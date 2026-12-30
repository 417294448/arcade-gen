"""Pre-record framing checks: mirror the renderer's camera / cursor / callout geometry on action logs.

The preview tool drives the storyboard on the live page (without recording) and feeds the resulting
action log here, so camera crops, subtitle-band nudges and callout pill placement can be verified in
about a minute instead of a full recording pass."""
from PIL import Image, ImageDraw

from vlib.camera import H as PAGE_H, W as PAGE_W, camera_at, camera_keys, cursor_at
from vlib.render import (BAR_H, CALLOUT_IN, CALLOUT_OUT, CONTENT_H, CONTENT_W, SUB_BAND_TOP, WIN_H, WIN_W,
                         WIN_Y, text_font)


def to_window(x, y, cam):
    """Map page CSS pixels to window pixels for a camera state (cx, cy, scale)."""
    cx, cy, s = cam
    kx, ky = s * CONTENT_W / PAGE_W, s * CONTENT_H / PAGE_H
    return (x - (cx - PAGE_W / s / 2)) * kx, BAR_H + (y - (cy - PAGE_H / s / 2)) * ky


def effective_camera(t, actions):
    """Camera state after the renderer's subtitle-band nudge; reports how far the nudge moved it."""
    keys = camera_keys(actions)
    pointer = [a for a in actions if a.get("point")]
    cx, cy, s = camera_at(t, keys)
    x, y, _ = cursor_at(t, pointer)
    sy = WIN_Y + BAR_H + (y - (cy - PAGE_H / s / 2)) * s * CONTENT_H / PAGE_H
    nudge = 0.0
    if sy > SUB_BAND_TOP and s > 1.0:
        cy2 = min(cy + (sy - SUB_BAND_TOP) / (s * CONTENT_H / PAGE_H), PAGE_H - PAGE_H / s / 2)
        nudge = cy2 - cy
        cy = cy2
    return {"cx": cx, "cy": cy, "scale": s, "nudge": nudge, "cursor": (x, y)}


def view_rect(cam):
    """Page-pixel rectangle visible at a camera state, clamped to the viewport."""
    cx, cy, s = cam
    w, h = PAGE_W / s, PAGE_H / s
    x0, y0 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
    return x0, y0, min(float(PAGE_W), x0 + w), min(float(PAGE_H), y0 + h)


def chapter_at(timeline, t):
    for chapter in timeline["chapters"]:
        if chapter["start"] <= t < chapter["end"]:
            return chapter
    return timeline["chapters"][-1]


def callout_info(chapter, pointer_actions, cam, lang):
    """Pill rectangle in window pixels for a chapter's callout, or None when the chapter has none."""
    text = chapter.get("callout")
    if not text:
        return None
    anchor = next((a for a in sorted(pointer_actions, key=lambda a: a["t"])
                   if chapter["start"] <= a["t"] < chapter["end"]), None)
    if anchor is None:
        return {"text": text, "x": 0, "y": 0, "w": 0, "h": 0, "inside": False,
                "reason": "chapter has callout text but no pointer action to anchor it"}
    f = text_font(lang, 24)
    tw = ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font=f)
    pw, ph = int(tw + 36), 46
    ax, ay = to_window(*anchor["point"], cam)
    x, y = ax + 24, ay - 24 - ph
    if x + pw > WIN_W - 12:
        x = ax - 24 - pw
    if y < BAR_H + 12:
        y = ay + 28
    inside = x >= 0 and x + pw <= WIN_W and y >= BAR_H and y + ph <= WIN_H
    return {"text": text, "anchor": anchor, "x": x, "y": y, "w": pw, "h": ph, "inside": inside,
            "reason": None if inside else "pill falls outside the window at this camera"}


def callout_window(chapter, pointer_actions, cam, lang):
    """Callout visibility window (t0, t1) for the chapter's anchor action."""
    anchor = next((a for a in sorted(pointer_actions, key=lambda a: a["t"])
                   if chapter["start"] <= a["t"] < chapter["end"]), None)
    if not chapter.get("callout") or anchor is None:
        return None
    return anchor["t"] + 0.3, chapter["end"] - CALLOUT_OUT


def analyze(t, timeline, actions, lang):
    """Camera, cursor and callout geometry for time t plus human-readable warnings."""
    cam = effective_camera(t, actions)
    pointer = [a for a in actions if a.get("point")]
    chapter = chapter_at(timeline, t)
    warnings = []
    if cam["nudge"] > 0.5:
        x, y = cam["cursor"]
        warnings.append(
            f"camera nudged {cam['nudge']:.0f}px down: cursor ({x:.0f},{y:.0f}) sits in the subtitle band while "
            f"zoomed; make the chapter's first step a `move` to a target near the camera subject")
    callout = callout_info(chapter, pointer, (cam["cx"], cam["cy"], cam["scale"]), lang)
    if callout and not callout["inside"]:
        warnings.append(f"callout \"{callout['text']}\": {callout['reason']}")
    return {"cam": cam, "view": view_rect((cam["cx"], cam["cy"], cam["scale"])), "callout": callout,
            "warnings": warnings}
