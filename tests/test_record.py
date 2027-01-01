import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from vlib.record import MAX_SLOW, MIN_SLOW, RecordError, navigation_url, record, resolve, slow_for_fps

PAGE = """<!doctype html><html><body style="margin:0">
<button id="a" style="position:absolute;left:100px;top:200px;width:80px;height:40px"
 onclick="this.textContent='clicked'">go</button>
<div id="hidden" style="display:none">x</div>
<button id="j" style="position:absolute;top:400px;width:80px;height:40px">js</button>
<script>document.getElementById('j').style.left = (innerWidth / 2 - 40) + 'px';</script></body></html>"""

TALL = """<!doctype html><html><body style="margin:0">
<div style="height:3000px;background:linear-gradient(#fff,#000)"></div>
<input id="q" style="position:absolute;left:100px;top:100px;width:300px">
<div id="s" style="position:absolute;top:2000px;height:50px;width:100px">s</div></body></html>"""


class ResolveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.page = cls.browser.new_page(viewport={"width": 1600, "height": 900})
        cls.page.set_content(PAGE)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def test_missing_selector_fails_with_chapter_id(self):
        with self.assertRaises(RecordError) as ctx:
            resolve(self.page, {"chapter": "canvas", "selector": "#nope"})
        self.assertIn("canvas", str(ctx.exception))
        self.assertIn("#nope", str(ctx.exception))

    def test_invisible_selector_fails(self):
        with self.assertRaises(RecordError):
            resolve(self.page, {"chapter": "focus", "selector": "#hidden"})

    def test_resolve_returns_center_point(self):
        box, point = resolve(self.page, {"chapter": "x", "selector": "#a"})
        self.assertEqual(box, [100, 200, 80, 40])
        self.assertEqual(point, [140, 220])


class RecordTest(unittest.TestCase):
    def test_navigation_url_accepts_urls_and_local_paths(self):
        self.assertEqual(navigation_url("https://example.com/app"), "https://example.com/app")
        self.assertEqual(navigation_url("http://localhost:3000/#/home"), "http://localhost:3000/#/home")
        self.assertEqual(navigation_url("file:///tmp/index.html"), "file:///tmp/index.html")
        tmp = Path(tempfile.mkdtemp())
        page = tmp / "index.html"
        page.write_text("<html></html>", encoding="utf-8")
        self.assertEqual(navigation_url(page), page.resolve().as_uri())
        self.assertEqual(navigation_url("index.html", tmp), page.resolve().as_uri())

    def test_slow_for_fps_rounds_up_to_half_step(self):
        self.assertEqual(slow_for_fps(8.5), 4.0)      # 8.5 x 4 = 34 effective (exactly target)
        self.assertEqual(slow_for_fps(8.0), 4.5)
        self.assertEqual(slow_for_fps(6.25), 5.5)
        self.assertEqual(slow_for_fps(100.0), MIN_SLOW)
        self.assertEqual(slow_for_fps(1.0), MAX_SLOW)
        self.assertEqual(slow_for_fps(0), MAX_SLOW)

    def test_auto_slow_calibrates(self):
        tmp = Path(tempfile.mkdtemp())
        page = tmp / "page.html"
        page.write_text(PAGE, encoding="utf-8")
        timeline = {"total": 0.8, "steps": [{"t": 0.2, "chapter": "x", "do": "move", "selector": "#a"}]}
        frames, _, slow = record(timeline, page, tmp / "rec", slow=None)
        self.assertGreaterEqual(slow, MIN_SLOW)
        self.assertLessEqual(slow, MAX_SLOW)
        self.assertGreater(len(frames), 1)

    def test_frames_json_monotonic(self):
        tmp = Path(tempfile.mkdtemp())
        page = tmp / "page.html"
        page.write_text(PAGE, encoding="utf-8")
        timeline = {"total": 1.6, "steps": [
            {"t": 0.3, "chapter": "x", "do": "camera", "selector": "#a", "scale": 1.5},
            {"t": 0.8, "chapter": "x", "do": "click", "selector": "#a"},
            {"t": 1.0, "chapter": "x", "do": "camera", "selector": "full"},
            {"t": 1.2, "chapter": "x", "do": "move", "selector": "#j"},
        ]}
        _, _, used = record(timeline, page, tmp / "rec", slow=2.0)
        self.assertEqual(used, 2.0)
        frames = json.loads((tmp / "rec" / "frames.json").read_text(encoding="utf-8"))
        actions = json.loads((tmp / "rec" / "actions.json").read_text(encoding="utf-8"))
        times = [f["t"] for f in frames]
        self.assertGreater(len(frames), 1)
        self.assertEqual(times, sorted(times))
        with Image.open(tmp / "rec" / frames[0]["file"]) as img:
            self.assertEqual(img.size, (3200, 1800))
        self.assertGreater(len(frames), 1.6 * 3)  # more than a handful of frames per second of video
        clicks = [a for a in actions if a["do"] == "click"]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(clicks[0]["point"], [140, 220])
        self.assertAlmostEqual(clicks[0]["t"], 0.8, delta=0.15)
        cams = [a for a in actions if a["do"] == "camera"]
        self.assertEqual(cams[0]["box"], [100, 200, 80, 40])
        self.assertIsNone(cams[1]["box"])
        moves = [a for a in actions if a["do"] == "move"]
        self.assertEqual(moves[0]["point"], [800, 420])  # page laid out at a true 1600px width

    def test_scroll_is_captured_mid_motion(self):
        tmp = Path(tempfile.mkdtemp()); page = tmp / "tall.html"; page.write_text(TALL, encoding="utf-8")
        tl = {"total": 2.0, "steps": [{"t": 0.2, "chapter": "x", "do": "scroll", "selector": "#s"}]}
        frames, _, _ = record(tl, page, tmp / "rec", slow=2.0)
        during = [f for f in frames if 0.2 < f["t"] < 0.2 + 0.7]
        self.assertGreaterEqual(len(during), 3)

    def test_typing_is_captured(self):
        tmp = Path(tempfile.mkdtemp()); page = tmp / "tall.html"; page.write_text(TALL, encoding="utf-8")
        tl = {"total": 1.6, "steps": [{"t": 0.1, "chapter": "x", "do": "click", "selector": "#q"},
                                      {"t": 0.3, "chapter": "x", "do": "type", "text": "hello world"}]}
        frames, _, _ = record(tl, page, tmp / "rec", slow=2.0)
        self.assertGreaterEqual(len([f for f in frames if 0.3 < f["t"] < 0.3 + 11 * 0.045]), 2)


if __name__ == "__main__":
    unittest.main()
