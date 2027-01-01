"""Easing curves, shutter-time sampling and motion-blur sizing for the kinetic style."""
import math

SHUTTER = 0.42          # open-shutter fraction of a frame (180-degree shutter)
BLUR_SPACING = 2.0      # page px of travel covered by one extra blur sample
MAX_BLUR_SAMPLES = 8


def _cubic(s, p1, p2):
    return 3 * (1 - s) ** 2 * s * p1 + 3 * (1 - s) * s * s * p2 + s ** 3


def _slope(s, p1, p2):
    return 3 * (1 - s) ** 2 * p1 + 6 * (1 - s) * s * (p2 - p1) + 3 * s * s * (1 - p2)


def cubic_bezier(x1, y1, x2, y2):
    """CSS cubic-bezier(x1, y1, x2, y2) easing as a function of progress u in [0, 1]."""
    def ease(u):
        u = min(1.0, max(0.0, u))
        if u == 0.0 or u == 1.0:
            return u
        lo, hi = 0.0, 1.0
        s = u
        for _ in range(8):
            err = _cubic(s, x1, x2) - u
            if abs(err) < 1e-12:
                break
            if err < 0:
                lo = s
            else:
                hi = s
            slope = _slope(s, x1, x2)
            nxt = s - err / slope if slope > 1e-9 else (lo + hi) / 2
            s = nxt if lo < nxt < hi else (lo + hi) / 2
        else:  # Newton stalled or wandered off: bisect the remaining bracket
            for _ in range(50):
                if _cubic(s, x1, x2) < u:
                    lo = s
                else:
                    hi = s
                s = (lo + hi) / 2
        return _cubic(s, y1, y2)
    return ease


ease_out = cubic_bezier(0.16, 1, 0.3, 1)       # expo out
soft = cubic_bezier(0.22, 1, 0.36, 1)
in_out = cubic_bezier(0.87, 0, 0.13, 1)        # expo in-out
glide = cubic_bezier(0.76, 0, 0.24, 1)         # quart in-out
ease_in = cubic_bezier(0.7, 0, 0.84, 0)        # expo in
back = cubic_bezier(0.34, 1.36, 0.64, 1)       # ~4% overshoot


def shutter_times(t, fps, n, shutter=SHUTTER):
    """n frame-sample times centred on t across the open-shutter interval."""
    if n == 1:
        return (t,)
    return tuple(t + shutter * ((j + 0.5) / n - 0.5) / fps for j in range(n))


def blur_samples(travel_px, spacing=BLUR_SPACING, cap=MAX_BLUR_SAMPLES):
    """Number of shutter samples needed to cover travel_px of motion in one frame."""
    return max(1, min(cap, math.ceil(travel_px / spacing)))
