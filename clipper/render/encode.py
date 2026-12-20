"""One place that decides which H.264 encoder to use: hardware on a Mac, software x264 everywhere else
(Windows and Linux ffmpeg builds have no VideoToolbox)."""

import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def _has_videotoolbox() -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return "h264_videotoolbox" in out


def video_encoder_args(bitrate: str = "9M", high_profile: bool = True) -> list[str]:
    profile = ["-profile:v", "high"] if high_profile else []
    if _has_videotoolbox():
        return ["-c:v", "h264_videotoolbox", "-b:v", bitrate, *profile]
    return ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", *profile]
