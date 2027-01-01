import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from vlib.render import (BAR_H, CARD_IN, FONTS, OUT_H, OUT_W, SUB_BOTTOM, WIN_H, WIN_W, WIN_X, WIN_Y, Renderer,
                         card_pose, font)
from vlib.srt import write_srt


def near(a, b, tol=3):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def fake_cache(colors):
    cache = Path(tempfile.mkdtemp())
    (cache / "frames").mkdir()
    frames = []
    for i, (t, color) in enumerate(colors):
        name = f"frames/{i:06d}.jpg"
        Image.new("RGB", (3200, 1800), color).save(cache / name)
        frames.append({"t": t, "file": name})
    return cache, frames


TIMELINE = {
    "total": 12.0,
    "chapters": [{"id": "intro", "start": 0.0, "end": 4.0, "badge": "", "callout": ""},
                 {"id": "canvas", "start": 4.0, "end": 8.0, "badge": "Canvas", "callout": "Light ↔ Dark"},
                 {"id": "outro", "start": 8.0, "end": 12.0, "badge": "", "callout": ""}],
    "lines": [{"chapter": "canvas", "index": 0, "start": 5.0, "end": 6.5, "text": "Switch the canvas.", "file": "x"}],
    "steps": [],
}


class SrtTest(unittest.TestCase):
    def test_srt_format(self):
        path = Path(tempfile.mkdtemp()) / "a.srt"
        write_srt([{"start": 0.5, "end": 2.1, "text": "One diagram."},
                   {"start": 3.0, "end": 4.25, "text": "Restyle every card and every connection, and watch it update live."}],
                  "en", path)
        self.assertEqual(path.read_text(encoding="utf-8"),
                         "1\n00:00:00,400 --> 00:00:02,100\nOne diagram.\n\n"
                         "2\n00:00:02,900 --> 00:00:04,250\nRestyle every card and every connection,\nand watch it update live.\n\n")

    def test_srt_lead_clamped_at_zero(self):
        path = Path(tempfile.mkdtemp()) / "a.srt"
        write_srt([{"start": 0.05, "end": 1.0, "text": "你好。"}], "zh", path)
        self.assertIn("00:00:00,000 --> 00:00:01,000", path.read_text(encoding="utf-8"))


class RendererTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache, cls.frames = fake_cache([(0.0, (255, 0, 0)), (6.0, (0, 0, 255))])
        cls.r = Renderer(TIMELINE, cls.frames, [], "en", cls.cache)

    def test_frame_size_and_mode(self):
        img = self.r.frame(4.5)
        self.assertEqual((img.size, img.mode), ((1920, 1080), "RGB"))

    def test_picks_latest_frame_before_t(self):
        self.assertEqual(self.r.source_at(5.9)["file"], "frames/000000.jpg")
        self.assertEqual(self.r.source_at(6.0)["file"], "frames/000001.jpg")
        center = self.r.frame(7.5).getpixel((960, 540))
        self.assertGreater(center[2], 200)
        self.assertLess(center[0], 60)

    def test_subtitle_drawn_only_during_line(self):
        y = 1080 - SUB_BOTTOM - 20
        inside = self.r.frame(5.5).crop((560, y - 60, 1360, y)).convert("L")
        outside = self.r.frame(7.0).crop((560, y - 60, 1360, y)).convert("L")
        self.assertGreater(max(inside.getdata()), 240)  # white subtitle glyphs over the red page
        self.assertNotEqual(list(inside.getdata()), list(outside.getdata()))

    def test_classic_backdrop_drifts_cinematic_is_static(self):
        strip = (0, 0, 120, 1080)  # backdrop left of the browser window
        band = lambda r, t: r.frame(t).crop(strip).tobytes()  # noqa: E731
        self.assertNotEqual(band(self.r, 4.5), band(self.r, 7.5))
        still = Renderer(TIMELINE, self.frames, [], "en", self.cache, config={"style": "cinematic"})
        self.assertEqual(band(still, 4.5), band(still, 7.5))

    def test_classic_intro_logo_and_end_card(self):
        logo = self.cache / "logo.png"
        Image.new("RGBA", (400, 100), (0, 255, 0, 255)).save(logo)
        r = Renderer(TIMELINE, self.frames, [], "en", self.cache, logo=str(logo),
                     config={"end_card": {"en": {"title": "Done [fast].", "subtitle": ""}}})
        self.assertTrue(near(r.frame(1.0).getpixel((960, 540)), (0, 255, 0), 40))   # logo mid-intro
        self.assertTrue(near(r.frame(11.5).getpixel((960, 540 - 40 - 250)), (0, 255, 0), 40))  # half-size logo on the end card


