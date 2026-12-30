# Operations: stages, caching, QA and tuning

## End-to-end runbook

The complete flow, in order. `<skill>` is this `vproduce/` directory and `<project>` is the project directory holding `project.json`, `storyboard.json`, `source/` and `out/`.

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
- Fonts resolve automatically from common OS locations (Windows `.ttf`/`.ttc` such as Segoe UI and Microsoft YaHei). If a role is missing, set `fonts.en`, `fonts.en-bold`, `fonts.zh`, `fonts.mono` in `project.json` to absolute TTF/OTF/TTC paths.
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

`scripts/build.py --project <dir> [--url <url-or-local-path>] [--lang en|zh|all] [--from voice|timeline|record|sound|compose] [--slow auto|6] [--force-record] [--skip-preview] [--validate-only]`

- `--slow` defaults to `auto`: after the page settles, `record.py` measures the real 2× capture rate (80th-percentile frame time) and picks the smallest half-step factor with effective fps (capture fps × slow) ≥ ~34, clamped to 2.0–10.0. Pass a number (e.g. `--slow 6`) to pin it; cached recordings record `slow` and `slow_auto` in `record.meta.json` so auto vs fixed caches never mix.
- `--url` (alias `--page`) overrides `project.json → page` for that run. It accepts `http://` / `https://` URLs, `file://` URLs, or local HTML paths (relative paths resolve from the current shell directory; relative paths in `project.json` resolve from the project directory).
- `project.json → page` itself accepts the same forms. URL pages are loaded directly by headless Chromium; ensure the URL is reachable and deterministic at 1600×900.
- Navigation tuning via `project.json → record`: `wait_until` (`load` default, `domcontentloaded`, `networkidle`, `commit`), `settle_ms` (1500), `timeout_ms` (30000).

| Stage | Input | Outputs (under `<project>/.vproduce/cache/<lang>/`) | Cache behavior |
|---|---|---|---|
| `voice` | `storyboard.json` lines | `voice/<chapter>-<i>.mp3` (raw), `voice/<chapter>-<i>.wav` (processed), `voice.json` | Reuses a sentence when its content hash matches; hash covers `tts` text, voice, rate, pitch, filter chain |
| `timeline` | `storyboard.json` + `voice.json` | `timeline.json` (chapters, lines, steps, total) | Rebuilt every run when voice stage or later stages run |
| `record` | source page (local path or URL) + `timeline.json` | `frames/*.jpg` (3200×1800), `frames.json`, `actions.json`, `record.meta.json` | Reused when `record.meta.json` matches timeline hash + slow mode/factor (`slow_auto` + `slow`) + source signature and last frame covers timeline; `--from record` or `--force-record` forces re-record. Local files include path/mtime/size in the signature (edits invalidate cache); remote URL content changes are not observable, so pass `--from record` or `--force-record` after deploying changes to the same URL |
| `sound` | `timeline.json`, `actions.json`, `voice/*.wav` | `audio/voice-track.wav`, `audio/bgm.wav` (generated if missing), `audio/{click,whoosh,hit}.wav`, `audio/sfx-track.wav`, `audio/mix.wav` | BGM/SFX wavs are generated once and reused; drop a custom `audio/bgm.wav` to replace music |
| `compose` | timeline, frames, actions, mix, `project.json` | `<project>/out/<slug>-<lang>.mp4`, `.srt`, `contact-<lang>.jpg`; `.vproduce/cache/logo.png` | Logo rasterized once per source change; frames render in parallel worker processes; if MP4 exceeds `qa.max_mb`, the existing MP4 is transcoded at CRF 28 → 30 → 32 instead of re-rendering frames |

Stage invocation notes:

- `--from voice` (default) runs everything; after an interruption resume with `--from timeline`, `--from record`, `--from sound` or `--from compose`.
- **Automatic framing preview**: whenever `record` will actually run (`--from voice|timeline|record`, `--force-record`, or a stale/missing recording) `build.py` first runs the framing preview on the live page and **stops with exit 1 on warnings** before spending time recording; fix the storyboard or pass `--skip-preview`. A clean preview writes `meta.json` (`key = timeline hash | source signature`, `warnings`); later runs with the same key and 0 warnings print `preview: reusing cached pass` and skip the ~1 min check (any warning, storyboard or page change invalidates it). Cached recordings (`record: reusing cached frames`) and `--from sound|compose` skip the preview. Preview images go to `<project>/.vproduce/preview/<lang>/` (`contact.jpg` + `cam_*.jpg`).
- `--lang` defaults to `zh` (Chinese only). Pass `--lang en` when the user asks for an English video, or `--lang all` for both.
- Pointing at an arbitrary page: `python <skill>/scripts/build.py --project <project> --url https://example.com/app --validate-only`, then `--url https://example.com/app` (Chinese) or add `--lang en` / `--lang all`; for a local file `--url ./pages/home.html`.
- The recording stage lasts roughly `timeline.total × slow` real seconds. Default `--slow auto` calibrates on the page (2× capture, 3200×1800): on the muse site (measured ~7.1 fps) it picks 5.0 → ~35 fps effective; a simple local page (~15 fps) picks 2.5–3.0; heavy pages settle near 10. Effective fps is `capture_fps × slow` and must stay ≥ 30; pass `--slow 6`/`10` to pin a fixed factor for an unusually heavy page (or when a video looks jittery).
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

