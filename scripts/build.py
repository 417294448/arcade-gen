"""Build a project's Arcade-style demo videos in one command (Chinese by default).

Stages: voice -> timeline -> preview -> record -> sound -> compose.
The framing preview runs automatically before recording (camera crops, subtitle-band nudges and
callout placement on the live page, ~1 min; a clean pass is cached) and blocks the recording pass on
warnings unless --skip-preview is passed. --slow defaults to auto: the recorder calibrates it from
the measured capture rate. A project directory supplies storyboard.json, project.json (optional) and
the source page; intermediates live in <project>/.vproduce/cache/<lang>/ (classic style) or
<project>/.vproduce/cache/cinematic/<lang>/ and the renders go to <project>/out/. Only the Chinese
version is built unless the user asks for English (--lang en) or both (--lang all). --style (or
project.json "style") picks the effect style: classic (default), cinematic or kinetic; an explicitly
chosen style is added to the output names (<slug>-<style>-<lang>.mp4). --fps overrides the output
frame rate (30, 60 or auto, default from project.json / the style).
"""
import argparse
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from compose import compose
from vlib.budget import capture_target_fps, output_fps
from vlib.config import (STYLES, apply_style, cache_dir, is_url, load_config, output_stem, page_target, resolve,
                         style_of, target_lufs)
from vlib.preview import preview_is_current, run_preview
from vlib.record import AUTO_TARGET_FPS, record
from vlib.sound import mix
from vlib.storyboard import KEYWORD_FX, load_storyboard, marked_segments, validate
from vlib.timeline import build_timeline
from vlib.voice import build_voice

STAGES = ("voice", "timeline", "record", "sound", "compose")


