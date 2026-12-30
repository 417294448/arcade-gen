---
name: vproduce
description: "Turn a real single-page web app at a local HTML path or an http(s) URL into a polished Arcade-style product demo video: 1920x1080 MP4 plus SRT subtitles, Chinese narration by default (English on request), smooth camera push-ins, synthetic cursor and click rings, chapter badges, callouts, procedural music/SFX, and automated QA. Use when the user asks to record, script, produce, or refresh a product demo video, product tour, walkthrough, launch video, or Arcade-style screen recording from an HTML page or URL."
---

# vproduce — Arcade-style product demo videos

Produce an Arcade-style 1920×1080 product demo video (Chinese by default; English only when the user asks) from a **real** page. The pipeline scripts the app, captures true 2× frames (3200×1800), draws the cursor / camera / callouts / subtitles in post, mixes narration and procedural music, encodes an MP4, and runs acceptance checks.

- **Chinese by default**: only the Chinese version is generated unless the user explicitly asks for English (`--lang en`) or both (`--lang all`).
- Default outputs: `<project>/out/<slug>-zh.mp4` plus matching `.srt` and `contact-zh.jpg`; add `<slug>-en.mp4` / `.srt` / `contact-en.jpg` only when English is requested.
- Default settings: 1920×1080, 30 fps, H.264 high + AAC, 48 kHz audio, ≤ 10 MB per video; aim for ~70–100 s per language (the bundled d2graph example runs 72 s EN / 64 s ZH).
- Typical build time for a ~66 s cut with auto-calibrated `--slow` (~5 on a ~6–7 fps page): voice ~0.2–0.5 min (sentences synthesised concurrently), timeline <1 s, preview ~1 min, record ≈ duration × slow (~5.5 min), sound ~10 s, compose ~1 min → **~8–9 min from scratch**; compose-only rebuilds take ~1 min (parallel workers + transcode retry). `--slow` defaults to `auto`: `record.py` measures the real capture rate (2× capture, 3200×1800) and picks the smallest half-step factor whose effective fps (capture fps × slow) reaches ~34, keeping the product safely ≥ 30. Pass `--slow 6` (or `auto`) explicitly to override; use 10 for heavy/animated pages.
- **Framing preview runs automatically before recording**: `build.py` checks camera crops, subtitle-band nudges and callout placement on the live page (~1 min, no frame capture) and stops with exit 1 on warnings before spending time recording; pass `--skip-preview` to bypass. A clean preview is cached (`meta.json` keyed by timeline hash + source signature) and reused until the storyboard or page changes. Cached recordings (`record: reusing cached frames`) and `--from sound|compose` skip it.
- The page can be a **local HTML file** (a copy under `source/` or any local path) or an **http(s) URL** (dev server, staging, production). Point `project.json → page` at it, or override per run with `--url <url-or-path>` / `--page <url-or-path>`.
- The page itself is never faked: every click, scroll, upload and typed label happens on the real page in a headless browser. The cursor is drawn in post at the exact recorded action coordinates.

## Skill layout

```
vproduce/
├── SKILL.md
├── scripts/
│   ├── build.py          one command: voice → timeline → preview → record → sound → compose
│   ├── preview.py        standalone framing/callout preview CLI (build.py runs the same check)
│   ├── compose.py        frame renderer + ffmpeg encode + SRT
│   ├── check.py          acceptance checks (format, loudness, silence, transcript, SRT)
│   └── vlib/             config, storyboard, timeline, voice, record, camera, render, sound, srt
├── references/
│   ├── arcade-style.md   visual, motion, typography and audio spec
│   ├── storyboard.md     storyboard schema, actions, timing and authoring rules
│   └── operations.md     stage/cache details, QA, tuning, troubleshooting, d2graph case study
├── templates/            starter project.json and storyboard.json
└── examples/d2graph/     real 12-chapter bilingual storyboard + project config
```

## Project workspace layout

Create a project directory (or reuse an existing one) with:

```
<project>/
├── project.json      branding, page address/URL, voices, QA and recording settings
├── storyboard.json   chapters, narration lines, page actions, camera moves
├── source/           optional: local page HTML + local assets (logo, upload files)
├── .vproduce/cache/  intermediates per language (gitignore)
└── out/              renders, SRT and contact sheets (gitignore)
```

