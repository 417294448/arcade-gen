"""The kinetic effect plan: which scene gets which effect, decided from the content."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from build import validate_project
from vlib import fx
from vlib.config import load_config
from vlib.stage import scenes
from vlib.storyboard import load_storyboard, validate
from vlib.timeline import build_timeline

MUSE = Path(__file__).resolve().parent.parent / "projects" / "muse"
SB = load_storyboard(MUSE / "storyboard.json")
CONFIG = load_config(MUSE)


def make(lang="zh", sb=None, config=None):
    """(timeline, storyboard, config) with every narration line two seconds long."""
    sb = copy.deepcopy(sb or SB)
    voice = [{"chapter": c["id"], "index": i, "duration": 2.0, "file": "x.mp3"}
             for c in sb["chapters"] for i in range(len(c["lines"]))]
    return build_timeline(sb, voice, lang, "kinetic"), sb, copy.deepcopy(config or CONFIG)


def plan(lang="zh", sb=None, config=None):
    tl, sb, config = make(lang, sb, config)
    return fx.plan(tl, sb, config, lang)


def chapter(sb, cid):
    return next(c for c in sb["chapters"] if c["id"] == cid)


def with_titles(hook=None, title=None, lang="zh"):
    sb, config = copy.deepcopy(SB), copy.deepcopy(CONFIG)
    if hook is not None:
        sb["chapters"][0]["hook"][lang] = hook
    if title is not None:
        config["end_card"][lang]["title"] = title
    return sb, config


def effects(out, scene):
    return [k["effect"] for k in out[scene]["keyword"]]


class NumbersTest(unittest.TestCase):
    def test_countable_integers(self):
        self.assertEqual(fx.numbers("7大厂商"), [[0, 1, 7]])
        self.assertEqual([n[2] for n in fx.numbers("470+ 模型 · 7 大厂商")], [470, 7])
        self.assertEqual(fx.numbers("99%"), [[0, 2, 99]])
        self.assertEqual(fx.numbers("共 1,200 个"), [[2, 7, 1200]])
        self.assertEqual(fx.numbers("We have 7."), [[8, 9, 7]])
        self.assertEqual(fx.numbers("🚀 470+"), [[2, 5, 470]])

    def test_names_decimals_years_and_compounds_are_not_counted(self):
        for text in ("GPT-4", "v2", "3D", "1.05M", "3.5", ".5", "-5", "−5", "2026", "24/7", "9:41", "10-20",
                     "10–20", "3~5", "3,5"):
            self.assertEqual(fx.numbers(text), [], text)

    def test_full_width_digits_are_not_counted(self):
        # The template tokenizer only knows ASCII digits; counting ４７０ would split the cells.
        self.assertEqual(fx.numbers("４７０"), [])


class KeywordRuleTest(unittest.TestCase):
    def test_muse_counts_the_hook_and_flaps_the_end_card(self):
        for lang in ("zh", "en"):
            out = plan(lang)
            self.assertEqual((effects(out, "intro"), effects(out, "outro")), (["count"], ["flap"]), lang)

    def test_long_hook_keyword_leaves_the_flap_for_the_title(self):
        sb, config = with_titles(hook="选模型，[无需反复纠结与猜测]。")
        out = plan(sb=sb, config=config)
        self.assertEqual((effects(out, "intro"), effects(out, "outro")), (["rise"], ["flap"]))

    def test_number_keyword_counts_and_every_short_keyword_flaps(self):
        sb, config = with_titles(hook="[470+] 模型，[随便挑]，[放心用]。")
        out = plan(sb=sb, config=config)
        self.assertEqual(effects(out, "intro"), ["count", "flap", "flap"])
        self.assertEqual(out["intro"]["keyword"][0]["numbers"], [[0, 3, 470]])

    def test_glint_override_still_works(self):
        sb = copy.deepcopy(SB)
        sb["chapters"][0]["fx"] = {"keyword": "glint"}
        out = plan(sb=sb)
        self.assertEqual(effects(out, "intro"), ["glint"])

    def test_no_marked_keyword_adds_nothing(self):
        sb, config = with_titles(hook="选模型，不再靠猜。")
        self.assertEqual(effects(plan(sb=sb, config=config), "intro"), [])

    def test_override_shifts_the_no_repeat_rule(self):
        sb = copy.deepcopy(SB)
        sb["chapters"][0]["fx"] = {"keyword": "rise"}
        out = plan(sb=sb)
        self.assertEqual((effects(out, "intro"), effects(out, "outro")), (["rise"], ["flap"]))

    def test_forced_count_without_integer_falls_back_with_a_warning(self):
        sb, config = with_titles(hook="选模型，[不再靠猜]。")
        sb["chapters"][0]["fx"] = {"keyword": "count"}
        out = plan(sb=sb, config=config)
        self.assertEqual(effects(out, "intro"), ["rise"])
        self.assertTrue(out["warnings"])

    def test_end_keyword_override(self):
        config = copy.deepcopy(CONFIG)
        config["styles"] = {"kinetic": {"fx": {"end_keyword": "rise"}}}
        self.assertEqual(effects(plan(config=config), "outro"), ["rise"])

    def test_subtitle_numbers(self):
        self.assertEqual([n[2] for n in plan()["outro"]["subtitle_numbers"]], [470, 7])


class CardRuleTest(unittest.TestCase):
    def test_muse_cards(self):
        for lang, other in (("zh", "Bilingual"), ("en", "中英双语")):
            cards = plan(lang)["cards"]
            self.assertEqual(len(cards), 10, lang)
            self.assertEqual(cards["overview"]["number"], "rise", lang)
            self.assertEqual({c["number"] for i, c in cards.items() if i != "overview"}, {"roll"}, lang)
            flips = {i: c["entrance"] for i, c in cards.items() if c["entrance"] != "plain"}
            self.assertEqual(flips, {"dark": "flip-theme", "bilingual": "flip-lang"}, lang)
            self.assertEqual(cards["bilingual"]["alt_title"], other, lang)
            self.assertNotIn("alt_title", cards["dark"], lang)

    def card(self, callout, selector=None, cid="naming", lang="zh"):
        sb = copy.deepcopy(SB)
        ch = chapter(sb, cid)
        ch["callout"][lang] = callout
        if selector:
            ch["steps"].append({"do": "click", "selector": selector, "line": 0})
        return plan(lang, sb=sb)["cards"][cid]["entrance"]

    def test_generic_or_ambiguous_switches_do_not_flip(self):
        self.assertEqual(self.card("Switch", lang="en"), "plain")
        self.assertEqual(self.card("深色与中文切换"), "plain")
        self.assertEqual(self.card("切换", "button.lang-theme"), "plain")
        self.assertEqual(self.card("Decode model names", lang="en"), "plain")

    def test_selector_words_are_matched_whole_or_camel_cased(self):
        self.assertEqual(self.card("读懂模型名", "#themeBtn"), "flip-theme")
        self.assertEqual(self.card("读懂模型名", "#i18n-menu"), "flip-lang")
        self.assertEqual(self.card("读懂模型名", "#legendBtn"), "plain")
        self.assertEqual(self.card("读懂模型名", ".model-card"), "plain")

    def test_callout_decides_before_the_selector(self):
        self.assertEqual(self.card("切换深色", "button[data-lang]"), "flip-theme")

    def test_missing_other_language_badge_keeps_the_card_plain(self):
        sb = copy.deepcopy(SB)
        chapter(sb, "bilingual")["badge"]["en"] = ""
        out = plan(sb=sb)
        self.assertEqual(out["cards"]["bilingual"]["entrance"], "plain")
        self.assertEqual(out["warnings"], [])
        chapter(sb, "bilingual")["fx"] = {"card": "flip-lang"}
        out = plan(sb=sb)
        self.assertEqual(out["cards"]["bilingual"]["entrance"], "plain")
        self.assertTrue(out["warnings"])

    def test_card_override(self):
        sb = copy.deepcopy(SB)
        chapter(sb, "dark")["fx"] = {"card": "plain"}
        chapter(sb, "naming")["fx"] = {"card": "flip-theme"}
        cards = plan(sb=sb)["cards"]
        self.assertEqual((cards["dark"]["entrance"], cards["naming"]["entrance"]), ("plain", "flip-theme"))

    def test_without_a_storyboard_only_the_timeline_is_used(self):
        tl, _, config = make()
        out = fx.plan(tl, None, config, "zh")
        self.assertEqual(out["cards"]["dark"]["entrance"], "flip-theme")     # callout is the zh "浅色 ↔ 深色" (light ↔ dark)
        self.assertEqual(out["cards"]["bilingual"]["entrance"], "plain")     # no other-language badge


class SwitchesTest(unittest.TestCase):
    def test_logo_glint_needs_a_long_enough_hold(self):
        tl, sb, config = make()
        self.assertEqual(fx.plan(tl, sb, config, "zh")["intro"]["glint"], True)
        self.assertEqual(fx.plan(tl, sb, config, "zh")["outro"]["glint"], True)
        intro = tl["stage"]["intro"]
        intro["logo_lock"] = intro["hook_at"] - 0.5 - 0.5
        self.assertEqual(fx.plan(tl, sb, config, "zh")["intro"]["glint"], False)

    def test_logo_glint_switch(self):
        config = dict(CONFIG, styles={"kinetic": {"fx": {"logo_glint": False}}})
        out = plan(config=config)
        self.assertEqual((out["intro"]["glint"], out["outro"]["glint"]), (False, False))

    def test_disabled_plans_nothing(self):
        config = dict(CONFIG, styles={"kinetic": {"fx": {"enabled": False}}})
        self.assertEqual(plan(config=config), {})


class ValidationTest(unittest.TestCase):
    def errors(self, index, value):
        sb = copy.deepcopy(SB)
        sb["chapters"][index]["fx"] = value
        return [e for e in validate(sb) if "fx" in e]

    def test_storyboard_fx(self):
        self.assertEqual(self.errors(0, {"keyword": "flap"}), [])
        self.assertEqual(self.errors(1, {"card": "flip-lang"}), [])
        self.assertEqual(len(self.errors(0, {"card": "plain"})), 1)
        self.assertEqual(len(self.errors(1, {"card": "spin"})), 1)
        self.assertEqual(len(self.errors(1, "x")), 1)
        self.assertEqual(len(self.errors(-1, {"keyword": "flap"})), 1)

    def project_errors(self, block):
        root = Path(tempfile.mkdtemp())
        (root / "source").mkdir()
        (root / "source" / "output.html").write_text("<html></html>", encoding="utf-8")
        (root / "storyboard.json").write_text(json.dumps(SB, ensure_ascii=False), encoding="utf-8")
        (root / "project.json").write_text(json.dumps({"styles": {"kinetic": {"fx": block}}}), encoding="utf-8")
        return [e for e in validate_project(root)[0] if "fx" in e]

    def test_project_fx(self):
        self.assertEqual(self.project_errors({"enabled": True, "end_keyword": "glint", "logo_glint": False}), [])
        for bad in ("on", {"enabled": "yes"}, {"end_keyword": "spin"}, {"logo_glint": 1}, {"speed": 2}):
            self.assertEqual(len(self.project_errors(bad)), 1, bad)


class SceneParamsTest(unittest.TestCase):
    def scenes(self, style="kinetic", project=MUSE, **changes):
        tl, _, config = make()
        config.update(changes)
        return scenes(tl, config, project, "zh", style=style)

    def test_kinetic_scenes_carry_their_part_of_the_plan(self):
        out = self.scenes()
        self.assertEqual(out["card-dark"]["fx"]["entrance"], "flip-theme")
        self.assertEqual(out["intro"]["fx"]["keyword"][0]["effect"], "count")
        self.assertTrue(out["outro"]["fx"]["subtitle_numbers"])
        self.assertRegex(out["card-dark"]["colors"]["bg"], r"^#[0-9A-F]{6}$")

    def test_background_top_wins(self):
        out = self.scenes(background={"top": "#112233"})
        self.assertEqual(out["intro"]["colors"]["bg"], "#112233")

    def test_cinematic_gets_neither(self):
        for params in self.scenes(style="cinematic").values():
            self.assertNotIn("fx", params)
            self.assertNotIn("bg", params["colors"])

    def test_disabled_effects_send_no_fx(self):
        out = self.scenes(styles={"kinetic": {"fx": {"enabled": False}}})
        for params in out.values():
            self.assertNotIn("fx", params)

    def test_missing_or_broken_storyboard_is_ignored(self):
        root = Path(tempfile.mkdtemp())
        self.assertEqual(self.scenes(project=root)["card-bilingual"]["fx"]["entrance"], "plain")
        (root / "storyboard.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.scenes(project=root)["card-dark"]["fx"]["entrance"], "flip-theme")

    def test_malformed_storyboard_structure_is_ignored(self):
        root = Path(tempfile.mkdtemp())
        plain = {k: v.get("fx") for k, v in self.scenes(project=root).items()}
        (root / "storyboard.json").write_text('{"chapters": "x"}', encoding="utf-8")
        self.assertEqual({k: v.get("fx") for k, v in self.scenes(project=root).items()}, plain)
        (root / "storyboard.json").write_text(json.dumps({"chapters": [{"id": "dark", "fx": "x"}]}), encoding="utf-8")
        self.assertEqual({k: v.get("fx") for k, v in self.scenes(project=root).items()}, plain)

    def test_non_object_fx_options_are_ignored(self):
        default = self.scenes()["intro"]["fx"]
        self.assertEqual(self.scenes(styles={"kinetic": {"fx": "on"}})["intro"]["fx"], default)


if __name__ == "__main__":
    unittest.main()
