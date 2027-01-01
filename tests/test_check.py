import unittest

from check import format_ok


class FormatTest(unittest.TestCase):
    def test_expected_fps(self):
        v = {"width": 1920, "height": 1080}
        self.assertTrue(format_ok(v, {"codec_type": "audio"}, 60.0, 60))
        self.assertFalse(format_ok(v, {"codec_type": "audio"}, 30.0, 60))
        self.assertFalse(format_ok(v, None, 30.0, 30))
        self.assertFalse(format_ok({"width": 1280, "height": 720}, {}, 30.0, 30))


if __name__ == "__main__":
    unittest.main()
