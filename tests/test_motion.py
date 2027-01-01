import unittest

from vlib.motion import back, blur_samples, cubic_bezier, ease_in, ease_out, glide, in_out, shutter_times, soft


class EaseTest(unittest.TestCase):
    def test_endpoints(self):
        for f in (ease_out, soft, in_out, glide, ease_in, back):
            self.assertAlmostEqual(f(0.0), 0.0, places=6)
            self.assertAlmostEqual(f(1.0), 1.0, places=6)
            self.assertEqual(f(-1), f(0.0))
            self.assertEqual(f(2), f(1.0))

    def test_symmetric_curve_midpoint(self):
        self.assertAlmostEqual(cubic_bezier(0.42, 0, 0.58, 1)(0.5), 0.5, places=4)
        self.assertAlmostEqual(glide(0.5), 0.5, places=4)

    def test_shapes(self):
        # expo-out bezier: at 10% of the time about half the distance is covered (exact ~0.4944)
        self.assertGreater(ease_out(0.1), 0.49)
        self.assertLess(ease_in(0.5), 0.2)
        self.assertGreater(max(back(i / 100) for i in range(101)), 1.03)   # ~4% overshoot
        vals = [glide(i / 50) for i in range(51)]
        self.assertEqual(vals, sorted(vals))                    # monotonic


class ShutterTest(unittest.TestCase):
    def test_single_sample_is_frame_time(self):
        self.assertEqual(shutter_times(2.0, 60, 1), (2.0,))

    def test_samples_centered_within_shutter(self):
        ts = shutter_times(2.0, 60, 4)
        self.assertEqual(len(ts), 4)
        self.assertAlmostEqual(sum(ts) / 4, 2.0, places=9)
        self.assertAlmostEqual(ts[-1] - ts[0], 0.42 / 60 * 3 / 4, places=9)

    def test_blur_samples(self):
        self.assertEqual((blur_samples(0), blur_samples(3.1), blur_samples(500)), (1, 2, 8))


if __name__ == "__main__":
    unittest.main()
