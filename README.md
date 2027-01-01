# arcade-gen · vproduce

**English** · [简体中文](README.zh-CN.md)

> An automated video-production pipeline for **Arcade-style product demo videos** — from a real web page to a broadcast-ready 1080p MP4 with narration, motion graphics and automated QA.

`vproduce` is packaged as a Claude Code skill, but every stage is a plain Python CLI. It drives a **real** single-page web app (local HTML or `http(s)://` URL) in headless Chromium, captures true 2× frames, and composites the synthetic cursor, camera moves, callouts, subtitles, chapter cards and motion-graphics scenes in post. The page is never mocked: clicks, scrolls, typing and uploads all happen on the live DOM.

---

## Highlights

- **Real-page capture, no faking** — 1600×900 CSS viewport at `deviceScaleFactor: 2` (3200×1800 captures); CSS animations, typing and scrolling are time-stretched together by an auto-calibrated `--slow` factor so the recording clock always matches real video time.
- **Three selectable effect styles**
  - `classic` — faithful original layout: logo fade-in, rising window, static end card, drifting backdrop, 30 fps, ≤ 10 MB, −16 LUFS.
  - `cinematic` — 3 s motion-graphics logo sting, intro `hook` headline with keyword highlight, bookend end card, riser/hit accents, 30 fps, ≤ 10 MB, −14 LUFS.
  - `kinetic` — GSAP kinetic typography and content-aware scene effects, beat-snapped 1.2 s chapter cards, glide camera with shutter-sampled motion blur, BT.709 encode, 60 fps when the 20 MB budget allows, −14 LUFS.
- **Content-aware kinetic motion** (planned by `vlib/fx.py`, never hard-coded into the storyboard)
  - Intro/outro keywords: per-character **card flip** for short words, **counting** for integers.
  - Chapter cards: previous→current **number roll**, **flip-theme / flip-lang** cards for switch chapters, 3D-tilted window during the card, directional exit.
  - Logo **sheen** and highlight-bar glint; subtitle tokens pop in one by one; elastic callouts fly in; click **zoom pulse**; **arc wipe** chapter transitions; **before/after wipe** on `restore` actions.
- **Typographic consistency** — Inter (SemiBold/Bold) for English and numerals, Noto Sans SC (variable) for Chinese, both bundled (SIL OFL) so every render is identical on any OS.
- **Audio built in** — per-sentence `edge-tts` narration (Chinese by default, English on request), procedural 100 BPM BGM with sidechain ducking, procedural SFX (click / pop / hit / whoosh / riser / shimmer), two-pass loudnorm to the style target.
- **Automated acceptance QA** — `check.py` gates format, size, loudness, silence, transcript similarity and SRT alignment (6/6 PASS) before delivery.
- **Deterministic caches** — each stage caches under `.vproduce/cache/`; recordings are keyed by the timeline hash, slow mode, target fps and page signature; `--from <stage>` resumes. Editing the storyboard text never re-records the page unless the timeline actually changes.

## Pipeline

```
project.json + storyboard.json
        │
        ▼
 voice ──▶ timeline ──▶ preview ──▶ record ──▶ sound ──▶ compose ──▶ check
 (TTS)     (layout)     (framing)   (2× page)  (BGM/SFX)  (render +    (6 QA
                                                          encode)      gates)
```

| Stage | What it does | Cache key highlights |
|---|---|---|
| `voice` | Synthesises narration per line with `edge-tts` (retries, silence trim, EQ, loudnorm) | text / voice / rate / pitch |
| `timeline` | Lays out chapters, lines, steps and stage marks on one clock (beat-snapped for kinetic) | storyboard + voice durations |
| `preview` | Re-crops every camera target and checks callout placement on the live page (~1 min, no capture) | timeline hash + source signature |
| `record` | Drives the real page in headless Chromium, captures 2× JPEG frames + action log | timeline hash, slow, target fps, page signature |
| `sound` | Procedural BGM + SFX cues + mix (voice 0 dB, sidechain ducking, final loudnorm) | timeline + audio config |
| `compose` | Renders every frame (camera crop, cursor, badges, callouts, subtitles, stage scenes, kinetic body motion) in parallel workers, two-pass H.264 encode, SRT | frames + template + stage params |
| `check` | Six acceptance gates on the delivered MP4/SRT | — |

