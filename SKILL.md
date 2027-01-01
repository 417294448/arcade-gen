---
name: arcadegen
description: "Turn a real single-page web app at a local HTML path or an http(s) URL into a polished Arcade-style product demo video: 1920x1080 MP4 plus SRT subtitles, Chinese narration by default (English on request), smooth camera push-ins, synthetic cursor and click rings, chapter badges, callouts, three selectable effect styles (classic, or cinematic with an HTML motion-graphics logo sting, hook headline and bookend end card, or kinetic with GSAP kinetic typography, beat-snapped chapter cards, a motion-blurred glide camera and 60 fps delivery when the budget allows), dark or light brand theme, procedural music/SFX, and automated QA. Use when the user asks to record, script, produce, or refresh a product demo video, product tour, walkthrough, launch video, or Arcade-style screen recording from an HTML page or URL."
license: MIT
compatibility: "Requires Python 3.12 with edge-tts, playwright, numpy, pillow and faster-whisper, Playwright Chromium, ffmpeg and ffprobe on PATH, and network access for edge-tts narration. Works in any Agent Skills client; every stage is a plain Python CLI."
---

# ArcadeGen — Arcade-style product demo videos

Produce an Arcade-style 1920×1080 product demo video (Chinese by default; English only when the user asks) from a **real** page. The pipeline scripts the app, captures true 2× frames (3200×1800), draws the cursor / camera / callouts / subtitles in post, mixes narration and procedural music, encodes an MP4, and runs acceptance checks.

