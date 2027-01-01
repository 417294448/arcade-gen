# Operations: stages, caching, QA and tuning

## End-to-end runbook

The complete flow, in order. `<skill>` is this `ArcadeGen/` directory and `<project>` is the project directory holding `project.json`, `storyboard.json`, `source/` and `out/`.

1. **Verify the toolchain.**
   ```powershell
   python --version                       # 3.10+ (3.12 tested)
   ffmpeg -version; ffprobe -version
   python -m playwright install chromium  # once per machine
   python -c "import edge_tts, playwright, numpy, PIL, faster_whisper"
   ```
   edge-tts needs network access to Microsoft's TTS service; `check.py` needs the faster-whisper `base` model cached locally (`HF_HUB_OFFLINE=1`).
2. **Scaffold the project.**
   ```powershell
   New-Item -ItemType Directory <project>\source, <project>\out -Force
   Copy-Item <skill>\templates\project.json <project>\project.json
   Copy-Item <skill>\templates\storyboard.json <project>\storyboard.json
   ```
   Copy the real page and its local assets into `<project>\source\` (or plan to pass an `http(s)` URL / another local HTML path). Add `.vproduce/` and `out/` to the project's `.gitignore`.
3. **Fill in `project.json`** — `slug`, `page`, `logo`, `brand_color`, `background`, end-card copy, `repo`, voices, QA limits and recording navigation settings; optional font overrides. Keys are documented in [../SKILL.md](../SKILL.md); defaults live in `scripts/vlib/config.py`.
4. **Author `storyboard.json`** — intro first, outro last, 8–11 content chapters with 1–2 narration lines each (EN / ZH plus optional `tts` pronunciation overrides), real actions anchored by `line` / `delay`, camera push-in and return to `full`, state restored per chapter. Schema and authoring rules: [storyboard.md](storyboard.md).
5. **Validate before spending time on synthesis or recording.**
   ```powershell
   python <skill>\scripts\build.py --project <project> --validate-only
   python <skill>\scripts\build.py --project <project> --url https://example.com/app --validate-only
   python <skill>\scripts\build.py --project <project> --url <path-to-local.html> --validate-only
   ```
   Fix every error. A configured but missing `logo` is only a warning. `--url` (alias `--page`) overrides `project.json → page` for that run.
   To iterate on camera framing / callout placement without a build, run the standalone preview (~1–2 min, no recording):
   ```powershell
   python <skill>\scripts\preview.py --project <project>
   ```
   It runs every step at `slow=1`, re-crops each camera target with the renderer's geometry and writes `.vproduce\preview\<lang>\contact.jpg` + `cam_*.jpg`. Fix every `[warn]` (subtitle-band nudge, clipped/missing callout) before recording; `--strict` turns warnings into a non-zero exit.
6. **Build the Chinese cut (default) and review the contact sheet.**
   ```powershell
   python <skill>\scripts\build.py --project <project>
   ```
   `--lang` defaults to `zh`, so this builds only the Chinese version. It runs `voice → timeline → preview → record → sound → compose` and writes `<project>\out\contact-zh.jpg` (one frame every 6 s, 4 columns). The framing preview runs automatically whenever the recording stage will actually execute (not when cached frames are reused); on any `[warn]` it stops before recording with exit 1 and points at `.vproduce\preview\<lang>\contact.jpg` — pass `--skip-preview` to record anyway. Inspect the sheet before going further; adjust selectors, delays or camera targets and rebuild. Cached stages are reused when their inputs are unchanged; `--from <stage>` resumes and `--force-record` re-records. Prefer iterating camera/callout changes through `preview.py` and running `--from timeline` only once the preview is clean.
7. **Build the English cut only if the user asks for English.** Same storyboard and config, English narration and subtitles, recorded separately because chapter lengths follow the English line durations.
   ```powershell
   python <skill>\scripts\build.py --project <project> --lang en
   ```
8. **Run acceptance checks on the rendered cut(s).**
   ```powershell
   python <skill>\scripts\check.py <project>\out\<slug>-zh.mp4 --project <project>
   python <skill>\scripts\check.py <project>\out\<slug>-en.mp4 --project <project>   # if English was built
   ```
   All six checks must PASS: format, size, loudness, silence, transcript and SRT. Thresholds and the manual review checklist are below.
9. **Iterate on failures** with the stage table and troubleshooting table below: change text / `tts` → rebuild `--from voice`; change timings or steps → `--from timeline`; change page or selectors → `--from record`; change mix or SFX → `--from sound`; change logo / brand / end-card copy → `--from compose`.
10. **Deliver.** Report output paths, durations, sizes and check results. Keep the generated language MP4(s) and their `.srt` files (and optionally `contact-<lang>.jpg`). Never commit `.vproduce/` or `out/`. When embedding in a README, link the video together with its language and duration.

## Environment

```powershell
python -m pip install edge-tts playwright numpy pillow faster-whisper
python -m playwright install chromium
# ffmpeg and ffprobe must be on PATH
```

- Python 3.12 (3.10+ works).
- `edge-tts` needs network access to Microsoft's TTS service. `faster-whisper` used by `check.py` runs offline with `HF_HUB_OFFLINE=1` and requires a cached `base` model; `check.py` also needs `ffmpeg`/`ffprobe`.
- Fonts are bundled in `scripts/vlib/fonts/` for every style: Inter (English/numerals) and the Noto Sans SC variable font (Chinese, SIL OFL). The Pillow renderer resolves `en`/`en-bold`/`zh`/`zh-bold`/`mono` from them first (OS fonts are fallbacks); the stage templates inline `@font-face` rules for the same files. If a role is missing or you want a different face, set `fonts.en`, `fonts.en-bold`, `fonts.zh`, `fonts.zh-bold`, `fonts.mono` in `project.json` to absolute TTF/OTF/TTC paths.
- Run unit tests from the skill root: `python -m unittest discover -s tests -t . -v` (Playwright and the Python packages are required for the recorder/render tests).

## Setting up a project

```powershell
New-Item -ItemType Directory <project>\source, <project>\out -Force
Copy-Item <skill>\templates\project.json <project>\project.json
Copy-Item <skill>\templates\storyboard.json <project>\storyboard.json
# copy the real page into <project>\source\ (and logo/upload assets)
# or skip the page copy and set project.json "page" / --url to an http(s) URL or any local HTML path
```

Add to the project's `.gitignore`:

```
.vproduce/
out/
```

Edit `project.json` and `storyboard.json` per [storyboard.md](storyboard.md). Validate first:

```powershell
python <skill>\scripts\build.py --project <project> --validate-only
# OK: <project>
#   storyboard: 12 chapters, 20 lines
#   page: <project>\source\output.html
#   outputs: out\<slug>-<lang>.mp4, out\<slug>-<lang>.srt
```

Validation covers storyboard structure, both languages, subtitle wrapping (EN 42 / ZH 18 chars per row, max 2 rows), step fields and line indexes, `project.json` JSON syntax, the source page path, and that `record.wait_until` is one of `load` / `domcontentloaded` / `networkidle` / `commit`. A configured but missing `logo` is a warning, not an error.

## Build stages

`scripts/build.py --project <dir> [--url <url-or-local-path>] [--style classic|cinematic|kinetic] [--fps 30|60|auto] [--lang en|zh|all] [--from voice|timeline|record|sound|compose] [--slow auto|6] [--force-record] [--skip-preview] [--validate-only]`

- `--style` overrides `project.json → style` for the run; `--fps` overrides the output frame rate (written into `styles.<style>.video.fps` so it wins over kinetic's forced `"auto"`). Each non-classic style caches under `.vproduce/cache/<style>/<lang>/` and names its outputs `<slug>-<style>-<lang>.mp4`.
- `--slow` defaults to `auto`: after the page settles, `record.py` measures the real 2× capture rate (80th-percentile frame time) and picks the smallest half-step factor with effective fps (capture fps × slow) ≥ ~34 (≥ ~64 for a 60 fps output, i.e. a kinetic `"auto"` build above the 60 fps threshold), clamped to 2.0–10.0. Pass a number (e.g. `--slow 6`) to pin it; cached recordings record `slow`, `slow_auto` and `target_fps` in `record.meta.json` so auto vs fixed caches and 30 vs 60 fps recordings never mix.
- `--url` (alias `--page`) overrides `project.json → page` for that run. It accepts `http://` / `https://` URLs, `file://` URLs, or local HTML paths (relative paths resolve from the current shell directory; relative paths in `project.json` resolve from the project directory).
- `project.json → page` itself accepts the same forms. URL pages are loaded directly by headless Chromium; ensure the URL is reachable and deterministic at 1600×900.
- Navigation tuning via `project.json → record`: `wait_until` (`load` default, `domcontentloaded`, `networkidle`, `commit`), `settle_ms` (1500), `timeout_ms` (30000).

