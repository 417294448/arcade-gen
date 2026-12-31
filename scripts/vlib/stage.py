"""Intro/outro and kinetic chapter card motion graphics: an HTML scene seeked frame by frame in headless Chromium.

Each frame is a transparent 1920x1080 PNG that the renderer composites between the backdrop and the
browser window. Timing comes from the timeline's `stage` marks, so the logo lock lines up with the
audio hit and the hook headline with the first narration line. Frames are cached per scene and only
re-rendered when the template, the scene parameters or the duration change."""
import base64
import hashlib
import json
import mimetypes
import re
from pathlib import Path

from vlib import fx
from vlib.config import hex_rgb, resolve, style_of
from vlib.timeline import CARD

FPS = 30
TEMPLATES = {"cinematic": Path(__file__).with_name("stage.html"), "kinetic": Path(__file__).with_name("kinetic.html")}
VENDOR = Path(__file__).with_name("vendor") / "gsap"
GSAP_FILES = ("gsap.min.js", "CustomEase.min.js", "DrawSVGPlugin.min.js")
FONT_DIR = Path(__file__).with_name("fonts")
VIEW_W, VIEW_H = 1920, 1080
DEFAULT_BRAND = (109, 94, 246)
PALETTES = {
    "dark": {"fg": "#FFFFFF", "fg2": "rgba(255,255,255,0.68)", "shine": "rgba(255,255,255,0.85)"},
    "light": {"fg": "#0F1B2D", "fg2": "rgba(15,27,45,0.62)", "shine": "rgba(255,255,255,0.9)"},
}


def theme_of(config):
    return "light" if str(config.get("theme") or "").lower() == "light" else "dark"


def luminance(rgb):
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255


def palette(config):
    brand = hex_rgb(config.get("brand_color"), DEFAULT_BRAND)
    colors = dict(PALETTES[theme_of(config)])
    colors["brand"] = "#%02X%02X%02X" % brand
    colors["hltext"] = "#0F1B2D" if luminance(brand) > 0.6 else "#FFFFFF"
    return colors


def lang_text(value, lang):
    """Config strings may be plain or per-language objects ({"en": ..., "zh": ...})."""
    if isinstance(value, dict):
        return str(value.get(lang) or value.get("en") or "")
    return str(value or "")


def logo_aspect(path):
    path = Path(path)
    if path.suffix.lower() == ".svg":
        head = path.read_text(encoding="utf-8")[:2000]
        box = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
        size = re.search(r'\swidth="([\d.]+)[^"]*"[^>]*\sheight="([\d.]+)', head)
        m = box or size
        w, h = (float(m.group(1)), float(m.group(2))) if m else (4.0, 1.0)
        return w / h if h else 4.0
    from PIL import Image
    with Image.open(path) as img:
        return img.width / img.height


def _data_uri(path):
    path = Path(path)
    mime = "image/svg+xml" if path.suffix.lower() == ".svg" else (mimetypes.guess_type(path.name)[0] or "image/png")
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def inline_svg(path):
    """SVG markup with its XML declaration and DOCTYPE stripped; "" for non-SVG files."""
    if not path or Path(path).suffix.lower() != ".svg":
        return ""
    text = Path(path).read_text(encoding="utf-8-sig")
    text = re.sub(r"<\?xml[^>]*\?>\s*", "", text, count=1)
    text = re.sub(r"<!DOCTYPE[^>]*>\s*", "", text, count=1, flags=re.IGNORECASE)
    return text


def template_text(style):
    """Scene HTML with the bundled fonts inlined; kinetic also inlines the vendored GSAP scripts."""
    text = TEMPLATES.get(style, TEMPLATES["cinematic"]).read_text(encoding="utf-8")
    text = text.replace("/*__FONTS__*/", font_css())
    if style == "kinetic":
        js = "\n".join((VENDOR / name).read_text(encoding="utf-8") for name in GSAP_FILES)
        text = text.replace("/*__GSAP__*/", js)
    return text


def _font_uris():
    return {"en": (FONT_DIR / "Inter-SemiBold.ttf").resolve().as_uri(),
            "en_bold": (FONT_DIR / "Inter-Bold.ttf").resolve().as_uri(),
            "zh": (FONT_DIR / "NotoSansSC-VF.ttf").resolve().as_uri(),
            "zh_bold": (FONT_DIR / "NotoSansSC-VF.ttf").resolve().as_uri()}


def font_css():
    """@font-face rules for the bundled fonts, inlined into the templates (not scene params, so the
    cinematic params stay unchanged). Inter is two static faces; Noto Sans SC is one variable file
    declared at every weight the templates use."""
    uris = _font_uris()
    faces = [("Inter", 600, uris["en"]), ("Inter", 700, uris["en_bold"])]
    faces += [("Noto Sans SC", weight, uris["zh_bold"] if weight == 700 else uris["zh"])
              for weight in (400, 500, 600, 700)]
    return "\n".join(f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: {weight}; '
                     f'src: url("{uri}") format("truetype"); }}'
                     for family, weight, uri in faces)


def pick_logo(config, project):
    """(path, tint): light themes prefer logo_light; a light-on-dark logo is tinted to the text color."""
    light = theme_of(config) == "light"
    if light and config.get("logo_light"):
        path = resolve(project, config["logo_light"])
        if path.exists():
            return path, False
    if config.get("logo"):
        path = resolve(project, config["logo"])
        if path.exists():
            return path, light
    return None, False


