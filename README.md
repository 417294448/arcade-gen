<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/arcadegen-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/arcadegen-logo-light.svg">
    <img src="assets/arcadegen-logo-light.svg" alt="ArcadeGen" width="440">
  </picture>
</p>

<p align="center"><b>From a real web page to a broadcast-ready 1080p product demo video — with narration, motion graphics and automated QA.</b></p>

<p align="center">
  <a href="https://agentskills.io/specification"><img alt="Agent Skills spec" src="https://img.shields.io/badge/Agent%20Skills-spec-6D5EF6"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&amp;logoColor=white">
  <img alt="212 tests passing" src="https://img.shields.io/badge/tests-212%20passing-3FA34D">
  <a href="https://github.com/417294448/arcade-gen/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/417294448/arcade-gen"></a>
  <a href="https://github.com/417294448/arcade-gen/actions/workflows/release.yml"><img alt="Release workflow" src="https://github.com/417294448/arcade-gen/actions/workflows/release.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2F6FEB"></a>
</p>

<p align="center">English · <a href="README.zh-CN.md">简体中文</a></p>

---

ArcadeGen is an automated production pipeline for **Arcade-style product demo videos**. Point it at a single-page web app — a local HTML file or an `http(s)` URL — and it delivers a 1920×1080 MP4 with SRT subtitles: it drives the real page in headless Chromium, captures true 2× frames, then composites the synthetic cursor, camera moves, callouts, subtitles, chapter cards and motion-graphics scenes in post. The page is never mocked: clicks, scrolls, typing and uploads all happen on the live DOM.

