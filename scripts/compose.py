"""Render every frame with Pillow, pipe it to ffmpeg, and write the MP4 plus its SRT."""
import argparse
import json
import multiprocessing as mp
import os
import subprocess
import time
from pathlib import Path

from vlib.config import load_config, resolve
from vlib.render import OUT_H, OUT_W, Renderer, render_logo
from vlib.srt import write_srt

FPS = 30
CRF_START, CRF_MAX, CRF_STEP = 26, 32, 2
FRAME_BYTES = OUT_W * OUT_H * 3
CHUNK = 6

_WORKER = None


def _init_worker(lang, cache, config, logo, tl, frames, actions):
    global _WORKER
    _WORKER = Renderer(tl, frames, actions, lang, cache, logo=logo, config=config)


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
    rel = config.get("logo")
    if not rel:
        return None
    src = resolve(project, rel)
    if not src.exists():
        return None
    png = Path(cache_root) / "logo.png"
    if not png.exists() or png.stat().st_mtime < src.stat().st_mtime:
        render_logo(src, png, 880)
    return png


def encode(lang, cache, out_mp4, crf, project, config):
    cache = Path(cache)
    tl = json.loads((cache / "timeline.json").read_text(encoding="utf-8"))
    frames = json.loads((cache / "frames.json").read_text(encoding="utf-8"))
    actions = json.loads((cache / "actions.json").read_text(encoding="utf-8"))
    mix = cache / "audio" / "mix.wav"
    if not mix.exists():
        raise FileNotFoundError(f"missing mix: {mix} (run the sound stage first)")
    logo = ensure_logo(project, config, cache.parent)
    logo_arg = str(logo) if logo else None
    count = round(tl["total"] * FPS)
    workers = _worker_count(config, count)
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-i", str(mix),
           "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out_mp4)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    written = 0
    next_report = 0
    try:
        if workers <= 1:
            renderer = Renderer(tl, frames, actions, lang, cache, logo=logo, config=config)
            for n in range(count):
                proc.stdin.write(renderer.frame(n / FPS).tobytes())
                if n % 300 == 0:
                    print(f"  [{lang}] frame {n}/{count} ({time.time() - t0:.0f}s)", flush=True)
        else:
            ranges = [(a, min(a + CHUNK, count)) for a in range(0, count, CHUNK)]
            ctx = mp.get_context("spawn")
            initargs = (lang, str(cache), config, logo_arg, tl, frames, actions)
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


def shrink(out_mp4, crf):
    """Re-encode an existing MP4 at a higher CRF instead of re-rendering every frame."""
    tmp = out_mp4.with_name(out_mp4.stem + ".tmp" + out_mp4.suffix)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(out_mp4),
           "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "copy", "-movflags", "+faststart", str(tmp)]
    subprocess.run(cmd, check=True)
    tmp.replace(out_mp4)


def compose(lang, cache, out_mp4, out_srt, crf=CRF_START, project=None):
    cache, out_mp4 = Path(cache), Path(out_mp4)
    if project is None:
        # <project>/.vproduce/cache/<lang> -> project root
        project = cache.resolve().parents[2] if len(cache.resolve().parents) > 2 else Path.cwd()
    project = Path(project).resolve()
    config = load_config(project)
    max_bytes = int(float((config.get("qa") or {}).get("max_mb", 10)) * 1024 * 1024)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tl = encode(lang, cache, out_mp4, crf, project, config)
    write_srt(tl["lines"], lang, out_srt)
    size = out_mp4.stat().st_size
    while size > max_bytes and crf < CRF_MAX:
        crf = min(CRF_MAX, crf + CRF_STEP)
        print(f"  [{lang}] {size / 1e6:.2f} MB > {max_bytes / 1e6:.0f} MB, transcoding at CRF {crf}", flush=True)
        shrink(out_mp4, crf)
        size = out_mp4.stat().st_size
    print(f"  [{lang}] wrote {out_mp4.name} ({size / 1e6:.2f} MB, {tl['total']:.2f}s)", flush=True)
    return out_mp4, out_srt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lang")
    ap.add_argument("cache")
    ap.add_argument("out_mp4")
    ap.add_argument("out_srt")
    ap.add_argument("--project", default=None, help="project directory (default: inferred from cache path)")
    args = ap.parse_args()
    compose(args.lang, args.cache, args.out_mp4, args.out_srt, project=args.project)


if __name__ == "__main__":
    main()