| Stage | Input | Outputs (under `<project>/.vproduce/cache/<lang>/`; classic, or `.vproduce/cache/<style>/<lang>/` for cinematic / kinetic) | Cache behavior |
|---|---|---|---|
| `voice` | `storyboard.json` lines | `voice/<chapter>-<i>.mp3` (raw), `voice/<chapter>-<i>.wav` (processed), `voice.json` | Reuses a sentence when its content hash matches; hash covers `tts` text, voice, rate, pitch, filter chain |
| `timeline` | `storyboard.json` + `voice.json` | `timeline.json` (chapters, lines, steps, total; plus `stage` marks for cinematic/kinetic and `stage.cards` for kinetic) | Rebuilt every run when voice stage or later stages run |
| `record` | source page (local path or URL) + `timeline.json` | `frames/*.jpg` (3200×1800), `frames.json`, `actions.json`, `record.meta.json` | Reused when `record.meta.json` matches timeline hash + slow mode/factor (`slow_auto` + `slow`) + capture `target_fps` + source signature and last frame covers timeline; `--from record` or `--force-record` forces re-record. Local files include path/mtime/size in the signature (edits invalidate cache); remote URL content changes are not observable, so pass `--from record` or `--force-record` after deploying changes to the same URL |
| `sound` | `timeline.json`, `actions.json`, `voice/*.wav` | `audio/voice-track.wav`, `audio/bgm.wav` (generated if missing), `audio/{click,whoosh,hit,riser,shimmer,pop}.wav`, `audio/sfx-track.wav`, `audio/mix.wav` | BGM/SFX wavs are generated once and reused; drop a custom `audio/bgm.wav` to replace music |
| `compose` | timeline, frames, actions, mix, `project.json` | `<project>/out/<slug>[-<style>]-<lang>.mp4`, `.srt`, `contact-[<style>-]<lang>.jpg`; `.vproduce/cache/[<style>/]<lang>/stage/{intro,outro[,card-<id>]}/*.png`, `master.mp4` | Intro/outro (and kinetic chapter card) HTML scenes are rendered frame by frame in Chromium (cached by template + parameters + fps, ~25–30 s when stale; kinetic cards add one short scene per content chapter); frames render in parallel worker processes into a near-lossless master; the delivery MP4 is a two-pass encode sized to fill `qa.max_mb` (retries at a lower bitrate if it overshoots) |

Stage invocation notes:

