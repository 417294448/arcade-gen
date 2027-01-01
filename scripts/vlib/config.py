"""Load per-project settings for the ArcadeGen pipeline.

A project directory contains:
  project.json      branding, paths and QA settings (optional; defaults below)
  storyboard.json   chapters, narration lines and page actions
  source/           the real HTML page plus local assets (logo, uploads)

Work products live under <project>/.vproduce/cache/<lang>/ (classic style) or
<project>/.vproduce/cache/<style>/<lang>/ (other styles), and <project>/out/.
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
    "logo_light": "",
    "brand_name": "",
    "brand_color": "#6D5EF6",
    "theme": "dark",
    "background": {},
    "repo": "",
    "end_card": {
        "en": {"title": "", "subtitle": ""},
        "zh": {"title": "", "subtitle": ""},
    },
    "legal": "",
    "subtitle": {"style": "plate"},
    "audio": {},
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


def mix_rgb(a, b, k):
    """Linear blend of two (r, g, b) colors: k=0 -> a, k=1 -> b."""
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


# Video effect styles. "style" is deliberately absent from DEFAULTS so `"style" in config` tells
# whether the project (or a --style override) chose one explicitly.
STYLES = ("classic", "cinematic", "kinetic")
DEFAULT_STYLE = "classic"
STYLE_LUFS = {"classic": -16.0, "cinematic": -14.0, "kinetic": -14.0}
# Styles rendered with the HTML intro/outro stage.
BOOKEND_STYLES = ("cinematic", "kinetic")
# Per-style values that are forced on top of project.json; styles.<style> in project.json wins.
STYLE_FORCED = {"kinetic": {"qa": {"max_mb": 20}, "video": {"fps": "auto"}}}


def style_of(config):
    """The project's effect style: classic (default), cinematic or kinetic."""
    style = str(config.get("style") or DEFAULT_STYLE).lower()
    return style if style in STYLES else DEFAULT_STYLE


def target_lufs(config):
    """Integrated loudness target: audio.lufs, else the style default (classic -16, others -14)."""
    try:
        return float((config.get("audio") or {})["lufs"])
    except (KeyError, TypeError, ValueError):
        return STYLE_LUFS[style_of(config)]


def apply_style(config):
    """Return a new config with the style's forced values merged in, then its styles.<style> block.

    Idempotent and never mutates the input."""
    style = style_of(config)
    return _merge(_merge(config, STYLE_FORCED.get(style, {})), (config.get("styles") or {}).get(style) or {})


def output_stem(config, lang):
    """Output file stem: <slug>-<lang>, or <slug>-<style>-<lang> when a style was chosen explicitly."""
    slug = config.get("slug") or "product-demo"
    return f"{slug}-{style_of(config)}-{lang}" if "style" in config else f"{slug}-{lang}"


def cache_dir(project, lang=None, style=DEFAULT_STYLE):
    """Cache root or a language-specific cache directory; non-classic styles get their own subtree
    so switching styles never invalidates the other style's recording."""
    root = Path(project) / ".vproduce" / "cache"
    if style != DEFAULT_STYLE:
        root = root / style
    return root / lang if lang else root