## Acceptance checks

```powershell
python <skill>\scripts\check.py <project>\out\<slug>-zh.mp4 --project <project>
python <skill>\scripts\check.py <project>\out\<slug>-en.mp4 --project <project>   # if English was built
```

- `--project` defaults to the current directory; `--lang` overrides suffix detection.
- Reads `timeline.json` from `.vproduce/cache/<lang>/` and narration text from `<project>/storyboard.json`.
- Thresholds come from `project.json → qa`: `max_mb` (10), `min_similarity` (0.85), `forbidden_transcripts`, `zh_prompt`.
- `transcript` runs faster-whisper `base` offline. For Chinese the initial prompt can include domain terms to improve recognition; `forbidden_transcripts` catches misheard brand names (e.g. `two graph`).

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
- **Branding**: edit `slug`, `brand_color`, `background`, `logo`, `window_title`, `repo`, `end_card` in `project.json`. Background/gradient glows, click rings, callout pills, badge numbers and end-card pill all follow `brand_color`.
- **Stage geometry / cursor / subtitle**: constants at the top of `scripts/vlib/render.py` (`WIN_W`, `SUB_BOTTOM`, `SUB_BAND_TOP`, `SUB_SIZE`, intro/outro timings) and `scripts/vlib/camera.py` (`MAX_SCALE`, `CAMERA_MOVE`, `MOVE_LEAD`, arc). Keep `PAGE_W/H = 1600×900` unless you also adjust the recording viewport and layouts.
- **Quality/size budget**: `qa.max_mb` sets the encode target; `CRF_START/CRF_MAX` in `compose.py` control the retry range. When a render is over budget, `shrink()` transcodes the existing MP4 at a higher CRF (no frame re-render).
- **Compose speed**: frames render in parallel worker processes (default `min(8, cpu_count - 2)`; override with `project.json → compose.workers` or env `VPRODUCE_WORKERS`, set `1` to disable). The renderer caches callout pills per (text, alpha) and rounded masks, reuses resized crops for repeated source/camera pairs and downscales 2× source crops with BICUBIC; the encode preset is `medium`; the size-retry pass only transcodes video and copies audio. Recording is the remaining bottleneck (`duration × slow`), so tune `--slow` (auto) rather than compose.
- **Capture resolution (keep 2×)**: `record.py → SCALE = 2` and `render.py → SRC_SCALE = 2` are fixed (3200×1800 source → 1652×929 window). A 1.5× capture mode was prototyped and compared on muse (camera 1.22–1.60×): at 100% viewing the frames were indistinguishable (Laplacian sharpness ratio 0.86–0.92, PSNR 30–35 dB) and recording was ~20% faster (slow 5.0 → 4.0), but 2× nearest-neighbour zoom showed slightly softer 12–13 px gray text at deep zoom, so the decision is to keep 2× for maximum crispness. If capture speed ever becomes critical, revisit that trade-off deliberately; changing either constant requires re-recording all frames.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `[error] ...: line N en: subtitle needs more than 2 rows` | Sentence too long: shorten it or split into two narration lines; English limit 42 chars/row, Chinese 18 chars/row |
| `[error] ...: step N: 'camera' needs a selector` or unknown action | Fix step fields; see action table in `storyboard.md` |
| `[error] source page not found` | Check `project.json → page` path relative to the project directory |
| `font 'zh' not found` | No CJK font at default locations; set `fonts.zh` (and other roles if needed) to absolute paths in `project.json` |
| `RecordError: <chapter>: <selector> not found or not visible` | Selector is wrong, the element is hidden, or a previous step did not open the expected panel; inspect `<cache>/error.png` and the page at 1600×900 |
| `RecordError: cannot open <target>: ...` or `HTTP 404/500` | URL unreachable, server not started, wrong path/route, or navigation timeout. Start/check the server, verify the `page`/`--url` value, or raise `record.timeout_ms`; for SPAs try `record.wait_until: "networkidle"` and a larger `record.settle_ms` |
| `[error] record.wait_until must be ...` | Use one of `load`, `domcontentloaded`, `networkidle`, `commit` in `project.json → record.wait_until` |
| URL page records but content is empty / unstyled | The page is client-rendered or blocks headless loads; increase `settle_ms`, use `wait_until: "networkidle"`, or record a local build/copy of the page instead |
| `recording is missing or stale; rerun with --from record` | `record.meta.json` does not match the timeline or frames are incomplete; run `--from record` (or `--force-record`) |
| `TTS failed after 3 tries` | edge-tts network failure or invalid voice; check network/voice name and rerun `--from voice` |
| `transcript` similarity < 0.85 or forbidden phrase heard | Add `tts` pronunciation overrides on the affected line (e.g. brands, acronyms); extend `qa.zh_prompt` with domain terms; rerun voice → build → check |
| `silence` FAIL | Long gap between narration lines or missing voice; check voice durations and line spans in `timeline.json`; verify mix produced a voice track |
| `loudness` FAIL | `sound.py` uses two-pass loudnorm targeting −16 LUFS / −1.8 dBTP; check the premix levels, adjust BGM/SFX placement gains or remove a custom `bgm.wav` that dominates |
| After clicking a nav link the frame is still zoomed on the old menu / new page title is cut | The camera was still pushed in when the client-side route changed. Add `{"do": "camera", "selector": "full"}` ~0.1–0.2 s after the navigation click, and delay the next push-in ~0.8–1.2 s so the new page has loaded |
| Filter popover / dropdown reappears or stays open on later pages | Close overlays with their toggle button before clicking a navigation link; Escape may not dismiss when focus is outside, and open popovers can persist across client-side navigation |
| A zoomed camera shot drifts down / shows lower content even though the target is near the top | The renderer nudges `cy` down when the cursor sits in the subtitle band. A chapter with no pointer steps leaves the cursor at its home position (1300, 760), so every zoomed shot in that chapter gets pushed. Make the chapter's first step a `move` to a visible target near the camera subject (it also anchors the callout). `preview.py` flags this as a nudge warning before recording |
| Callout pill missing or clipped at the window edge | The callout anchors to the chapter's first pointer action. A click in the sidebar, the bottom of the page or the top bar leaves the anchor outside the zoomed view, and anchors near the right edge push the pill off-window. Put a `move` on a main-content element before the click, lower the camera scale, or leave `callout` empty for that chapter. `preview.py` prints the pill rectangle and warns when it falls outside the window |
| Camera on a wide table row cuts off the model name / first column | A full-width row centers the crop in the middle of the table. Target the first cell (`tr.hit td:first-child`) or the table itself with a moderate scale (≤1.3) so the first column stays in frame |
| `size` FAIL | Composer already escalated CRF up to 32; shorten chapters or long static holds, or raise `qa.max_mb` if the larger file is acceptable |
| Build interrupted | Caches persist per stage; resume with `--from <next stage>` |
| Logo missing in intro/outro | Build prints a warning and renders without logo; verify `project.json → logo` and that the SVG/PNG is visible on a dark background |

