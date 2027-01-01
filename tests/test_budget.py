import unittest

from vlib.budget import capture_target_fps, max_bytes, output_fps, video_kbps, FPS60_MIN_KBPS

MB = 1024 * 1024


class BudgetTest(unittest.TestCase):
    def test_max_bytes(self):
        self.assertEqual(max_bytes({"qa": {"max_mb": 20}}), 20 * MB)
        self.assertEqual(max_bytes({}), 10 * MB)

    def test_output_fps_fixed_and_default(self):
        self.assertEqual(output_fps({}, 80.0), 30)
        self.assertEqual(output_fps({"video": {"fps": 60}}, 300.0), 60)

    def test_output_fps_auto_prefers_clarity(self):
        cfg = {"qa": {"max_mb": 20}, "video": {"fps": "auto"}}
        short = next(d for d in range(10, 200) if video_kbps(20 * MB, d) < FPS60_MIN_KBPS) - 1
        self.assertEqual(output_fps(cfg, short), 60)
        self.assertEqual(output_fps(cfg, short + 1), 30)
        self.assertEqual(output_fps(cfg, 120.0), 30)      # a typical 120 s video stays at 30 fps with double the bitrate

    def test_capture_target(self):
        self.assertEqual((capture_target_fps(30), capture_target_fps(60)), (34.0, 64.0))


if __name__ == "__main__":
    unittest.main()
