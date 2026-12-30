import unittest

from vlib.camera import CURSOR_HOME, camera_at, camera_keys
from vlib.framing import analyze, callout_info, effective_camera, to_window, view_rect
from vlib.render import BAR_H, CONTENT_H, CONTENT_W, configure_fonts

TIMELINE = {
    "total": 12.0,
    "chapters": [
        {"id": "intro", "start": 0.0, "end": 3.0, "badge": "", "callout": ""},
        {"id": "hero", "start": 3.0, "end": 8.0, "badge": "Hero", "callout": "All models"},
        {"id": "outro", "start": 8.0, "end": 12.0, "badge": "", "callout": ""},
    ],
}


def camera_action(t, box, scale):
    return {"t": t, "do": "camera", "chapter": "hero", "box": box, "point": None, "scale": scale}


class FramingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        configure_fonts()

    def test_to_window_and_view_rect_at_full_scale(self):
        self.assertEqual(view_rect((800, 450, 1.0)), (0.0, 0.0, 1600.0, 900.0))
        wx, wy = to_window(800, 450, (800, 450, 1.0))
        self.assertAlmostEqual(wx, CONTENT_W / 2)
        self.assertAlmostEqual(wy, BAR_H + CONTENT_H / 2)

    def test_clean_chapter_has_no_warnings(self):
        actions = [
            {"t": 3.1, "do": "move", "chapter": "hero", "point": [700, 160], "box": None},
            camera_action(3.2, [316, 86, 600, 150], 1.4),
            camera_action(7.5, None, None),
        ]
        res = analyze(4.2, TIMELINE, actions, "en")
        self.assertEqual(res["warnings"], [])
        self.assertLess(res["cam"]["nudge"], 0.5)
        self.assertTrue(res["callout"]["inside"])

    def test_resting_cursor_triggers_nudge_warning(self):
        actions = [camera_action(3.2, [316, 86, 600, 150], 1.5)]
        res = analyze(4.2, TIMELINE, actions, "en")
        self.assertGreater(res["cam"]["nudge"], 50)
        self.assertTrue(any("nudged" in w for w in res["warnings"]))
        # without the nudge the camera would sit at the clamped target
        raw = camera_at(4.2, camera_keys(actions))
        self.assertGreater(res["cam"]["cy"], raw[1] + 50)

    def test_cursor_in_band_does_not_nudge_at_full_scale(self):
        actions = [{"t": 3.1, "do": "move", "chapter": "hero", "point": CURSOR_HOME, "box": None}]
        cam = effective_camera(4.0, actions)
        self.assertEqual(cam["scale"], 1.0)
        self.assertEqual(cam["nudge"], 0.0)

    def test_callout_clipped_near_right_edge_is_flagged(self):
        actions = [{"t": 3.1, "do": "click", "chapter": "hero", "point": [1525, 30], "box": None},
                   camera_action(3.3, [316, 86, 600, 150], 1.45)]
        res = analyze(4.2, TIMELINE, actions, "en")
        self.assertFalse(res["callout"]["inside"])
        self.assertTrue(any("callout" in w for w in res["warnings"]))

    def test_callout_without_anchor_is_flagged(self):
        actions = [{"t": 1.0, "do": "click", "chapter": "intro", "point": [400, 400], "box": None}]
        info = callout_info(TIMELINE["chapters"][1], actions, (800, 450, 1.0), "en")
        self.assertFalse(info["inside"])
        self.assertIn("no pointer action", info["reason"])

    def test_chapter_without_callout_returns_none(self):
        self.assertIsNone(callout_info(TIMELINE["chapters"][0], [], (800, 450, 1.0), "en"))


if __name__ == "__main__":
    unittest.main()
