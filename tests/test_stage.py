import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from vlib.stage import FPS, frame_count, logo_aspect, palette, pick_logo, render_scene, scenes, scene_key, template_text

TL = {
    "total": 20.0,
    "chapters": [{"id": "intro", "start": 0.0, "end": 6.0, "badge": "", "callout": "", "hook": "Ship [faster]."},
                 {"id": "a", "start": 6.0, "end": 14.0, "badge": "A", "callout": ""},
                 {"id": "outro", "start": 14.0, "end": 20.0, "badge": "", "callout": ""}],
    "lines": [],
    "stage": {"intro": {"start": 0.0, "end": 6.0, "logo_lock": 1.1, "hook_at": 2.85, "highlight_at": 3.45, "rise_at": 5.1},
              "outro": {"start": 15.0, "end": 20.0, "logo_at": 17.0, "logo_lock": 18.1}},
}
KTL = dict(TL, stage=dict(TL["stage"], cards=[{"id": "a", "start": 6.0, "end": 7.2, "number": 1, "total": 1,
                                                "title": "搜索"}]))


def project_dir(svg=True):
    root = Path(tempfile.mkdtemp())
    (root / "source").mkdir()
    if svg:
        (root / "source" / "logo.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 100" width="400" height="100">'
            '<rect width="400" height="100" fill="#FFFFFF"/></svg>', encoding="utf-8")
    return root


