import unittest

from vlib.timeline import (GAP, INTRO_MIN, INTRO_STING, LEAD_IN, LOGO_LOCK, OUTRO_LOGO, OUTRO_MIN, RISE,
                           STEP_PAD, TAIL, beat_ceil, build_timeline, max_transition_gap)


def line(en, zh):
    return {"en": {"text": en, "tts": en}, "zh": {"text": zh, "tts": zh}}


SB = {"chapters": [
    {"id": "intro", "badge": {"en": "", "zh": ""}, "callout": {"en": "", "zh": ""},
     "lines": [line("Hi.", "你好。")], "steps": []},
    {"id": "canvas", "badge": {"en": "Canvas", "zh": "画布"}, "callout": {"en": "Dark", "zh": "暗色"},
     "lines": [line("One.", "一。"), line("Two.", "二。")],
     "steps": [{"line": 1, "delay": 0.4, "do": "click", "selector": "#a"},
               {"line": -1, "delay": 0.2, "do": "restore", "selector": "#b"},
               {"line": 0, "delay": 0.1, "do": "type", "text": "abc"}]},
    {"id": "outro", "badge": {"en": "", "zh": ""}, "callout": {"en": "", "zh": ""},
     "lines": [line("Bye.", "再见。")], "steps": []},
]}


def voice(durations, lang="en", sb=SB):
    out, k = [], 0
    for chapter in sb["chapters"]:
        for i, l in enumerate(chapter["lines"]):
            out.append({"chapter": chapter["id"], "index": i, "text": l[lang]["text"],
                        "file": f"voice/{chapter['id']}-{i}.wav", "duration": durations[k]})
            k += 1
    return out


# Four chapters: intro, two content chapters (a, b) and outro.
SB4 = {"chapters": [
    {"id": "intro", "badge": {"en": "", "zh": ""}, "callout": {"en": "", "zh": ""},
     "lines": [line("Hi.", "你好。")], "steps": []},
    {"id": "a", "badge": {"en": "Alpha", "zh": "甲"}, "callout": {"en": "A", "zh": "甲"},
     "lines": [line("One.", "一。"), line("Two.", "二。")],
     "steps": [{"line": 1, "delay": 0.2, "do": "click", "selector": "#a"},
               {"line": -1, "delay": 0.1, "do": "restore", "selector": "#b"}]},
    {"id": "b", "badge": {"en": "Beta", "zh": "乙"}, "callout": {"en": "B", "zh": "乙"},
     "lines": [line("Three.", "三。"), line("Four.", "四。")],
     "steps": [{"line": 0, "delay": 0.1, "do": "type", "text": "abc"}]},
    {"id": "outro", "badge": {"en": "", "zh": ""}, "callout": {"en": "", "zh": ""},
     "lines": [line("Bye.", "再见。")], "steps": []},
]}
VOICE4 = voice([1, 2, 2, 2, 2, 1], sb=SB4)


