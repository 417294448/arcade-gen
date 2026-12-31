import copy
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from vlib.sound import RISER_SECONDS, SR, ensure_bgm, make_bgm, make_sfx, read_wav, sfx_cues, voice_track, write_wav

STAGE_TIMELINE = {"total": 30.0,
                  "chapters": [{"id": "intro", "start": 0, "end": 6, "hook": "Go [fast]."},
                               {"id": "a", "start": 6, "end": 20}, {"id": "outro", "start": 20, "end": 30}],
                  "stage": {"intro": {"logo_lock": 1.1, "highlight_at": 3.4, "rise_at": 5.1},
                            "outro": {"start": 21, "logo_at": 27, "logo_lock": 28.1}}}


def db(x):
    return 20 * np.log10(max(float(np.max(np.abs(x))), 1e-9))


class SoundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_bgm_duration_and_peak(self):
        path = self.tmp / "bgm.wav"
        make_bgm(10.0, path)
        data = read_wav(path)
        self.assertEqual(data.shape[1], 2)
        self.assertLess(abs(data.shape[0] / SR - 10.0), 1 / 30)
        self.assertLessEqual(db(data), -6 + 0.1)
        self.assertGreater(db(data), -12)

    def test_bgm_fades_out(self):
        path = self.tmp / "bgm.wav"
        make_bgm(10.0, path)
        data = read_wav(path)
        self.assertLess(db(data[-200:]), db(data[SR * 4:SR * 6]) - 20)

    def test_sfx_kinds(self):
        for kind in ("click", "whoosh", "hit", "riser", "shimmer"):
            path = self.tmp / f"{kind}.wav"
            make_sfx(kind, path)
            self.assertGreater(db(read_wav(path)), -20, kind)
        with self.assertRaises(ValueError):
            make_sfx("boing", self.tmp / "x.wav")

    def test_voice_track_places_lines(self):
        tone = 0.5 * np.sin(2 * np.pi * 220 * np.arange(SR) / SR)
        for name in ("a", "b"):
            write_wav(self.tmp / f"{name}.wav", tone[:, None])
        timeline = {"total": 5.0, "lines": [{"start": 0.5, "file": "a.wav"}, {"start": 3.0, "file": "b.wav"}]}
        out = self.tmp / "voice.wav"
        voice_track(timeline, self.tmp, out)
        data = read_wav(out)
        self.assertLess(abs(data.shape[0] / SR - 5.0), 1 / 30)
        rms = lambda a, b: float(np.sqrt(np.mean(data[int(a * SR):int(b * SR)] ** 2)))  # noqa: E731
        self.assertGreater(rms(0.6, 1.4), 0.1)
        self.assertLess(rms(1.6, 2.9), 1e-4)
        self.assertGreater(rms(3.1, 3.9), 0.1)

    def test_write_wav_is_48k_16bit(self):
        path = self.tmp / "x.wav"
        write_wav(path, np.zeros((SR, 2)))
        with wave.open(str(path)) as w:
            self.assertEqual((w.getframerate(), w.getsampwidth(), w.getnchannels()), (48000, 2, 2))

    def test_riser_peaks_at_its_end(self):
        path = self.tmp / "riser.wav"
        make_sfx("riser", path)
        data = read_wav(path)
        self.assertAlmostEqual(data.shape[0] / SR, RISER_SECONDS, places=2)
        self.assertGreater(db(data[-SR // 10:]), db(data[:SR // 4]) + 15)

    def test_stage_cues(self):
        tl = copy.deepcopy(STAGE_TIMELINE)
        cues = sfx_cues(tl, [{"do": "click", "t": 8.0}, {"do": "move", "t": 9.0}])
        kinds = [(k, round(t, 2)) for k, t, _ in cues]
        self.assertIn(("click", 8.0), kinds)
        self.assertNotIn(("click", 9.0), kinds)
        self.assertIn(("whoosh", 5.0), kinds)            # window rise, not the chapter boundary
        self.assertIn(("whoosh", 19.75), kinds)
        self.assertIn(("riser", 0.1), kinds)
        self.assertIn(("hit", 1.1), kinds)
        self.assertIn(("shimmer", 3.4), kinds)
        self.assertIn(("hit", 28.1), kinds)
        tl["chapters"][0]["hook"] = ""
        self.assertNotIn("shimmer", [k for k, _, _ in sfx_cues(tl, [])])

    def test_kinetic_cues_are_dry_transients(self):
        tl = dict(STAGE_TIMELINE, stage=dict(STAGE_TIMELINE["stage"],
                  cards=[{"id": "a", "start": 6.0, "end": 7.2, "number": 1, "total": 1, "title": "A"}]))
        cues = sfx_cues(tl, [{"do": "click", "t": 8.0}], style="kinetic")
        kinds = {k for k, _, _ in cues}
        self.assertEqual(kinds, {"click", "pop", "hit"})
        self.assertIn(("pop", 6.0, -13.0), cues)
        self.assertIn(("hit", tl["stage"]["intro"]["logo_lock"], -8.0), cues)

    def test_pop_is_short_and_front_loaded(self):
        path = Path(tempfile.mkdtemp()) / "pop.wav"
        make_sfx("pop", path)
        data = read_wav(path)
        self.assertAlmostEqual(len(data) / SR, 0.12, delta=0.01)
        peak = int(np.argmax(np.abs(data[:, 0])))
        self.assertLess(peak / SR, 0.012)

    def test_procedural_bgm_tracks_length_but_user_track_is_kept(self):
        path = self.tmp / "bgm.wav"
        ensure_bgm(4.0, path)
        ensure_bgm(6.0, path)
        self.assertAlmostEqual(read_wav(path).shape[0] / SR, 6.0, places=2)
        path.with_suffix(".json").unlink()               # now looks like a licensed drop-in
        ensure_bgm(8.0, path)
        self.assertAlmostEqual(read_wav(path).shape[0] / SR, 6.0, places=2)


if __name__ == "__main__":
    unittest.main()
