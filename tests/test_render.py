import tempfile
import unittest
from pathlib import Path

from PIL import Image

from vlib.render import OUT_H, OUT_W, SUB_BOTTOM, Renderer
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
