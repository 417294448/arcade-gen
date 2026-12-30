"""Fast pre-record framing preview: run the storyboard on the live page and simulate camera crops.

Drives every step with Playwright (slow=1.0, no frame capture), screenshots each camera target, then
re-crops those screenshots with the renderer's camera/cursor/callout geometry. Returns framing warnings
for subtitle-band camera nudges and misplaced/clipped callout pills, and writes preview images plus a
contact sheet under <project>/.vproduce/preview/<lang>/."""
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from vlib.camera import CAMERA_MOVE, CURSOR_HOME
from vlib.config import hex_rgb
from vlib.framing import analyze, to_window
from vlib.record import PAGE_H, PAGE_W, RecordError, _perform, navigation_url
from vlib.render import (BAR_H, CONTENT_H, CONTENT_W, DEFAULT_BRAND, configure_fonts, rounded_mask, text_font)

CLICK_WAIT_MS = 800
CAMERA_WAIT_MS = 700
TYPE_WAIT_MS = 220
STEP_WAIT_MS = 80
INTER_MIN_WAIT, INTER_MAX_WAIT = 0.1, 0.35
THUMB_W = 640
PREVIEW_META = "meta.json"


def preview_dir(project, lang):
    return Path(project).resolve() / ".vproduce" / "preview" / lang


def preview_is_current(project, lang, key):
    """True when a previous preview for the exact same key finished with zero warnings."""
    meta = preview_dir(project, lang) / PREVIEW_META
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("key") == key and data.get("warnings") == 0


def collect_shots(steps, page, project, out_dir):
    """Run the storyboard once, logging actions and screenshotting every zoomed camera step."""
    actions, shots = [], []
    prev_t = None
    for step in steps:
        t = step["t"]
        if prev_t is not None:
            page.wait_for_timeout(int(max(INTER_MIN_WAIT, min(INTER_MAX_WAIT, t - prev_t)) * 1000))
        prev_t = t
        try:
            entry = _perform(page, step, project, 1.0)
        except RecordError as exc:
            page.screenshot(path=str(out_dir / "error.png"))
            raise SystemExit(f"[error] {step['chapter']} t={t:.2f} {step['do']} "
                             f"{step.get('selector') or step.get('text') or step.get('key', '')}: {exc}")
        actions.append({"t": round(t, 3), "do": step["do"], "chapter": step["chapter"], **entry})
        do = step["do"]
        if do in ("click", "restore"):
            page.wait_for_timeout(CLICK_WAIT_MS)
        elif do == "camera":
            page.wait_for_timeout(CAMERA_WAIT_MS)
            if step["selector"] != "full":
                shots.append({"step": step, "t": round(t + CAMERA_MOVE, 3), "png": page.screenshot(type="png")})
        elif do == "type":
            page.wait_for_timeout(TYPE_WAIT_MS)
        else:
            page.wait_for_timeout(STEP_WAIT_MS)
    return actions, shots


