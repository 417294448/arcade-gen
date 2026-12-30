"""Narration: one edge-tts call per sentence, then a light broadcast polish with ffmpeg."""
import asyncio
import hashlib
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import edge_tts

VOICES = {"en": "en-US-AndrewMultilingualNeural", "zh": "zh-CN-YunyangNeural"}
RATE = "-4%"
PITCH = "-2Hz"
FILTER = (
    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
    "highpass=f=70,equalizer=f=120:t=q:w=1:g=2,equalizer=f=250:t=q:w=1.2:g=-2.5,"
    "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,"
    "loudnorm=I=-16:TP=-1.5:LRA=7"
)
MIN_BYTES = 1024
TTS_WORKERS = 5     # concurrent edge-tts requests; each sentence is network-bound


def line_hash(tts, lang, voice=None, rate=None, pitch=None):
    voice = voice or VOICES[lang]
    rate = rate or RATE
    pitch = pitch or PITCH
    key = "|".join((tts, voice, rate, pitch, FILTER))
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def synth(text, voice, out_mp3, tries=3, _comm=edge_tts.Communicate, _sleep=1.5, rate=None, pitch=None):
    rate = rate or RATE
    pitch = pitch or PITCH
    out_mp3 = Path(out_mp3)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(tries):
        try:
            asyncio.run(_comm(text, voice, rate=rate, pitch=pitch).save(str(out_mp3)))
            if out_mp3.exists() and out_mp3.stat().st_size >= MIN_BYTES:
                return out_mp3
            last = RuntimeError("empty audio")
        except Exception as exc:  # edge-tts raises several network error types
            last = exc
        if attempt < tries - 1 and _sleep:
            time.sleep(_sleep)
    raise RuntimeError(f"TTS failed after {tries} tries ({last}): {text}")


def duration_of(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def postprocess(src, dst_wav):
    dst_wav = Path(dst_wav)
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", FILTER,
                    "-ar", "48000", "-ac", "1", str(dst_wav)], check=True)
    return duration_of(dst_wav)


def build_voice(sb, lang, cache, voice=None, rate=None, pitch=None):
    voice = voice or VOICES[lang]
    rate = rate or RATE
    pitch = pitch or PITCH
    cache = Path(cache)
    (cache / "voice").mkdir(parents=True, exist_ok=True)
    manifest = cache / "voice.json"
    old = {}
    if manifest.exists():
        for entry in json.loads(manifest.read_text(encoding="utf-8")):
            old[(entry["chapter"], entry["index"])] = entry
    slots, pending = [], []
    for chapter in sb["chapters"]:
        for index, line in enumerate(chapter["lines"]):
            item = line[lang]
            tts = item.get("tts", item["text"])
            digest = line_hash(tts, lang, voice, rate, pitch)
            rel = f"voice/{chapter['id']}-{index}.wav"
            prev = old.get((chapter["id"], index))
            if prev and prev.get("hash") == digest and (cache / rel).exists():
                slot = dict(prev, text=item["text"])
            else:
                slot = {"chapter": chapter["id"], "index": index, "text": item["text"],
                        "file": rel, "hash": digest}
                pending.append((slot, tts))
            slots.append(slot)

    if pending:
        def synth_one(job):
            slot, tts = job
            mp3 = cache / "voice" / f"{slot['chapter']}-{slot['index']}.mp3"
            synth(tts, voice, mp3, rate=rate, pitch=pitch)
            slot["duration"] = round(postprocess(mp3, cache / slot["file"]), 3)
        with ThreadPoolExecutor(max_workers=min(TTS_WORKERS, len(pending))) as pool:
            list(pool.map(synth_one, pending))

    keys = ("chapter", "index", "text", "file", "duration", "hash")
    out = [{key: slot[key] for key in keys} for slot in slots]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
