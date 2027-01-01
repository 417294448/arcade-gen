"""Compose one 1920x1080 output frame: backdrop, intro/outro, browser window, camera crop, cursor, callout,
badge, subtitles.

Three effect styles share everything but the bookends and the camera feel: `classic` (logo fade-in, rising
window, static end card, slowly drifting backdrop), `cinematic` (pre-rendered HTML stage frames from
stage.py, static backdrop) and `kinetic` (same stage frames plus chapter cards, a glide camera with
motion blur, elastic callouts and the bundled Inter font)."""
import bisect
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from vlib.camera import H as PAGE_H, PRESS_ACTIONS, W as PAGE_W, camera_at, camera_keys, cursor_at, ease_in_out
from vlib.config import DEFAULTS, hex_rgb, mix_rgb, style_of
from vlib.motion import back, blur_samples, ease_in, ease_out, glide, in_out, shutter_times, soft
from vlib.srt import LEAD
from vlib.stage import FONT_DIR as STAGE_FONT_DIR, FPS as STAGE_FPS, theme_of
from vlib.storyboard import wrap
from vlib.timeline import RISE

OUT_W, OUT_H = 1920, 1080
SRC_SCALE = 2
DEFAULT_BRAND = (109, 94, 246)
DEFAULT_BG_TOP, DEFAULT_BG_BOTTOM = (11, 11, 26), (26, 20, 64)
WHITE = (255, 255, 255)
BACKDROP_OFFSET = (80, 60)                  # cinematic: fixed crop, a static backdrop costs no bitrate

WIN_W = 1652                                # ~86% of the frame width
BAR_H = 36
CONTENT_W, CONTENT_H = WIN_W, round(WIN_W * PAGE_H / PAGE_W)
WIN_H = BAR_H + CONTENT_H
WIN_X, WIN_Y = (OUT_W - WIN_W) // 2, (OUT_H - WIN_H) // 2
RADIUS = 16
SHADOW_BLUR, SHADOW_ALPHA = 40, 0.45

SUB_BOTTOM = 64
SUB_BAND_TOP = 860                          # keep camera targets above the subtitle band
SUB_FADE = 0.12
CALLOUT_DELAY, CALLOUT_IN, CALLOUT_OUT, CALLOUT_RISE = 0.3, 0.35, 0.4, 12
BADGE_SLIDE = 0.4
INTRO_LOGO_END, INTRO_RISE_END, INTRO_RISE = 1.6, 3.2, 120   # classic intro
OUTRO_FADE = 0.6
KINETIC_CAMERA_MOVE = 0.9                   # kinetic camera push takes a little longer, eased by glide
CARD_IN, CARD_OUT = 0.25, 0.35              # chapter card window pose (in fast, so the card shows)
CARD_SCALE, CARD_DROP = 0.12, 70            # chapter card: window shrinks to 0.88 and drops 70 px
CALLOUT_POP = 0.14                          # kinetic callout scales 0.86 -> 1.0 with a back overshoot
CALLOUT_FLY = 20                            # kinetic callout slides up 20 px while popping in
SUB_WORD_DUR, SUB_WORD_RISE = 0.16, 14      # kinetic subtitle tokens pop up 14 px in 0.16 s, staggered
SUB_STAGGER = {"zh": 0.03, "en": 0.035}
WIPE_IN = 0.30                              # kinetic chapter wipe: brand arc sweeps the frame just before the card
WIPE_THICK, WIPE_EDGE = 700, 70             # arc band thickness and its light leading edge
TILT_DEG, TILT_FOCAL = 6.0, 2.2             # kinetic card pose: window rotateX amount and focal length (× height)
CLICK_ZOOM, CLICK_ZOOM_DUR = 0.045, 0.36    # kinetic click feedback: short zoom pulse around the click point
COMPARE_AFTER, COMPARE_DUR = 0.12, 0.5      # kinetic restore feedback: before/after seam starts after this delay
COMPARE_MIN, COMPARE_LAG = 0.25, 0.35       # skip when the chapter leaves < 0.25 s; old frame sampled this far back