def draw_preview(png, results, lang, brand):
    """Crop a full-page screenshot with the analyzed camera and overlay cursor + callout pill."""
    img = Image.open(io.BytesIO(png)).convert("RGB")
    crop = img.resize((CONTENT_W, CONTENT_H), Image.LANCZOS, box=results["view"]).convert("RGBA")
    cam = results["cam"]
    cx, cy = to_window(*cam["cursor"], (cam["cx"], cam["cy"], cam["scale"]))
    py = cy - BAR_H
    if 0 <= cx <= CONTENT_W and 0 <= py <= CONTENT_H:
        d = ImageDraw.Draw(crop)
        d.ellipse((cx - 12, py - 12, cx + 12, py + 12), outline=(255, 255, 255, 235), width=3)
        d.ellipse((cx - 5, py - 5, cx + 5, py + 5), fill=(*brand, 255))
    callout = results["callout"]
    if callout and callout["inside"]:
        w, h = callout["w"], callout["h"]
        pill = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        pill.paste((*brand, 245), (0, 0), rounded_mask((w, h), h // 2))
        ImageDraw.Draw(pill).text((w / 2, h / 2), callout["text"], font=text_font(lang, 24),
                                  fill=(255, 255, 255, 255), anchor="mm")
        crop.alpha_composite(pill, (int(callout["x"]), int(callout["y"] - BAR_H)))
    return crop.convert("RGB")


def build_contact(rows, path, lang):
    """Two-column contact sheet of all camera previews with chapter/camera captions."""
    if not rows:
        return
    tw, th, cap = THUMB_W, round(THUMB_W * CONTENT_H / CONTENT_W), 34
    cols = 2
    grid_rows = (len(rows) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 12, grid_rows * (th + cap) + (grid_rows + 1) * 12),
                      (18, 18, 24))
    d = ImageDraw.Draw(sheet)
    f = text_font(lang, 17)
    for i, (img, label) in enumerate(rows):
        gx, gy = i % cols, i // cols
        x, y = 12 + gx * (tw + 12), 12 + gy * (th + cap + 12)
        sheet.paste(img.resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 4, y + th + cap / 2), label, font=f, fill=(225, 228, 240), anchor="lm")
    sheet.save(path, quality=86)


def run_preview(project, lang, config, timeline, page_value, log=print, cache_key=None):
    """Drive the storyboard once, write preview images and return (warning_count, out_dir)."""
    project = Path(project).resolve()
    out_dir = preview_dir(project, lang)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.jpg"):
        old.unlink()

    rec = config.get("record") or {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": PAGE_W, "height": PAGE_H}, device_scale_factor=1)
        target = navigation_url(page_value, project)
        response = page.goto(target, wait_until=rec.get("wait_until", "load"), timeout=rec.get("timeout_ms", 30000))
        if response is not None and response.status >= 400:
            browser.close()
            raise SystemExit(f"[error] cannot open {target}: HTTP {response.status}")
        page.wait_for_timeout(rec.get("settle_ms", 1500))
        page.mouse.move(*CURSOR_HOME)
        actions, shots = collect_shots(timeline["steps"], page, project, out_dir)
        browser.close()

    configure_fonts(config.get("fonts"))
    brand = hex_rgb(config.get("brand_color"), DEFAULT_BRAND)
    rows, warning_count = [], 0
    for i, shot in enumerate(shots):
        step = shot["step"]
        res = analyze(shot["t"], timeline, actions, lang)
        cam, view = res["cam"], res["view"]
        img = draw_preview(shot["png"], res, lang, brand)
        img.save(out_dir / f"cam_{i:02d}_{step['chapter']}.jpg", quality=86)
        co = res["callout"]
        co_text = f" callout@{int(co['x'])},{int(co['y'])}" if co and co["w"] else ""
        flag = " [warn]" if res["warnings"] else ""
        log(f"  preview {i:02d} {step['chapter']:<10s} t={shot['t']:6.2f} cam=({cam['cx']:.0f},{cam['cy']:.0f},{cam['scale']:.2f}) "
            f"view=({view[0]:.0f},{view[1]:.0f})-({view[2]:.0f},{view[3]:.0f}) "
            f"cursor=({cam['cursor'][0]:.0f},{cam['cursor'][1]:.0f}){co_text}{flag}")
        for warning in res["warnings"]:
            warning_count += 1
            log(f"  [warn] {step['chapter']}: {warning}")
        label = f"{i:02d}  {step['chapter']}  cam=({cam['cx']:.0f},{cam['cy']:.0f},{cam['scale']:.2f})" + \
                ("   ! " + res["warnings"][0][:60] if res["warnings"] else "")
        rows.append((img, label))

    build_contact(rows, out_dir / "contact.jpg", lang)
    if cache_key is not None:
        (out_dir / PREVIEW_META).write_text(
            json.dumps({"key": cache_key, "warnings": warning_count}), encoding="utf-8")
    log(f"  preview: {len(shots)} camera shots -> {out_dir}")
    if warning_count:
        log(f"  preview: {warning_count} framing warning(s)")
    else:
        log("  preview: no framing warnings")
    return warning_count, out_dir