- **Chinese by default**: only the Chinese version is generated unless the user explicitly asks for English (`--lang en`) or both (`--lang all`).
- Default outputs: `<project>/out/<slug>-zh.mp4` plus matching `.srt` and `contact-zh.jpg`; add `<slug>-en.mp4` / `.srt` / `contact-en.jpg` only when English is requested. When a style is set explicitly (`--style` or `project.json → style`), the style is part of the names: `<slug>-<style>-<lang>.mp4` / `.srt` / `contact-<style>-<lang>.jpg`.
- Default settings: 1920×1080, 30 fps (kinetic: 60 fps when the budget allows, else 30 — `video.fps: "auto"`), H.264 high (two-pass, bitrate sized to fill the budget) + AAC 128 kbps, 48 kHz audio, −16 LUFS (classic) / −14 LUFS (cinematic, kinetic), ≤ 10 MB per video (kinetic 20 MB, BT.709 tagged); aim for ~70–100 s per language.
- Typical build time for a ~66 s cut with auto-calibrated `--slow` (~5 on a ~6–7 fps page): voice ~0.2–0.5 min (sentences synthesised concurrently), timeline <1 s, preview ~1 min, record ≈ duration × slow (~5.5 min), sound ~10 s, compose ~1 min → **~8–9 min from scratch**; compose-only rebuilds take ~1 min (parallel workers + transcode retry). Kinetic at 60 fps is heavier: the capture target rises to 64 fps effective, auto `--slow` hits its 10.0 cap on a ~5 fps page and records longer (~16 min for a ~95 s cut), and compose renders twice the frames (~4–6 min, plus stage frame rendering on first compose) — see [references/operations.md](references/operations.md#kinetic-style). `--slow` defaults to `auto`: `record.py` measures the real capture rate (2× capture, 3200×1800) and picks the smallest half-step factor whose effective fps (capture fps × slow) reaches ~34 (or ~64 for a 60 fps output), keeping the product safely ≥ 30. Pass `--slow 6` (or `auto`) explicitly to override; use 10 for heavy/animated pages.
- **Framing preview runs automatically before recording**: `build.py` checks camera crops, subtitle-band nudges and callout placement on the live page (~1 min, no frame capture) and stops with exit 1 on warnings before spending time recording; pass `--skip-preview` to bypass. A clean preview is cached (`meta.json` keyed by timeline hash + source signature) and reused until the storyboard or page changes. Cached recordings (`record: reusing cached frames`) and `--from sound|compose` skip it.
- The page can be a **local HTML file** (a copy under `source/` or any local path) or an **http(s) URL** (dev server, staging, production). Point `project.json → page` at it, or override per run with `--url <url-or-path>` / `--page <url-or-path>`.
- The page itself is never faked: every click, scroll, upload and typed label happens on the real page in a headless browser. The cursor is drawn in post at the exact recorded action coordinates.

## Skill layout

```
ArcadeGen/
├── SKILL.md
├── scripts/
│   ├── build.py          one command: voice → timeline → preview → record → sound → compose
│   ├── preview.py        standalone framing/callout preview CLI (build.py runs the same check)
│   ├── compose.py        frame renderer + ffmpeg encode + SRT
│   ├── check.py          acceptance checks (format, loudness, silence, transcript, SRT)
│   ├── vlib/             config, storyboard, timeline, voice, record, camera, motion, render, stage, sound, srt
│   │                     (stage.html = cinematic intro/outro template; kinetic.html = kinetic
│   │                      intro/outro/chapter-card template; vendor/gsap + fonts/Inter-*.ttf, NotoSansSC-VF.ttf)
│   └── tools/            encode_ab.py (dev-only kinetic encode calibration tool)
├── references/
│   ├── arcade-style.md   visual, motion, typography and audio spec
│   ├── storyboard.md     storyboard schema, actions, timing and authoring rules
│   └── operations.md     stage/cache details, QA, tuning, troubleshooting, project case studies
└── templates/            starter project.json and storyboard.json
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
- Fonts are bundled for all three styles: Inter (English/numerals) and Noto Sans SC (Chinese) ship in `scripts/vlib/fonts/` (SIL OFL), so every render is identical on any OS. Override any role with `fonts.<role>` in `project.json` (`en`, `en-bold`, `zh`, `zh-bold`, `mono`); OS fonts are only fallbacks.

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
| `logo` | Logo asset (SVG or PNG; light-on-dark variant) for the intro sting and outro bookend. Optional |
| `logo_light` | Optional dark-on-light logo for `theme: light`; without it the `logo` is tinted to the theme text color |
| `brand_name` | Wordmark text used when no logo is configured (falls back to `window_title` / `slug`) |
| `brand_color` | Hex accent used for glows, click rings, callouts, badges, headline highlight bars, URL underline, outro rings |
| `theme` | `dark` (default) or `light` (white → brand-tinted backdrop, Peak3-style); drives the backdrop, window shadow and intro/outro colors |
| `background.top`, `background.bottom` | Optional backdrop gradient override (otherwise derived from `theme` + `brand_color`) |
| `repo` | URL / text on the end card (underlined) and under the bookend logo; leave empty to omit |
| `end_card.<lang>.title`, `.subtitle` | Outro end-card copy for `en` and `zh`; wrap a keyword in `[...]` to get the brand highlight sweep, e.g. `"选型[不再纠结]。"` |
| `legal` | Optional small disclaimer line on the final logo frame (string or `{en, zh}`) |
| `subtitle.style` | `plate` (default, dark plate) or `minimal` (no plate, outlined white glyphs with a soft shadow). Applies to classic and cinematic only — kinetic always uses `minimal` |
| `style` | Effect style: `classic` (default; logo fade-in, rising window, static end card, drifting backdrop), `cinematic` (3 s logo sting, intro `hook` headline, highlighted end card, bookend logo, static backdrop, riser/hit accents) or `kinetic` (GSAP kinetic typography with a drawn-in logo, content-aware scene effects — keyword card flips/counting/bar glint, rolling chapter numbers, theme/lang chapter card flips, logo sheen — beat-snapped 1.2 s chapter cards from `badge`, glide camera with shutter-sampled motion blur, elastic callouts, Inter font, pop/hit accents, 20 MB budget, `video.fps: "auto"`). Setting it (here or with `--style`) adds the style to output names: `<slug>-<style>-<lang>.mp4`; each non-classic style keeps its own cache (`.vproduce/cache/<style>/<lang>/`) |
| `styles.<style>` | Optional per-style override block, merged **on top of** everything else (also over a forced style value): e.g. `{"styles": {"kinetic": {"qa": {"max_mb": 15}, "video": {"fps": 30, "motion_blur": false}}}}`. `build.py --fps` writes its value here for the run's style, so it wins over kinetic's forced `"auto"` |
| `styles.kinetic.fx` | Optional block tuning the kinetic scene effects: `{"enabled": false}` turns all of them off (plain motion everywhere), `{"end_keyword": "auto"\|"flap"\|"count"\|"glint"\|"rise"}` overrides the end-card title keyword, `{"logo_glint": false}` turns off the logo sheen. Invalid values fail `validate_project`. Per-chapter overrides live in storyboard `fx` (see [references/storyboard.md](references/storyboard.md)); the rules are in [references/arcade-style.md → Scene effects](references/arcade-style.md#scene-effects-fx) |
| `video.fps` | Output frame rate: `30`, `60` or `"auto"` (default 30). Kinetic forces `"auto"`: 60 fps when the video bitrate budget is ≥ 1528 kbps, else 30 fps (20 MB over 96.2 s → 1528 kbps → 60 fps; past 96.25 s it falls back to 30 fps). Override per style in `styles.<style>.video.fps` or with `build.py --fps 30|60|auto` |
| `video.motion_blur` | Kinetic only, default `true`: shutter-sampled motion blur while the camera travels; `false` uses the sharp crop |
| `audio.lufs` | Integrated loudness target for the final mix and `check.py` (default −16 classic, −14 cinematic and kinetic) |
| `voice.en`, `voice.zh`, `voice.rate`, `voice.pitch` | edge-tts voice and delivery settings |
| `qa.max_mb` | Size budget (default 10 MB; kinetic is forced to **20 MB** unless `styles.kinetic.qa.max_mb` overrides it); the two-pass encode sizes its bitrate to fill ~95% of it, retrying lower if it still overshoots (no frame re-render) |
| `qa.min_similarity` | Transcript similarity threshold (default 0.85) |
| `qa.forbidden_transcripts.<lang>` | Phrases that must NOT appear in Whisper output (e.g. `["wrong phrase"]`) |
| `qa.zh_prompt` | Whisper initial prompt with domain terms for Chinese transcription |
| `record.wait_until` | Playwright navigation wait condition for URL/local pages: `load` (default), `domcontentloaded`, `networkidle`, `commit` |
| `record.settle_ms` | Extra wait after navigation before the recording clock starts (default 1500 ms) |
| `record.timeout_ms` | Navigation timeout in ms (default 30000) |
| `compose.workers` | Parallel frame-render worker processes (default `min(8, cpu_count - 2)`; `1` disables parallelism; env `VPRODUCE_WORKERS` overrides) |
| `fonts.en`, `fonts.en-bold`, `fonts.zh`, `fonts.zh-bold`, `fonts.mono` | Optional absolute font paths overriding the bundled fonts (Inter for English/numerals, Noto Sans SC variable font for Chinese; `zh` renders weight 600, `zh-bold` weight 700, `en`/`en-bold` are the two Inter files) |

### 3. Author `storyboard.json`

The storyboard is the single source of truth for narration, subtitles, page actions, camera moves and chapter labels. Read [references/storyboard.md](references/storyboard.md) for the schema and all action fields.

Conventions enforced by the pipeline:

- **First chapter is the intro**, **last chapter is the outro** (min 4 s / 6 s). Middle chapters are numbered automatically as `NN / total` next to `badge` in the browser chrome.
- Cinematic and kinetic styles: the intro opens with a 3 s music-only logo sting; its narration starts at 3.0 s. Give the intro an optional `hook: {en, zh}` headline (one short punchy line, keyword in `[...]`) shown over the intro narration. The outro holds the bookend logo for 2.6 s after its last line.
- Kinetic style: every content chapter opens with a 1.2 s chapter card built from its `badge` — keep content badges short, plain text (~12 CJK / ~28 Latin chars) — on a 100 BPM beat (chapter starts snap up to the 0.6 s grid), and the first narration line starts 1.5 s after the chapter start. The `hook` headline and `end_card.title` use the same `[keyword]` highlight markup; in kinetic the highlighted keyword gets an effect chosen from its own content — counting for integers, per-character card flips for a short keyword (every short keyword flips), otherwise the plain rise; a bar `glint` is available as an explicit override (per chapter with `fx`, or globally with `styles.kinetic.fx`).
- Each content chapter has 1–2 short narration lines and 1–4 seconds of real interaction; target ~70–100 s total with 8–11 content chapters.
- Every line has `en` and `zh` objects with `text` (subtitle + SRT) and optional `tts` (spoken text when the two differ, e.g. `my-skill` → `my skill`).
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
python <skill>/scripts/build.py --project <project> --style cinematic   # cinematic effect style -> out/<slug>-cinematic-zh.mp4
python <skill>/scripts/build.py --project <project> --style kinetic --lang all   # kinetic, zh + en -> out/<slug>-kinetic-{zh,en}.mp4
python <skill>/scripts/build.py --project <project> --style kinetic --fps 30     # pin the frame rate (kinetic defaults to "auto": 60 fps when the budget allows)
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
python <skill>/scripts/check.py <project>/out/<slug>-cinematic-zh.mp4 --project <project>   # style inferred from the name
python <skill>/scripts/check.py <project>/out/<slug>-kinetic-zh.mp4 --project <project>   # kinetic: 60 fps / 20 MB / −14 LUFS / 3.0 s gaps
python <skill>/scripts/check.py <project>/out/<slug>-en.mp4 --project <project>   # if English was built
```

`check.py` reports PASS/FAIL for:

- 1920×1080 with an audio stream at the style's expected frame rate — 30 fps, or 60 fps for a kinetic `video.fps: "auto"` build whose bitrate budget reaches 1528 kbps (the same rule the encoder used; `check.py` has no `--fps` flag, so check builds made with the project's own fps setting, not a one-off `--fps` override);
- size ≤ `qa.max_mb` (default 10 MB; 20 MB for kinetic);
- integrated loudness within ±1 LU of `audio.lufs` (default −16 LUFS classic / −14 LUFS cinematic and kinetic) and true peak ≤ −1.0 dBTP;
- no narration silence > 0.9 s, and transition gaps ≤ 1.2 s (kinetic 3.0 s, to cover the chapter cards);
- faster-whisper transcript similarity ≥ `qa.min_similarity` (default 0.85) and no forbidden phrases;
- SRT entry count and timing aligned with narration lines.