## Quick start

Prerequisites: Python 3.12, `ffmpeg`/`ffprobe` on `PATH`, network access for `edge-tts` synthesis, and a cached faster-whisper `base` model for `check.py` (`HF_HUB_OFFLINE=1`).

```bash
pip install edge-tts playwright numpy pillow faster-whisper
python -m playwright install chromium

# Chinese by default; add --lang en or --lang all only when requested
python scripts/build.py --project projects/muse-p0 --style kinetic
python scripts/check.py projects/muse-p0/out/muse-p0-kinetic-zh.mp4 --project projects/muse-p0
```

Scaffold a new project from [`templates/`](templates): copy `project.json` and `storyboard.json` into `<project>/`, optionally place the page and assets under `<project>/source/`, then:

```bash
python scripts/build.py --project <project> --validate-only
python scripts/preview.py --project <project>                              # framing / callout check only
python scripts/build.py --project <project> --style cinematic              # 30 fps, 10 MB, −14 LUFS
python scripts/build.py --project <project> --style kinetic --lang all     # zh + en, 60 fps when budget allows
python scripts/build.py --project <project> --style kinetic --from compose # re-render only (no re-record)
python scripts/build.py --project <project> --url https://example.com/app  # override the page for one run
```

## CLI reference

| Script | Purpose | Key flags |
|---|---|---|
| `scripts/build.py` | One command for the whole pipeline | `--project DIR` `--style classic\|cinematic\|kinetic` `--lang zh\|en\|all` `--fps 30\|60\|auto` `--slow auto\|N` `--from voice\|timeline\|record\|sound\|compose` `--validate-only` `--skip-preview` `--force-record` `--url/--page` |
| `scripts/preview.py` | Framing and callout preview without recording | `--project DIR` `--strict` |
| `scripts/compose.py` | Frame renderer + encode + SRT only | `--project DIR` |
| `scripts/check.py` | Acceptance QA on a delivered MP4 | `<mp4>` `--project DIR` `[--lang]` |
| `scripts/tools/encode_ab.py` | Dev tool: kinetic encode A/B calibration | see script help |

## Effect styles at a glance

| | `classic` | `cinematic` | `kinetic` |
|---|---|---|---|
| Intro / outro | logo fade, rising window, static end card | 3 s logo sting + `hook` headline, bookend logo | GSAP scene: drawn-in logo, flip/count keyword, glint sheen, counting subtitle |
| Chapter cards | — | — | 1.2 s beat-snapped card per chapter; number roll, flip cards, 3D window tilt, directional exit |
| Camera | 0.8 s ease-in-out pushes | same | 0.9 s `glide` in log-zoom + shutter-sampled motion blur |
| Body motion | cursor, callout, badges, subtitles | + elastic callout pop | + token-popped subtitles, callout fly-in, click zoom pulse, arc chapter wipe, before/after wipe on `restore` |
| Typography | Inter + Noto Sans SC | Inter + Noto Sans SC | Inter + Noto Sans SC |
| Video | 30 fps, ≤ 10 MB, −16 LUFS | 30 fps, ≤ 10 MB, −14 LUFS | 60 fps when the 20 MB budget allows (else 30), ≤ 20 MB, −14 LUFS, BT.709 |

All styles share the same recording, cursor, subtitle, theme, cache and QA machinery; classic and cinematic keep byte-identical behavior when not selected.

## Project workspace

```
<project>/
├── project.json      branding, page path/URL, theme, voices, QA and recording settings
├── storyboard.json   chapters, narration lines, page actions, camera moves, optional fx overrides
├── source/           optional: local page HTML + assets (logo, upload files)
├── .vproduce/cache/  per-stage intermediates (git-ignored)
└── out/              <slug>[-<style>]-<lang>.mp4 / .srt / contact-*.jpg (git-ignored)
```