## Case study: d2graph-skill Arcade videos

`vproduce/` is the generalized skill distilled from the original one-off `video/` pipeline in this repository (design and implementation records: `video/docs/2026-12-22-arcade-demo-video-design.md`, `video/docs/2026-12-22-arcade-demo-video-plan.md`, `video/README.md`; storyboard copy in `examples/d2graph/storyboard.json`, config in `examples/d2graph/project.json`). Like `video/`, it sits outside the `scripts/package.mjs` `INCLUDE` list and is never packed into `d2graph.zip`; `docs/media/` promotional files are also skipped from the archive.

Final d2graph outputs: 12 chapters, 20 narration lines, 70 steps; 1920×1080 / 30 fps; **71.9 s EN (9.17 MB)** and **64.5 s ZH (8.95 MB)**, each with a matching `.srt`; contact sheets are written to `out/` during the build for review. (The original design targeted 90–100 s; the tuned storyboard landed at ~64–72 s.) Delivered under `docs/media/` as `d2graph-skill-arcade-en.mp4`, `d2graph-skill-arcade-zh.mp4`, matching `.srt` files and a silent 15 s animated `d2graph-skill-arcade-en-highlight.webp`; embedded in all four READMEs (GitHub attachments plus `docs/media` links and durations) and logged in `CHANGELOG.md`.

Case study: `projects/openalternative/` (remote URL `https://openalternative.co/`, 11 chapters, 21 lines, 66.5 s ZH) — lessons: use `record.wait_until: "domcontentloaded"` with `settle_ms: 4500` when analytics keep `load` from settling; scope header clicks with `:visible` because mobile nav copies precede desktop links in the DOM; wait for a slow RSC navigation (~1 s video) before targeting new-page elements; insert `camera full` right after the Collections → Trending link click (client-side route change while zoomed); close the Filters popover via its toggle button before navigating; `restore` (`el.click()`) still works on the hidden "Clear all" button after the popover closes.