class TimelineTest(unittest.TestCase):
    def test_chapters_contiguous(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        chapters = tl["chapters"]
        self.assertEqual(chapters[0]["start"], 0.0)
        for a, b in zip(chapters, chapters[1:]):
            self.assertAlmostEqual(a["end"], b["start"])
        self.assertAlmostEqual(tl["total"], chapters[-1]["end"])

    def test_intro_outro_minimums(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        self.assertGreaterEqual(tl["chapters"][0]["end"] - tl["chapters"][0]["start"], INTRO_MIN)
        self.assertGreaterEqual(tl["chapters"][-1]["end"] - tl["chapters"][-1]["start"], OUTRO_MIN)

    def test_chapter_length_from_narration(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        canvas = tl["chapters"][1]
        self.assertAlmostEqual(canvas["end"] - canvas["start"], LEAD_IN + 2 + GAP + 2 + TAIL)

    def test_steps_follow_language_line_times(self):
        en = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        zh = build_timeline(SB, voice([1, 3, 3, 1], "zh"), "zh")
        for tl in (en, zh):
            second = [l for l in tl["lines"] if l["chapter"] == "canvas"][1]
            click = [s for s in tl["steps"] if s["do"] == "click"][0]
            self.assertAlmostEqual(click["t"], second["start"] + 0.4)
        self.assertNotAlmostEqual([s for s in en["steps"] if s["do"] == "click"][0]["t"],
                                  [s for s in zh["steps"] if s["do"] == "click"][0]["t"])

    def test_steps_keep_their_fields(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        typed = [s for s in tl["steps"] if s["do"] == "type"][0]
        self.assertEqual((typed["text"], typed["chapter"]), ("abc", "canvas"))

    def test_steps_sorted_by_time(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        times = [s["t"] for s in tl["steps"]]
        self.assertEqual(times, sorted(times))

    def test_end_of_chapter_step(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        last = [l for l in tl["lines"] if l["chapter"] == "canvas"][-1]
        canvas = tl["chapters"][1]
        restore = [s for s in tl["steps"] if s["do"] == "restore"][0]
        self.assertAlmostEqual(restore["t"], last["end"] + 0.2)
        self.assertLess(restore["t"], canvas["end"])

    def test_late_step_extends_chapter(self):
        sb = {"chapters": [dict(SB["chapters"][1], steps=[{"line": 0, "delay": 9.0, "do": "click", "selector": "#a"}])]}
        v = [{"chapter": "canvas", "index": i, "text": "x", "file": "f", "duration": 1} for i in range(2)]
        tl = build_timeline(sb, v, "en")
        self.assertGreaterEqual(tl["chapters"][0]["end"], tl["steps"][0]["t"] + STEP_PAD)

    def test_lines_do_not_overlap(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        for a, b in zip(tl["lines"], tl["lines"][1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_language_strings_selected(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1], "zh"), "zh")
        self.assertEqual(tl["chapters"][1]["badge"], "画布")
        self.assertEqual(tl["chapters"][1]["callout"], "暗色")
        self.assertEqual(tl["lines"][0]["text"], "你好。")

    def test_classic_layout_has_no_stage(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en")
        self.assertAlmostEqual(tl["lines"][0]["start"], LEAD_IN)
        self.assertNotIn("stage", tl)
        self.assertNotIn("hook", tl["chapters"][0])
        self.assertEqual(tl, build_timeline(SB, voice([1, 2, 2, 1]), "en", "classic"))

    def test_intro_opens_with_music_only_sting(self):
        tl = build_timeline(SB, voice([1, 2, 2, 1]), "en", "cinematic")
        self.assertAlmostEqual(tl["lines"][0]["start"], INTRO_STING)
        intro = tl["stage"]["intro"]
        self.assertAlmostEqual(intro["logo_lock"], LOGO_LOCK)
        self.assertLess(intro["hook_at"], tl["lines"][0]["start"])
        self.assertAlmostEqual(intro["rise_at"], tl["chapters"][0]["end"] - RISE)

    def test_outro_ends_on_logo_bookend(self):
        tl = build_timeline(SB, voice([1, 2, 2, 3]), "en", "cinematic")
        last = tl["lines"][-1]
        outro = tl["stage"]["outro"]
        self.assertAlmostEqual(tl["total"], max(last["end"] + OUTRO_LOGO, tl["chapters"][-1]["start"] + OUTRO_MIN))
        self.assertGreater(outro["logo_at"], last["end"])
        self.assertAlmostEqual(outro["start"], tl["chapters"][-1]["start"])  # single outro line: fade at once
        self.assertEqual(outro["end"], tl["total"])

    def test_outro_keeps_page_for_first_of_two_lines(self):
        sb = {"chapters": SB["chapters"][:2] + [dict(SB["chapters"][2], lines=[line("A.", "甲。"), line("B.", "乙。")])]}
        v = voice([1, 2, 2, 1]) + [{"chapter": "outro", "index": 1, "text": "B.", "file": "f", "duration": 1}]
        tl = build_timeline(sb, v, "en", "cinematic")
        outro_lines = [l for l in tl["lines"] if l["chapter"] == "outro"]
        self.assertAlmostEqual(tl["stage"]["outro"]["start"], outro_lines[0]["end"])

    def test_hook_carried_per_language(self):
        sb = {"chapters": [dict(SB["chapters"][0], hook={"en": "Go [fast].", "zh": "[更快]。"})] + SB["chapters"][1:]}
        self.assertEqual(build_timeline(sb, voice([1, 2, 2, 1], "zh"), "zh", "cinematic")["chapters"][0]["hook"], "[更快]。")
        self.assertEqual(build_timeline(SB, voice([1, 2, 2, 1]), "en", "cinematic")["chapters"][0]["hook"], "")

    def test_beat_helpers(self):
        self.assertEqual(beat_ceil(0.0), 0.0)
        self.assertEqual(beat_ceil(0.6), 0.6)
        self.assertEqual(beat_ceil(0.61), 1.2)
        self.assertEqual(max_transition_gap("classic"), 1.2)
        self.assertEqual(max_transition_gap("cinematic"), 1.2)
        self.assertEqual(max_transition_gap("kinetic"), 3.0)
        self.assertEqual(max_transition_gap("unknown"), 1.2)

    def test_kinetic_cards_land_on_beat(self):
        tl = build_timeline(SB4, VOICE4, "zh", "kinetic")
        cards = tl["stage"]["cards"]
        self.assertEqual([c["id"] for c in cards], ["a", "b"])
        self.assertEqual([(c["number"], c["total"]) for c in cards], [(1, 2), (2, 2)])
        self.assertEqual(cards[0]["title"], SB4["chapters"][1]["badge"]["zh"])
        for c in cards:
            self.assertAlmostEqual((c["start"] / 0.6) % 1, 0.0, delta=1e-3)
            self.assertAlmostEqual(c["end"] - c["start"], 1.2, places=3)
            first = next(l for l in tl["lines"] if l["chapter"] == c["id"])
            self.assertAlmostEqual(first["start"], c["start"] + 1.5, places=3)
        ch = tl["chapters"]
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(ch, ch[1:])))
        self.assertIn("intro", tl["stage"]); self.assertIn("outro", tl["stage"])

    def test_kinetic_gaps_within_limit(self):
        tl = build_timeline(SB4, VOICE4, "en", "kinetic")
        for a, b in zip(tl["lines"], tl["lines"][1:]):
            self.assertLessEqual(b["start"] - a["end"], max_transition_gap("kinetic"))

    def test_kinetic_without_content_chapters(self):
        two = {"chapters": [SB4["chapters"][0], SB4["chapters"][-1]]}
        self.assertEqual(build_timeline(two, VOICE4, "zh", "kinetic")["stage"]["cards"], [])
        one = {"chapters": [SB4["chapters"][0]]}
        self.assertEqual(build_timeline(one, VOICE4, "zh", "kinetic")["stage"]["cards"], [])

    def test_classic_and_cinematic_unchanged_by_kinetic(self):
        self.assertNotIn("cards", build_timeline(SB4, VOICE4, "zh", "cinematic")["stage"])
        self.assertNotIn("stage", build_timeline(SB4, VOICE4, "zh", "classic"))


if __name__ == "__main__":
    unittest.main()