def read_storyboard(project):
    """storyboard.json for the effect plan; None (no overrides, no steps) when it cannot be read
    or its structure is unusable."""
    try:
        data = json.loads((Path(project) / "storyboard.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("chapters"), list):
        return None
    return data if all(isinstance(c, dict) for c in data["chapters"]) else None


def backdrop_top(config):
    """Top color of the renderer's backdrop gradient, which sits behind the chapter cards."""
    from vlib.render import theme_colors     # render imports this module, so import late
    top = theme_colors(theme_of(config), hex_rgb(config.get("brand_color"), DEFAULT_BRAND))[0]
    return "#%02X%02X%02X" % hex_rgb((config.get("background") or {}).get("top"), top)


def scenes(tl, config, project, lang, style="cinematic", fps=FPS):
    """Scene parameters for the intro and outro (and kinetic chapter cards), with marks relative to
    each scene's start. Cinematic params are unchanged; kinetic adds its template fields and cards."""
    marks = tl.get("stage") or {}
    logo, tint = pick_logo(config, project)
    base = {"lang": lang, "colors": palette(config),
            "logo": _data_uri(logo) if logo else "", "logo_tint": tint,
            "logo_aspect": logo_aspect(logo) if logo else 1.0,
            "brand_name": str(config.get("brand_name") or config.get("window_title") or config.get("slug") or "")}
    if style == "kinetic":
        base.update({"style": "kinetic", "fps": fps, "logo_svg": inline_svg(logo),
                     "colors": dict(base["colors"], bg=backdrop_top(config))})
    out = {}
    intro = marks.get("intro")
    if intro:
        rel = {k: round(v - intro["start"], 3) for k, v in intro.items() if k not in ("start", "end")}
        out["intro"] = dict(base, mode="intro", start=intro["start"], duration=round(intro["end"] - intro["start"], 3),
                            marks=rel, hook=tl["chapters"][0].get("hook", ""))
    outro = marks.get("outro")
    if outro:
        card = (config.get("end_card") or {}).get(lang) or (config.get("end_card") or {}).get("en") or {}
        rel = {k: round(v - outro["start"], 3) for k, v in outro.items() if k not in ("start", "end")}
        out["outro"] = dict(base, mode="outro", start=outro["start"], duration=round(outro["end"] - outro["start"], 3),
                            marks=rel, title=card.get("title", ""), subtitle=card.get("subtitle", ""),
                            url=str(config.get("repo") or ""), legal=lang_text(config.get("legal"), lang))
    if style == "kinetic":
        for card in marks.get("cards") or []:
            out[f"card-{card['id']}"] = dict(base, mode="card", start=card["start"], duration=CARD,
                                             number=card["number"], total=card["total"], title=card["title"], marks={})
        plan = fx.plan(tl, read_storyboard(project), config, lang)
        if plan:
            for warning in plan["warnings"]:
                print(f"  [warning] {warning}", flush=True)
            for kind, params in out.items():
                params["fx"] = plan["cards"][kind[5:]] if kind.startswith("card-") else plan[kind]
    return out


def scene_key(params):
    blob = template_text(params.get("style", "cinematic")) + json.dumps(params, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def frame_count(params):
    return max(1, round(params["duration"] * params.get("fps", FPS)))


def render_scene(params, out_dir, page=None):
    """Write <out_dir>/00000.png ... for one scene; returns the frame count."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    html = template_text(params.get("style", "cinematic")).replace(
        "/*__STAGE__*/", "window.STAGE = " + json.dumps(params, ensure_ascii=False).replace("</", "<\\/") + ";")
    scene = out_dir / "scene.html"
    scene.write_text(html, encoding="utf-8")
    count, fps = frame_count(params), params.get("fps", FPS)
    page.goto(scene.resolve().as_uri())
    page.evaluate("() => window.ready")
    for n in range(count):
        t = n / fps
        page.evaluate("t => window.seek(t)", t)
        try:
            page.screenshot(path=str(out_dir / f"{n:05d}.png"), omit_background=True)
        except PlaywrightTimeoutError:
            # One retry for a slow frame (seek is a pure function of t, so re-seek and shoot again).
            page.evaluate("t => window.seek(t)", t)
            page.screenshot(path=str(out_dir / f"{n:05d}.png"), omit_background=True)
    return count


def ensure_stage(tl, config, project, lang, cache, fps=FPS):
    """Render (or reuse) the stage frames for the config's style;
    returns {kind: {"dir", "start", "count", "fps"}}."""
    style = style_of(config)
    root = Path(cache) / "stage"
    todo, result = [], {}
    for kind, params in scenes(tl, config, project, lang, style=style, fps=fps).items():
        out_dir = root / kind
        key, count = scene_key(params), frame_count(params)
        result[kind] = {"dir": str(out_dir), "start": params["start"], "count": count,
                        "fps": params.get("fps", FPS)}
        meta = out_dir / "meta.json"
        try:
            current = json.loads(meta.read_text(encoding="utf-8")).get("key") == key
        except (OSError, ValueError):
            current = False
        if not (current and (out_dir / f"{count - 1:05d}.png").exists()):
            todo.append((kind, params, out_dir, meta, key))
    if todo:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": VIEW_W, "height": VIEW_H}, device_scale_factor=1)
            for kind, params, out_dir, meta, key in todo:
                print(f"  stage: rendering {kind} ({frame_count(params)} frames)", flush=True)
                render_scene(params, out_dir, page)
                meta.write_text(json.dumps({"key": key}), encoding="utf-8")
            browser.close()
    else:
        print("  stage: reusing cached stage frames", flush=True)
    return result