## Repository layout

```
arcade-gen/
├── SKILL.md                  Claude Code skill definition and full authoring guide
├── scripts/
│   ├── build.py              voice → timeline → preview → record → sound → compose
│   ├── preview.py            framing / callout preview CLI
│   ├── compose.py            frame renderer + ffmpeg encode + SRT
│   ├── check.py              acceptance checks
│   └── vlib/                 config, storyboard, timeline, voice, record, camera, motion,
│                             render, stage, sound, srt, fx; stage.html / kinetic.html
│                             templates; vendor/gsap; bundled fonts (Inter, Noto Sans SC)
├── references/
│   ├── arcade-style.md       visual, motion, typography and audio spec
│   ├── storyboard.md         storyboard schema, actions, timing and authoring rules
│   └── operations.md         runbook, caches, QA, tuning, troubleshooting, case studies
├── templates/                starter project.json and storyboard.json
├── projects/                 example projects (muse, muse-p0, openalternative)
├── docs/superpowers/         design specs and implementation plans
└── tests/                    211 unit and browser tests (unittest)
```

## Acceptance gates (`check.py`)

| Gate | Target |
|---|---|
| Format | 1920×1080, expected fps (30, or 60 for a kinetic `auto` build whose bitrate budget reaches 1528 kbps), audio stream present |
| Size | ≤ `qa.max_mb` (10 MB default; 20 MB for kinetic) |
| Loudness | integrated within ±1 LU of `audio.lufs`; true peak ≤ −1.0 dBTP |
| Silence | no narration gap > 0.9 s inside narration spans; inter-line gaps ≤ 1.2 s (kinetic 3.0 s) |
| Transcript | faster-whisper similarity ≥ `qa.min_similarity` (default 0.85), no forbidden phrases |
| SRT | one entry per narration line, aligned within 0.02 s of the line start |

## Testing

```bash
python -m unittest discover -s tests -t .      # 211 tests, ~1 min (needs Playwright + the pip packages)
```

Covers the effect planner and validators, timeline/camera/sound maths, stage HTML rendering in Chromium (intro/outro/cards, kinetic scene effects), compose-layer rendering (styles, fonts, kinetic body motion), recorder error handling and the acceptance checker.

## Example projects

| Project | Page | Styles exercised |
|---|---|---|
| `projects/muse-p0` | live site (`https://muse.cloudproduct.top/`) | `classic`, `cinematic`, `kinetic` (zh, en) — full effect showcase |
| `projects/muse` | live site | `classic` |
| `projects/openalternative` | `https://openalternative.co/` | `classic` (remote URL, async hydration) |

Bundled sample output: `muse-p0-kinetic-zh.mp4` — 96.23 s, 60 fps, 20 MB, 6/6 PASS.

## Documentation

- [`SKILL.md`](SKILL.md) — skill entry point: workflow, `project.json` / storyboard authoring, quality rules.
- [`references/arcade-style.md`](references/arcade-style.md) — exact motion, typography, audio and style parameters.
- [`references/storyboard.md`](references/storyboard.md) — storyboard schema, actions, timing model and authoring guide.
- [`references/operations.md`](references/operations.md) — runbook, caching, tuning recipes, troubleshooting, case studies.

## Third-party notices

- **Inter** — Copyright The Inter Project Authors, SIL Open Font License 1.1 (`scripts/vlib/fonts/OFL.txt`).
- **Noto Sans SC** — Copyright Adobe (Source Han Sans / Noto Sans SC), SIL Open Font License 1.1 (`scripts/vlib/fonts/OFL-NotoSansSC.txt`).
- **GSAP 3.15.1** (gsap, CustomEase, DrawSVGPlugin) — vendored for local stage rendering only; GreenSock standard license, see `scripts/vlib/vendor/gsap/README.md`.
