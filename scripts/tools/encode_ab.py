"""Encode A/B tool: calibrate the kinetic x264 preset and the 60 fps bitrate threshold.

Dev tool, not part of the build. For every (preset, fps, kbps) it runs a two-pass x264 encode of
<master> with compose.two_pass's rate-control args (30 fps variants sample the 60 fps master with
-r 30), measures the mean Y-channel SSIM against the master frames with ffmpeg's ssim filter, and
prints `preset, fps, kbps, ssim_y, size_mb`. A last row labelled `slow(baseline)` is the current
classic clarity: preset slow, 30 fps, kbps = video_kbps(10 MB, full duration of <master>).

<master> may be sampled as a segment with --start / --duration; the baseline bitrate is still
computed from the full file's duration, so --kbps values must be computed the same way
(e.g. video_kbps(20 MB, full duration)).

    python scripts/tools/encode_ab.py <master60.mp4> --kbps 1528,2000,2500,3000,4000 \
        --presets slow,slower,slower+aq3 [--start 0 --duration 30] [--work DIR] [--keep]
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from compose import rate_args  # noqa: E402
from vlib.budget import video_kbps  # noqa: E402

MB = 1024 * 1024
FPS_VARIANTS = (30, 60)
BASELINE_PRESET = "slow"
BASELINE_FPS = 30
BASELINE_BYTES = 10 * MB
X264_MODIFIERS = {"aq3": "aq-mode=3"}

SSIM_Y = re.compile(r"\bY:([0-9.]+)")


def x264_for(name):
    """'slower+aq3' -> ['-preset', 'slower', '-x264-params', 'aq-mode=3']."""
    preset, *mods = name.split("+")
    args = ["-preset", preset]
    if mods:
        args += ["-x264-params", ":".join(X264_MODIFIERS.get(m, m) for m in mods)]
    return args


def run(cmd, cwd=None):
    subprocess.run(cmd, cwd=cwd, check=True)


def probe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def encode(master, out_mp4, fps, kbps, passlog, x264, seg):
    """Two-pass video-only encode; -r 30 samples the 60 fps master down to 30 fps."""
    rate = rate_args(kbps, passlog, x264)
    fps_args = ["-r", "30"] if fps == 30 else []
    base = ["ffmpeg", "-nostdin", "-v", "error", "-y", *seg, "-i", str(master), *rate, *fps_args]
    run([*base, "-pass", "1", "-an", "-f", "null", "-"])
    run([*base, "-pass", "2", "-an", str(out_mp4)])


def reference30(master, ref30, seg):
    """Lossless 30 fps frame dump of the master, sampled with the same -r 30 as the encodes."""
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *seg, "-i", str(master), "-r", "30",
         "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p", "-an", str(ref30)])


def ssim_y(enc, reference, seg, work):
    """Mean Y-channel SSIM over the frame pairs of enc vs reference (ffmpeg ssim stats_file)."""
    graph = "[0:v]setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]ssim=stats_file=ssim.log"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(enc), *seg, "-i", str(reference),
         "-lavfi", graph, "-f", "null", "-"], cwd=work)
    values = [float(m.group(1)) for line in (work / "ssim.log").read_text().splitlines()
              if (m := SSIM_Y.search(line))]
    if not values:
        raise RuntimeError(f"no SSIM frames for {enc}")
    return sum(values) / len(values)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("master", help="60 fps master MP4")
    ap.add_argument("--kbps", default="1500,2000,2500,3000,4000", help="comma-separated video bitrates")
    ap.add_argument("--presets", default="slow,slower,slower+aq3",
                    help="comma-separated x264 presets; +aq3 adds -x264-params aq-mode=3")
    ap.add_argument("--start", type=float, default=0.0, help="segment start in seconds (default 0)")
    ap.add_argument("--duration", type=float, default=None, help="segment length in seconds (default: to the end)")
    ap.add_argument("--work", default=None, help="directory for encodes and pass logs (default: temp dir, removed)")
    ap.add_argument("--keep", action="store_true", help="keep the temporary work directory")
    args = ap.parse_args()

    master = Path(args.master).resolve()
    total = probe_duration(master)
    kbps_list = [int(k) for k in args.kbps.split(",") if k.strip()]
    presets = [p.strip() for p in args.presets.split(",") if p.strip()]
    seg, seg_tag = [], ""
    if args.start or args.duration is not None:
        duration = args.duration if args.duration is not None else total - args.start
        seg = ["-ss", f"{args.start}", "-t", f"{duration}"]
        seg_tag = f"_{args.start:g}-{duration:g}"
    if args.work:
        work = Path(args.work).resolve()
        work.mkdir(parents=True, exist_ok=True)
    else:
        work = Path(tempfile.mkdtemp(prefix="encode_ab_"))
    try:
        base_kbps = video_kbps(BASELINE_BYTES, total)
        print(f"master: {master} ({total:.2f}s); budget kbps over the full duration: "
              f"10 MB -> {base_kbps}, 20 MB -> {video_kbps(20 * MB, total)}; segment: {seg or 'full'}",
              flush=True)
        ref30 = work / f"ref30{seg_tag}.mp4"
        if not ref30.exists() or ref30.stat().st_size == 0:
            reference30(master, ref30, seg)

        def measure(preset, fps, kbps, label=None):
            tag = f"{preset.replace('+', '_')}_{fps}_{kbps}{seg_tag}"
            out = work / f"{tag}.mp4"
            cached = out.exists() and out.stat().st_size > 0
            if not cached:
                encode(master, out, fps, kbps, work / f"pass_{tag}", x264_for(preset), seg)
                for leftover in work.glob(f"pass_{tag}*"):
                    leftover.unlink()
            ssim = ssim_y(out, ref30 if fps == 30 else master, [] if fps == 30 else seg, work)
            size_mb = out.stat().st_size / 1e6
            print(f"  {label or preset}, {fps} fps, {kbps} kbps -> ssim_y {ssim:.4f}, {size_mb:.2f} MB"
                  + (" (cached)" if cached else ""), flush=True)
            return label or preset, fps, kbps, ssim, size_mb

        rows = [measure(preset, fps, kbps) for preset in presets for fps in FPS_VARIANTS for kbps in kbps_list]
        rows.append(measure(BASELINE_PRESET, BASELINE_FPS, base_kbps, f"{BASELINE_PRESET}(baseline)"))
        print("\npreset, fps, kbps, ssim_y, size_mb")
        for preset, fps, kbps, ssim, size_mb in rows:
            print(f"{preset}, {fps}, {kbps}, {ssim:.4f}, {size_mb:.2f}")
    finally:
        if not args.work and not args.keep:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