STAGE_TL = dict(TIMELINE, stage={"intro": {"start": 0.0, "end": 4.0, "logo_lock": 1.1, "hook_at": 2.0,
                                           "highlight_at": 2.5, "rise_at": 3.1},
                                 "outro": {"start": 9.0, "end": 12.0, "logo_at": 10.0, "logo_lock": 11.1}})


def stage_dir(color, count=3):
    d = Path(tempfile.mkdtemp())
    for n in range(count):
        img = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
        img.paste(Image.new("RGBA", (200, 200), color), (860, 440))
        img.save(d / f"{n:05d}.png")
    return str(d)


class StageCompositeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache, cls.frames = fake_cache([(0.0, (255, 0, 0))])
        stage = {"intro": {"dir": stage_dir((0, 255, 0, 255)), "start": 0.0, "count": 3},
                 "outro": {"dir": stage_dir((255, 255, 0, 255)), "start": 9.0, "count": 3}}
        cls.r = Renderer(STAGE_TL, cls.frames, [], "en", cls.cache, stage=stage, config={"style": "cinematic"})

    def test_intro_shows_stage_before_window_rises(self):
        self.assertTrue(near(self.r.frame(1.0).getpixel((960, 540)), (0, 255, 0)))
        self.assertTrue(near(self.r.frame(5.0).getpixel((960, 540)), (255, 0, 0)))  # page after the intro

    def test_outro_stage_appears_as_window_fades(self):
        self.assertTrue(near(self.r.frame(8.5).getpixel((960, 540)), (255, 0, 0)))
        self.assertTrue(near(self.r.frame(11.0).getpixel((960, 540)), (255, 255, 0)))


def top_band_dir(color, count=72):
    """Stage frames with a solid band only across y 60-170, like the card title zone."""
    d = Path(tempfile.mkdtemp())
    for n in range(count):
        img = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
        img.paste(Image.new("RGBA", (OUT_W, 110), color), (0, 60))
        img.save(d / f"{n:05d}.png")
    return str(d)


def striped_cache():
    """Like fake_cache but the source frame is 8 px black/white vertical stripes (lossless)."""
    cache = Path(tempfile.mkdtemp())
    (cache / "frames").mkdir()
    img = Image.new("RGB", (3200, 1800), (0, 0, 0))
    d = ImageDraw.Draw(img)
    for x in range(0, 3200, 16):
        d.rectangle((x, 0, x + 7, 1799), fill=(255, 255, 255))
    img.save(cache / "frames/000000.png")
    return cache, [{"t": 0.0, "file": "frames/000000.png"}]


KIN_TL = dict(STAGE_TL, stage=dict(STAGE_TL["stage"], cards=[{"id": "canvas", "start": 4.0, "end": 5.2,
                                                             "number": 1, "total": 1, "title": "Canvas"}]))


class KineticRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache, cls.frames = fake_cache([(0.0, (255, 0, 0))])
        cls.stage = {"intro": {"dir": stage_dir((0, 255, 0, 255)), "start": 0.0, "count": 3, "fps": 60},
                     "outro": {"dir": stage_dir((255, 255, 0, 255)), "start": 9.0, "count": 3, "fps": 60},
                     "card-canvas": {"dir": top_band_dir((0, 0, 255, 255)), "start": 4.0, "count": 72, "fps": 60}}
        cls.r = Renderer(KIN_TL, cls.frames, [], "en", cls.cache, stage=cls.stage,
                         config={"style": "kinetic"}, fps=60)

    def test_card_pose(self):
        card = KIN_TL["stage"]["cards"][0]
        self.assertEqual(card_pose(3.9, card), 0.0)
        self.assertAlmostEqual(card_pose(4.6, card), 1.0, places=3)
        self.assertAlmostEqual(CARD_IN, 0.25)                  # 窗口在 0.25 s 内让出卡片行
        self.assertAlmostEqual(card_pose(4.0 + CARD_IN, card), 1.0, places=3)
        self.assertEqual(card_pose(5.2, card), 0.0)

    def test_window_shrinks_and_card_shows_during_card(self):
        corner = (WIN_X + 8, WIN_Y + BAR_H + 8)               # 静止时属于页面（红色）
        self.assertTrue(near(self.r.frame(6.0).getpixel(corner), (255, 0, 0), 40))
        mid = self.r.frame(4.6)
        self.assertFalse(near(mid.getpixel(corner), (255, 0, 0), 40))   # 卡片期间窗口缩小下移
        self.assertTrue(near(mid.getpixel((960, 110)), (0, 0, 255), 40))  # 顶部卡片层可见

    def test_kinetic_backdrop_static(self):
        strip = (0, 300, 100, 800)
        self.assertEqual(self.r.frame(6.0).crop(strip).tobytes(), self.r.frame(7.5).crop(strip).tobytes())

    def test_motion_blur_only_while_camera_moves(self):
        cache, frames = striped_cache()                       # 3200×1800 黑白竖条纹（每条 8 px）
        acts = [{"t": 6.0, "do": "camera", "box": [700, 400, 200, 100], "scale": 2.0, "point": None}]
        blur = Renderer(TIMELINE, frames, acts, "en", cache, config={"style": "kinetic"}, fps=30)
        sharp = Renderer(TIMELINE, frames, acts, "en", cache,
                         config={"style": "kinetic", "video": {"motion_blur": False}}, fps=30)
        box = (WIN_X + 200, WIN_Y + 200, WIN_X + 600, WIN_Y + 500)
        grey = lambda img: list(img.crop(box).convert("L").getdata())   # noqa: E731
        mid_blur, mid_sharp = grey(blur.frame(6.45)), grey(sharp.frame(6.45))
        self.assertLess(sum(v in (0, 255) for v in mid_blur), sum(v in (0, 255) for v in mid_sharp))
        self.assertEqual(grey(blur.frame(7.5)), grey(sharp.frame(7.5)))  # 镜头静止时无差别

    def test_kinetic_uses_inter(self):
        Renderer(TIMELINE, self.frames, [], "en", self.cache, config={"style": "kinetic"})
        self.assertEqual(FONTS["en"].name, "Inter-SemiBold.ttf")

    def test_bundled_fonts_are_the_default_for_every_style(self):
        for style in ("classic", "cinematic", "kinetic"):
            Renderer(TIMELINE, self.frames, [], "zh", self.cache, config={"style": style})
            self.assertEqual((FONTS["en"].name, FONTS["en-bold"].name),
                             ("Inter-SemiBold.ttf", "Inter-Bold.ttf"), style)
            self.assertEqual((FONTS["zh"].name, FONTS["zh-bold"].name),
                             ("NotoSansSC-VF.ttf", "NotoSansSC-VF.ttf"), style)
            # The two Chinese roles are two weights of the variable font, not the same render.
            self.assertNotEqual(font("zh", 40).getlength("OpenAI 470"),
                                font("zh-bold", 40).getlength("OpenAI 470"), style)