class StageParamsTest(unittest.TestCase):
    def test_palette_contrast(self):
        self.assertEqual(palette({"brand_color": "#1F7A8A"})["hltext"], "#FFFFFF")
        self.assertEqual(palette({"brand_color": "#7CF5D8"})["hltext"], "#0F1B2D")
        self.assertEqual(palette({"theme": "light"})["fg"], "#0F1B2D")
        self.assertEqual(palette({})["fg"], "#FFFFFF")

    def test_logo_aspect_from_svg(self):
        root = project_dir()
        self.assertAlmostEqual(logo_aspect(root / "source" / "logo.svg"), 4.0)

    def test_light_theme_tints_dark_logo_unless_logo_light(self):
        root = project_dir()
        cfg = {"logo": "source/logo.svg", "theme": "light"}
        self.assertEqual(pick_logo(cfg, root), (root / "source" / "logo.svg", True))
        self.assertEqual(pick_logo(dict(cfg, theme="dark"), root), (root / "source" / "logo.svg", False))
        self.assertEqual(pick_logo(dict(cfg, logo_light="source/logo.svg"), root)[1], False)
        self.assertEqual(pick_logo({"logo": "source/missing.svg"}, root), (None, False))

    def test_scene_marks_are_relative(self):
        root = project_dir()
        cfg = {"logo": "source/logo.svg", "repo": "example.com", "legal": {"en": "Legal.", "zh": "声明。"},
               "end_card": {"zh": {"title": "更[快]。", "subtitle": "副标题"}}}
        out = scenes(TL, cfg, root, "zh")
        self.assertEqual(out["intro"]["marks"]["hook_at"], 2.85)
        self.assertEqual(out["intro"]["hook"], "Ship [faster].")
        self.assertEqual(out["outro"]["marks"], {"logo_at": 2.0, "logo_lock": 3.1})
        self.assertEqual((out["outro"]["start"], out["outro"]["duration"]), (15.0, 5.0))
        self.assertEqual((out["outro"]["title"], out["outro"]["legal"]), ("更[快]。", "声明。"))
        self.assertTrue(out["intro"]["logo"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(frame_count(out["outro"]), 5 * FPS)

    def test_scene_key_changes_with_params(self):
        root = project_dir()
        a = scenes(TL, {"logo": "source/logo.svg"}, root, "en")["intro"]
        b = scenes(TL, {"logo": "source/logo.svg", "brand_color": "#FF0000"}, root, "en")["intro"]
        self.assertNotEqual(scene_key(a), scene_key(b))
        self.assertEqual(scene_key(a), scene_key(dict(a)))

    def test_kinetic_scenes_include_cards(self):
        root = project_dir()
        for lang in ("zh", "en"):
            out = scenes(KTL, {"logo": "source/logo.svg", "style": "kinetic"}, root, lang, style="kinetic", fps=60)
            card = out["card-a"]
            self.assertEqual((card["mode"], card["number"], card["total"], card["title"]), ("card", 1, 1, "搜索"))
            self.assertEqual(frame_count(card), round(1.2 * 60))
            self.assertTrue(out["intro"]["logo_svg"].startswith("<svg"))

    def test_templates_inline_the_bundled_fonts(self):
        for style in ("cinematic", "kinetic"):
            text = template_text(style)
            self.assertNotIn("/*__FONTS__*/", text)
            self.assertIn('font-family: "Noto Sans SC"', text)
            self.assertIn('font-family: "Inter"', text)
            self.assertIn("NotoSansSC-VF.ttf", text)
            self.assertIn("Inter-SemiBold.ttf", text)
            self.assertIn("file://", text)

    def test_cinematic_params_unchanged(self):
        root = project_dir()
        out = scenes(TL, {"logo": "source/logo.svg"}, root, "en")
        for key in ("style", "fps", "logo_svg", "fonts"):
            self.assertNotIn(key, out["intro"])

    def test_scene_key_tracks_fps_and_style(self):
        root = project_dir()
        a = scenes(KTL, {"logo": "source/logo.svg"}, root, "en", style="kinetic", fps=30)["intro"]
        b = scenes(KTL, {"logo": "source/logo.svg"}, root, "en", style="kinetic", fps=60)["intro"]
        c = scenes(KTL, {"logo": "source/logo.svg"}, root, "en")["intro"]
        self.assertEqual(len({scene_key(a), scene_key(b), scene_key(c)}), 3)

    def test_kinetic_template_inlines_gsap(self):
        text = template_text("kinetic")
        self.assertNotIn("/*__GSAP__*/", text)
        self.assertIn("GSAP 3.15.1", text)
        self.assertIn("DrawSVGPlugin", text)


class StageRenderTest(unittest.TestCase):
    def test_renders_transparent_frames(self):
        from playwright.sync_api import sync_playwright
        root = project_dir()
        params = scenes(TL, {"logo": "source/logo.svg"}, root, "en")["intro"]
        params = dict(params, duration=4 / FPS)
        out = Path(tempfile.mkdtemp()) / "intro"
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            count = render_scene(params, out, page)
            # The logo is fully revealed and lit once the reveal locks.
            page.evaluate("t => window.seek(t)", 1.6)
            page.screenshot(path=str(out / "lock.png"), omit_background=True)
            browser.close()
        self.assertEqual(count, 4)
        first = Image.open(out / "00000.png")
        self.assertEqual((first.size, first.mode), ((1920, 1080), "RGBA"))
        self.assertEqual(first.getchannel("A").getextrema()[1], 0)  # nothing visible at t=0
        lock = Image.open(out / "lock.png")
        self.assertGreater(lock.getpixel((960, 540))[3], 200)  # logo center is opaque
        self.assertEqual(lock.getpixel((20, 20))[3], 0)        # background stays transparent


class FlakyPage:
    """Stand-in for a Playwright page whose screenshot times out on the given calls (1-based)."""
    def __init__(self, fail_on=()):
        self.fail_on = set(fail_on)
        self.seeks, self.shots = [], 0

    def goto(self, url):
        pass

    def evaluate(self, script, arg=None):
        if script.startswith("t =>"):
            self.seeks.append(arg)

    def screenshot(self, path, omit_background=False):
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        self.shots += 1
        if self.shots in self.fail_on:
            raise PlaywrightTimeoutError("Timeout 30000ms exceeded.")
        Path(path).write_bytes(b"png")


class StageRetryTest(unittest.TestCase):
    PARAMS = {"duration": 3 / FPS, "fps": FPS}

    def test_screenshot_timeout_retries_same_frame_once(self):
        out = Path(tempfile.mkdtemp()) / "intro"
        page = FlakyPage(fail_on=(2,))                  # frame 1's first screenshot times out
        self.assertEqual(render_scene(self.PARAMS, out, page), 3)
        self.assertEqual(page.shots, 4)
        self.assertEqual(page.seeks, [0.0, 1 / FPS, 1 / FPS, 2 / FPS])
        self.assertEqual(sorted(p.name for p in out.glob("*.png")),
                         ["00000.png", "00001.png", "00002.png"])

    def test_second_timeout_raises(self):
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        out = Path(tempfile.mkdtemp()) / "intro"
        page = FlakyPage(fail_on=(1, 2))                # the retry times out too
        with self.assertRaises(PlaywrightTimeoutError):
            render_scene(self.PARAMS, out, page)
        self.assertEqual(page.shots, 2)


if __name__ == "__main__":
    unittest.main()
