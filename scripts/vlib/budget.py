"""Size-budget and frame-rate rules shared by compose, build and QA."""

AUDIO_KBPS = 128
SIZE_HEADROOM = 0.95        # container overhead + rate-control overshoot
MIN_VIDEO_KBPS, MAX_VIDEO_KBPS = 300, 8000
FPS60_MIN_KBPS = 1528       # 60 fps only when the size budget can feed it (calibrated, see operations.md)


def video_kbps(max_bytes, duration, audio_kbps=AUDIO_KBPS, headroom=SIZE_HEADROOM):
    """Video bitrate that, with the audio track, fills `headroom` of the size budget."""
    budget = max_bytes * 8 / 1000 * headroom / max(duration, 0.1)
    return int(max(MIN_VIDEO_KBPS, min(MAX_VIDEO_KBPS, budget - audio_kbps)))


def max_bytes(config):
    """Size budget in bytes from qa.max_mb (default 10 MB)."""
    return int(float((config.get("qa") or {}).get("max_mb", 10)) * 1024 * 1024)


def output_fps(config, total):
    """Output frame rate: video.fps 30/60, or 'auto' -> 60 when the bitrate budget allows, else 30."""
    raw = (config.get("video") or {}).get("fps")
    if raw in (30, 60):
        return int(raw)
    if raw == "auto":
        return 60 if video_kbps(max_bytes(config), total) >= FPS60_MIN_KBPS else 30
    return 30


def capture_target_fps(fps):
    """Recorder capture rate for an output frame rate (a little above it to leave sampling margin)."""
    return 34.0 if fps <= 30 else 64.0
