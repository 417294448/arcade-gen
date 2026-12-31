import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from compose import (AUDIO_KBPS, MAX_VIDEO_KBPS, MIN_VIDEO_KBPS, encode, master_args, two_pass, video_kbps,
                     x264_args)
from vlib.config import apply_style


def ffprobe_stream(mp4):
    """First video stream tags (frame rate and color properties) via ffprobe."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=avg_frame_rate,color_space,color_primaries,color_transfer,color_range",
         "-of", "json", str(mp4)],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def minimal_project():
    """A 1.0 s kinetic cache with no stage marks: timeline/frames/actions JSON plus one source PNG."""
    root = Path(tempfile.mkdtemp())
    cache = root / "cache"
    (cache / "frames").mkdir(parents=True)
    Image.new("RGB", (3200, 1800), (200, 120, 40)).save(cache / "frames/000000.png")
    tl = {"lang": "en", "total": 1.0,
          "chapters": [{"id": "intro", "start": 0.0, "end": 1.0, "badge": "", "callout": ""}],
          "lines": [{"chapter": "intro", "index": 0, "start": 0.1, "end": 0.9, "text": "Hi.", "file": "x"}],
          "steps": []}
    (cache / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    (cache / "frames.json").write_text(json.dumps([{"t": 0.0, "file": "frames/000000.png"}]), encoding="utf-8")
    (cache / "actions.json").write_text("[]", encoding="utf-8")
    return cache, root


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


class StyleEncodeTest(unittest.TestCase):
    def test_style_specific_encoder_args(self):
        self.assertEqual(x264_args({}), ["-preset", "slow"])
        self.assertEqual(master_args({}), [])
        self.assertEqual(x264_args({"style": "cinematic"}), ["-preset", "slow"])
        kin = {"style": "kinetic"}
        self.assertIn("bt709", x264_args(kin))
        master = master_args(kin)
        self.assertTrue(any("scale=out_color_matrix=bt709:out_range=tv" in arg for arg in master))
        self.assertTrue(any("setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" in arg
                            for arg in master))

    def test_kinetic_master_is_60fps_bt709(self):
        cache, project = minimal_project()
        with contextlib.redirect_stdout(io.StringIO()):
            tl, fps = encode("en", cache, cache / "master.mp4", project,
                             apply_style({"style": "kinetic", "video": {"fps": 60}}))
        info = ffprobe_stream(cache / "master.mp4")
        self.assertEqual((fps, info["avg_frame_rate"], info["color_space"]), (60, "60/1", "bt709"))
        self.assertEqual((info["color_primaries"], info["color_transfer"], info["color_range"]),
                         ("bt709", "bt709", "tv"))

    def test_kinetic_delivery_keeps_bt709_tags(self):
        cache, project = minimal_project()
        with contextlib.redirect_stdout(io.StringIO()):
            tl, _ = encode("en", cache, cache / "master.mp4", project,
                           apply_style({"style": "kinetic", "video": {"fps": 60}}))
            mix = cache / "audio" / "mix.wav"
            mix.parent.mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                            "-t", str(tl["total"]), str(mix)], check=True)
            two_pass(cache / "master.mp4", mix, cache / "out.mp4", 2000, cache / "x264pass",
                     x264=x264_args(apply_style({"style": "kinetic"})))
        info = ffprobe_stream(cache / "out.mp4")
        self.assertEqual((info["color_space"], info["color_primaries"], info["color_transfer"]),
                         ("bt709", "bt709", "bt709"))


if __name__ == "__main__":
    unittest.main()
