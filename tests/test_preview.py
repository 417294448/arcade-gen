import json
import tempfile
import unittest
from pathlib import Path

from vlib.preview import PREVIEW_META, preview_dir, preview_is_current


class PreviewCacheTest(unittest.TestCase):
    def test_missing_or_warned_meta_is_not_current(self):
        tmp = Path(tempfile.mkdtemp())
        self.assertFalse(preview_is_current(tmp, "zh", "k1"))
        out = preview_dir(tmp, "zh")
        out.mkdir(parents=True)
        (out / PREVIEW_META).write_text(json.dumps({"key": "k1", "warnings": 0}), encoding="utf-8")
        self.assertTrue(preview_is_current(tmp, "zh", "k1"))
        self.assertFalse(preview_is_current(tmp, "zh", "k2"))
        self.assertFalse(preview_is_current(tmp, "en", "k1"))
        (out / PREVIEW_META).write_text(json.dumps({"key": "k1", "warnings": 2}), encoding="utf-8")
        self.assertFalse(preview_is_current(tmp, "zh", "k1"))


if __name__ == "__main__":
    unittest.main()
