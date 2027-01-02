# AGENTS.md

ArcadeGen turns a real single-page web app (a local HTML file or an `http(s)` URL) into a 1920×1080
Arcade-style product demo video with narration, motion graphics and automated QA. Every stage is a plain
Python CLI, so any agent that can run a shell command can drive it. This file is the entry point for
harnesses that read `AGENTS.md`; skill-aware clients load [`SKILL.md`](SKILL.md) instead.

## Read before acting

- [`SKILL.md`](SKILL.md) — the full workflow: project setup, `project.json` keys, storyboard rules, quality rules.
- [`references/storyboard.md`](references/storyboard.md) — storyboard schema, actions, timing model, authoring rules.
- [`references/arcade-style.md`](references/arcade-style.md) — motion, typography, audio and style parameters.
- [`references/operations.md`](references/operations.md) — runbook, caches, QA, tuning, troubleshooting.

## Requirements

Python 3.12 with `edge-tts`, `playwright`, `numpy`, `pillow`, `faster-whisper`; Playwright Chromium
(`python -m playwright install chromium`); `ffmpeg` and `ffprobe` on `PATH`; network access for `edge-tts`
narration and for remote pages; a cached faster-whisper `base` model for `check.py` (it runs offline).

## Commands

Scripts resolve their own paths, so they work from any working directory. `<repo>` is this repository,
`<project>` a project directory containing `project.json` and `storyboard.json`.

```bash
python <repo>/scripts/build.py --project <project> --validate-only            # cheap: config + storyboard + page
python <repo>/scripts/preview.py --project <project>                          # camera framing / callouts, no capture
python <repo>/scripts/build.py --project <project> --style kinetic             # voice → timeline → preview → record → sound → compose
python <repo>/scripts/build.py --project <project> --from compose              # resume from a stage
python <repo>/scripts/check.py <project>/out/<name>.mp4 --project <project>    # six acceptance gates
python -m unittest discover -s tests -t .                                      # 212 tests, run from <repo>
```

## Project layout

```
<project>/
├── project.json      branding, page path/URL, theme, voices, QA and recording settings
├── storyboard.json   chapters, narration lines, page actions, camera moves
├── source/           optional: local page HTML + assets (logo, upload files)
├── .vproduce/        per-stage caches and previews (git-ignored)
└── out/              <slug>[-<style>]-<lang>.mp4 / .srt / contact-*.jpg (git-ignored)
```

## Rules

- Validate first (`--validate-only`), then `preview.py`, then build; a build takes minutes, a preview about one.
- Never mock the page: clicks, scrolls, typing and uploads happen on the live DOM; no injected demo CSS/JS.
- Chinese narration is the default; add `--lang en` or `--lang all` only when the user asks for it.
- Restore page state at the end of every chapter (`restore` or the inverse `click`) and return the camera to `full`.
- Do not commit `.vproduce/`, `out/` or cache frames; do not edit `scripts/vlib/fonts/` or `scripts/vlib/vendor/`.
- After a build, report the output paths, durations, sizes and the `check.py` results.