Case study: `projects/muse/` (remote URL `https://muse.cloudproduct.top/`, hash-routed bilingual LLM selection SPA, 11 chapters, 22 lines, 49 steps, 81.8 s ZH) — lessons: hide the resting cursor from zoomed shots by making each camera chapter start with a `move` to the camera subject (otherwise the subtitle-band nudge pans the camera); TOC links below the fold still report visible, so click only entries inside the 1600×900 viewport (or whose sidebar auto-scrolled into view); pick sidebars with short TOCs so the target link is on screen; clicking a vendor link resets scroll to the top; a wide table row centers the crop on its middle, so zoom to `tr.hit td:first-child` or the table itself at ≤1.3; top-bar toggles (theme / language) should be preceded by a `move` on content so the callout pill anchors inside the zoomed view; a domain glossary in `qa.zh_prompt` lifts Whisper similarity from ~0.84 to ~0.90 on Chinese narration full of product terms.

Chapter walkthrough (one storyboard for both languages; the page stays English, only narration and subtitles are localized):

| # | id | badge (EN / ZH) | Callout | Real page actions | End-of-chapter state |
|---|---|---|---|---|---|
| 0 | `intro` | — | — | Logo fades in, then the browser window rises to the full diagram | untouched |
| 1 | `page` | One page / 一页即全部 | Single HTML · Offline | Push in on `#viewport` (1.3×); push in on the title-bar filename `header.bar .file` (1.9×); hover `#file` | camera back to `full` |
| 2 | `canvas` | Canvas / 画布 | Light ↔ Dark | Open Background, push in on panel (1.6×), click Night (`#opt-bg [data-value="4"]`), Escape, view at 1.15× | `restore` background back to Mist (`0`) |
| 3 | `renderer` | Renderer / 渲染 | SVG ↔ Sketch | Open Renderer, pick Sketch (`#opt-renderer [data-value="sketch"]`), push in on the sketch (1.7×) | `restore` renderer back to SVG |
| 4 | `styling` | Styling / 样式 | Live styling | Open Border → preset 2; open Lines → preset 4; Escape; view at 1.2× | `restore` via `#look-reset` |
| 5 | `motion` | Motion / 动效 | Animated flow | Switch to Animated, push in on flowing connections (1.6×), pause / play twice | `restore` back to Static |
| 6 | `edit` | Edit / 编辑 | Edit in place | Enter edit mode, click the diagram label "Advisory support" at 2.0×, type "Advisory & synod support", Escape, exit edit mode | label edit **kept** for Export / Source |
| 7 | `branding` | Branding / 品牌 | Logo + signature | Open Brand, upload `source/logo.svg`, choose bottom-right, type signature "Made with d2graph-skill" | logo + signature **kept** for Export / Source |
| 8 | `focus` | Focus / 专注 | Distraction-free | Hide title, open view menu, switch to Fit, Escape | `restore` title and Fit → Fill |
| 9 | `export` | Export / 导出 | PNG · SVG · Animated SVG | Switch to Animated, scroll to downloads, push in (1.6×), click PNG @2x, SVG, Animated SVG | Animated still on (reset at the end of Source); camera `full` |
| 10 | `source` | Source / 源码 | Edits included | Expand D2 source, scroll, push in on `.source-bar` (1.6×), download source, scroll to header | `restore` Animated → Static |
| 11 | `outro` | — | — | Camera `full`; when the first outro line ends, window fades / scales to the end card (logo, title, subtitle, repo pill) | end card |

To reproduce the d2graph example from this skill:

```powershell
$ex = "vproduce\examples\d2graph"
# source/ needs the page, the intro/outro logo and the uploaded Branding logo
New-Item -ItemType Directory "$ex\source" -Force
Copy-Item video\source\output.html,video\source\logo-dark.svg,video\source\logo.svg "$ex\source\"
python vproduce\scripts\build.py --project $ex --lang en
python vproduce\scripts\check.py "$ex\out\d2graph-skill-en.mp4" --project $ex
python vproduce\scripts\build.py --project $ex --lang zh
python vproduce\scripts\check.py "$ex\out\d2graph-skill-zh.mp4" --project $ex
```

(`logo-dark.svg` is `project.json → logo` for intro/outro; `logo.svg` is uploaded by the Branding chapter. The example folder intentionally ships only config + storyboard; `.vproduce/` and `out/` are git-ignored there.)

Or reuse the same storyboard / config with a page elsewhere (URL or local path):

```powershell
python vproduce\scripts\build.py --project $ex --url https://example.com/output.html --lang en
python vproduce\scripts\build.py --project $ex --url ..\video\source\output.html --lang en
```
