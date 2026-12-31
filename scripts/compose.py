"""Render every frame with Pillow, pipe it to ffmpeg, and write the MP4 plus its SRT.

Frames go into a near-lossless master first; the delivery MP4 is then a two-pass x264 encode whose
bitrate is computed to fill the size budget (qa.max_mb), so short or simple videos get every bit
the budget allows instead of a fixed CRF."""
import argparse
import json
import multiprocessing as mp
import os
import subprocess
import time
from pathlib import Path

from vlib.config import STYLES, load_config, resolve, style_of
from vlib.render import OUT_H, OUT_W, Renderer, render_logo
from vlib.srt import write_srt
from vlib.stage import ensure_stage, pick_logo

FPS = 30
MASTER_CRF = 12
AUDIO_KBPS = 128
SIZE_HEADROOM = 0.95        # container overhead + rate-control overshoot
MIN_VIDEO_KBPS, MAX_VIDEO_KBPS = 300, 8000
FIT_RETRIES = 3
FRAME_BYTES = OUT_W * OUT_H * 3
CHUNK = 6

_WORKER = None


def _init_worker(lang, cache, config, logo, stage, tl, frames, actions):
    global _WORKER
    _WORKER = Renderer(tl, frames, actions, lang, cache, logo=logo, stage=stage, config=config)


def _render_chunk(bounds):
    start, end = bounds
    renderer = _WORKER
    return b"".join(renderer.frame(n / FPS).tobytes() for n in range(start, end))


def _worker_count(config, count):
    raw = (config.get("compose") or {}).get("workers")
    if raw is None:
        raw = os.environ.get("VPRODUCE_WORKERS")
    try:
        workers = int(raw) if raw not in (None, "") else 0
    except (TypeError, ValueError):
        workers = 0
    if workers <= 0:
        workers = max(1, min(8, (os.cpu_count() or 1) - 2))
    return max(1, min(workers, max(1, count // 60)))


def ensure_logo(project, config, cache_root):
    """Classic style: rasterise the logo once per source change (880 px wide PNG).

    Light themes use logo_light, or tint a light-on-dark logo to the dark text color."""
    src, tint = pick_logo(config, project)
    if src is None:
        return None
    name = "logo.png" if src == resolve(project, config.get("logo") or "") and not tint else \
        ("logo-tinted.png" if tint else "logo-light.png")
    png = Path(cache_root) / name
    if not png.exists() or png.stat().st_mtime < src.stat().st_mtime:
        png.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() == ".svg":
            render_logo(src, png, 880)
        else:
            from PIL import Image
            with Image.open(src) as img:
                img = img.convert("RGBA")
                img.resize((880, round(img.height * 880 / img.width)), Image.LANCZOS).save(png)
        if tint:
            from PIL import Image
            img = Image.open(png).convert("RGBA")
            solid = Image.new("RGBA", img.size, (15, 27, 45, 255))
            solid.putalpha(img.getchannel("A"))
            solid.save(png)
    return png


def encode(lang, cache, master, project, config):
    """Render every frame into a near-lossless, video-only master MP4."""
    cache = Path(cache)
    tl = json.loads((cache / "timeline.json").read_text(encoding="utf-8"))
    frames = json.loads((cache / "frames.json").read_text(encoding="utf-8"))
    actions = json.loads((cache / "actions.json").read_text(encoding="utf-8"))
    if style_of(config) == "cinematic":
        logo, stage = None, ensure_stage(tl, config, project, lang, cache)
    else:
        png = ensure_logo(project, config, cache.parent)
        logo, stage = (str(png) if png else None), None
    count = round(tl["total"] * FPS)
    workers = _worker_count(config, count)
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(MASTER_CRF), "-pix_fmt", "yuv420p", str(master)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    written = 0
    next_report = 0
    try:
        if workers <= 1:
            renderer = Renderer(tl, frames, actions, lang, cache, logo=logo, stage=stage, config=config)
            for n in range(count):
                proc.stdin.write(renderer.frame(n / FPS).tobytes())
                if n % 300 == 0:
                    print(f"  [{lang}] frame {n}/{count} ({time.time() - t0:.0f}s)", flush=True)
        else:
            ranges = [(a, min(a + CHUNK, count)) for a in range(0, count, CHUNK)]
            ctx = mp.get_context("spawn")
            initargs = (lang, str(cache), config, logo, stage, tl, frames, actions)
            with ctx.Pool(processes=workers, initializer=_init_worker, initargs=initargs) as pool:
                for buf in pool.imap(_render_chunk, ranges, chunksize=1):
                    proc.stdin.write(buf)
                    written += len(buf) // FRAME_BYTES
                    if written >= next_report:
                        print(f"  [{lang}] frame {min(written, count)}/{count} ({time.time() - t0:.0f}s, {workers} workers)", flush=True)
                        next_report += 300
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {proc.returncode}")
    return tl


def video_kbps(max_bytes, duration, audio_kbps=AUDIO_KBPS, headroom=SIZE_HEADROOM):
    """Video bitrate that, with the audio track, fills `headroom` of the size budget."""
    budget = max_bytes * 8 / 1000 * headroom / max(duration, 0.1)
    return int(max(MIN_VIDEO_KBPS, min(MAX_VIDEO_KBPS, budget - audio_kbps)))


def two_pass(master, mix, out_mp4, kbps, passlog):
    """Two-pass x264 (preset slow) at a target bitrate, muxed with the AAC narration mix."""
    rate = ["-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-maxrate", f"{kbps * 2}k",
            "-bufsize", f"{kbps * 4}k", "-pix_fmt", "yuv420p", "-profile:v", "high", "-passlogfile", str(passlog)]
    # -nostdin: ffmpeg otherwise polls stdin for keystrokes and can stall under a background shell
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(master), *rate, "-pass", "1", "-an",
                    "-f", "null", "-"], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(master), "-i", str(mix), "-map", "0:v", "-map", "1:a",
                    *rate, "-pass", "2", "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ar", "48000",
                    "-movflags", "+faststart", "-shortest", str(out_mp4)], check=True)