FONT_DIR = Path("C:/Windows/Fonts")
# Bundled first, for every style: Inter (English/numbers) and the Noto Sans SC variable font (Chinese)
# make renders identical across machines. The OS paths stay as fallbacks, and project fonts.<role>
# overrides any of them.
FONT_CANDIDATES = {
    "en": [STAGE_FONT_DIR / "Inter-SemiBold.ttf",
           FONT_DIR / "seguisb.ttf",
           Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
           Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
           Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")],
    "en-bold": [STAGE_FONT_DIR / "Inter-Bold.ttf",
                FONT_DIR / "seguibl.ttf",
                Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")],
    "zh": [STAGE_FONT_DIR / "NotoSansSC-VF.ttf",
           FONT_DIR / "msyhbd.ttc",
           Path("/System/Library/Fonts/PingFang.ttc"),
           Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
           Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")],
    "zh-bold": [STAGE_FONT_DIR / "NotoSansSC-VF.ttf",
                FONT_DIR / "msyhbd.ttc",
                Path("/System/Library/Fonts/PingFang.ttc"),
                Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
                Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")],
    "mono": [FONT_DIR / "consola.ttf",
             Path("/System/Library/Fonts/Menlo.ttc"),
             Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
             Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf")],
}
# Weight of each role when its font carries a variable Weight axis (Noto Sans SC); static fonts
# (Inter) ignore it. zh (600 SemiBold) sets subtitles, callouts and badges; zh-bold (700) the
# classic end-card title.
FONT_WEIGHT = {"en": 600, "en-bold": 700, "zh": 600, "zh-bold": 700}
FONTS = {}
SUB_SIZE = {"en": 40, "zh": 42}
SUB_SIZE_MINIMAL = {"en": 34, "zh": 36}
SUB_STYLES = ("plate", "minimal")
POINTER_ACTIONS = {"move", "click", "upload"}


def configure_fonts(overrides=None):
    """Resolve the font roles from project config or the bundled / per-OS candidates."""
    overrides = overrides or {}
    resolved = {}
    for kind, candidates in FONT_CANDIDATES.items():
        override = overrides.get(kind)
        chosen = Path(override) if override else next((p for p in candidates if p.exists()), None)
        if chosen is None or not chosen.exists():
            tried = ", ".join(str(p) for p in ([chosen] if chosen else candidates))
            raise RuntimeError(f"font '{kind}' not found; set fonts.{kind} in project.json to a TTF/OTF path (tried: {tried})")
        resolved[kind] = chosen
    FONTS.clear()
    FONTS.update(resolved)
    font.cache_clear()


def _axis_name(axis):
    name = axis["name"]
    return name.decode("utf-8", "ignore") if isinstance(name, bytes) else name


@lru_cache(maxsize=None)
def font(kind, size):
    face = ImageFont.truetype(str(FONTS[kind]), size)
    weight = FONT_WEIGHT.get(kind)
    if weight:
        try:
            axes = face.get_variation_axes()
        except (AttributeError, OSError):
            axes = []
        if axes:
            face.set_variation_by_axes([weight if _axis_name(a) == "Weight" else a["default"] for a in axes])
    return face


def text_font(lang, size):
    return font("zh" if lang == "zh" else "en", size)


def _persp_coeffs(dst, src):
    """PIL PERSPECTIVE coefficients mapping output points `dst` back to source points `src`."""
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return np.linalg.solve(np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64))


def rounded_mask(size, radius, corners=(True, True, True, True), ss=4):
    w, h = size
    big = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius * ss, fill=255, corners=corners)
    return big.resize((w, h), Image.LANCZOS)


def theme_colors(theme, brand):
    """Default backdrop gradient (top, bottom) for a theme; project.json background overrides it."""
    if theme == "light":
        return mix_rgb(WHITE, brand, 0.03), mix_rgb(WHITE, brand, 0.16)
    return DEFAULT_BG_TOP, DEFAULT_BG_BOTTOM


def build_backdrop(brand=DEFAULT_BRAND, bg_top=DEFAULT_BG_TOP, bg_bottom=DEFAULT_BG_BOTTOM, theme="dark"):
    """Oversized gradient with two soft brand glows (light theme: a brighter wash pooled bottom-right)."""
    w, h = OUT_W + 160, OUT_H + 120
    grad = Image.linear_gradient("L").resize((w, h))
    top, bottom = Image.new("RGB", (w, h), bg_top), Image.new("RGB", (w, h), bg_bottom)
    bg = Image.composite(bottom, top, grad).convert("RGBA")
    if theme == "light":
        # Blur only the alpha: blurring RGBA drags the transparent black into the edge and leaves a
        # grey ring that reads as muddy on a light backdrop.
        alpha = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(alpha)
        for (gx, gy, r, a) in ((0.12, 0.18, 480, 34), (0.9, 0.95, 720, 110)):
            d.ellipse((gx * w - r, gy * h - r, gx * w + r, gy * h + r), fill=a)
        glow = Image.new("RGBA", (w, h), (*brand, 255))
        glow.putalpha(alpha.filter(ImageFilter.GaussianBlur(220)))
        return Image.alpha_composite(bg, glow)
    # Dark theme keeps its original look (the darkened RGBA blur doubles as a vignette).
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    for (gx, gy, r, a) in ((0.18, 0.22, 520, 120), (0.86, 0.82, 600, 95)):
        d.ellipse((gx * w - r, gy * h - r, gx * w + r, gy * h + r), fill=(*brand, a))
    glow = glow.filter(ImageFilter.GaussianBlur(220))
    return Image.alpha_composite(bg, glow)


def build_shadow(color=(0, 0, 0), alpha=SHADOW_ALPHA):
    pad = SHADOW_BLUR * 3
    sh = Image.new("L", (WIN_W + 2 * pad, WIN_H + 2 * pad), 0)
    sh.paste(rounded_mask((WIN_W, WIN_H), RADIUS), (pad, pad + 18))
    sh = sh.filter(ImageFilter.GaussianBlur(SHADOW_BLUR)).point(lambda v: int(v * alpha))
    layer = Image.new("RGBA", sh.size, (*color, 255))
    layer.putalpha(sh)
    return layer, pad


def build_cursor(height=28, ss=4):
    """Arrow pointer: white fill, thin dark outline, soft drop shadow. Returns RGBA with tip at (pad, pad)."""
    pts = [(0, 0), (0, 22), (5.4, 17.2), (9.2, 25.6), (12.6, 24.1), (8.9, 15.9), (16, 15.6)]
    k = height / 26 * ss
    pad = 6 * ss
    size = (int(18 * k + 2 * pad), int(28 * k + 2 * pad))
    poly = [(pad + x * k, pad + y * k) for x, y in pts]
    shadow = Image.new("L", size, 0)
    ImageDraw.Draw(shadow).polygon([(x + 1.5 * ss, y + 2.5 * ss) for x, y in poly], fill=110)
    shadow = shadow.filter(ImageFilter.GaussianBlur(2.2 * ss))
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    img.putalpha(shadow)
    d = ImageDraw.Draw(img)
    d.polygon(poly, fill=(255, 255, 255, 255), outline=(24, 24, 36, 255), width=int(1.5 * ss))
    out = img.resize((size[0] // ss, size[1] // ss), Image.LANCZOS)
    return out, pad // ss


def render_logo(svg, png, width):
    """Rasterise an SVG lockup with a transparent background (Chromium does the SVG work)."""
    from playwright.sync_api import sync_playwright
    markup = Path(svg).read_text(encoding="utf-8")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": width}, device_scale_factor=1)
        page.set_content(f"<html><body style='margin:0;background:transparent'>"
                         f"<div id='l' style='width:{width}px;display:inline-block;line-height:0'>{markup}</div></body></html>")
        page.eval_on_selector("#l svg", f"s => {{ s.setAttribute('width', {width}); s.removeAttribute('height'); }}")
        page.locator("#l").screenshot(path=str(png), omit_background=True)
        browser.close()


def card_pose(t, card):
    """Chapter card window pose: 0 outside the card, 1 while it holds (fast in, softer out)."""
    return min(ease_out((t - card["start"]) / CARD_IN), in_out((card["end"] - t) / CARD_OUT))


class Renderer:
    def __init__(self, timeline, frames, actions, lang, cache, logo=None, stage=None, config=None, fps=30):
        self.tl, self.lang, self.cache = timeline, lang, Path(cache)
        self.config = config or DEFAULTS
        self.style = style_of(self.config)
        configure_fonts(self.config.get("fonts"))
        self.brand = hex_rgb(self.config.get("brand_color"), DEFAULT_BRAND)
        self.theme = theme_of(self.config)
        self.fps = fps
        self.motion_blur = bool((self.config.get("video") or {}).get("motion_blur", True))
        top, bottom = theme_colors(self.theme, self.brand)
        bg = self.config.get("background") or {}
        self.bg_top = hex_rgb(bg.get("top"), top)
        self.bg_bottom = hex_rgb(bg.get("bottom"), bottom)
        self.window_title = str(self.config.get("window_title") or "")
        self.repo = str(self.config.get("repo") or "")
        self.end_card = self.config.get("end_card") or {}
        # Kinetic subtitles are always the plate-less outlined style (token pop + soft shadow look);
        # subtitle.style only drives classic and cinematic.
        style = str((self.config.get("subtitle") or {}).get("style") or "plate")
        if self.style == "kinetic":
            style = "minimal"
        self.sub_style = style if style in SUB_STYLES else "plate"
        self.marks = timeline.get("stage") or {}
        self.stage = stage or {}
        self._stage_key, self._stage_img = None, None
        self.frames = sorted(frames, key=lambda f: f["t"])
        self.frame_times = [f["t"] for f in self.frames]
        self.actions = sorted(actions, key=lambda a: a["t"])
        self.pointer = [a for a in self.actions if a.get("point")]
        self.presses = [a for a in self.pointer if a.get("do") in PRESS_ACTIONS]
        self.restores = [a for a in self.actions if a.get("do") == "restore"]
        self.keys = camera_keys(self.actions)
        self.chapters = timeline["chapters"]
        self.content_ids = [c["id"] for c in self.chapters[1:-1]]
        self._wipe_dist = None
        self.backdrop = build_backdrop(self.brand, self.bg_top, self.bg_bottom, self.theme)
        if self.style in ("cinematic", "kinetic"):
            ox, oy = BACKDROP_OFFSET
            self.backdrop = self.backdrop.crop((ox, oy, ox + OUT_W, oy + OUT_H))
        if self.theme == "light":
            self.shadow, self.shadow_pad = build_shadow(mix_rgb((16, 32, 48), self.brand, 0.35), 0.22)
        else:
            self.shadow, self.shadow_pad = build_shadow()
        self.win_mask = rounded_mask((WIN_W, WIN_H), RADIUS)
        self.chrome = self._chrome()
        self.cursor, self.cursor_pad = build_cursor()
        self.logo = Image.open(logo).convert("RGBA") if logo and Path(logo).exists() else None
        self._src_key, self._src_img = None, None
        self._page_key, self._page_img = None, None
        self._subs = {}
        self._pills = {}
        self._masks = {}

    # ---- lookups -------------------------------------------------------
    def source_at(self, t):
        i = bisect.bisect_right(self.frame_times, t) - 1
        return self.frames[max(i, 0)]

    def chapter_at(self, t):
        for c in self.chapters:
            if c["start"] <= t < c["end"]:
                return c
        return self.chapters[-1]

    def _source(self, t):
        f = self.source_at(t)
        if f["file"] != self._src_key:
            self._src_key, self._src_img = f["file"], Image.open(self.cache / f["file"]).convert("RGB")
        return self._src_img

    # ---- static pieces ---------------------------------------------------
    def _chrome(self):
        img = Image.new("RGBA", (WIN_W, WIN_H), (255, 255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, WIN_W, BAR_H), fill=(243, 244, 248, 255))
        d.line((0, BAR_H - 1, WIN_W, BAR_H - 1), fill=(226, 228, 236, 255))
        for i, c in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
            cx = 22 + i * 20
            d.ellipse((cx - 6, BAR_H / 2 - 6, cx + 6, BAR_H / 2 + 6), fill=(*c, 255))
        if self.window_title:
            f = font("mono", 15)
            w = d.textlength(self.window_title, font=f)
            d.text(((WIN_W - w) / 2, BAR_H / 2), self.window_title, font=f, fill=(90, 96, 112, 255), anchor="lm")
        return img

    def _subtitle(self, text):
        if text not in self._subs:
            minimal = self.sub_style == "minimal"
            size = (SUB_SIZE_MINIMAL if minimal else SUB_SIZE)[self.lang]
            f = text_font(self.lang, size)
            rows = wrap(text, self.lang)
            gap = round(size * 0.3)
            widths = [ImageDraw.Draw(Image.new("L", (1, 1))).textlength(r, font=f) for r in rows]
            pw, ph = int(max(widths) + 56), int(len(rows) * size + (len(rows) - 1) * gap + 30)
            img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            if not minimal:
                plate = Image.new("RGBA", (pw, ph), (10, 10, 24, 190))
                img.paste(plate, (0, 0), rounded_mask((pw, ph), 14))
            glyphs = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            d = ImageDraw.Draw(glyphs)
            y = 15 + size / 2
            for r, w in zip(rows, widths):
                # minimal: no plate, a thin dark outline keeps white glyphs legible on any page
                d.text(((pw - w) / 2, y), r, font=f, fill=(255, 255, 255, 255), anchor="lm",
                       stroke_width=3 if minimal else 0, stroke_fill=(12, 14, 28, 215))
                y += size + gap
            if minimal:
                shadow = glyphs.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.55))
                soft = Image.new("RGBA", (pw, ph), (0, 0, 0, 255))
                soft.putalpha(shadow)
                img.alpha_composite(soft, (0, 2))
            img.alpha_composite(glyphs)
            self._subs[text] = img
        return self._subs[text]

    def _row_tokens(self, row):
        """Kinetic subtitle tokens: CJK per character with Latin words whole, English per word."""
        if self.lang == "zh":
            return re.findall(r"[A-Za-z0-9][A-Za-z0-9'’+.\-]*|\s+|.", row)
        return re.findall(r"\s+|\S+", row)

    def _sub_parts(self, text):
        """Kinetic subtitle pieces: the plate plus one image per token, each with its position and
        stagger delay, so tokens can pop in one after another over the plate."""
        key = ("parts", text)
        if key not in self._subs:
            minimal = self.sub_style == "minimal"
            size = (SUB_SIZE_MINIMAL if minimal else SUB_SIZE)[self.lang]
            f = text_font(self.lang, size)
            rows = wrap(text, self.lang)
            gap = round(size * 0.3)
            meas = ImageDraw.Draw(Image.new("L", (1, 1)))
            widths = [meas.textlength(r, font=f) for r in rows]
            pw, ph = int(max(widths) + 56), int(len(rows) * size + (len(rows) - 1) * gap + 30)
            plate = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            if not minimal:
                body = Image.new("RGBA", (pw, ph), (10, 10, 24, 190))
                plate.paste(body, (0, 0), rounded_mask((pw, ph), 14))
            tokens, n = [], 0
            th = int(size + 14)
            y = 15 + size / 2
            for row, w in zip(rows, widths):
                x = (pw - w) / 2
                for chunk in self._row_tokens(row):
                    cw = meas.textlength(chunk, font=f)
                    if chunk.strip():
                        tile = Image.new("RGBA", (int(cw) + 8, th), (0, 0, 0, 0))
                        ImageDraw.Draw(tile).text((4, th / 2), chunk, font=f, fill=(255, 255, 255, 255),
                                                  anchor="lm", stroke_width=3 if minimal else 0,
                                                  stroke_fill=(12, 14, 28, 215))
                        if minimal:
                            shadow = tile.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(
                                lambda v: int(v * 0.55))
                            soft = Image.new("RGBA", tile.size, (0, 0, 0, 255))
                            soft.putalpha(shadow)
                            base = Image.new("RGBA", tile.size, (0, 0, 0, 0))
                            base.alpha_composite(soft, (0, 2))
                            base.alpha_composite(tile)
                            tile = base
                        tokens.append((tile, x - 4, y - th / 2, n * SUB_STAGGER.get(self.lang, 0.035)))
                        n += 1
                    x += cw
                y += size + gap
            self._subs[key] = {"size": (pw, ph), "plate": plate, "tokens": tokens}
        return self._subs[key]

    # ---- per-frame pieces ----------------------------------------------
    def _camera(self, t):
        if self.style == "kinetic":
            cx, cy, s = camera_at(t, self.keys, move=KINETIC_CAMERA_MOVE, ease=glide, log_zoom=True)
        else:
            cx, cy, s = camera_at(t, self.keys)
        x, y, _ = cursor_at(t, self.pointer)
        sy = WIN_Y + BAR_H + (y - (cy - PAGE_H / s / 2)) * s * CONTENT_H / PAGE_H
        if sy > SUB_BAND_TOP and s > 1.0:
            cy += (sy - SUB_BAND_TOP) / (s * CONTENT_H / PAGE_H)
            cy = min(cy, PAGE_H - PAGE_H / s / 2)
        if self.style == "kinetic":
            cx, cy, s = self._click_pulse(t, cx, cy, s)
        return cx, cy, s

    def _click_pulse(self, t, cx, cy, s):
        """Kinetic click feedback: a short zoom pulse around the click point, a pure function of t."""
        for a in self.presses:
            u = (t - a["t"]) / CLICK_ZOOM_DUR
            if 0.0 <= u < 1.0:
                k = 1.0 + CLICK_ZOOM * math.sin(math.pi * u)
                px, py = a["point"]
                return px + (cx - px) / k, py + (cy - py) / k, s * k
        return cx, cy, s

    def _to_window(self, x, y, cam):
        cx, cy, s = cam
        kx, ky = s * CONTENT_W / PAGE_W, s * CONTENT_H / PAGE_H
        return (x - (cx - PAGE_W / s / 2)) * kx, BAR_H + (y - (cy - PAGE_H / s / 2)) * ky

    def _crop_page(self, t, cam, resample):
        cx, cy, s = cam
        w, h = PAGE_W / s, PAGE_H / s
        x0, y0 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x1, y1 = min(float(PAGE_W), x0 + w), min(float(PAGE_H), y0 + h)
        box = tuple(v * SRC_SCALE for v in (x0, y0, x1, y1))
        return self._source(t).resize((CONTENT_W, CONTENT_H), resample, box=box)

    def _page(self, t, cam):
        cx, cy, s = cam
        key = (self.source_at(t)["file"], round(cx, 3), round(cy, 3), round(s, 4))
        if key == self._page_key:
            return self._page_img
        img = self._crop_page(t, cam, Image.LANCZOS if self.style == "kinetic" else Image.BICUBIC)
        self._page_key, self._page_img = key, img
        return img

    def _page_kinetic(self, t, cam):
        """Kinetic page crop: average shutter samples while the camera travels, cached sharp page when still.

        Blur samples bypass the single-entry page cache so they never evict the still-frame entry."""
        if not self.motion_blur:
            return self._page(t, cam)
        t0, t1 = shutter_times(t, self.fps, 2)
        c0, c1 = self._camera(t0), self._camera(t1)
        avg = (c0[2] + c1[2]) / 2
        kx, ky = avg * CONTENT_W / PAGE_W, avg * CONTENT_H / PAGE_H
        travel = abs(c1[0] - c0[0]) * kx + abs(c1[1] - c0[1]) * ky + abs(math.log(c1[2] / c0[2])) * CONTENT_W / 2
        n = blur_samples(travel)
        if n == 1:
            return self._page(t, cam)
        acc = np.zeros((CONTENT_H, CONTENT_W, 3), dtype=np.float32)
        for ts in shutter_times(t, self.fps, n):
            acc += np.asarray(self._crop_page(t, self._camera(ts), Image.LANCZOS), dtype=np.float32)
        acc /= n
        return Image.fromarray(np.clip(acc + 0.5, 0, 255).astype(np.uint8))

    def _draw_cursor(self, win, t, cam):
        x, y, press = cursor_at(t, self.pointer)
        wx, wy = self._to_window(x, y, cam)
        if not (-40 < wx < WIN_W + 40 and BAR_H - 40 < wy < WIN_H + 40):
            return
        if press > 0:
            ring = Image.new("RGBA", win.size, (0, 0, 0, 0))
            r = 12 + (1 - press) * 22
            ImageDraw.Draw(ring).ellipse((wx - r, wy - r, wx + r, wy + r), fill=(*self.brand, int(90 * press)),
                                         outline=(*self.brand, int(230 * press)), width=3)
            win.alpha_composite(ring)
        k = (0.85 + 0.15 * cam[2]) * (1 - 0.08 * press)
        sprite = self.cursor if abs(k - 1) < 1e-3 else self.cursor.resize(
            (max(1, round(self.cursor.width * k)), max(1, round(self.cursor.height * k))), Image.LANCZOS)
        pad = self.cursor_pad * k
        win.alpha_composite(sprite, (round(wx - pad), round(wy - pad)))

    def _pill(self, text, alpha):
        """Callout pill image cached per (text, quantised alpha); steady frames hit the cache."""
        step = max(0, min(32, int(round(alpha * 32))))
        key = (text, step)
        pill = self._pills.get(key)
        if pill is None:
            f = text_font(self.lang, 24)
            tw = ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=f)
            pw, ph = int(tw + 36), 46
            pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            body = Image.new("RGBA", (pw, ph), (*self.brand, 245))
            pill.paste(body, (0, 0), self._mask(pw, ph, ph // 2))
            ImageDraw.Draw(pill).text((pw / 2, ph / 2), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
            if step < 32:
                pill.putalpha(pill.getchannel("A").point(lambda v: int(v * step / 32)))
            self._pills[key] = pill
        return pill

    def _mask(self, w, h, radius):
        key = (w, h, radius)
        mask = self._masks.get(key)
        if mask is None:
            mask = self._masks[key] = rounded_mask((w, h), radius)
        return mask

    def _draw_callout(self, win, t, cam, chapter):
        text = chapter.get("callout")
        if not text:
            return
        anchor = next((a for a in self.pointer if chapter["start"] <= a["t"] < chapter["end"]), None)
        if not anchor:
            return
        t0, t1 = anchor["t"] + CALLOUT_DELAY, chapter["end"] - CALLOUT_OUT
        if not t0 <= t < t1:
            return
        alpha = min(ease_in_out((t - t0) / CALLOUT_IN), ease_in_out((t1 - t) / 0.25))
        rise = (1 - ease_in_out((t - t0) / CALLOUT_IN)) * CALLOUT_RISE
        pill = self._pill(text, alpha)
        pw, ph = pill.size
        ax, ay = self._to_window(*anchor["point"], cam)
        x, y = ax + 24, ay - 24 - ph
        left = x + pw > WIN_W - 12
        if left:
            x = ax - 24 - pw
        below = y < BAR_H + 12
        if below:
            y = ay + 28
        if self.style == "kinetic" and t < t0 + CALLOUT_IN:
            # Elastic pop from the anchor-side corner (bottom-left in the default placement), flying
            # up from 20 px below while it grows.
            u = (t - t0) / CALLOUT_IN
            k = 0.86 + CALLOUT_POP * back(u)
            sw, sh = max(1, round(pw * k)), max(1, round(ph * k))
            pill = pill.resize((sw, sh), Image.LANCZOS)
            fly = round((1 - min(1.0, u)) * CALLOUT_FLY)
            win.alpha_composite(pill, (round(x + pw - sw if left else x),
                                       round(y if below else y + ph - sh) + fly))
            return
        win.alpha_composite(pill, (round(x), round(y + rise)))

    def _draw_badge(self, win, t, chapter):
        if chapter["id"] not in self.content_ids:
            return
        n = self.content_ids.index(chapter["id"]) + 1
        u = ease_in_out((t - chapter["start"]) / BADGE_SLIDE)
        d = ImageDraw.Draw(win)
        x = 92 - (1 - u) * 30
        num = f"{n:02d} / {len(self.content_ids)}"
        fn, fl = font("mono", 14), text_font(self.lang, 15)
        a = int(255 * u)
        d.text((x, BAR_H / 2), num, font=fn, fill=(*self.brand, a), anchor="lm")
        d.text((x + d.textlength(num, font=fn) + 10, BAR_H / 2), chapter["badge"], font=fl, fill=(55, 60, 78, a), anchor="lm")

    def _window(self, t, chapter):
        cam = self._camera(t)
        win = self.chrome.copy()
        if self.style == "kinetic":
            page = self._compare_wipe(self._page_kinetic(t, cam), t, cam)
        else:
            page = self._page(t, cam)
        win.paste(page, (0, BAR_H))
        self._draw_badge(win, t, chapter)
        self._draw_callout(win, t, cam, chapter)
        self._draw_cursor(win, t, cam)
        win.putalpha(self.win_mask)
        return win

    def _compare_span(self, a):
        """Time span of the before/after wipe for a `restore` action, or None if too short."""
        start = a["t"] + COMPARE_AFTER
        chapter = next((c for c in self.chapters if c["start"] <= a["t"] < c["end"]), None)
        end = chapter["end"] if chapter else a["t"] + 1.0
        dur = min(COMPARE_DUR, end - 0.05 - start)
        return (start, start + dur) if dur >= COMPARE_MIN else None

    def _compare_wipe(self, page, t, cam):
        """Kinetic restore feedback: after a `restore` action a brand seam sweeps left to right, showing
        the pre-restore page on its right and the restored page on its left."""
        for a in self.restores:
            span = self._compare_span(a)
            if span and span[0] <= t < span[1]:
                seam = round(ease_in_out((t - span[0]) / (span[1] - span[0])) * CONTENT_W)
                if seam <= 0:
                    return page
                old = self._crop_page(a["t"] - COMPARE_LAG, cam, Image.LANCZOS)
                out = old.copy()
                out.paste(page.crop((0, 0, seam, CONTENT_H)), (0, 0))
                ImageDraw.Draw(out).rectangle((seam - 1, 0, seam + 2, CONTENT_H), fill=self.brand)
                return out
        return page

    def _tilt_window(self, win, tilt):
        """Kinetic chapter-card pose: rotateX about the window's horizontal mid-line (top edge recedes,
        bottom comes forward); `tilt` is the 0..1 fraction of TILT_DEG. Returns (image, dx, dy) where
        dx/dy shift the warped image relative to the unwarped top-left."""
        w, h = win.size
        theta = math.radians(TILT_DEG * tilt)
        focal = TILT_FOCAL * h
        cx, cy = w / 2, h / 2
        src = [(0, 0), (w, 0), (w, h), (0, h)]
        dst = []
        for x, y in src:
            xr, yr = x - cx, y - cy
            z = -yr * math.sin(theta)                  # top (yr < 0) moves away from the camera
            f = focal / (focal + z)
            dst.append((cx + xr * f, cy + yr * math.cos(theta) * f))
        min_x, max_x = min(p[0] for p in dst), max(p[0] for p in dst)
        min_y, max_y = min(p[1] for p in dst), max(p[1] for p in dst)
        ow, oh = int(math.ceil(max_x - min_x)), int(math.ceil(max_y - min_y))
        moved = [(x - min_x, y - min_y) for x, y in dst]
        warped = win.transform((ow, oh), Image.Transform.PERSPECTIVE, _persp_coeffs(moved, src),
                               resample=Image.BICUBIC)
        return warped, min_x, min_y

    def _place_window(self, canvas, win, dy=0.0, alpha=1.0, scale=1.0, tilt=0.0):
        if alpha <= 0:
            return
        sh = self.shadow
        if scale != 1.0:
            win = win.resize((round(WIN_W * scale), round(WIN_H * scale)), Image.LANCZOS)
            sh = sh.resize((round(sh.width * scale), round(sh.height * scale)), Image.LANCZOS)
        if alpha < 1.0:
            win = win.copy()
            win.putalpha(win.getchannel("A").point(lambda v: int(v * alpha)))
            sh = sh.copy()
            sh.putalpha(sh.getchannel("A").point(lambda v: int(v * alpha)))
        x = (OUT_W - win.width) / 2
        y = (OUT_H - win.height) / 2 + dy
        canvas.alpha_composite(sh, (round(x - self.shadow_pad * scale), round(y - self.shadow_pad * scale)))
        if tilt > 0:
            win, ox, oy = self._tilt_window(win, tilt)
            canvas.alpha_composite(win, (round(x + ox), round(y + oy)))
        else:
            canvas.alpha_composite(win, (round(x), round(y)))

    def _draw_logo(self, canvas, center_y, alpha, scale=1.0):
        if not self.logo or alpha <= 0:
            return
        logo = self.logo
        if scale != 1.0:
            logo = logo.resize((round(logo.width * scale), round(logo.height * scale)), Image.LANCZOS)
        if alpha < 1.0:
            logo = logo.copy()
            logo.putalpha(logo.getchannel("A").point(lambda v: int(v * alpha)))
        canvas.alpha_composite(logo, (round((OUT_W - logo.width) / 2), round(center_y - logo.height / 2)))

    def _end_card(self, canvas, alpha):
        if alpha <= 0:
            return
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        card = self.end_card.get(self.lang) or self.end_card.get("en") or {}
        # "[keyword]" highlight markup belongs to the cinematic end card; classic shows plain text.
        title = card.get("title", "").replace("[", "").replace("]", "")
        sub = card.get("subtitle", "")
        light = self.theme == "light"
        cy = OUT_H / 2 - 40
        if self.logo:
            logo = self.logo.resize((round(self.logo.width * 0.5), round(self.logo.height * 0.5)), Image.LANCZOS)
            layer.alpha_composite(logo, (round((OUT_W - logo.width) / 2), round(cy - 250)))
        if title:
            d.text((OUT_W / 2, cy - 40), title, font=font("zh-bold", 76) if self.lang == "zh" else font("en-bold", 76),
                   fill=(15, 27, 45, 255) if light else (255, 255, 255, 255), anchor="mm")
        if sub:
            d.text((OUT_W / 2, cy + 50), sub, font=text_font(self.lang, 28),
                   fill=(74, 85, 104, 255) if light else (196, 200, 228, 255), anchor="mm")
        if self.repo:
            url_f = font("mono", 30)
            uw = d.textlength(self.repo, font=url_f)
            d.rounded_rectangle((OUT_W / 2 - uw / 2 - 26, cy + 112, OUT_W / 2 + uw / 2 + 26, cy + 170), 29, fill=(*self.brand, 255))
            d.text((OUT_W / 2, cy + 141), self.repo, font=url_f, fill=(255, 255, 255, 255), anchor="mm")
        if alpha < 1.0:
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
        canvas.alpha_composite(layer)

    def _draw_stage(self, canvas, kind, t):
        """Composite the pre-rendered intro/outro frame (transparent PNG from stage.html) for time t."""
        info = self.stage.get(kind)
        if not info:
            return
        n = max(0, min(info["count"] - 1, int((t - info["start"]) * info.get("fps", STAGE_FPS) + 1e-6)))
        key = (kind, n)
        if key != self._stage_key:
            path = Path(info["dir"]) / f"{n:05d}.png"
            self._stage_key = key
            self._stage_img = Image.open(path).convert("RGBA") if path.exists() else None
        if self._stage_img is not None:
            canvas.alpha_composite(self._stage_img)

    def _draw_subtitle(self, canvas, t):
        for line in self.tl["lines"]:
            start, end = line["start"] - LEAD, line["end"]
            if start <= t < end:
                a = min(1.0, (t - start) / SUB_FADE, (end - t) / SUB_FADE)
                if self.style == "kinetic":
                    self._draw_kinetic_subtitle(canvas, line["text"], t - start, a)
                    return
                img = self._subtitle(line["text"])
                if a < 1.0:
                    img = img.copy()
                    img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
                canvas.alpha_composite(img, (round((OUT_W - img.width) / 2), OUT_H - SUB_BOTTOM - img.height))
                return

    def _draw_kinetic_subtitle(self, canvas, text, u, a):
        """Kinetic subtitle: the plate fades as a whole while each token pops up out of it in turn."""
        parts = self._sub_parts(text)
        pw, ph = parts["size"]
        ox, oy = round((OUT_W - pw) / 2), OUT_H - SUB_BOTTOM - ph
        plate = parts["plate"]
        if plate.getbbox():
            if a < 1.0:
                plate = plate.copy()
                plate.putalpha(plate.getchannel("A").point(lambda v: int(v * a)))
            canvas.alpha_composite(plate, (ox, oy))
        for tile, x, y, delay in parts["tokens"]:
            k = ease_out((u - delay) / SUB_WORD_DUR)
            if k <= 0.0:
                continue
            alpha = min(a, k)
            if alpha >= 0.999:
                img = tile
            else:
                img = tile.copy()
                img.putalpha(tile.getchannel("A").point(lambda v: int(v * alpha)))
            canvas.alpha_composite(img, (round(ox + x), round(oy + y + (1 - k) * SUB_WORD_RISE)))

    def _draw_wipe(self, canvas, t):
        """Kinetic chapter transition: a brand-coloured arc (a ring band expanding from the frame centre,
        with a light outer edge) sweeps outward across the whole frame in the WIPE_IN seconds before a
        content chapter starts, ending as the chapter card comes in."""
        for c in self.chapters[1:-1]:
            start = c["start"] - WIPE_IN
            if start <= t < c["start"]:
                spans = (self._compare_span(a) for a in self.restores)
                if any(s and s[0] < c["start"] and s[1] > start for s in spans):
                    return                      # the before/after wipe owns this cut
                if self._wipe_dist is None:
                    ys, xs = np.mgrid[0:OUT_H, 0:OUT_W]
                    self._wipe_dist = np.hypot(xs - OUT_W / 2, ys - OUT_H / 2).astype(np.float32)
                d = self._wipe_dist
                outer = (t - start) / WIPE_IN * (math.hypot(OUT_W / 2, OUT_H / 2) + WIPE_THICK)
                ring = (d <= outer) & (d > outer - WIPE_THICK)
                if not ring.any():
                    return
                rgba = np.zeros((OUT_H, OUT_W, 4), dtype=np.uint8)
                rgba[ring] = (*self.brand, 240)
                rgba[(d <= outer) & (d > outer - WIPE_EDGE)] = (255, 255, 255, 110)
                canvas.alpha_composite(Image.fromarray(rgba))
                return

    # ---- public --------------------------------------------------------
    def frame(self, t):
        if self.style == "cinematic":
            return self._frame_cinematic(t)
        if self.style == "kinetic":
            return self._frame_kinetic(t)
        ox = 80 + 60 * math.sin(t / 9.0)
        oy = 60 + 45 * math.cos(t / 11.0)
        canvas = self.backdrop.crop((round(ox), round(oy), round(ox) + OUT_W, round(oy) + OUT_H))
        chapter = self.chapter_at(t)
        first, last = self.chapters[0], self.chapters[-1]
        if chapter is first and t < INTRO_RISE_END:
            logo_in = ease_in_out(t / 0.8)
            logo_out = 1 - ease_in_out((t - INTRO_LOGO_END) / (INTRO_RISE_END - INTRO_LOGO_END))
            self._draw_logo(canvas, OUT_H / 2 - (1 - logo_out) * 80, min(logo_in, logo_out), 0.96 + 0.04 * logo_in)
            if t >= INTRO_LOGO_END:
                u = ease_in_out((t - INTRO_LOGO_END) / (INTRO_RISE_END - INTRO_LOGO_END))
                self._place_window(canvas, self._window(t, chapter), dy=(1 - u) * INTRO_RISE, alpha=u)
        elif chapter is last and len(self.chapters) > 1:
            outro_lines = [l for l in self.tl["lines"] if l["chapter"] == last["id"]]
            fade_at = outro_lines[0]["end"] if outro_lines else last["start"]
            u = ease_in_out((t - fade_at) / OUTRO_FADE)
            self._place_window(canvas, self._window(t, chapter), alpha=1 - u, scale=1 - 0.08 * u)
            self._end_card(canvas, u)
        else:
            self._place_window(canvas, self._window(t, chapter))
        self._draw_subtitle(canvas, t)
        return canvas.convert("RGB")

    def _frame_cinematic(self, t):
        return self._frame_staged(t)

    def _frame_kinetic(self, t):
        return self._frame_staged(t, rise=soft, fade=ease_in, cards=self.marks.get("cards") or ())

    def _frame_staged(self, t, rise=ease_in_out, fade=ease_in_out, cards=()):
        canvas = self.backdrop.copy()
        chapter = self.chapter_at(t)
        intro, outro = self.marks.get("intro"), self.marks.get("outro")
        card = next((c for c in cards if c["start"] <= t < c["end"]), None)
        if intro and t < intro["end"]:
            # Logo sting + hook headline, then the window rises over the last RISE seconds.
            self._draw_stage(canvas, "intro", t)
            if t >= intro["rise_at"]:
                u = rise((t - intro["rise_at"]) / RISE)
                self._place_window(canvas, self._window(t, chapter), dy=(1 - u) * INTRO_RISE, alpha=u)
        elif outro and t >= outro["start"]:
            # The window shrinks away over the end card; the stage sits underneath it.
            self._draw_stage(canvas, "outro", t)
            u = fade((t - outro["start"]) / OUTRO_FADE)
            if u < 1.0:
                self._place_window(canvas, self._window(t, chapter), alpha=1 - u, scale=1 - 0.08 * u)
        elif card:
            # Chapter card: the window drops back and shrinks while the card animates on the stage.
            k = card_pose(t, card)
            self._draw_stage(canvas, f"card-{card['id']}", t)
            self._place_window(canvas, self._window(t, chapter), dy=CARD_DROP * k, scale=1 - CARD_SCALE * k,
                               tilt=k if self.style == "kinetic" else 0.0)
        else:
            self._place_window(canvas, self._window(t, chapter))
        if self.style == "kinetic":
            self._draw_wipe(canvas, t)
        self._draw_subtitle(canvas, t)
        return canvas.convert("RGB")
