"""Drive the real page on the timeline clock, grab true 2x frames, and log every action.

Headless Chromium screencasts at CSS-pixel size even with deviceScaleFactor 2, so frames come from
Page.captureScreenshot with a scale-2 clip (re-rasterised, ~0.27 s each). To still get a smooth video
the whole page runs `slow` times slower: CSS animations via the Animation domain, our own actions,
typing and scrolling by stretching the clock. Boxes and points are logged in 1600x900 page pixels."""
import base64
import json
import math
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

PAGE_W, PAGE_H = 1600, 900
SCALE = 2
CLIP = {"x": 0, "y": 0, "width": PAGE_W, "height": PAGE_H, "scale": SCALE}
JPEG_QUALITY = 90
SETTLE_MS = 1500        # fonts / first render before the clock starts
HOVER_LEAD = 0.08       # real mouse lands just before the drawn cursor's click
SCROLL_SECONDS = 0.7
HEADER_OFFSET = 72      # sticky header height when scrolling a section into view
TYPE_DELAY_MS = 45
POINTER_ACTIONS = {"move", "click", "upload"}
AUTO_TARGET_FPS = 34.0      # effective (video) fps to guarantee when auto-calibrating slow
MIN_SLOW, MAX_SLOW = 2.0, 10.0
CALIBRATION_FRAMES = 6


def slow_for_fps(fps, target=AUTO_TARGET_FPS):
    """Smallest half-step slow whose effective fps (capture fps x slow) reaches target."""
    if fps <= 0:
        return MAX_SLOW
    slow = math.ceil(target / fps * 2) / 2
    return max(MIN_SLOW, min(MAX_SLOW, slow))


def _measure_capture_fps(page, cdp):
    """Conservative capture fps (80th-percentile slow frame) mirroring the recording loop."""
    samples = []
    for _ in range(CALIBRATION_FRAMES):
        scroll = page.evaluate("() => [window.scrollX, window.scrollY]")
        clip = dict(CLIP, x=scroll[0], y=scroll[1])
        t0 = time.monotonic()
        shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": JPEG_QUALITY, "clip": clip,
                                                    "optimizeForSpeed": True})
        base64.b64decode(shot["data"])
        samples.append(time.monotonic() - t0)
    samples.sort()
    return 1.0 / max(samples[int(len(samples) * 0.8)], 1e-3)

SCROLL_TARGET = """([selector, offset]) => {
  const el = document.querySelector(selector);
  return el.matches('header, header *') ? 0
    : Math.max(0, el.getBoundingClientRect().top + window.scrollY - offset);
}"""


class RecordError(RuntimeError):
    pass


def resolve(page, step):
    selector = step["selector"]
    loc = page.locator(selector)
    if loc.count() == 0 or not loc.first.is_visible():
        raise RecordError(f"{step.get('chapter', '?')}: {selector} not found or not visible")
    b = loc.first.bounding_box()
    box = [round(b["x"], 1), round(b["y"], 1), round(b["width"], 1), round(b["height"], 1)]
    point = [round(b["x"] + b["width"] / 2, 1), round(b["y"] + b["height"] / 2, 1)]
    return box, point


def _perform(page, step, root, slow, capture=None):
    """Run one step; return the action-log fields (box / point / scale) for it.

    When `capture` is given, scrolling and typing grab frames while they animate the page."""
    do = step["do"]
    entry = {"point": None, "box": None, "scale": step.get("scale")}
    if do in POINTER_ACTIONS:
        box, point = resolve(page, step)
        entry.update(box=box, point=point)
        page.mouse.move(*point, steps=4)
        if do == "click":
            page.mouse.down()
            page.mouse.up()
        elif do == "upload":
            with page.expect_file_chooser() as chooser:
                page.mouse.down()
                page.mouse.up()
            chooser.value.set_files(str(root / step["file"]))
    elif do == "camera" and step["selector"] != "full":
        entry["box"], _ = resolve(page, step)
    elif do == "restore":
        if not page.locator(step["selector"]).count():
            raise RecordError(f"{step.get('chapter', '?')}: {step['selector']} not found")
        page.eval_on_selector(step["selector"], "el => el.click()")
    elif do == "type":
        if capture is None:
            page.keyboard.type(step["text"], delay=TYPE_DELAY_MS * slow)
        else:
            window = TYPE_DELAY_MS * slow / 1000
            for ch in step["text"]:
                page.keyboard.type(ch)
                t0 = time.monotonic()
                while True:
                    capture()
                    if time.monotonic() - t0 >= window:
                        break
    elif do == "key":
        page.keyboard.press(step["key"])
    elif do == "scroll":
        resolve(page, step)
        start = page.evaluate("() => window.scrollY")
        target = page.evaluate(SCROLL_TARGET, [step["selector"], HEADER_OFFSET])
        span = SCROLL_SECONDS * slow
        t0 = time.monotonic()
        while True:
            u = min(1.0, (time.monotonic() - t0) / span)
            eased = u * u * u * 4 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2
            page.evaluate("(y) => window.scrollTo(0, y)", start + (target - start) * eased)
            if u >= 1.0:
                break
            if capture is None:
                time.sleep(0.03)
            else:
                capture()
        page.evaluate("(y) => window.scrollTo(0, y)", target)
    return entry