def project_of(cache):
    """<project>/.vproduce/cache[/<style>]/<lang> -> project root."""
    for parent in Path(cache).resolve().parents:
        if parent.name == ".vproduce":
            return parent.parent
    return Path.cwd()


def compose(lang, cache, out_mp4, out_srt, project=None, config=None):
    cache, out_mp4 = Path(cache), Path(out_mp4)
    project = Path(project).resolve() if project else project_of(cache)
    config = config if config is not None else load_config(project)
    max_bytes = int(float((config.get("qa") or {}).get("max_mb", 10)) * 1024 * 1024)
    mix = cache / "audio" / "mix.wav"
    if not mix.exists():
        raise FileNotFoundError(f"missing mix: {mix} (run the sound stage first)")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    master = cache / "master.mp4"
    tl = encode(lang, cache, master, project, config)
    write_srt(tl["lines"], lang, out_srt)
    kbps = video_kbps(max_bytes, tl["total"])
    for attempt in range(FIT_RETRIES + 1):
        print(f"  [{lang}] two-pass encode at {kbps} kbps video + {AUDIO_KBPS} kbps audio", flush=True)
        two_pass(master, mix, out_mp4, kbps, cache / "x264pass")
        size = out_mp4.stat().st_size
        if size <= max_bytes or kbps <= MIN_VIDEO_KBPS:
            break
        kbps = max(MIN_VIDEO_KBPS, int(kbps * max_bytes / size * 0.96))
        print(f"  [{lang}] {size / 1e6:.2f} MB > {max_bytes / 1e6:.0f} MB, retrying", flush=True)
    for leftover in cache.glob("x264pass*"):
        leftover.unlink()
    print(f"  [{lang}] wrote {out_mp4.name} ({size / 1e6:.2f} MB, {tl['total']:.2f}s)", flush=True)
    return out_mp4, out_srt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lang")
    ap.add_argument("cache")
    ap.add_argument("out_mp4")
    ap.add_argument("out_srt")
    ap.add_argument("--project", default=None, help="project directory (default: inferred from cache path)")
    ap.add_argument("--style", choices=STYLES, default=None, help="effect style override (default: project.json)")
    args = ap.parse_args()
    project = Path(args.project).resolve() if args.project else project_of(args.cache)
    config = load_config(project)
    if args.style:
        config["style"] = args.style
    compose(args.lang, args.cache, args.out_mp4, args.out_srt, project=project, config=config)


if __name__ == "__main__":
    main()