- `--from voice` (default) runs everything; after an interruption resume with `--from timeline`, `--from record`, `--from sound` or `--from compose`.
- **Automatic framing preview**: whenever `record` will actually run (`--from voice|timeline|record`, `--force-record`, or a stale/missing recording) `build.py` first runs the framing preview on the live page and **stops with exit 1 on warnings** before spending time recording; fix the storyboard or pass `--skip-preview`. A clean preview writes `meta.json` (`key = timeline hash | source signature`, `warnings`); later runs with the same key and 0 warnings print `preview: reusing cached pass` and skip the ~1 min check (any warning, storyboard or page change invalidates it). Cached recordings (`record: reusing cached frames`) and `--from sound|compose` skip the preview. Preview images go to `<project>/.vproduce/preview/<lang>/` (`contact.jpg` + `cam_*.jpg`).
- `--lang` defaults to `zh` (Chinese only). Pass `--lang en` when the user asks for an English video, or `--lang all` for both.
- Pointing at an arbitrary page: `python <skill>/scripts/build.py --project <project> --url https://example.com/app --validate-only`, then `--url https://example.com/app` (Chinese) or add `--lang en` / `--lang all`; for a local file `--url ./pages/home.html`.
- The recording stage lasts roughly `timeline.total × slow` real seconds. Default `--slow auto` calibrates on the page (2× capture, 3200×1800): on the muse site (measured ~7.1 fps) it picks 5.0 → ~35 fps effective for a 30 fps output; a kinetic build whose `"auto"` rule selects 60 fps targets 64 fps effective instead, so on the same page auto picks the 10.0 cap (~15–16 min for a ~95 s cut, see [Kinetic style](#kinetic-style)). A simple local page (~15 fps) picks 2.5–3.0; heavy pages settle near 10. Effective fps is `capture_fps × slow` and must stay ≥ 30; pass `--slow 6`/`10` to pin a fixed factor for an unusually heavy page (or when a video looks jittery).
- Changing narration text invalidates the TTS cache by hash; changing timings/text changes `timeline.json`, which invalidates the recording cache automatically. Switching `page`/`--url` or editing a local page file also invalidates the recording cache via its source signature; for a remote URL whose content changed in place use `--from record` / `--force-record`. Changing only the logo or `brand_color`/end-card copy needs only `--from compose`.

## Pre-record framing preview

`build.py` runs the framing preview automatically before the recording stage; the standalone `scripts/preview.py --project <dir> [--lang zh|en] [--url <url-or-path>] [--strict]` wraps the same check (`vlib/preview.py`) for iterating without a build. It replaces the old "record 10+ minutes → find a framing problem → re-record" loop with a ~1 minute dry pass (waits are trimmed: click/restore 0.8 s, camera 0.7 s, step gap 0.1–0.35 s; 12 shots on the muse cut ≈ 55 s):

- It reuses the built `timeline.json`, drives every storyboard step on the live page with Playwright at `slow=1.0` (no frame capture), logging the same action fields as the recorder.
- After each zoomed `camera` step it screenshots the 1600×900 page and re-crops it with the renderer's own geometry (`camera._clamp`, the subtitle-band nudge, the callout anchor rule and cursor position), overlaying the cursor marker and callout pill. Outputs land in `<project>/.vproduce/preview/<lang>/`: `cam_<NN>_<chapter>.jpg` per shot, `contact.jpg` two-column contact sheet, and `error.png` if a selector fails.
- Printed warnings: **nudged camera** (resting cursor in the subtitle band pushes the zoomed shot down — make the chapter's first step a `move` to the camera subject); **callout clipped / off-window** or **callout without an anchor** (put a `move` on main content before a sidebar/top-bar click, lower the camera scale, or leave `callout` empty); selector errors abort immediately.
- Each line also prints `cam=(cx,cy,scale)`, the visible page rect, cursor page position and callout pill coordinates, so framing can be tuned numerically before recording.
- In `build.py` any warning blocks recording (exit 1) unless `--skip-preview` is passed; the standalone CLI exits 0 by default and 1 on warnings with `--strict`. A clean automatic pass writes `.vproduce/preview/<lang>/meta.json` (`key = timeline hash | source signature`) and is reused on later runs (`preview: reusing cached pass`) until the storyboard or page changes. Preview images and `error.png` live under `.vproduce/`, which is already gitignored.
- Check `contact.jpg` for: first column of a table/model name inside the crop, the bottom row not swallowed by the subtitle band, callout not covering the key numbers, and every chapter showing a sensible push-in.
- Each language is recorded separately because chapter lengths follow that language's narration.
- Output filename uses `project.json → slug`. `check.py` detects the language from the `-en` / `-zh` suffix.

## Timing expectations

Measured on an 81.8 s Chinese muse cut (14-core Windows machine, 22 narration lines, 8 compose workers):

| Stage | Time | Notes |
|---|---|---|
| `voice` | ~10–15 s | 22 lines synthesised concurrently (`TTS_WORKERS=5`); was ~42 s sequential; edge-tts retries can still stretch it |
| `timeline` | <1 s | Local computation |
| `preview` | ~55 s (or ~0 s cached) | Automatic before recording; trimmed waits, 12 camera shots on the muse cut ≈ 55 s; a clean pass is cached until storyboard/page change |
| `record` | **≈ duration × slow** | 81.8 s at auto `slow=5.0` (~35 fps effective) ≈ 409 s (~6.8 min); `slow=6` was 490 s; `slow=10` ≈ 14 min |
| `sound` | ~3–10 s | BGM/SFX cached; two-pass loudnorm adds ~1–2 s |
| `compose` | ~1 min | 8 workers render ~2450 frames with cached callout pills / BICUBIC page resize: encode ~50 s; CRF transcode retry (when >10 MB) adds ~10–15 s |
| **Total from scratch** | **~8–9.5 min** | Dominated by the recording stage; preview ~1 min prevents 14-min re-records |

Incremental rebuilds: logo/brand/end-card/BGM changes → `--from compose` or `--from sound` ≈ 1 min; storyboard steps/timing changes → `--from timeline` ≈ 7–8 min (preview + re-record at auto slow); narration text changes → `--from voice` ≈ 8–9.5 min.

Kinetic style is heavier: when `video.fps: "auto"` resolves to 60 fps, `record` targets 64 fps effective (auto slow hits the 10.0 cap on the muse site, ~16 min for a ~95 s cut) and `compose` renders twice the frames of a 30 fps cut (~4.5 min with stage rendering, ~4 min with cached stage). Measured numbers: [Kinetic style](#kinetic-style).

## Acceptance checks

```powershell
python <skill>\scripts\check.py <project>\out\<slug>-zh.mp4 --project <project>
python <skill>\scripts\check.py <project>\out\<slug>-en.mp4 --project <project>   # if English was built
```

- `--project` defaults to the current directory; `--lang` overrides suffix detection. The style comes from `--style`, else from the `<slug>-<style>-<lang>` file name, else `project.json → style`; it selects the cache directory (`.vproduce/cache/<style>/<lang>/`) and the style's forced settings (kinetic: 20 MB, `video.fps: "auto"` → expected 60 fps when the bitrate budget reaches 1528 kbps, −14 LUFS, 3.0 s transition-gap limit).
- Reads `timeline.json` from `.vproduce/cache/[<style>/]<lang>/` and narration text from `<project>/storyboard.json`.
- Thresholds come from `project.json → qa` merged with the style: `max_mb` (10; 20 for kinetic), `min_similarity` (0.85), `forbidden_transcripts`, `zh_prompt`.
- `check.py` has no `--fps` flag: it derives the expected frame rate from the project config and style (`output_fps`), the same rule the encoder used. A build made with a one-off `--fps` override must be checked against a project whose `styles.<style>.video.fps` matches (otherwise `format` FAILs on fps).
- `transcript` runs faster-whisper `base` offline. For Chinese the initial prompt can include domain terms to improve recognition; `forbidden_transcripts` catches misheard brand names (e.g. a brand spoken as two separate words).

Manual review checklist:

1. Open `out/contact-zh.jpg` (and `out/contact-en.jpg` if English was built); every 6 s frame should show the expected chapter and no broken layout.
2. Verify each chapter's main action appears within the matching narration line; check for accidental mid-sentence camera drift.
3. Open frames around the deepest zoom (`scale` near 2.0): UI text must be sharp (source frames are 2×, so 2.0× output is still 1:1).
4. Confirm subtitles never cover the active control; adjust camera selector/scale if the target sits near the bottom.
5. Listen (or rely on transcript/loudness checks) for brand pronunciation and balance between voice, BGM and SFX.

## Tuning recipes

- **Change wording / chapter order / timing**: edit `storyboard.json`; rerun validation and rebuild. TTS and record caches update automatically when hashes/timeline change.
- **Change voice, rate or pitch**: edit `project.json → voice` (`en`, `zh`, `rate`, `pitch`). The voice cache hash includes them, so only affected sentences re-synthesize.
- **Replace BGM**: place a licensed 48 kHz stereo WAV at `<project>/.vproduce/cache/<lang>/audio/bgm.wav`, then run `--from sound` (delete the file to return to procedural BGM). Note the cache is per language; copy to both language folders for both videos.
- **Change SFX / mix levels**: edit constants in `scripts/vlib/sound.py` (`_sfx_*`, placement gains in `mix`, `BGM_BASE_DB`, loudnorm). Delete the affected `audio/*.wav` and rerun `--from sound`.
- **Branding**: edit `slug`, `theme`, `brand_color`, `background`, `logo` / `logo_light`, `window_title`, `repo`, `end_card`, `legal` in `project.json`, and the intro `hook` in `storyboard.json`. Backdrop glows, click rings, callout pills, badge numbers, headline highlight bars, URL underline and outro rings all follow `brand_color`.
- **Effect style**: `style: classic | cinematic | kinetic` in `project.json`, or `--style` on `build.py` / `preview.py` / `compose.py` / `check.py` for one run. Each style caches separately (`.vproduce/cache/<lang>/` for classic, `.vproduce/cache/<style>/<lang>/` for cinematic and kinetic), so after both have been built once, switching only needs `--from compose` (~3 min). The first cinematic or kinetic build of a project re-records, because the 3 s logo sting shifts every action (kinetic also snaps content chapters to the beat and adds chapter-card lead time). `build.py --fps 30|60|auto` pins the frame rate for the run, and a `styles.<style>` block in `project.json` overrides that style's forced values (e.g. `styles.kinetic.qa.max_mb`, `styles.kinetic.video.fps`, `styles.kinetic.video.motion_blur`).
- **Cinematic / kinetic intro/outro motion**: timing marks are constants at the top of `scripts/vlib/timeline.py` (`INTRO_STING`, `LOGO_LOCK`, `RISE`, `OUTRO_LOGO`, `CARD`, `CARD_LEAD`, …); the look lives in `scripts/vlib/stage.html` (cinematic) and `scripts/vlib/kinetic.html` (kinetic intro/outro/chapter cards — GSAP `CustomEase`s, tokens, `TYPE_CPS`, the scene-effect executors `scheduleFlaps` / `scheduleCounts` / `scheduleGlints` and the `.flap` / `.count` / `.roll` / `.face` / `.sheen` styles; easing and camera constants in `scripts/vlib/motion.py` and `render.py`). Both are pure functions of `t`. Editing either re-renders the stage frames automatically on the next compose.
- **Kinetic scene effects (which effect where)**: the rules live in `scripts/vlib/fx.py` (`SHORT` keyword length limits 6 zh / 18 en, `LOGO_HOLD` 0.8 s logo hold, the countable-integer filters, the switch-word sets) and run at `stage.scenes` time — `fx` enters the scene key, never the timeline, so changing them only re-renders the affected stage scenes, no re-record. Tune per video without code: `styles.kinetic.fx` in `project.json` (`enabled`, `end_keyword`, `logo_glint`) and per chapter `fx` in `storyboard.json` (`keyword` on the intro, `card` on content chapters). Timing numbers per effect are next to `scheduleFlaps` / `scheduleCounts` / `scheduleGlints` / the card block in `kinetic.html`. Fallbacks print `[warning] <scene>: ...` during compose.
- **Stage geometry / cursor / subtitle**: constants at the top of `scripts/vlib/render.py` (`WIN_W`, `SUB_BOTTOM`, `SUB_BAND_TOP`, `SUB_SIZE`, `SUB_SIZE_MINIMAL`) and `scripts/vlib/camera.py` (`MAX_SCALE`, `CAMERA_MOVE`, `MOVE_LEAD`, arc). Keep `PAGE_W/H = 1600×900` unless you also adjust the recording viewport and layouts.
- **Quality/size budget**: `qa.max_mb` sets the encode target; `compose.py` computes the video bitrate from it (`SIZE_HEADROOM`, `AUDIO_KBPS`, `MIN/MAX_VIDEO_KBPS`) and re-runs only the two-pass encode from the cached master when a result is over budget (no frame re-render). Kinetic's `KINETIC_X264` and `FPS60_MIN_KBPS` are measured, not guessed: see [Kinetic encode calibration](#kinetic-encode-calibration).
- **Compose speed**: frames render in parallel worker processes (default `min(8, cpu_count - 2)`; override with `project.json → compose.workers` or env `VPRODUCE_WORKERS`, set `1` to disable). The renderer caches callout pills per (text, alpha) and rounded masks, reuses resized crops for repeated source/camera pairs and downscales 2× source crops with BICUBIC; the delivery encode preset is `slow` (master `veryfast`); the size-retry pass only transcodes video and copies audio. Recording is the remaining bottleneck (`duration × slow`), so tune `--slow` (auto) rather than compose.
- **Capture resolution (keep 2×)**: `record.py → SCALE = 2` and `render.py → SRC_SCALE = 2` are fixed (3200×1800 source → 1652×929 window). A 1.5× capture mode was prototyped and compared on muse (camera 1.22–1.60×): at 100% viewing the frames were indistinguishable (Laplacian sharpness ratio 0.86–0.92, PSNR 30–35 dB) and recording was ~20% faster (slow 5.0 → 4.0), but 2× nearest-neighbour zoom showed slightly softer 12–13 px gray text at deep zoom, so the decision is to keep 2× for maximum crispness. If capture speed ever becomes critical, revisit that trade-off deliberately; changing either constant requires re-recording all frames.

## Kinetic style

`build.py --style kinetic` (or `"style": "kinetic"` in `project.json`) renders `<slug>-kinetic-<lang>.mp4` / `.srt` / `contact-kinetic-<lang>.jpg` from its own cache `<project>/.vproduce/cache/kinetic/<lang>/` (voice, timeline, frames, stage, audio, master.mp4). The visual/motion spec is in [arcade-style.md → Kinetic style](arcade-style.md#kinetic-style); this section is the operational side.

- **What differs in the pipeline**: `timeline` snaps every content chapter start up to the next 100 BPM beat (0.6 s) and moves its first line to chapter start + 1.5 s, adds the 1.2 s chapter cards to `timeline.json → stage.cards`; intro/outro keep the cinematic 3.0 s sting and 2.6 s bookend. `sound` mixes clicks + a `pop` per chapter card + a `hit` on each logo lock (no whoosh/riser/shimmer) at −14 LUFS. `compose` renders the intro, the outro and one `card-<id>` stage scene per content chapter with `kinetic.html` at the **output fps**, composites them under the browser window (0.9 s glide camera with shutter-sampled motion blur, callout pop, LANCZOS page crop), and writes a BT.709 master + delivery encode (`KINETIC_X264`, `COLOR_TAGS`).
- **Budget and frame rate**: kinetic forces `qa.max_mb = 20` and `video.fps = "auto"`. Auto picks **60 fps** when `video_kbps(max_bytes, total) ≥ FPS60_MIN_KBPS` (1528 kbps): `muse-p0` at 96.2 s gets exactly 1528 kbps → 60 fps; 97 s gives 1515 kbps → 30 fps. Override per style in `project.json`: `styles.kinetic.qa.max_mb`, `styles.kinetic.video.fps`, `styles.kinetic.video.motion_blur`, or `build.py --fps 30|60|auto` (written into `styles.kinetic.video.fps` for that run; use the config value if the build will be checked with `check.py`, which derives the expected fps from the config).
- **Recording at 60 fps**: `capture_target_fps(60) = 64` fps effective instead of 34, so `--slow auto` calibrates against 64. On the muse site (capture ~4–5 fps) that hits the 10.0 cap (`auto slow=10 (capture 4.3 fps, target >= 64 fps effective)`), still reaching ~58–63 fps effective (~5.5–5.9k frames for a ~95 s cut, vs ~2.5–3.1k for a 30 fps cut). Recording lasts ≈ `timeline.total × slow`: on muse-p0 kinetic that is ~15.6 min for the 93.5 s English cut (slow 10.0), versus ~8.6 min for the 86.3 s cinematic cut (slow 6.0) — **roughly 1.7–1.9×** a 30 fps recording. A 30↔60 fps switch changes `target_fps` in `record.meta.json` (recording re-runs) and the stage scene keys (all stage frames re-render), so pick the frame rate before recording.
- **Measured kinetic build (muse-p0, Windows 14-core, 8 compose workers, 22 narration lines, 9 chapter cards)**:

  | Stage | en (recorded fresh) | zh (voice/record cached from an earlier kinetic build) |
  |---|---|---|
  | `voice` | ~1.5 min (concurrent edge-tts) | cached (~0 s) |
  | `timeline` | <1 s → 93.55 s, 49 steps, 9 cards | <1 s → 96.23 s, 49 steps, 9 cards |
  | `preview` | ~55 s, 12 shots, 0 warnings | skipped (cached recording) |
  | `record` | ~15.6 min (5854 frames, 62.6 fps effective, slow=10.0) | reused (5538 frames, 57.6 fps effective, slow=10.0) |
  | `sound` | ~11 s | ~5 s |
  | `compose` | ~4.5 min: 11 stage scenes / 1465 PNGs (~85 s) + 5613-frame master (~2.3 min) + two-pass (~46 s) | ~3.9 min: stage reused + 5774-frame master (~2.3 min) + two-pass (~59 s) |
  | **total** | **~21.5 min** | **~4 min** |

  A from-scratch `--lang all` run is therefore ~26 min (zh voice synthesis adds ~0.5–1.5 min when not cached). Compose-only rebuilds take ~4 min per language while the template is unchanged; editing `kinetic.html` changes every kinetic scene key (the template text is part of `scene_key`), so the next compose re-renders all intro/outro/card scenes (~1.5 min extra) — the cinematic cache is untouched. Outputs: `muse-p0-kinetic-en.mp4` 20.01 MB / 93.55 s / 60 fps (1575 kbps) and `muse-p0-kinetic-zh.mp4` 20.02 MB / 96.23 s / 60 fps (1528 kbps); `check.py` 6/6 PASS for both (zh −14.5 LUFS, peak −1.4 dBTP, transcript 0.900; en −13.8 LUFS, peak −1.6 dBTP, transcript 0.914; 22 SRT entries each).
- **Where the numbers live**: `timeline.py` (`CARD`, `CARD_LEAD`, `MAX_GAP`), `render.py` (`KINETIC_CAMERA_MOVE`, `CARD_IN`, `CARD_OUT`, `CARD_SCALE`, `CARD_DROP`, `CALLOUT_POP`, `CALLOUT_FLY`, `SUB_WORD_DUR`, `SUB_WORD_RISE`, `SUB_STAGGER`, `WIPE_IN`, `WIPE_THICK`, `WIPE_EDGE`, `TILT_DEG`, `TILT_FOCAL`, `CLICK_ZOOM`, `CLICK_ZOOM_DUR`, `COMPARE_AFTER`, `COMPARE_DUR`, `COMPARE_MIN`, `COMPARE_LAG`), `motion.py` (`SHUTTER`, `BLUR_SPACING`, `MAX_BLUR_SAMPLES`, the easing curves), `fx.py` (`SHORT`, `LOGO_HOLD`, the number/switch rules), `kinetic.html` (`TYPE_CPS`, GSAP `CustomEase`s, the flip/count/roll/flip-card/sheen timings), `budget.py` (`FPS60_MIN_KBPS`, `capture_target_fps`), `compose.py` (`KINETIC_X264`, `master_args`, `x264_args`), `sound.py` (`sfx_cues` kinetic branch, `_sfx_pop`).

## Kinetic encode calibration

`scripts/tools/encode_ab.py` is a dev tool (not part of the build) that calibrates the two kinetic delivery-encode constants. For every (preset, fps, kbps) it runs a two-pass video-only x264 encode with `compose.two_pass`'s rate args (`compose.rate_args`; 30 fps variants sample the 60 fps master with `-r 30`, the 30 fps reference frames are dumped the same way), then measures the mean Y-channel SSIM against the master frames with ffmpeg's `ssim` filter. The last row, `slow(baseline)`, is the classic clarity: preset `slow`, 30 fps, `video_kbps(10 MB, duration)`.

Measured on the `muse-p0` kinetic 60 fps master (96.23 s, 1920×1080, BT.709): 20 MB budget → `video_kbps(20 MB, 96.23 s)` = 1528 kbps, 10 MB baseline → 700 kbps. The encodes were run on the first 30 s of the master (`--start 0 --duration 30`: intro logo lock and hook, chapter cards 1–3, hero/quick/naming camera moves) to keep the matrix cheap; the kbps values, however, are the full video's budgets and `size_mb` is the segment's video size. The low end of the planned bitrate list was set to the exact 1528 kbps budget value (instead of 1500) so the preset decision is made at the bitrate kinetic actually gets.

```text
python scripts/tools/encode_ab.py projects/muse-p0/.vproduce/cache/kinetic/zh/master.mp4 \
    --kbps 1528,2000,2500,3000,4000 --presets slow,slower,slower+aq3 --start 0 --duration 30
master: master.mp4 (96.23s); budget kbps over the full duration: 10 MB -> 700, 20 MB -> 1528; segment: ['-ss', '0.0', '-t', '30.0']

preset, fps, kbps, ssim_y, size_mb
slow, 30, 1528, 0.9954, 5.64
slow, 30, 2000, 0.9965, 7.37
slow, 30, 2500, 0.9973, 9.19
slow, 30, 3000, 0.9978, 11.07
slow, 30, 4000, 0.9986, 14.65
slow, 60, 1528, 0.9940, 5.62
slow, 60, 2000, 0.9953, 7.38
slow, 60, 2500, 0.9963, 9.18
slow, 60, 3000, 0.9969, 11.02
slow, 60, 4000, 0.9978, 14.67
slower, 30, 1528, 0.9957, 5.62
slower, 30, 2000, 0.9967, 7.31
slower, 30, 2500, 0.9974, 9.15
slower, 30, 3000, 0.9980, 11.00
slower, 30, 4000, 0.9987, 14.62
slower, 60, 1528, 0.9943, 5.56
slower, 60, 2000, 0.9956, 7.29
slower, 60, 2500, 0.9965, 9.10
slower, 60, 3000, 0.9971, 10.88
slower, 60, 4000, 0.9980, 14.55
slower+aq3, 30, 1528, 0.9956, 5.59
slower+aq3, 30, 2000, 0.9967, 7.30
slower+aq3, 30, 2500, 0.9974, 9.17
slower+aq3, 30, 3000, 0.9979, 10.98
slower+aq3, 30, 4000, 0.9986, 14.59
slower+aq3, 60, 1528, 0.9942, 5.56
slower+aq3, 60, 2000, 0.9955, 7.29
slower+aq3, 60, 2500, 0.9964, 9.08
slower+aq3, 60, 3000, 0.9970, 10.88
slower+aq3, 60, 4000, 0.9979, 14.57
slow(baseline), 30, 700, 0.9903, 2.63
```

Decisions (fixed rules, applied to the table):

1. **`KINETIC_X264 = ["-preset", "slow"]`** — at 30 fps / 1528 kbps the highest SSIM is `slower` (0.9957), but `slow` (0.9954) is within 0.001, so the faster preset wins; `slower+aq3` (0.9956) buys nothing for its encode time. The kinetic delivery encode is therefore the classic preset plus the BT.709 color tags (`compose.x264_args`).
2. **`FPS60_MIN_KBPS = 1528`** — with `slow`, 60 fps at 1528 kbps scores 0.9940, already above the classic baseline 0.9903, and 1528 is the smallest tested bitrate; 4000 kbps is not needed. So `video.fps: "auto"` picks 60 fps when the 20 MB budget allows ≥ 1528 kbps (muse-p0 kinetic at 96.2 s lands exactly on it), and 30 fps below that (e.g. a 120 s cut at 20 MB gets 1200 kbps).

Re-run the A/B after changing the master format, the kinetic budget or the title durations; `--work DIR` keeps the encodes so an interrupted run resumes.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `[error] ...: line N en: subtitle needs more than 2 rows` | Sentence too long: shorten it or split into two narration lines; English limit 42 chars/row, Chinese 18 chars/row |
| `[error] ...: step N: 'camera' needs a selector` or unknown action | Fix step fields; see action table in `storyboard.md` |
| `[error] source page not found` | Check `project.json → page` path relative to the project directory |
| `font 'zh' not found` | The bundled `scripts/vlib/fonts/NotoSansSC-VF.ttf` (or `fonts.zh`) is missing and no OS CJK fallback was found; restore the bundled font or set `fonts.zh` / `fonts.zh-bold` to absolute paths in `project.json` |
| `RecordError: <chapter>: <selector> not found or not visible` | Selector is wrong, the element is hidden, or a previous step did not open the expected panel; inspect `<cache>/error.png` and the page at 1600×900 |
| `RecordError: cannot open <target>: ...` or `HTTP 404/500` | URL unreachable, server not started, wrong path/route, or navigation timeout. Start/check the server, verify the `page`/`--url` value, or raise `record.timeout_ms`; for SPAs try `record.wait_until: "networkidle"` and a larger `record.settle_ms` |
| `[error] record.wait_until must be ...` | Use one of `load`, `domcontentloaded`, `networkidle`, `commit` in `project.json → record.wait_until` |
| URL page records but content is empty / unstyled | The page is client-rendered or blocks headless loads; increase `settle_ms`, use `wait_until: "networkidle"`, or record a local build/copy of the page instead |
| `recording is missing or stale; rerun with --from record` | `record.meta.json` does not match the timeline or frames are incomplete; run `--from record` (or `--force-record`) |
| `TTS failed after 3 tries` | edge-tts network failure or invalid voice; check network/voice name and rerun `--from voice` |
| `transcript` similarity < 0.85 or forbidden phrase heard | Add `tts` pronunciation overrides on the affected line (e.g. brands, acronyms); extend `qa.zh_prompt` with domain terms; rerun voice → build → check |
| `silence` FAIL | Long gap between narration lines or missing voice; check voice durations and line spans in `timeline.json`; verify mix produced a voice track |
| `loudness` FAIL | `sound.py` uses two-pass loudnorm targeting `audio.lufs` (default −14 LUFS) / −1.8 dBTP; check the premix levels, adjust BGM/SFX placement gains or remove a custom `bgm.wav` that dominates |
| After clicking a nav link the frame is still zoomed on the old menu / new page title is cut | The camera was still pushed in when the client-side route changed. Add `{"do": "camera", "selector": "full"}` ~0.1–0.2 s after the navigation click, and delay the next push-in ~0.8–1.2 s so the new page has loaded |
| Filter popover / dropdown reappears or stays open on later pages | Close overlays with their toggle button before clicking a navigation link; Escape may not dismiss when focus is outside, and open popovers can persist across client-side navigation |
| A zoomed camera shot drifts down / shows lower content even though the target is near the top | The renderer nudges `cy` down when the cursor sits in the subtitle band. A chapter with no pointer steps leaves the cursor at its home position (1300, 760), so every zoomed shot in that chapter gets pushed. Make the chapter's first step a `move` to a visible target near the camera subject (it also anchors the callout). `preview.py` flags this as a nudge warning before recording |
| Callout pill missing or clipped at the window edge | The callout anchors to the chapter's first pointer action. A click in the sidebar, the bottom of the page or the top bar leaves the anchor outside the zoomed view, and anchors near the right edge push the pill off-window. Put a `move` on a main-content element before the click, lower the camera scale, or leave `callout` empty for that chapter. `preview.py` prints the pill rectangle and warns when it falls outside the window |
| Camera on a wide table row cuts off the model name / first column | A full-width row centers the crop in the middle of the table. Target the first cell (`tr.hit td:first-child`) or the table itself with a moderate scale (≤1.3) so the first column stays in frame |
| `size` FAIL | Composer already retried the two-pass encode at lower bitrates; shorten the video or raise `qa.max_mb` if the larger file is acceptable |
| Build interrupted | Caches persist per stage; resume with `--from <next stage>` |
| Logo missing in intro/outro | Build prints a warning and falls back to a `brand_name` wordmark; verify `project.json → logo` (and `logo_light` for `theme: light`) |
| `check.py` `format` FAILs on fps for a kinetic build ("expected 30" or "expected 60") | Expected fps is derived from the config/style (kinetic `"auto"`: 60 fps when the bitrate budget ≥ 1528 kbps, else 30), not from the file. Check a build made with the project's own fps setting: set `styles.kinetic.video.fps` (e.g. `60`) instead of a one-off `build.py --fps`, or pass `--style` / rely on the file name so `check.py` reads the right style |
| Kinetic recording takes much longer than a 30 fps build | Expected: a kinetic `"auto"` build at 60 fps asks the recorder for 64 fps effective, so `--slow auto` hits the 10.0 cap on a ~4–5 fps page (~15–16 min for a ~95 s cut vs ~5–8 min at 30 fps for 34 fps effective). Pin `--fps 30` (or `styles.kinetic.video.fps: 30`) when a faster 30 fps build is acceptable |
| A kinetic content chapter starts slightly later than its previous chapter's natural end | Expected: content chapter starts snap up to the next 100 BPM beat (`BEAT = 0.6 s`), stretching the previous chapter by up to 0.6 s so the chapter card and its `pop` land on the BGM pulse |
| Kinetic `silence` FAIL with a gap 1.2–3.0 s | Classic/cinematic allow 1.2 s between narration lines; kinetic allows 3.0 s (1.2 s chapter card + 1.5 s lead). A longer gap means a chapter has too much un-narrated action — shorten the step delays or split the line |
| Kinetic compose renders slowly / stage frame timeout | Kinetic renders `fps × duration` frames (≈ 2× the frames of 30 fps) and a camera move re-crops up to 8 blurred samples per frame (`video.motion_blur: false` disables it for a faster compose). `stage.render_scene` retries a timed-out screenshot once; a repeated timeout usually means a non-terminating tween — check `kinetic.html` |
| `stage: rendering card-<id>` on a `--from compose` rebuild | The `card-<id>` stage scenes are cached per scene key (template + parameters incl. fps); a changed `badge`, chapter order/count, fps, brand colour or title duration re-renders only the affected cards |
| A kinetic scene effect did not appear (or the wrong one did) | Expected behaviour of the automatic plan: an effect only fires when the content calls for it (e.g. a keyword with no integer and longer than 6 zh / 18 en chars stays `rise`; a chapter with no switch word in its callout or `click`/`restore` selectors stays `plain`; a glint needs ≥ 0.3 s free before the element leaves; chapter 1 never rolls its number). Check `compose` for `[warning]` lines (forced `count` without an integer → `rise`, forced `flip-lang` without the other language's `badge` → `plain`). Override per chapter with storyboard `fx` or globally with `styles.kinetic.fx`; `styles.kinetic.fx.enabled: false` turns everything off |
| `[warning] <scene>: fx ...` during compose | An explicit override could not be honoured and fell back (not an error); fix the storyboard `badge` / keyword text or remove the override |
| Changing a storyboard `fx`, `styles.kinetic.fx` or `fx.py` re-renders stage scenes but does not re-record | Expected: the effect plan travels in the stage scene parameters (part of `scene_key`), never in `timeline.json`, so recordings and the timeline hash stay valid |

Case study: `projects/openalternative/` (remote URL `https://openalternative.co/`, 11 chapters, 21 lines, 66.5 s ZH) — lessons: use `record.wait_until: "domcontentloaded"` with `settle_ms: 4500` when analytics keep `load` from settling; scope header clicks with `:visible` because mobile nav copies precede desktop links in the DOM; wait for a slow RSC navigation (~1 s video) before targeting new-page elements; insert `camera full` right after the Collections → Trending link click (client-side route change while zoomed); close the Filters popover via its toggle button before navigating; `restore` (`el.click()`) still works on the hidden "Clear all" button after the popover closes.

Case study: `projects/muse/` (remote URL `https://muse.cloudproduct.top/`, hash-routed bilingual LLM selection SPA, 11 chapters, 22 lines, 49 steps, 81.8 s ZH) — lessons: hide the resting cursor from zoomed shots by making each camera chapter start with a `move` to the camera subject (otherwise the subtitle-band nudge pans the camera); TOC links below the fold still report visible, so click only entries inside the 1600×900 viewport (or whose sidebar auto-scrolled into view); pick sidebars with short TOCs so the target link is on screen; clicking a vendor link resets scroll to the top; a wide table row centers the crop on its middle, so zoom to `tr.hit td:first-child` or the table itself at ≤1.3; top-bar toggles (theme / language) should be preceded by a `move` on content so the callout pill anchors inside the zoomed view; a domain glossary in `qa.zh_prompt` lifts Whisper similarity from ~0.84 to ~0.90 on Chinese narration full of product terms.