It ships as an open [Agent Skill](https://agentskills.io/specification) ([`SKILL.md`](SKILL.md)) with a root [`AGENTS.md`](AGENTS.md), and every stage is a plain Python CLI — so it runs from Claude Code, Codex, Gemini CLI, GitHub Copilot, Cursor, or any harness that can run a shell command.

## Table of contents

- [Demo video](#demo-video)
- [Highlights](#highlights)
- [How it works](#how-it-works)
- [Getting started](#getting-started)
- [Use it from your coding agent](#use-it-from-your-coding-agent)
- [CLI reference](#cli-reference)
- [Effect styles](#effect-styles)
- [Project workspace](#project-workspace)
- [Acceptance gates](#acceptance-gates)
- [Example projects](#example-projects)
- [Repository layout](#repository-layout)
- [Testing](#testing)
- [Releases](#releases)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)
- [Third-party notices](#third-party-notices)

## Demo video

The sample output built from [`projects/muse`](#example-projects) — a kinetic-style English demo for the *LLM Selection & Scenario Guide* site:

<p align="center">
  <a href="https://www.youtube.com/watch?v=im2-iJidvGY"><img src="https://img.youtube.com/vi/im2-iJidvGY/maxresdefault.jpg" alt="Watch the ArcadeGen demo video on YouTube" width="720"></a>
</p>

<p align="center"><a href="https://www.youtube.com/watch?v=im2-iJidvGY">Watch on YouTube</a></p>

## Highlights

- **Real-page capture, no faking** — 1600×900 CSS viewport at `deviceScaleFactor: 2` (3200×1800 captures); CSS animations, typing and scrolling are time-stretched together by an auto-calibrated `--slow` factor, so the recording clock always matches real video time.
- **Three selectable effect styles** — `classic`, `cinematic` and `kinetic`; see [Effect styles](#effect-styles).
- **Content-aware kinetic motion** — planned by `vlib/fx.py` from the storyboard content, never hard-coded into it:
  - intro/outro keywords: per-character **card flip** for short words, **counting** for integers;
  - chapter cards: previous→current **number roll**, **flip-theme / flip-lang** cards for switch chapters, 3D-tilted window during the card, directional exit;
  - body: logo **sheen** and highlight-bar glint, subtitles that pop in token by token, callouts that fly in, click **zoom pulse**, **arc wipe** chapter transitions, **before/after wipe** on `restore` actions.
- **Identical typography on every OS** — Inter (SemiBold/Bold) for English and numerals, Noto Sans SC (variable) for Chinese; both bundled under the SIL OFL.
- **Audio built in** — per-sentence `edge-tts` narration (Chinese by default, English on request), procedural 100 BPM music with sidechain ducking, procedural SFX (click / pop / hit / whoosh / riser / shimmer), two-pass loudness normalization to the style target.
- **Automated acceptance QA** — `check.py` gates format, size, loudness, silence, transcript similarity and SRT alignment (6/6 PASS) before delivery.
- **Deterministic, resumable caches** — every stage caches under `.vproduce/cache/`; recordings are keyed by timeline hash, slow mode, target frame rate and page signature, and `--from <stage>` resumes. Editing narration text never re-records the page unless the timeline actually changes.
- **Agent-native** — a spec-compliant skill folder plus `AGENTS.md`, with no vendor lock-in.

## How it works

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
| `voice` | Synthesizes narration per line with `edge-tts` (retries, silence trim, EQ, loudnorm) | text / voice / rate / pitch |
| `timeline` | Lays out chapters, lines, steps and stage marks on one clock (beat-snapped for kinetic) | storyboard + voice durations |
| `preview` | Re-crops every camera target and checks callout placement on the live page (~1 min, no capture) | timeline hash + source signature |
| `record` | Drives the real page in headless Chromium, captures 2× JPEG frames + action log | timeline hash, slow, target fps, page signature |
| `sound` | Procedural BGM + SFX cues + mix (voice 0 dB, sidechain ducking, final loudnorm) | timeline + audio config |
| `compose` | Renders every frame (camera crop, cursor, badges, callouts, subtitles, stage scenes, kinetic body motion) in parallel workers, two-pass H.264 encode, SRT | frames + template + stage params |
| `check` | Six acceptance gates on the delivered MP4/SRT | — |

## Getting started

### Requirements

| Requirement | Notes |
|---|---|
| Python 3.12 | with `edge-tts`, `playwright`, `numpy`, `pillow`, `faster-whisper` |
| Playwright Chromium | `python -m playwright install chromium` |
| `ffmpeg` / `ffprobe` | on `PATH` |
| Network access | for `edge-tts` narration and for remote pages |
| faster-whisper `base` model | only for `check.py`, which runs offline (`HF_HUB_OFFLINE=1`); it must already be cached |
| OS | any platform that runs the above (developed and tested on Windows; the scripts have no OS-specific code paths) |

### Install

```bash
git clone https://github.com/417294448/arcade-gen.git
cd arcade-gen
pip install edge-tts playwright numpy pillow faster-whisper
python -m playwright install chromium
```

Prefer a snapshot? Install from the latest Release package: download `arcade-gen-vX.Y.Z.zip` from [Releases](https://github.com/417294448/arcade-gen/releases/latest) (current: [arcade-gen-v0.1.0.zip](https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip)), unzip it, and run the same `pip install` and Playwright commands inside the unpacked `arcade-gen-<tag>/` directory — it contains the same tracked files as the repository.

Or let your coding agent install it for you — paste this prompt:

```text
Install arcade-gen for me by reading https://raw.githubusercontent.com/417294448/arcade-gen/main/llms.txt
```

### Build your first video

```bash
# Chinese narration by default; add --lang en or --lang all only when you need English
python scripts/build.py --project projects/muse --style kinetic
python scripts/check.py projects/muse/out/muse-kinetic-zh.mp4 --project projects/muse
```

`projects/muse` records the live site `https://muse.cloudproduct.top/` — 12 chapters, 19 narration lines, 50 real page actions, with both Chinese and English narration (79 s; add `--lang en` for the English cut). A from-scratch kinetic build takes ~20 min, dominated by recording. Review `out/contact-*.jpg` (one frame every 6 s) before delivering.

### Create your own project

Scaffold from [`templates/`](templates): copy `project.json` and `storyboard.json` into `<project>/`, optionally place the page and its assets under `<project>/source/`, then:

```bash
python scripts/build.py --project <project> --validate-only
python scripts/preview.py --project <project>                              # framing / callout check only
python scripts/build.py --project <project> --style cinematic              # 30 fps, 10 MB, −14 LUFS
python scripts/build.py --project <project> --style kinetic --lang all     # zh + en, 60 fps when the budget allows
python scripts/build.py --project <project> --style kinetic --from compose # re-render only (no re-record)
python scripts/build.py --project <project> --url https://example.com/app  # override the page for one run
```

## Use it from your coding agent

ArcadeGen follows the open [Agent Skills specification](https://agentskills.io/specification): `SKILL.md` uses only spec frontmatter fields, and `scripts/`, `references/` and `assets/` are the spec's optional directories. Install the repository as a directory named **`arcadegen`** — the spec requires the folder name to match the skill `name`.

```bash
# user-wide, for every client that reads ~/.agents/skills
git clone https://github.com/417294448/arcade-gen.git ~/.agents/skills/arcadegen
# or per repository
git clone https://github.com/417294448/arcade-gen.git .agents/skills/arcadegen
```

| Client | Project scope | User scope |
|---|---|---|
| Claude Code | `.claude/skills/arcadegen/` | `~/.claude/skills/arcadegen/` |
| OpenAI Codex | `.agents/skills/arcadegen/` | `~/.agents/skills/arcadegen/` |
| Gemini CLI | `.gemini/skills/arcadegen/`, `.agents/skills/arcadegen/` | `~/.gemini/skills/arcadegen/`, `~/.agents/skills/arcadegen/` |
| VS Code / GitHub Copilot | `.github/skills/arcadegen/`, `.claude/skills/arcadegen/`, `.agents/skills/arcadegen/` | `~/.copilot/skills/arcadegen/`, `~/.claude/skills/arcadegen/`, `~/.agents/skills/arcadegen/` |
| Cursor | `.cursor/skills/arcadegen/`, `.claude/skills/arcadegen/` | `~/.cursor/skills/arcadegen/`, `~/.claude/skills/arcadegen/` |
| OpenCode | `.opencode/skills/arcadegen/`, `.claude/skills/arcadegen/`, `.agents/skills/arcadegen/` | `~/.config/opencode/skills/arcadegen/`, `~/.claude/skills/arcadegen/`, `~/.agents/skills/arcadegen/` |

Ask for a demo video and the agent activates the skill on its own, or invoke it explicitly (`/arcadegen` in Claude Code, `/skills` in Codex and Gemini CLI). Other clients that implement the format are listed at [agentskills.io/clients](https://agentskills.io/clients).

Harnesses without skill support can work in this repository as-is: [`AGENTS.md`](AGENTS.md) explains the pipeline, and every stage is a plain CLI that runs from any working directory.

## CLI reference

| Script | Purpose | Key flags |
|---|---|---|
| `scripts/build.py` | Whole pipeline in one command | `--project DIR` `--style classic\|cinematic\|kinetic` `--lang zh\|en\|all` `--fps 30\|60\|auto` `--slow auto\|N` `--from voice\|timeline\|record\|sound\|compose` `--validate-only` `--skip-preview` `--force-record` `--url/--page` |
| `scripts/preview.py` | Framing and callout preview without recording | `--project DIR` `--lang zh\|en` `--style` `--url/--page` `--strict` |
| `scripts/compose.py` | Frame render + encode + SRT only | `<lang> <cache> <out.mp4> <out.srt>` `--project DIR` `--style` |
| `scripts/check.py` | Acceptance QA on a delivered MP4 | `<mp4>` `--project DIR` `--lang zh\|en` `--style` |
| `scripts/tools/encode_ab.py` | Dev tool: kinetic encode A/B calibration | see `--help` |

## Effect styles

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

Every `project.json` key is documented in [SKILL.md → Write `project.json`](SKILL.md#2-write-projectjson); the storyboard schema lives in [`references/storyboard.md`](references/storyboard.md).

## Acceptance gates

`check.py` must report 6/6 PASS before delivery.

| Gate | Target |
|---|---|
| Format | 1920×1080, expected fps (30, or 60 for a kinetic `auto` build whose bitrate budget reaches 1528 kbps), audio stream present |
| Size | ≤ `qa.max_mb` (10 MB default; 20 MB for kinetic) |
| Loudness | integrated within ±1 LU of `audio.lufs`; true peak ≤ −1.0 dBTP |
| Silence | no narration gap > 0.9 s inside narration spans; inter-line gaps ≤ 1.2 s (kinetic 3.0 s) |
| Transcript | faster-whisper similarity ≥ `qa.min_similarity` (default 0.85), no forbidden phrases |
| SRT | one entry per narration line, aligned within 0.02 s of the line start |

## Example projects

| Project | Page | Styles exercised |
|---|---|---|
| `projects/muse` | live site (`https://muse.cloudproduct.top/`) | `kinetic` (zh, en) — full effect showcase |
| `projects/openalternative` | `https://openalternative.co/` | `classic` (remote URL, async hydration) |

Reference build of `projects/muse` (kinetic, en): 79.4 s, 1920×1080 @ 60 fps, 20.1 MB, 6/6 gates PASS. Renders and caches are git-ignored, so build it yourself with the command above. Watch the reference cut on [YouTube](https://www.youtube.com/watch?v=im2-iJidvGY).

## Repository layout

```
arcade-gen/
├── SKILL.md                  Agent Skill definition and full authoring guide
├── AGENTS.md                 instructions for harnesses that read AGENTS.md
├── LICENSE                   MIT
├── llms.txt                  one-prompt install instructions for coding agents
├── assets/                   logo (dark and light SVG)
├── .github/workflows/
│   └── release.yml           v* tag → zip + sha256 + GitHub Release
├── scripts/
│   ├── build.py              voice → timeline → preview → record → sound → compose
│   ├── preview.py            framing / callout preview CLI
│   ├── compose.py            frame renderer + ffmpeg encode + SRT
│   ├── check.py              acceptance checks
│   ├── tools/encode_ab.py    dev-only kinetic encode calibration
│   └── vlib/                 config, storyboard, timeline, voice, record, camera, motion,
│                             render, stage, sound, srt, fx, preview, framing, budget;
│                             stage.html / kinetic.html templates; vendor/gsap;
│                             bundled fonts (Inter, Noto Sans SC)
├── references/
│   ├── arcade-style.md       visual, motion, typography and audio spec
│   ├── storyboard.md         storyboard schema, actions, timing and authoring rules
│   └── operations.md         runbook, caches, QA, tuning, troubleshooting, case studies
├── templates/                starter project.json and storyboard.json
├── projects/                 example projects (muse, openalternative)
├── docs/superpowers/         design specs and implementation plans
└── tests/                    212 unit and browser tests (unittest)
```

## Testing

```bash
python -m unittest discover -s tests -t .      # 212 tests, ~1 min (needs Playwright and the pip packages)
```

Covers the effect planner and validators, timeline/camera/sound math, stage HTML rendering in Chromium (intro/outro/cards, kinetic scene effects), compose-layer rendering (styles, fonts, kinetic body motion), recorder error handling and the acceptance checker.

## Releases

Published packages live on the [Releases](https://github.com/417294448/arcade-gen/releases) page; the [latest release](https://github.com/417294448/arcade-gen/releases/latest) always points to the newest version. Each release attaches:

- `arcade-gen-<tag>.zip` — the full source tree at that tag (tracked files only, no `.git`), unpacked under `arcade-gen-<tag>/`;
- `arcade-gen-<tag>.zip.sha256` — SHA-256 checksum of the zip.

**Current release — [`v0.1.0`](https://github.com/417294448/arcade-gen/releases/tag/v0.1.0):**

- Package: https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip (11.4 MB / 11,988,377 bytes)
- Checksum: https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip.sha256

Download and verify from the command line:

```bash
curl -L -O https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip
curl -L -O https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip.sha256
sha256sum -c arcade-gen-v0.1.0.zip.sha256      # macOS: shasum -a 256 -c arcade-gen-v0.1.0.zip.sha256
```

Releases are automated by [`.github/workflows/release.yml`](.github/workflows/release.yml): pushing a `v*` tag packages the tree with `git archive` and publishes a GitHub Release with generated notes.

```bash
git tag v0.2.0
git push origin v0.2.0
```

## Documentation

- [`SKILL.md`](SKILL.md) — skill entry point: workflow, `project.json` / storyboard authoring, quality rules.
- [`references/arcade-style.md`](references/arcade-style.md) — exact motion, typography, audio and style parameters.
- [`references/storyboard.md`](references/storyboard.md) — storyboard schema, actions, timing model and authoring guide.
- [`references/operations.md`](references/operations.md) — runbook, caching, tuning recipes, troubleshooting, case studies.
- [`AGENTS.md`](AGENTS.md) — condensed instructions for coding agents.

## Contributing

Issues and pull requests are welcome. The repository is public, so anyone can fork it and open a PR against `main` (or `develop`).

1. Fork the repository and create a branch from `main` (or `develop`).
2. Keep changes focused and follow the Conventional Commits style used in the history (`feat:`, `fix:`, `docs:`, `ci:`).
3. Run the test suite before opening a PR: `python -m unittest discover -s tests -t .`
4. Never commit `.vproduce/`, `out/` or cache frames — they are git-ignored.

`main` and `develop` are protected against force-pushes and deletion. PRs can be merged with a merge commit, squash or rebase; auto-merge and update-branch are enabled. Releases are cut from `main` by pushing a `v*` tag — see [Releases](#releases).

## License

Released under the [MIT License](LICENSE).

## Third-party notices

Bundled assets keep their own licenses:

- **Inter** — Copyright The Inter Project Authors, SIL Open Font License 1.1 (`scripts/vlib/fonts/OFL.txt`).
- **Noto Sans SC** — Copyright Adobe (Source Han Sans / Noto Sans SC), SIL Open Font License 1.1 (`scripts/vlib/fonts/OFL-NotoSansSC.txt`).
- **GSAP 3.15.1** (gsap, CustomEase, DrawSVGPlugin) — vendored for local stage rendering only; GreenSock standard license, see `scripts/vlib/vendor/gsap/README.md`.
