"""Acceptance checks for a rendered video: format, size, loudness, silence gaps, transcript and SRT."""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from vlib.budget import max_bytes, output_fps
from vlib.config import STYLES, apply_style, cache_dir, load_config, style_of, target_lufs
from vlib.timeline import max_transition_gap


def format_ok(video: dict | None, audio, fps: float, expected_fps: int) -> bool:
    """1920x1080, the style's expected frame rate and a present audio stream."""
    return bool(video) and (video.get("width"), video.get("height")) == (1920, 1080) \
        and abs(fps - expected_fps) < 0.05 and audio is not None


def run(cmd):
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out.stdout + out.stderr


def probe(mp4):
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height,avg_frame_rate:format=duration,size", "-of", "json", str(mp4)],
        capture_output=True, text=True, check=True).stdout)
    streams = info["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    num, den = (video or {}).get("avg_frame_rate", "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return video, audio, fps, float(info["format"]["duration"]), int(info["format"]["size"])


def loudness(mp4):
    log = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = log[log.rfind("Summary:"):] if "Summary:" in log else log
    m = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", tail)
    p = re.search(r"Peak:\s*(-?[\d.]+)\s*dBFS", tail)
    return (float(m.group(1)) if m else None), (float(p.group(1)) if p else None)


def silences(mp4, noise_db=-35, min_d=0.9):
    log = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn",
               "-af", f"silencedetect=noise={noise_db}dB:d={min_d}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", log)]
    return list(zip(starts, ends))


def overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def normalize(text, lang):
    text = text.lower()
    if lang == "zh":
        return re.sub(r"[^\u4e00-\u9fff0-9a-z]", "", text)
    return re.sub(r"[^a-z0-9' ]+", " ", text).split()


def transcript(mp4, lang, zh_prompt=None, span=None):
    """Whisper transcript; `span` (start, end) limits it to the narrated part so the music-only
    logo sting and bookend cannot make Whisper hallucinate words."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel, decode_audio
    model = WhisperModel("base", device="cpu", compute_type="int8", local_files_only=True)
    options = {"language": lang, "beam_size": 5}
    if lang == "zh":
        options["initial_prompt"] = zh_prompt or "以下是普通话的句子，使用简体中文："
    audio = decode_audio(str(mp4), sampling_rate=16000)
    if span:
        audio = audio[max(0, int(span[0] * 16000)):int(span[1] * 16000)]
    segments, _ = model.transcribe(audio, **options)
    return " ".join(seg.text for seg in segments)


def parse_srt(path):
    blocks = [b for b in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8").strip()) if b.strip()]
    entries = []
    for block in blocks:
        rows = block.splitlines()
        m = re.match(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)", rows[1])
        start = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000
        entries.append({"start": start, "text": "\n".join(rows[2:])})
    return entries


def check(mp4, project=None, lang=None, style=None):
    mp4 = Path(mp4).resolve()
    if lang is None:
        lang = next((code for code in ("zh", "en") if mp4.stem.endswith(f"-{code}")), "en")
    project = Path(project).resolve() if project else Path.cwd()
    config = load_config(project)
    # style: explicit argument, else the <slug>-<style>-<lang> file name, else project.json
    style = style or next((s for s in STYLES if mp4.stem.endswith(f"-{s}-{lang}")), None)
    if style:
        config["style"] = style
    config = apply_style(config)
    qa = config.get("qa") or {}
    limit = max_bytes(config)
    min_similarity = float(qa.get("min_similarity", 0.85))
    cache = cache_dir(project, lang, style_of(config))
    tl = json.loads((cache / "timeline.json").read_text(encoding="utf-8"))
    sb = json.loads((project / "storyboard.json").read_text(encoding="utf-8-sig"))
    results = []

    def report(ok, label, detail):
        results.append(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {label}: {detail}")

    video, audio, fps, duration, size = probe(mp4)
    v = video or {}
    expected_fps = output_fps(config, tl["total"])
    report(format_ok(video, audio, fps, expected_fps), "format",
           f"{v.get('width')}x{v.get('height')} @ {fps:.2f} fps (expected {expected_fps}), audio={'yes' if audio else 'no'}, {duration:.2f}s")
    report(size <= limit, "size", f"{size / 1e6:.2f} MB (limit {limit / 1e6:.0f} MB)")

    lufs, peak = loudness(mp4)
    goal = target_lufs(config)
    ok = lufs is not None and peak is not None and abs(lufs - goal) <= 1.0 and peak <= -1.0
    report(ok, "loudness", f"I={lufs} LUFS (target {goal:g} ±1), true peak={peak} dBTP")

    lines = tl["lines"]
    gaps = silences(mp4)
    max_gap = max_transition_gap(style_of(config))
    bad = []
    for s, e in gaps:
        inside = sum(overlap(s, e, l["start"] - 0.1, l["end"] + 0.05) for l in lines)
        if inside > 0.9 or (inside <= 0.05 and e - s > max_gap):
            bad.append((round(s, 2), round(e, 2), round(inside, 2)))
    report(not bad, "silence", f"{len(gaps)} silence(s) >= 0.9 s detected, {len(bad)} too long {bad}")

    heard = transcript(mp4, lang, qa.get("zh_prompt"), span=(lines[0]["start"] - 0.5, lines[-1]["end"] + 0.5))
    expect = " ".join(l[lang]["text"] for c in sb["chapters"] for l in c["lines"])
    if lang == "zh":
        a, b = list("".join(normalize(expect, lang))), list("".join(normalize(heard, lang)))
        heard_norm = "".join(b)
    else:
        a, b = normalize(expect, lang), normalize(heard, lang)
        heard_norm = " ".join(b)
    ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()

    def norm_phrase(phrase):
        normalized = normalize(phrase, lang)
        return "".join(normalized) if lang == "zh" else " ".join(normalized)

    forbidden = (qa.get("forbidden_transcripts") or {}).get(lang, [])
    hits = [phrase for phrase in forbidden if norm_phrase(phrase) and norm_phrase(phrase) in heard_norm]
    ok = ratio >= min_similarity and not hits
    detail = f"similarity {ratio:.3f} (need >= {min_similarity})"
    if hits:
        detail += f"; forbidden phrases heard: {hits}"
    detail += f"; heard: {heard.strip()[:160]!r}"
    report(ok, "transcript", detail)

    srt = mp4.with_suffix(".srt")
    entries = parse_srt(srt) if srt.exists() else []
    timing_ok = len(entries) == len(lines) and all(
        abs(entry["start"] - max(0.0, line["start"] - 0.1)) <= 0.02 and entry["start"] <= line["start"] + 0.02
        for entry, line in zip(entries, lines))
    report(timing_ok, "srt", f"{len(entries)} entries for {len(lines)} lines, timing aligned"
           if timing_ok else f"{len(entries)} entries for {len(lines)} lines, timing mismatch")

    print(f"== {lang}: {sum(results)}/{len(results)} checks passed ==")
    return all(results)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mp4")
    ap.add_argument("--project", default=".", help="project directory (default: current directory)")
    ap.add_argument("--lang", choices=("en", "zh"), default=None)
    ap.add_argument("--style", choices=STYLES, default=None,
                    help="effect style (default: from the file name, else project.json)")
    args = ap.parse_args()
    sys.exit(0 if check(args.mp4, project=args.project, lang=args.lang, style=args.style) else 1)


if __name__ == "__main__":
    main()
