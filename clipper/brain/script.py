"""Writes one original dog-podcast episode: a short dialogue between the host and 1-3 guests that works
a sponsor's product in, in a form that is safe to post.

LLM path follows each character's personality brief. With no API key a template script is used, so the
whole generate path still runs for free. Either way the result is checked against the banned-claims
list (no "guaranteed", "risk-free", betting language...) and must contain a spoken sponsor disclosure.
"""

import logging
import random
import re

from pydantic import BaseModel, Field

from .. import llm

log = logging.getLogger(__name__)

MAX_LINE_WORDS = 32

# Always banned, on top of a campaign's own banned_claims. Prediction-market ads are only allowed when
# framed as trading, and regulators are targeting win/risk-free claims.
DEFAULT_BANNED = [
    "guaranteed", "risk-free", "risk free", "can't lose", "cannot lose", "sure thing", "free money",
    "get rich", "bet", "bets", "betting", "gamble", "gambling", "parlay",
]


class ScriptLine(BaseModel):
    speaker: str = Field(description="a character id from the cast")
    text: str = Field(description="what they say, plain words, max 30 words")


class Script(BaseModel):
    title: str = Field(description="episode title, max 60 chars")
    hook: str = Field(description="on-screen text for the first 3 seconds, max 8 words")
    lines: list[ScriptLine] = Field(description="8 to 14 lines, host opens and closes")


SYSTEM = ("You write funny, fast two-to-four-dog podcast scenes for short vertical video. "
          "The humor comes from character, never from claims about money.")

PROMPT = """Write one episode (35-50 seconds spoken, 90-130 words total) of the dog podcast "{show}".

Sponsor: {brand}
What to say about it (work in two of these, naturally):
{points}
Topic for today: {topic}

Cast (use these exact ids as `speaker`):
{cast}

Rules:
- The host opens with the hook and closes the episode. Guests react in their own personality.
- Mention that the episode is sponsored by {brand} once, out loud, in plain words (e.g. "this episode is sponsored by {brand}").
- Frame the product as trading or using a tool. Never promise or imply winnings, profit or safety.
- NEVER use these words or ideas: {banned}.
- Do NOT spell accents phonetically (no "ye" for "you", no dropped letters): the voice engine adds the accent.
  Show accent and personality through word choice and rhythm only.
- Keep jokes on the characters and the situation, not on the way anyone talks.
- Every line is at most {max_words} words."""


def banned_hits(text: str, banned: list[str]) -> list[str]:
    low = text.lower()
    hits = []
    for term in banned:
        t = term.lower().strip()
        if t and re.search(rf"(?<![a-z']){re.escape(t)}(?![a-z'])", low):
            hits.append(term)
    return hits


def check(script: Script, cast_ids: set[str], banned: list[str], brand: str) -> list[str]:
    """Everything wrong with a script, as human-readable strings. Empty list = good to go."""
    problems = []
    text = " ".join(line.text for line in script.lines) + " " + script.hook
    if not 6 <= len(script.lines) <= 16:
        problems.append(f"needs 6 to 16 lines, has {len(script.lines)}")
    for line in script.lines:
        if line.speaker not in cast_ids:
            problems.append(f"unknown speaker '{line.speaker}'")
        if len(line.text.split()) > MAX_LINE_WORDS:
            problems.append(f"a line is longer than {MAX_LINE_WORDS} words")
    if script.lines and script.lines[0].speaker != "host":
        problems.append("the host must speak first")
    if hits := banned_hits(text, banned):
        problems.append(f"banned words: {', '.join(sorted(set(hits)))}")
    if "sponsor" not in text.lower() or (brand and brand.lower() not in text.lower()):
        problems.append(f"no spoken sponsor disclosure naming {brand or 'the brand'}")
    return problems


def pick_cast(characters: dict, n_guests: int | None = None, rng: random.Random | None = None,
              avoid: list[str] | None = None) -> list[dict]:
    """The host plus 1-3 guests. `avoid` (ids used in recent episodes) is skipped while enough others remain."""
    rng = rng or random.Random()
    host = characters.get("host")
    guests = list(characters.get("guests", []))
    if not host or not guests:
        raise ValueError("config/characters.yaml needs a host and at least one guest")
    n = n_guests if n_guests else rng.randint(1, min(3, len(guests)))
    n = max(1, min(n, 3, len(guests)))
    fresh = [g for g in guests if g["id"] not in (avoid or [])]
    pool = fresh if len(fresh) >= n else guests
    return [host, *rng.sample(pool, n)]


def _cast_text(cast: list[dict]) -> str:
    lines = []
    for c in cast:
        accent = f"; accent: {c['accent']}" if c.get("accent") else ""
        lines.append(f"- {c['id']} ({c.get('name', c['id'])}, {c.get('species', 'dog')}): "
                     f"{c.get('personality', '').strip()}{accent}")
    return "\n".join(lines)


def fallback(brand: str, points: list[str], topic: str, cast: list[dict], show: str) -> Script:
    """Free template script: plain, safe, and guaranteed to pass check()."""
    guests = [c for c in cast if c["id"] != "host"]
    g1, g2 = guests[0], guests[-1]
    p1 = points[0] if points else f"{brand} is worth a look"
    p2 = points[1] if len(points) > 1 else p1
    lines = [
        ("host", f"Welcome to {show}. Today: {topic or brand}, and yes, this episode is sponsored by {brand}."),
        (g1["id"], f"Sponsored? I came here for the snacks. What is {brand}?"),
        ("host", f"{p1}. That's it. That's the pitch."),
        (g1["id"], "That sounds too simple. What's the catch?"),
        ("host", f"No catch, but trading always carries risk, so do your homework. Also: {p2}."),
        (g2["id"], "Fine. That is actually useful."),
        ("host", f"Check out {brand} through the link, and see you next episode."),
    ]
    return Script(title=f"{topic or brand} with the dogs"[:60], hook=f"Dogs explain {brand}"[:60],
                  lines=[ScriptLine(speaker=s, text=t) for s, t in lines])


def write_script(camp: dict, cast: list[dict], topic: str = "", show: str = "Talkin' Dogs") -> Script:
    brief = camp.get("brief", {})
    brand = camp.get("brand", camp.get("creator", ""))
    points = brief.get("talking_points", [])
    banned = DEFAULT_BANNED + list(brief.get("banned_claims", []))
    cast_ids = {c["id"] for c in cast}
    prompt = PROMPT.format(show=show, brand=brand, topic=topic or f"what {brand} is", cast=_cast_text(cast),
                           points="\n".join(f"- {p}" for p in points) or f"- {brand}",
                           banned=", ".join(f'"{b}"' for b in banned), max_words=MAX_LINE_WORDS)
    if llm.available():
        for attempt in range(2):
            try:
                script = llm.ask_json(prompt, Script, SYSTEM)
            except Exception as e:
                log.warning("LLM script failed (%s); using the template", e)
                break
            problems = check(script, cast_ids, banned, brand)
            if not problems:
                return script
            log.warning("Script attempt %d rejected: %s", attempt + 1, "; ".join(problems))
            prompt += f"\n\nYour previous draft was rejected: {'; '.join(problems)}. Fix every problem."
    script = fallback(brand, points, topic, cast, show)
    problems = check(script, cast_ids, banned, brand)
    if problems:  # the campaign's own talking points broke a rule: a person has to fix the brief
        raise ValueError(f"Template script failed checks ({'; '.join(problems)}). Fix the campaign brief.")
    return script