`page` in `project.json` accepts:

- a relative/absolute local HTML path (resolved against the project directory), e.g. `source/output.html`;
- a `file://` URL;
- an `http://` or `https://` URL, e.g. `http://localhost:3000/` or `https://example.com/app`.

CLI `--url` / `--page` overrides `project.json → page`; relative CLI paths are resolved from the current working directory. A URL page must be reachable from the build machine, render deterministically at 1600×900, and be operable without manual login.

## Prerequisites

- Python 3.12 with `edge-tts`, `playwright`, `numpy`, `pillow`, `faster-whisper` installed (`pip install edge-tts playwright numpy pillow faster-whisper`).
- Playwright Chromium: `python -m playwright install chromium`.
- `ffmpeg` and `ffprobe` on `PATH`.
- Network access for edge-tts narration synthesis. `check.py` uses an offline faster-whisper `base` model (`HF_HUB_OFFLINE=1`), so it must already be cached.
- Fonts: the renderer auto-detects common Windows / macOS / Linux fonts (Segoe UI + 微软雅黑 on Windows). Override any role with `fonts.<role>` in `project.json` when a font is missing (`en`, `en-bold`, `zh`, `mono`).

## Workflow

A single numbered checklist of the complete flow (environment check → scaffold → configure → author → validate → build ZH (default) → review → optional EN → checks → deliver) is in [references/operations.md](references/operations.md#end-to-end-runbook).

### 1. Prepare the project and the real page

1. Choose the source:
   - **Local HTML**: copy the page into `<project>/source/` (with its assets) and set `page` to its relative path, or point `page`/`--url` at any local path on disk.
   - **URL**: set `page` to an `http(s)://` address (for example a local dev server or staging URL) or pass `--url https://...`. Start the server before building and confirm it responds in a normal browser.
2. Put the page into a clean initial state. The recorder opens local files via `file://` or fetches the URL directly at a **1600×900 CSS viewport** with `deviceScaleFactor: 2`; verify the layout looks right at 1600 px wide, does not depend on manual login, and renders deterministically. For async/hydrated pages tune `project.json → record.wait_until` (`load` | `domcontentloaded` | `networkidle` | `commit`), `record.settle_ms` (default 1500) and `record.timeout_ms` (default 30000).
3. Prefer stable selectors: IDs or `data-*` attributes on buttons, panels and target labels. Avoid timing-sensitive selectors (`:nth-child` on animated lists, `:has`, etc.). Playwright text selectors such as `text:text-is("...")` are allowed. When recording a remote/local URL, make sure the page content is stable across runs and does not require interaction with external services that are unavailable in headless Chromium.
4. Copy `templates/project.json` and `templates/storyboard.json` into the project root and replace placeholders.

### 2. Write `project.json`

Key settings (all relative paths resolve against the project directory):

| Key | Purpose |
|---|---|
| `slug` | Output file prefix: `out/<slug>-en.mp4`, `out/<slug>-zh.mp4` |
| `page` | Source local HTML path (relative to project), `file://`, or `http(s)://` URL. CLI `--url` / `--page` overrides it for one run |
| `window_title` | Text in the fake browser title bar (e.g. `output.html`; may be empty) |
| `logo` | Logo asset shown in the intro and end card (SVG or PNG rasterized to 880 px wide; use the light-on-dark variant). Optional |
| `brand_color` | Hex accent used for glows, click rings, callouts, badges, end-card URL pill |
| `background.top`, `background.bottom` | Backdrop gradient colors |
| `repo` | URL / text on the end-card pill; leave empty to omit |
| `end_card.<lang>.title`, `.subtitle` | Outro end-card copy for `en` and `zh` |
| `voice.en`, `voice.zh`, `voice.rate`, `voice.pitch` | edge-tts voice and delivery settings |
| `qa.max_mb` | Size budget (default 10 MB; when exceeded, the composer transcodes the existing MP4 at higher CRF up to 32 without re-rendering frames) |
| `qa.min_similarity` | Transcript similarity threshold (default 0.85) |
| `qa.forbidden_transcripts.<lang>` | Phrases that must NOT appear in Whisper output (e.g. `["two graph"]`) |
| `qa.zh_prompt` | Whisper initial prompt with domain terms for Chinese transcription |
| `record.wait_until` | Playwright navigation wait condition for URL/local pages: `load` (default), `domcontentloaded`, `networkidle`, `commit` |
| `record.settle_ms` | Extra wait after navigation before the recording clock starts (default 1500 ms) |
| `record.timeout_ms` | Navigation timeout in ms (default 30000) |
| `compose.workers` | Parallel frame-render worker processes (default `min(8, cpu_count - 2)`; `1` disables parallelism; env `VPRODUCE_WORKERS` overrides) |
| `fonts.en`, `fonts.en-bold`, `fonts.zh`, `fonts.mono` | Optional absolute font paths overriding auto-detection |

### 3. Author `storyboard.json`

The storyboard is the single source of truth for narration, subtitles, page actions, camera moves and chapter labels. Read [references/storyboard.md](references/storyboard.md) for the schema and all action fields.

Conventions enforced by the pipeline:

- **First chapter is the intro**, **last chapter is the outro** (min 4 s / 6 s). Middle chapters are numbered automatically as `NN / total` next to `badge` in the browser chrome.
- Each content chapter has 1–2 short narration lines and 1–4 seconds of real interaction; target ~70–100 s total with 8–11 content chapters (the bundled example uses 10 content chapters, 20 lines and 70 steps for ~64–72 s).
- Every line has `en` and `zh` objects with `text` (subtitle + SRT) and optional `tts` (spoken text when the two differ, e.g. `d2graph-skill` → `D-two graph skill`).
- Subtitle limits (validated): English ≤ 42 characters per row, Chinese ≤ 18 characters per row, at most 2 rows. Keep English/Chinese lines short; split punctuation cleanly.
- Steps use `line` (index within the chapter, or `-1` for after the last line) + `delay` seconds. Actions on a sentence should start ~0.3–0.6 s after it starts.
- **Restore state after each demo**: switch themes, renderer, styles, modes, title visibility and fit back before the chapter ends (`restore` action or inverse `click`). Only deliberately retain edits/branding that later chapters (export, source, outro) need to reference.
- Start each content chapter with a push-in (`camera` with a selector) and return to overview with `{"do": "camera", "selector": "full"}` before the chapter ends. Keep targets above the subtitle band (y > 860 in page pixels is partially covered); an explicit `scale` between 1.0 and 2.0 is clamped.
- Do not use `//` or real newlines inside labels; labels are single-line strings.
- Keep actions visible: chapters must end with the page in the expected state.

Validate before any expensive stage:

```bash
python <skill>/scripts/build.py --project <project> --validate-only
python <skill>/scripts/build.py --project <project> --url https://example.com/app --validate-only
python <skill>/scripts/build.py --project <project> --url ../local/page.html --validate-only
```

It checks storyboard fields, subtitle wrapping, step line indexes, config JSON and the source page path.

Camera framing and callout placement are previewed on the live page automatically by `build.py` before recording (~1 min, no frame capture): it runs each step at `slow=1`, re-crops every camera target with the renderer's geometry, writes `.vproduce/preview/<lang>/cam_*.jpg` + `contact.jpg`, and stops with exit 1 on warnings for subtitle-band camera nudges, clipped/missing callouts and selector errors (fix the storyboard, or pass `--skip-preview` to record anyway). A clean pass is reused on later runs while the timeline and page are unchanged. To iterate without a build, run the same check standalone:

```bash
python <skill>/scripts/preview.py --project <project>   # add --strict to fail on warnings
```

### 4. Build and visually iterate

```bash
python <skill>/scripts/build.py --project <project>              # Chinese only (default)
python <skill>/scripts/build.py --project <project> --lang en    # English only, when requested
python <skill>/scripts/build.py --project <project> --lang all   # both
python <skill>/scripts/build.py --project <project> --from timeline
python <skill>/scripts/build.py --project <project> --force-record
python <skill>/scripts/build.py --project <project> --skip-preview   # bypass the automatic framing check
# source override: URL or local page path
python <skill>/scripts/build.py --project <project> --url https://example.com/app
python <skill>/scripts/build.py --project <project> --page ./local/index.html --lang all
```

Stages: `voice → timeline → preview → record → sound → compose` (the preview runs automatically whenever recording will execute; cached recordings skip it). `--from <stage>` resumes from a stage; cached recordings are reused when the timeline hash and slow mode/`--slow` are unchanged (a clean preview pass is reused under the same timeline hash + source signature). See [references/operations.md](references/operations.md) for cache files and tuning.

First pass: run the default build (Chinese), inspect `<project>/out/contact-zh.jpg` (one frame every 6 s). On every storyboard/camera change, review the contact sheet again and iterate on selectors, timing delays and camera targets before final delivery. Iterate camera/callout/storyboard changes through `preview.py` (~1 min, or cached pass) and run `--from timeline` only after the preview is clean. Only add an English cut (`--lang en` or `--lang all`) when the user asks for it.

### 5. Run acceptance checks and inspect

```bash
python <skill>/scripts/check.py <project>/out/<slug>-zh.mp4 --project <project>
python <skill>/scripts/check.py <project>/out/<slug>-en.mp4 --project <project>   # if English was built
```

`check.py` reports PASS/FAIL for:

- 1920×1080 at ~30 fps with an audio stream;
- size ≤ `qa.max_mb` (default 10 MB);
- integrated loudness within −17…−15 LUFS and true peak ≤ −1.0 dBTP;
- no narration silence > 0.9 s, and transition gaps ≤ 1.2 s;
- faster-whisper transcript similarity ≥ `qa.min_similarity` (default 0.85) and no forbidden phrases;
- SRT entry count and timing aligned with narration lines.

Then do the manual visual check: open the contact sheet, inspect the deepest zoom frames for sharp text, verify subtitles do not cover the active UI, and confirm actions match the narration sentence by sentence. For an existing repo like d2graph-skill, also run the unit tests: `cd vproduce && python -m unittest discover -s tests -t . -v`.

### 6. Deliver

- Report output paths, durations, sizes and check results.
- Keep the generated language MP4(s) and their `.srt` files (and optionally `contact-<lang>.jpg` for review).
- Add the project's `.vproduce/` and `out/` directories to its `.gitignore`; never commit cache frames.
- If embedding in a README, reference the video together with its language and duration.

## Quality rules

- **Chinese by default**: do not generate English unless the user explicitly asks for an English (or bilingual) video; the default `--lang` is `zh`.
- **Clean page transitions**: after a click that navigates to another page, add `camera full` ~0.1–0.2 s later before any push-in, and wait ~0.8–1.2 s (video time) before targeting the new page. Close popovers/dropdowns with their toggle button before navigating — Escape may not dismiss them and overlays can persist across client-side routing.
- **Real UI only**: no mock panels, no injected demo CSS/JS. If the page cannot be driven reliably, fix the page state or selectors first.
- **Do not fake motion**: type speed and scroll duration are time-stretched by the same `--slow` factor as CSS animations, so the recording clock matches real video time.
- **No drifting camera**: move the camera only on `camera` steps; do not leave a sentence with an unintended mid-sentence pan. Every chapter returns to `full`.
- **Subtitles never cover the target**: the renderer nudges the camera up when the cursor target enters the subtitle band, but still verify in the contact sheet; prefer camera targets in the upper 2/3 of the page.
- **Audio hierarchy**: narration is dominant; BGM is ducked down ~8–10 dB under speech; clicks/whooshes stay well below voice; final mix is normalized to −16 LUFS.
- **Deterministic rebuilds**: changing text invalidates TTS cache by content hash; changing line durations/timing, switching `page`/`--url`, or editing a local page invalidates the recording cache (`record.meta.json`); use `--force-record` after remote URL content changes that keep the same timeline.
- **Respect the page**: `restore` uses JavaScript `el.click()` (no cursor/sound) and is only for returning state at the end of a chapter; visible user actions should be real `click`/`move`/`upload` steps.
- **Privacy**: edge-tts sends the narration text to Microsoft's TTS service; frames and renders stay local. When the source is an `http(s)` URL, headless Chromium fetches that URL and its assets from the network; do not use private or credential-bearing URLs unless the environment allows it.

## References

- [references/arcade-style.md](references/arcade-style.md) — exact stage, camera, cursor, subtitle, voice, music and QA values.
- [references/storyboard.md](references/storyboard.md) — schema, all actions, timing model, state restoration, selector and subtitle authoring guide.
- [references/operations.md](references/operations.md) — end-to-end runbook, scripts, cache invalidation, QA, tuning recipes, troubleshooting and the d2graph-skill case study.