def timeline_hash(tl):
    return hashlib.sha1(json.dumps(tl, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def page_signature(project, page_value):
    """Stable identity for the recording cache: URL, or local path plus mtime/size."""
    target, local = page_target(project, page_value)
    if local is None:
        return target
    try:
        stat = local.stat()
    except OSError:
        return target
    return f"{target}|{stat.st_mtime_ns}|{stat.st_size}"


def record_is_current(cache, tl, slow, source=None, target_fps=AUTO_TARGET_FPS):
    meta_path = cache / "record.meta.json"
    for name in ("frames.json", "actions.json"):
        if not (cache / name).exists():
            return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        frames = json.loads((cache / "frames.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if meta.get("timeline") != timeline_hash(tl):
        return False
    if slow is None:
        if not meta.get("slow_auto"):
            return False
    elif meta.get("slow") != slow:
        return False
    # Caches recorded before target_fps was tracked were captured for 34 fps effective.
    if meta.get("target_fps", AUTO_TARGET_FPS) != target_fps:
        return False
    if source is not None and meta.get("source") != source:
        return False
    if not frames or frames[-1]["t"] < tl["total"] - 0.6:
        return False
    return (cache / frames[-1]["file"]).exists()


def contact_sheet(mp4, path, total, every=6.0, cols=4, width=480):
    times = [i * every for i in range(int(math.ceil(total / every)))]
    tmp = Path(tempfile.mkdtemp())
    for i, t in enumerate(times):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4),
                        "-frames:v", "1", "-vf", f"scale={width}:-1", str(tmp / f"{i:03d}.jpg")], check=True)
    imgs = [Image.open(p).convert("RGB") for p in sorted(tmp.glob("*.jpg"))]
    if not imgs:
        return
    w, h = imgs[0].size
    rows = math.ceil(len(imgs) / cols)
    sheet = Image.new("RGB", (cols * w, rows * h), (11, 11, 26))
    for i, img in enumerate(imgs):
        sheet.paste(img, ((i % cols) * w, (i // cols) * h))
    sheet.save(path, quality=88)


def parse_slow(value):
    """--slow accepts a number or 'auto' (None = calibrate from the measured capture rate)."""
    if value in (None, "auto"):
        return None
    return float(value)


def parse_fps(value):
    """--fps accepts 30, 60 or 'auto'."""
    return "auto" if value == "auto" else int(value)


def normalize_page_override(value):
    """CLI --url/--page: keep URLs as-is, resolve local paths from the current directory."""
    if not value:
        return None
    text = str(value).strip()
    if is_url(text):
        return text
    return str(Path(text).resolve())


def fx_errors(block):
    """Problems in project.json's styles.kinetic.fx."""
    if not isinstance(block, dict):
        return ["styles.kinetic.fx must be an object"]
    errors = []
    for key, value in block.items():
        if key in ("enabled", "logo_glint"):
            if not isinstance(value, bool):
                errors.append(f"styles.kinetic.fx.{key} must be true or false")
        elif key == "end_keyword":
            if value not in KEYWORD_FX:
                errors.append(f"styles.kinetic.fx.end_keyword must be one of {', '.join(KEYWORD_FX)}")
        else:
            errors.append(f"styles.kinetic.fx.{key} is not a known setting")
    return errors


def validate_project(project, page_override=None):
    """Return (errors, storyboard, config) for a project directory."""
    project = Path(project).resolve()
    sb_path = project / "storyboard.json"
    if not sb_path.exists():
        return [f"missing storyboard: {sb_path}"], None, None
    try:
        sb = load_storyboard(sb_path)
    except (OSError, ValueError, KeyError) as exc:
        return [f"cannot read storyboard: {exc}"], None, None
    errors = list(validate(sb))
    try:
        config = load_config(project)
    except ValueError as exc:
        return errors + [str(exc)], sb, None
    page_value = page_override if page_override else config["page"]
    try:
        _, local = page_target(project, page_value)
    except ValueError as exc:
        errors.append(str(exc))
    else:
        if local is not None and not local.exists():
            errors.append(f"source page not found: {local} (set \"page\" in project.json or pass --url)")
    if "style" in config and str(config["style"]).lower() not in STYLES:
        errors.append(f"style must be one of {', '.join(STYLES)}")
    if "styles" in config and not isinstance(config["styles"], dict):
        errors.append("styles must be an object keyed by style name")
    elif isinstance(config.get("styles"), dict):
        for style_name, block in config["styles"].items():
            if not isinstance(block, dict):
                errors.append(f"styles.{style_name} must be an object")
                continue
            for key in ("video", "qa", "audio"):
                if key in block and not isinstance(block[key], dict):
                    errors.append(f"styles.{style_name}.{key} must be an object")
            if style_name == "kinetic" and block.get("fx") is not None:
                errors.extend(fx_errors(block["fx"]))
    if str(config.get("theme") or "dark").lower() not in ("dark", "light"):
        errors.append("theme must be dark or light")
    if str((config.get("subtitle") or {}).get("style") or "plate") not in ("plate", "minimal"):
        errors.append("subtitle.style must be plate or minimal")
    for lang, card in (config.get("end_card") or {}).items():
        try:
            marked_segments(str((card or {}).get("title", "")))
        except ValueError as exc:
            errors.append(f"end_card.{lang}.title: {exc}")
    rec = config.get("record") or {}
    wait_until = rec.get("wait_until", "load")
    if wait_until not in ("load", "domcontentloaded", "networkidle", "commit"):
        errors.append("record.wait_until must be load, domcontentloaded, networkidle or commit")
    return errors, sb, config


def record_needed(cache, tl, slow, source_sig, start, force_record=False, target_fps=AUTO_TARGET_FPS):
    """Whether the record stage will actually drive the page (vs. reuse cached frames)."""
    if STAGES.index(start) > STAGES.index("record"):
        return False
    if force_record or start == "record":
        return True
    return not record_is_current(cache, tl, slow, source_sig, target_fps=target_fps)


def run_lang(lang, project, config, start, slow, page_value, force_record=False, skip_preview=False):
    project = Path(project).resolve()
    style = style_of(config)
    cache = cache_dir(project, lang, style)
    cache.mkdir(parents=True, exist_ok=True)
    first = STAGES.index(start)
    sb = load_storyboard(project / "storyboard.json")
    print(f"== {lang} ({style}) ==", flush=True)

    if first <= STAGES.index("voice"):
        vcfg = config.get("voice") or {}
        print("  voice: synthesising narration", flush=True)
        build_voice(sb, lang, cache, voice=vcfg.get(lang), rate=vcfg.get("rate"), pitch=vcfg.get("pitch"))
    elif not (cache / "voice.json").exists():
        raise SystemExit(f"{lang}: missing voice.json, run the voice stage first")

    if first <= STAGES.index("timeline"):
        voice = json.loads((cache / "voice.json").read_text(encoding="utf-8"))
        tl = build_timeline(sb, voice, lang, style)
        (cache / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  timeline: {tl['total']:.2f}s, {len(tl['steps'])} steps", flush=True)
    else:
        if not (cache / "timeline.json").exists():
            raise SystemExit(f"{lang}: missing timeline.json, run the timeline stage first")
        tl = json.loads((cache / "timeline.json").read_text(encoding="utf-8"))

    rec = config.get("record") or {}
    source_sig = page_signature(project, page_value)
    fps = output_fps(config, tl["total"])
    target = capture_target_fps(fps)
    if first <= STAGES.index("record"):
        if not record_needed(cache, tl, slow, source_sig, start, force_record, target_fps=target):
            print("  record: reusing cached frames", flush=True)
        else:
            preview_key = f"{timeline_hash(tl)}|{source_sig}"
            if skip_preview:
                print("  preview: skipped (--skip-preview)", flush=True)
            elif preview_is_current(project, lang, preview_key):
                print("  preview: reusing cached pass", flush=True)
            else:
                print("  preview: checking camera framing and callouts", flush=True)
                warnings, preview_dir = run_preview(project, lang, config, tl, page_value, cache_key=preview_key)
                if warnings:
                    raise SystemExit(
                        f"{lang}: {warnings} framing warning(s) found; fix storyboard.json "
                        f"(preview: {preview_dir}) or pass --skip-preview to record anyway")
            print(f"  record: driving page at slow={slow if slow is not None else 'auto'}", flush=True)
            _, _, used_slow = record(tl, page_value, cache, slow=slow, root=project,
                                     wait_until=rec.get("wait_until", "load"),
                                     settle_ms=rec.get("settle_ms", 1500),
                                     timeout_ms=rec.get("timeout_ms", 30000), target_fps=target)
            (cache / "record.meta.json").write_text(json.dumps(
                {"timeline": timeline_hash(tl), "slow": used_slow, "slow_auto": slow is None,
                 "total": tl["total"], "source": source_sig, "target_fps": target}), encoding="utf-8")
    elif not record_is_current(cache, tl, slow, target_fps=target):
        raise SystemExit(f"{lang}: recording is missing or stale; rerun with --from record")

    actions = json.loads((cache / "actions.json").read_text(encoding="utf-8"))
    if first <= STAGES.index("sound"):
        print("  sound: mixing bgm, sfx and narration", flush=True)
        mix(tl, actions, cache, cache / "audio" / "mix.wav", lufs=target_lufs(config), style=style_of(config))

    out_dir = project / "out"
    out_dir.mkdir(exist_ok=True)
    stem = output_stem(config, lang)
    mp4, srt = out_dir / f"{stem}.mp4", out_dir / f"{stem}.srt"
    if first <= STAGES.index("compose"):
        print("  compose: rendering frames", flush=True)
        compose(lang, cache, mp4, srt, project=project, config=config)
        total = json.loads((cache / "timeline.json").read_text(encoding="utf-8"))["total"]
        sheet = f"contact-{style}-{lang}.jpg" if "style" in config else f"contact-{lang}.jpg"
        contact_sheet(mp4, out_dir / sheet, total)
    elif not mp4.exists():
        raise SystemExit(f"{lang}: {mp4} missing, run the compose stage first")
    print(f"  done: {mp4}  {srt}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".", help="project directory (default: current directory)")
    ap.add_argument("--url", "--page", dest="url", default=None,
                    help="page URL (http/https/file) or local HTML path; overrides project.json page")
    ap.add_argument("--style", choices=STYLES, default=None,
                    help="effect style: classic (default), cinematic or kinetic; overrides project.json style")
    ap.add_argument("--fps", type=parse_fps, choices=(30, 60, "auto"), default=None,
                    help="output frame rate: 30, 60 or auto (default: project.json / the style)")
    ap.add_argument("--lang", choices=("zh", "en", "all"), default="zh",
                    help="narration language: zh (default), en, or all")
    ap.add_argument("--from", dest="start", choices=STAGES, default="voice")
    ap.add_argument("--slow", type=parse_slow, default=None,
                    help="slow-motion factor or 'auto' (default: auto-calibrated from the measured capture rate)")
    ap.add_argument("--force-record", action="store_true", help="re-record even when cached frames are current")
    ap.add_argument("--skip-preview", action="store_true",
                    help="skip the pre-record framing preview (camera crops, nudge and callout checks)")
    ap.add_argument("--validate-only", action="store_true", help="validate storyboard/config and exit")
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
    if args.fps is not None:
        # Written into the styles block so it wins over the style's forced fps in apply_style.
        config.setdefault("styles", {}).setdefault(style_of(config), {}).setdefault("video", {})["fps"] = args.fps
    config = apply_style(config)

    logo = config.get("logo")
    if logo and not resolve(project, logo).exists():
        print(f"[warning] logo not found: {resolve(project, logo)}; intro/outro render without a logo")

    if args.validate_only:
        lines = sum(len(c["lines"]) for c in sb["chapters"])
        stem = output_stem(config, "<lang>")
        target, local = page_target(project, page_value)
        print(f"OK: {project}")
        print(f"  storyboard: {len(sb['chapters'])} chapters, {lines} lines")
        print(f"  page: {local if local is not None else target}")
        print(f"  style: {style_of(config)}")
        print(f"  outputs: out/{stem}.mp4, out/{stem}.srt")
        return

    langs = ("en", "zh") if args.lang == "all" else (args.lang,)
    for lang in langs:
        run_lang(lang, project, config, args.start, args.slow, page_value, force_record=args.force_record,
                 skip_preview=args.skip_preview)


if __name__ == "__main__":
    main()