Then do the manual visual check: open the contact sheet, inspect the deepest zoom frames for sharp text, verify subtitles do not cover the active UI, and confirm actions match the narration sentence by sentence. Also run the unit tests from the skill repository root: `python -m unittest discover -s tests -t . -v`.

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
- **Audio hierarchy**: narration is dominant; BGM is ducked down ~8–10 dB under speech; clicks/whooshes stay well below voice; final mix is normalized to `audio.lufs` (default −16 / −14 LUFS by style).
- **Deterministic rebuilds**: changing text invalidates TTS cache by content hash; changing line durations/timing, switching `page`/`--url`, or editing a local page invalidates the recording cache (`record.meta.json`); use `--force-record` after remote URL content changes that keep the same timeline.
- **Respect the page**: `restore` uses JavaScript `el.click()` (no cursor/sound) and is only for returning state at the end of a chapter; visible user actions should be real `click`/`move`/`upload` steps.
- **Privacy**: edge-tts sends the narration text to Microsoft's TTS service; frames and renders stay local. When the source is an `http(s)` URL, headless Chromium fetches that URL and its assets from the network; do not use private or credential-bearing URLs unless the environment allows it.

## References

- [references/arcade-style.md](references/arcade-style.md) — exact stage, camera, cursor, subtitle, voice, music and QA values.
- [references/storyboard.md](references/storyboard.md) — schema, all actions, timing model, state restoration, selector and subtitle authoring guide.
- [references/operations.md](references/operations.md) — end-to-end runbook, scripts, cache invalidation, QA, tuning recipes, troubleshooting and project case studies.