class KineticBodyFxTest(unittest.TestCase):
    """Kinetic motion on the body of the video: subtitles, callouts, chapter wipes and click pulses."""

    @classmethod
    def setUpClass(cls):
        cls.cache, cls.frames = fake_cache([(0.0, (255, 0, 0))])

    def make(self, actions=()):
        return Renderer(TIMELINE, self.frames, list(actions), "en", self.cache, config={"style": "kinetic"})

    def test_kinetic_subtitle_pops_in_word_by_word(self):
        r = self.make()
        start = 5.0 - 0.1                                    # line start - LEAD
        img = r._subtitle("Switch the canvas.")
        x0 = round((OUT_W - img.width) / 2)
        y0 = OUT_H - SUB_BOTTOM - img.height
        third = img.width // 3

        def ink(frame, xa, xb):
            crop = frame.crop((x0 + xa, y0, x0 + xb, y0 + img.height)).convert("L")
            return sum(1 for v in crop.getdata() if v > 150)

        early = r.frame(start + 0.06)
        late = r.frame(start + 0.5)
        self.assertGreater(ink(early, 0, third), 20)          # 第一个词已经弹出
        self.assertEqual(ink(early, img.width - third, img.width), 0)   # 末尾的词还没出现
        self.assertGreater(ink(late, 0, third), 20)
        self.assertGreater(ink(late, img.width - third, img.width), 20)

    def test_kinetic_callout_flies_in(self):
        acts = [{"t": 4.6, "do": "move", "point": [800, 450], "box": [700, 400, 200, 100], "selector": "#x"}]
        r = self.make(acts)

        def pill_center_y(t):
            img = r.frame(t).crop((WIN_X, WIN_Y, WIN_X + WIN_W, WIN_Y + WIN_H)).convert("RGB")
            px = img.load()
            ys = [y for y in range(img.height) for x in range(img.width)
                  if px[x, y][2] > 120 and px[x, y][1] > 50 and px[x, y][0] < 235]
            return (sum(ys) / len(ys), len(ys)) if ys else (0.0, 0)

        early_y, n1 = pill_center_y(4.6 + 0.3 + 0.24)         # 出现中：还偏低
        late_y, n2 = pill_center_y(4.6 + 0.3 + 0.7)           # 落定
        self.assertGreater(n1, 500)
        self.assertGreater(n2, 500)
        self.assertGreater(early_y, late_y + 2.0)

    def test_kinetic_chapter_wipe_band(self):
        r = self.make()
        brand = (109, 94, 246)

        def brand_count(img):
            px = img.load()
            return sum(1 for y in range(0, OUT_H, 4) for x in range(0, OUT_W, 4)
                       if abs(px[x, y][0] - brand[0]) < 32 and abs(px[x, y][1] - brand[1]) < 32
                       and abs(px[x, y][2] - brand[2]) < 32)

        self.assertGreater(brand_count(r.frame(3.85)), 15000)       # 章节切换前的品牌色斜带
        self.assertLess(brand_count(r.frame(3.5)), 2000)
        self.assertLess(brand_count(r.frame(4.05)), 2000)
        classic = Renderer(TIMELINE, self.frames, [], "en", self.cache)
        self.assertLess(brand_count(classic.frame(3.85)), 2000)     # classic 不受影响

    def test_kinetic_click_zoom_pulse(self):
        acts = [{"t": 6.0, "do": "click", "point": [800, 450], "box": [700, 400, 200, 100], "selector": "#x"}]
        r = self.make(acts)
        base = r._camera(5.9)[2]
        self.assertGreater(r._camera(6.18)[2], base + 0.02)          # 点击后短暂放大
        self.assertAlmostEqual(r._camera(6.40)[2], base, places=3)   # 脉冲结束恢复
        classic = Renderer(TIMELINE, self.frames, acts, "en", self.cache)
        self.assertAlmostEqual(classic._camera(6.18)[2], classic._camera(5.9)[2], places=3)


class ThemeAndSubtitleTest(unittest.TestCase):
    def test_light_theme_backdrop_is_bright(self):
        cache, frames = fake_cache([(0.0, (255, 0, 0))])
        dark = Renderer(TIMELINE, frames, [], "en", cache).frame(4.5).getpixel((1915, 5))
        light = Renderer(TIMELINE, frames, [], "en", cache, config={"theme": "light", "brand_color": "#1F7A8A"}).frame(4.5).getpixel((1915, 5))
        self.assertLess(sum(dark), 120)
        self.assertGreater(sum(light), 650)

    def test_minimal_subtitle_has_no_plate(self):
        cache, frames = fake_cache([(0.0, (255, 0, 0))])
        plate = Renderer(TIMELINE, frames, [], "en", cache)._subtitle("Switch the canvas.")
        minimal = Renderer(TIMELINE, frames, [], "en", cache, config={"subtitle": {"style": "minimal"}})._subtitle("Switch the canvas.")
        self.assertGreater(plate.getpixel((4, plate.height // 2))[3], 150)   # plate edge is filled
        self.assertEqual(minimal.getpixel((4, minimal.height // 2))[3], 0)   # no plate behind the text
        self.assertLess(minimal.height, plate.height)


if __name__ == "__main__":
    unittest.main()
