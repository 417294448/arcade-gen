import json
import tempfile
import unittest
from pathlib import Path

from build import page_signature, record_is_current, record_needed, timeline_hash, validate_project
from vlib.config import (DEFAULTS, apply_style, cache_dir, hex_rgb, is_url, load_config, output_stem, page_target,
                         resolve, style_of, target_lufs)

ROOT = Path(__file__).resolve().parent.parent


class ConfigTest(unittest.TestCase):
    def test_defaults_and_merge(self):
        tmp = Path(tempfile.mkdtemp())
        config = load_config(tmp)
        self.assertEqual(config["slug"], DEFAULTS["slug"])
        (tmp / "project.json").write_text(json.dumps({"slug": "x", "qa": {"max_mb": 8}}), encoding="utf-8")
        config = load_config(tmp)
        self.assertEqual(config["slug"], "x")
        self.assertEqual(config["qa"]["max_mb"], 8)
        self.assertEqual(config["qa"]["min_similarity"], 0.85)

    def test_templates_use_expected_settings(self):
        config = load_config(ROOT / "templates")
        self.assertEqual(config["slug"], "product-demo")
        self.assertEqual(config["repo"], "github.com/your-org/your-project")
        self.assertEqual(config["qa"]["forbidden_transcripts"]["en"], [])

    def test_paths_and_colors(self):
        self.assertEqual(resolve("/tmp/p", "source/a.html"), Path("/tmp/p/source/a.html"))
        self.assertEqual(hex_rgb("#6D5EF6", (0, 0, 0)), (109, 94, 246))
        self.assertEqual(hex_rgb("nope", (1, 2, 3)), (1, 2, 3))
        self.assertEqual(cache_dir("/tmp/p", "en"), Path("/tmp/p/.vproduce/cache/en"))

    def test_scaffolded_project_validates(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "source").mkdir()
        (tmp / "source" / "output.html").write_text("<html></html>", encoding="utf-8")
        (tmp / "project.json").write_text((ROOT / "templates" / "project.json").read_text(encoding="utf-8"), encoding="utf-8-sig")
        (tmp / "storyboard.json").write_text((ROOT / "templates" / "storyboard.json").read_text(encoding="utf-8"), encoding="utf-8-sig")
        errors, sb, config = validate_project(tmp)
        self.assertEqual(errors, [])
        self.assertEqual(len(sb["chapters"]), 3)
        self.assertEqual(config["slug"], "product-demo")

    def test_validate_reports_missing_page(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "storyboard.json").write_text((ROOT / "templates" / "storyboard.json").read_text(encoding="utf-8"), encoding="utf-8")
        errors, _, _ = validate_project(tmp)
        self.assertTrue(any("source page not found" in error for error in errors), errors)

    def test_page_targets_url_and_local_path(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "source").mkdir()
        local = tmp / "source" / "index.html"
        local.write_text("<html></html>", encoding="utf-8")
        self.assertTrue(is_url("https://example.com/demo"))
        self.assertTrue(is_url("file:///tmp/index.html"))
        self.assertFalse(is_url(str(local)))

        target, path = page_target(tmp, "source/index.html")
        self.assertEqual(path, local.resolve())
        self.assertEqual(target, local.resolve().as_uri())

        target, path = page_target(tmp, "https://example.com/demo?x=1#top")
        self.assertEqual(target, "https://example.com/demo?x=1#top")
        self.assertIsNone(path)
        with self.assertRaises(ValueError):
            page_target(tmp, "  ")

    def test_url_override_validates_without_local_page(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "storyboard.json").write_text((ROOT / "templates" / "storyboard.json").read_text(encoding="utf-8"), encoding="utf-8")
        errors, _, config = validate_project(tmp, "https://example.com/demo")
        self.assertEqual(errors, [])
        self.assertEqual(config["record"]["wait_until"], "load")

    def test_page_signature_tracks_local_edits_and_urls(self):
        tmp = Path(tempfile.mkdtemp())
        local = tmp / "index.html"
        local.write_text("<html>v1</html>", encoding="utf-8")
        first = page_signature(tmp, "index.html")
        self.assertIn(local.resolve().as_uri(), first)
        local.write_text("<html>v2 changed</html>", encoding="utf-8")
        self.assertNotEqual(page_signature(tmp, "index.html"), first)
        self.assertEqual(page_signature(tmp, "https://example.com/app"), "https://example.com/app")


