import unittest

from compose import AUDIO_KBPS, MAX_VIDEO_KBPS, MIN_VIDEO_KBPS, video_kbps


class BitrateBudgetTest(unittest.TestCase):
    def test_fills_size_budget(self):
        max_bytes, duration = 10 * 1024 * 1024, 80.0
        kbps = video_kbps(max_bytes, duration)
        total_bytes = (kbps + AUDIO_KBPS) * 1000 / 8 * duration
        self.assertLess(total_bytes, max_bytes)
        self.assertGreater(total_bytes, max_bytes * 0.9)

    def test_clamped(self):
        self.assertEqual(video_kbps(10 * 1024 * 1024, 1.0), MAX_VIDEO_KBPS)
        self.assertEqual(video_kbps(1024 * 1024, 600.0), MIN_VIDEO_KBPS)


if __name__ == "__main__":
    unittest.main()
