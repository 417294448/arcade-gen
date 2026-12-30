"""Load per-project settings for the vproduce pipeline.

A project directory contains:
  project.json      branding, paths and QA settings (optional; defaults below)
  storyboard.json   chapters, narration lines and page actions
  source/           the real HTML page plus local assets (logo, uploads)

Work products live under <project>/.vproduce/cache/<lang>/ and <project>/out/.
Both JSON files are read as UTF-8 with or without a BOM.
"""
import copy
import json
from pathlib import Path
from urllib.parse import urlparse

DEFAULTS = {
    "slug": "product-demo",
    "page": "source/output.html",
    "window_title": "output.html",
    "logo": "source/logo-dark.svg",
    "brand_color": "#6D5EF6",
    "background": {"top": "#0B0B1A", "bottom": "#1A1440"},
    "repo": "",
    "end_card": {
        "en": {"title": "", "subtitle": ""},
        "zh": {"title": "", "subtitle": ""},
    },
    "voice": {
        "en": "en-US-AndrewMultilingualNeural",
        "zh": "zh-CN-YunyangNeural",
        "rate": "-4%",
        "pitch": "-2Hz",
    },
    "qa": {
        "max_mb": 10,
        "min_similarity": 0.85,
        "forbidden_transcripts": {"en": [], "zh": []},
        "zh_prompt": "以下是普通话的句子，使用简体中文：",
    },
    "record": {
        "wait_until": "load",
        "settle_ms": 1500,
        "timeout_ms": 30000,
    },
    "fonts": {},
}


def _merge(base, override):
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(project):
    """Return the merged config for a project directory (project.json is optional)."""
    project = Path(project)
    path = project / "project.json"
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{path} must contain a JSON object")
    return _merge(DEFAULTS, data)


def resolve(project, value):
    """Resolve a config path against the project directory."""
    path = Path(value)
    return path if path.is_absolute() else Path(project) / path


def is_url(value):
    """True when a page address is an http(s) or file URL (not a local path)."""
    text = str(value or "").strip()
    return urlparse(text).scheme.lower() in ("http", "https", "file")


def page_target(project, value):
    """Return (navigation_target, local_path_or_None) for a URL or local page path."""
    text = str(value or "").strip()
    if not text:
        raise ValueError("page address is empty")
    if is_url(text):
        return text, None
    path = resolve(project, text).resolve()
    return path.as_uri(), path


def hex_rgb(value, fallback):
    """Parse '#RRGGBB' into an (r, g, b) tuple, falling back on malformed input."""
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return fallback
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return fallback


def cache_dir(project, lang=None):
    """Cache root or a language-specific cache directory inside the project."""
    root = Path(project) / ".vproduce" / "cache"
    return root / lang if lang else root