class RecordNeededTest(unittest.TestCase):
    TL = {"total": 5.0, "steps": []}

    def _cache(self, tl=None, slow=6.0, source="src", last_t=5.0):
        tl = tl or self.TL
        cache = Path(tempfile.mkdtemp())
        (cache / "frames").mkdir()
        (cache / "frames" / "000000.jpg").write_bytes(b"x")
        frames = [{"t": 0.0, "file": "frames/000000.jpg"}, {"t": last_t, "file": "frames/000000.jpg"}]
        (cache / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
        (cache / "actions.json").write_text("[]", encoding="utf-8")
        (cache / "record.meta.json").write_text(json.dumps(
            {"timeline": timeline_hash(tl), "slow": slow, "source": source}), encoding="utf-8")
        return cache

    def test_empty_cache_needs_record(self):
        self.assertTrue(record_needed(Path(tempfile.mkdtemp()), self.TL, 6.0, "src", "voice"))

    def test_current_cache_is_reused_unless_forced(self):
        cache = self._cache()
        self.assertFalse(record_needed(cache, self.TL, 6.0, "src", "voice"))
        self.assertFalse(record_needed(cache, self.TL, 6.0, "src", "sound"))
        self.assertTrue(record_needed(cache, self.TL, 6.0, "src", "record"))
        self.assertTrue(record_needed(cache, self.TL, 6.0, "src", "voice", force_record=True))

    def test_stale_cache_needs_record(self):
        self.assertTrue(record_needed(self._cache(slow=10.0), self.TL, 6.0, "src", "voice"))
        self.assertTrue(record_needed(self._cache(source="old"), self.TL, 6.0, "src", "voice"))
        self.assertTrue(record_needed(self._cache(last_t=3.0), self.TL, 6.0, "src", "voice"))
        self.assertTrue(record_needed(self._cache(tl={"total": 9.0, "steps": []}), self.TL, 6.0, "src", "voice"))

    def test_auto_slow_cache_matches_only_auto(self):
        cache = self._cache(slow=5.5)
        meta = json.loads((cache / "record.meta.json").read_text(encoding="utf-8"))
        (cache / "record.meta.json").write_text(json.dumps(dict(meta, slow_auto=True)), encoding="utf-8")
        self.assertFalse(record_needed(cache, self.TL, None, "src", "voice"))
        self.assertFalse(record_needed(cache, self.TL, 5.5, "src", "voice"))
        self.assertTrue(record_needed(cache, self.TL, 6.0, "src", "voice"))
        fixed = self._cache(slow=5.5)
        self.assertTrue(record_is_current(fixed, self.TL, 5.5, "src"))
        self.assertTrue(record_needed(fixed, self.TL, None, "src", "voice"))

    def test_auto_cache_tracks_target_fps(self):
        # meta: {"timeline": h, "slow": 5.5, "slow_auto": True, "source": sig} (no target_fps)
        cache = self._cache(slow=5.5)
        meta = json.loads((cache / "record.meta.json").read_text(encoding="utf-8"))
        (cache / "record.meta.json").write_text(json.dumps(dict(meta, slow_auto=True)), encoding="utf-8")
        self.assertTrue(record_is_current(cache, self.TL, None, "src"))                    # old cache = 34 fps
        self.assertFalse(record_is_current(cache, self.TL, None, "src", target_fps=64.0))
        (cache / "record.meta.json").write_text(json.dumps(dict(meta, slow_auto=True, target_fps=64.0)),
                                                encoding="utf-8")
        self.assertTrue(record_is_current(cache, self.TL, None, "src", target_fps=64.0))
        self.assertTrue(record_needed(cache, self.TL, None, "src", "voice", target_fps=34.0))
        self.assertFalse(record_needed(cache, self.TL, None, "src", "voice", target_fps=64.0))

    def test_fixed_slow_cache_tracks_target_fps(self):
        # Fixed-slow caches are also keyed by target_fps: a 30 ↔ 60 fps switch must re-record.
        cache = self._cache(slow=6.0)
        meta = json.loads((cache / "record.meta.json").read_text(encoding="utf-8"))
        (cache / "record.meta.json").write_text(json.dumps(dict(meta, target_fps=34.0)), encoding="utf-8")
        self.assertTrue(record_is_current(cache, self.TL, 6.0, "src", target_fps=34.0))
        self.assertFalse(record_is_current(cache, self.TL, 6.0, "src", target_fps=64.0))
        self.assertTrue(record_needed(cache, self.TL, 6.0, "src", "voice", target_fps=64.0))
        (cache / "record.meta.json").write_text(json.dumps(dict(meta, target_fps=64.0)), encoding="utf-8")
        self.assertTrue(record_is_current(cache, self.TL, 6.0, "src", target_fps=64.0))



class StyleTest(unittest.TestCase):
    def test_style_defaults_and_validation(self):
        self.assertEqual(style_of({}), "classic")
        self.assertEqual(style_of({"style": "Cinematic"}), "cinematic")
        self.assertEqual(style_of({"style": "bogus"}), "classic")
        self.assertNotIn("style", load_config(Path(tempfile.mkdtemp())))

    def test_loudness_follows_style_unless_set(self):
        self.assertEqual(target_lufs({}), -16.0)
        self.assertEqual(target_lufs({"style": "cinematic"}), -14.0)
        self.assertEqual(target_lufs({"style": "cinematic", "audio": {"lufs": -18}}), -18.0)

    def test_output_suffix_only_when_style_chosen(self):
        self.assertEqual(output_stem({"slug": "muse"}, "zh"), "muse-zh")
        self.assertEqual(output_stem({"slug": "muse", "style": "classic"}, "zh"), "muse-classic-zh")
        self.assertEqual(output_stem({"slug": "muse", "style": "cinematic"}, "en"), "muse-cinematic-en")

    def test_cache_dir_per_style(self):
        root = Path("p")
        self.assertEqual(cache_dir(root, "zh"), root / ".vproduce" / "cache" / "zh")
        self.assertEqual(cache_dir(root, "zh", "classic"), root / ".vproduce" / "cache" / "zh")
        self.assertEqual(cache_dir(root, "zh", "cinematic"), root / ".vproduce" / "cache" / "cinematic" / "zh")

    def test_kinetic_style_registered(self):
        self.assertEqual(style_of({"style": "kinetic"}), "kinetic")
        self.assertEqual(target_lufs({"style": "kinetic"}), -14.0)
        self.assertEqual(output_stem({"slug": "x", "style": "kinetic"}, "zh"), "x-kinetic-zh")
        self.assertEqual(cache_dir("/tmp/p", "zh", "kinetic"), Path("/tmp/p/.vproduce/cache/kinetic/zh"))

    def test_apply_style_forces_kinetic_budget_but_styles_block_wins(self):
        base = {"style": "kinetic", "qa": {"max_mb": 10, "min_similarity": 0.85}}
        self.assertEqual(apply_style(base)["qa"], {"max_mb": 20, "min_similarity": 0.85})
        self.assertEqual(apply_style(base)["video"]["fps"], "auto")
        own = dict(base, styles={"kinetic": {"qa": {"max_mb": 15}}})
        self.assertEqual(apply_style(own)["qa"]["max_mb"], 15)
        self.assertEqual(apply_style(apply_style(own)), apply_style(own))   # idempotent
        self.assertEqual(apply_style({"qa": {"max_mb": 10}})["qa"]["max_mb"], 10)  # classic is untouched
        self.assertEqual(base["qa"]["max_mb"], 10)                          # does not mutate the input

    def test_validate_rejects_non_object_styles(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "source").mkdir()
        (tmp / "source" / "output.html").write_text("<html></html>", encoding="utf-8")
        (tmp / "storyboard.json").write_text((ROOT / "templates" / "storyboard.json").read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "project.json").write_text(json.dumps({"styles": ["kinetic"]}), encoding="utf-8")
        errors, _, _ = validate_project(tmp)
        self.assertIn("styles must be an object keyed by style name", errors)

    def test_validate_rejects_non_object_style_blocks(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "source").mkdir()
        (tmp / "source" / "output.html").write_text("<html></html>", encoding="utf-8")
        (tmp / "storyboard.json").write_text((ROOT / "templates" / "storyboard.json").read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "project.json").write_text(json.dumps({"styles": {"kinetic": None, "cinematic": {"video": "60"}}}),
                                        encoding="utf-8")
        errors, _, _ = validate_project(tmp)
        self.assertIn("styles.kinetic must be an object", errors)
        self.assertIn("styles.cinematic.video must be an object", errors)


if __name__ == "__main__":
    unittest.main()
