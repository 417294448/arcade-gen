#!/usr/bin/env python3
"""Fast pre-record framing preview: run the storyboard on the live page and simulate camera crops.

`build.py` runs the same check automatically before the recording stage; use this CLI to iterate on
camera/callout framing without a build. Prints warnings for subtitle-band camera nudges and misplaced
or clipped callout pills, and writes preview images plus a contact sheet under
<project>/.vproduce/preview/<lang>/.

Usage: python scripts/preview.py --project <dir> [--lang zh|en] [--url <url-or-path>] [--strict]
"""
import argparse
import json
import sys
from pathlib import Path

from build import normalize_page_override, validate_project
from vlib.config import STYLES, cache_dir, style_of
from vlib.preview import run_preview
from vlib.storyboard import load_storyboard
from vlib.timeline import build_timeline
from vlib.voice import build_voice


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".", help="project directory (default: current directory)")
    ap.add_argument("--url", "--page", dest="url", default=None, help="page URL or local HTML path override")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh")
    ap.add_argument("--style", choices=STYLES, default=None, help="effect style override (default: project.json)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when framing warnings are found")
    args = ap.parse_args()

    project = Path(args.project).resolve()
    page_override = normalize_page_override(args.url)
    errors, sb, config = validate_project(project, page_override)
    if errors:
        for error in errors:
            print(f"[error] {error}", file=sys.stderr)
        raise SystemExit(1)
    page_value = page_override or config["page"]
    if args.style:
        config["style"] = args.style
    style = style_of(config)

    cache = cache_dir(project, args.lang, style)
    cache.mkdir(parents=True, exist_ok=True)
    vcfg = config.get("voice") or {}
    build_voice(sb, args.lang, cache, voice=vcfg.get(args.lang), rate=vcfg.get("rate"), pitch=vcfg.get("pitch"))
    voice = json.loads((cache / "voice.json").read_text(encoding="utf-8"))
    tl = build_timeline(sb, voice, args.lang, style)
    (cache / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"timeline: {tl['total']:.2f}s, {len(tl['steps'])} steps", flush=True)

    warning_count, _ = run_preview(project, args.lang, config, tl, page_value)
    if warning_count and args.strict:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