def navigation_url(page_path, root=None):
    """Turn a URL, file:// address or local page path into a browser navigation target."""
    text = str(page_path).strip()
    if urlparse(text).scheme.lower() in ("http", "https", "file"):
        return text
    path = Path(text)
    if not path.is_absolute() and root is not None:
        path = Path(root) / path
    return path.resolve().as_uri()


def record(timeline, page_path, out, slow=None, root=None, wait_until="load", settle_ms=SETTLE_MS, timeout_ms=30000,
           target_fps=AUTO_TARGET_FPS):
    """Capture frames for the timeline; slow=None auto-calibrates from the measured capture rate.

    Returns (frames, actions, slow) where slow is the factor actually used."""
    out = Path(out)
    root = Path(root) if root else Path.cwd()
    target = navigation_url(page_path, root)
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.jpg"):
        old.unlink()
    frames, actions = [], []
    steps = timeline["steps"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": PAGE_W, "height": PAGE_H},
                                device_scale_factor=SCALE, accept_downloads=True)
        try:
            response = page.goto(target, wait_until=wait_until or "load", timeout=timeout_ms)
        except Exception as exc:
            browser.close()
            raise RecordError(f"cannot open {target}: {exc}") from exc
        if response is not None and response.status >= 400:
            browser.close()
            raise RecordError(f"cannot open {target}: HTTP {response.status}")
        page.wait_for_timeout(settle_ms)
        page.mouse.move(1300, 760)
        cdp = page.context.new_cdp_session(page)
        cdp.send("Animation.enable")
        if slow is None:
            fps = _measure_capture_fps(page, cdp)
            slow = slow_for_fps(fps, target_fps)
            print(f"  auto slow={slow:g} (capture {fps:.1f} fps, target >= {target_fps:.0f} fps effective)",
                  file=sys.stderr)
        cdp.send("Animation.setPlaybackRate", {"playbackRate": 1.0 / slow})
        mono0 = time.monotonic()
        clock = lambda: (time.monotonic() - mono0) / slow  # noqa: E731 - video time

        def capture():
            """Grab one frame at the current video time (also used during scroll and typing)."""
            now = clock()
            # CDP clip coordinates are document coordinates; offset by the scroll position so the
            # captured frame is always the current 1600x900 viewport.
            scroll = page.evaluate("() => [window.scrollX, window.scrollY]")
            clip = dict(CLIP, x=scroll[0], y=scroll[1])
            shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": JPEG_QUALITY, "clip": clip,
                                                        "optimizeForSpeed": True})
            name = f"{len(frames):06d}.jpg"
            (frames_dir / name).write_bytes(base64.b64decode(shot["data"]))
            frames.append({"t": round(now, 4), "file": f"frames/{name}"})

        i = 0
        while True:
            now = clock()
            if i < len(steps):
                step = steps[i]
                lead = HOVER_LEAD if step["do"] in POINTER_ACTIONS else 0.0
                if now >= step["t"] - lead:
                    try:
                        entry = _perform(page, step, root, slow, capture)
                    except RecordError:
                        page.screenshot(path=str(out / "error.png"))
                        raise
                    late = now - (step["t"] - lead)
                    if late > 0.15:
                        print(f"  warn: {step['chapter']} {step['do']} ran {late:.2f}s late", file=sys.stderr)
                    actions.append({"t": round(now + lead, 3), "do": step["do"], "chapter": step["chapter"], **entry})
                    i += 1
                    continue
            if now >= timeline["total"]:
                break
            capture()
        browser.close()
    if not frames:
        raise RecordError("no frames captured")
    span = frames[-1]["t"] - frames[0]["t"]
    print(f"  recorded {len(frames)} frames, {len(frames) / max(span, 1e-6):.1f} fps effective (slow={slow})", file=sys.stderr)
    (out / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
    (out / "actions.json").write_text(json.dumps(actions, indent=1), encoding="utf-8")
    return frames, actions, slow
