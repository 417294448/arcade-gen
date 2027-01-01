# Storyboard schema and authoring guide

`storyboard.json` is the only place that defines chapters, narration, subtitles, page actions and camera moves. `scripts/vlib/storyboard.py` validates it; `scripts/build.py --validate-only` prints errors without running any stage.

## Structure

```json
{
  "chapters": [
    {
      "id": "feature",
      "badge": {"en": "Feature", "zh": "功能"},
      "callout": {"en": "One click", "zh": "一键完成"},
      "lines": [
        {"en": {"text": "One click opens the panel.", "tts": "One click opens the panel."},
         "zh": {"text": "一键打开面板。", "tts": "一键打开面板。"}}
      ],
      "steps": [
        {"line": 0, "delay": 0.3, "do": "click", "selector": "#demo-button"},
        {"line": 0, "delay": 0.4, "do": "camera", "selector": "#demo-panel", "scale": 1.6},
        {"line": -1, "delay": 0.0, "do": "camera", "selector": "full"}
      ]
    }
  ]
}
```

### Chapters

| Field | Meaning |
|---|---|
| `id` | Unique chapter id; also used in voice cache filenames (`voice/<id>-<index>.wav`) |
| `badge` | `{en, zh}` short chapter label shown next to `NN / total`; empty string for intro/outro. In the kinetic style a content chapter's `badge` is also its **chapter card title** (shown large with its `NN / TT` counter): keep it plain text and short — ~12 CJK chars / ~28 Latin chars at most (the card shrinks longer titles in 2 px steps down to 40 px to fit 1560 px) |
| `hook` | Cinematic and kinetic styles, intro chapter only, optional: `{en, zh}` one-line headline shown over the intro narration after the logo sting; wrap the keyword in `[...]` for the brand highlight sweep (e.g. `"选模型，[不再靠猜]。"`). In kinetic the highlighted keyword also gets an effect chosen automatically from its content (counting for integers, per-character card flips for a short keyword, otherwise plain; bar glint only as an explicit override; see [arcade-style.md](arcade-style.md#scene-effects-fx)) — override with `fx.keyword`. Auto-shrinks to fit; keep it under ~14 CJK chars / ~30 Latin chars |
| `fx` | Kinetic only, optional object overriding the automatic scene effects: intro chapter `{"keyword": "auto"\|"flap"\|"count"\|"glint"\|"rise"}`; content chapters `{"card": "auto"\|"flip-theme"\|"flip-lang"\|"plain"}`. Unknown keys or values fail validation. A forced `count` without an integer falls back to `rise`, a forced `flip-lang` without the other language's `badge` falls back to `plain` (one `[warning]` at compose). See [arcade-style.md → Scene effects](arcade-style.md#scene-effects-fx) |
| `callout` | `{en, zh}` short annotation pill shown after the first pointer action; empty to hide |
| `lines` | Non-empty array of narration lines (1–2 per content chapter recommended) |
| `steps` | Array of page/camera actions (may be empty) |

Ordering convention: **first chapter = intro**, **last chapter = outro**, middle chapters are content chapters and receive automatic badges `01 / N … N / N`. Intro/outro have minimum durations of 4 s / 6 s. In the cinematic and kinetic styles the intro's first line starts after a 3.0 s music-only logo sting and the outro ends 2.6 s after its last line on the bookend logo; kinetic additionally opens every content chapter with a 1.2 s chapter card and starts that chapter's first line 1.5 s after the chapter start. The classic style keeps the timings below unchanged.

### Lines

- `en` and `zh` objects are both required. Each has `text` (shown in subtitles and written to SRT) and optional `tts` (spoken text; defaults to `text`).
- Use `tts` whenever a brand, acronym or symbol should be pronounced differently from its written form:
  - `acme-app` → `Acme app` (English) / `Acme App` (Chinese)
  - `SVG` → `S V G` if the TTS reads it as a word; numbers, URLs, short product names likewise.
- Keep labels one line; write concise conversational sentences. Subtitles wrap automatically:
  - English: max 42 characters per row, breaks only at spaces (prefers breaks after `. , ? ! ; :`), max 2 rows.
  - Chinese: max 18 characters per row, prefers breaks after `，、。；：？！）》」`, never splits inside an ASCII word (e.g. `HTML`, `acme-app`), max 2 rows.
  - If a sentence cannot fit two rows the validator reports an error: shorten it or split into two lines.

### Steps

Each step has:

- `do`: action name.
- `line`: index in the chapter's `lines`, or `-1` (means "after the last line ends").
- `delay`: seconds relative to the anchor (line start for `line >= 0`, last line end for `line == -1`).

| `do` | Extra fields | Behavior |
|---|---|---|
| `move` | `selector` | Move the real mouse to the element center; logs cursor point (no click) |
| `click` | `selector` | Move and click at the element center; logs point; draws cursor ring and click sound |
| `upload` | `selector`, `file` | Click the control and supply `file` (relative to project directory) via the file chooser |
| `type` | `text` | Type text into the focused element; per-key delay 45 ms × slow |
| `key` | `key` | Press a key (e.g. `Escape`, `Enter`) |
| `scroll` | `selector` | Resolve the element (must exist and be visible) and smooth-scroll so it sits 72 px below the viewport top (sticky header elements scroll to 0); 0.7 s × slow; no cursor point is logged, so the drawn cursor stays where it was |
| `camera` | `selector`, optional `scale` | Animate camera to the element box at `scale` (or auto 1.0–2.0); `selector: "full"` returns to overview. The move itself is rendered in post (0.8 s ease-in-out; kinetic: 0.9 s `glide` with log-space zoom and motion blur while moving) |
| `restore` | `selector` | Click the element via JavaScript (`el.click()`) with no cursor, click sound or hover animation; used to reset state at chapter end |
| `wait` | — | No-op placeholder; accepted by the validator, does not interact with the page |

Notes:

- `click`, `upload`, `move`, `camera`, `scroll` require a visible `selector`, and `restore` requires the selector to exist (its target may be hidden); a missing/invisible element aborts recording with `RecordError` and a saved `error.png`. `upload.file` is resolved relative to the project directory for both local and URL sources.
- When the source is an `http(s)` URL, ensure the server is running and the page is fully loaded before the clock starts; raise `record.wait_until` to `networkidle` and/or increase `record.settle_ms` for client-side rendered pages.
- Steps are sorted globally by time before execution, so declaration order across `line` anchors does not matter, but keeping them in chronological order is easier to read.
- Recording is against the real page only. Avoid steps that depend on network or on nondeterministic data; pre-set page state in the HTML or reset it before recording.
- Hover styling follows the real mouse position, so the recorded hover state matches the post-drawn cursor.

## Timing model

Constants in `scripts/vlib/timeline.py`:

| Constant | Value | Meaning |
|---|---|---|
| `LEAD_IN` | 0.5 s | Chapter start → first narration line |
| `GAP` | 0.4 s | Gap between narration lines |
| `TAIL` | 0.6 s | Last line end → natural chapter end (room for `restore` steps) |
| `STEP_PAD` | 0.4 s | A chapter cannot end sooner than this after its last step |
| `INTRO_MIN` | 4.0 s | Minimum intro chapter duration |
| `OUTRO_MIN` | 6.0 s | Minimum outro chapter duration |
| `INTRO_STING` (cinematic, kinetic) | 3.0 s | Intro start → first narration line (music-only logo sting) |
| `LOGO_LOCK` (cinematic, kinetic) | 1.1 s | Logo reveal completes (hit lands here; cinematic riser ends here) |
| `RISE` (cinematic, kinetic) | 0.9 s | Browser window rises over the last 0.9 s of the intro |
| `OUTRO_LOGO` (cinematic, kinetic) | 2.6 s | Last outro line end → video end (bookend logo hold) |
| `BEAT` (kinetic) | 0.6 s | 100 BPM beat (same grid as the BGM pulse); every content chapter start is rounded **up** to the next beat, stretching the previous chapter to it |
| `CARD` (kinetic) | 1.2 s | Chapter card duration at the start of each content chapter (window shrinks to 0.88 and drops 70 px while it plays) |
| `CARD_LEAD` (kinetic) | 1.5 s | Content chapter start → first narration line (0.3 s after the card has left) |
| `MAX_GAP` (kinetic) | 3.0 s | Longest non-narration silence `check.py` tolerates (classic/cinematic: 1.2 s) — covers the 1.2 s card + 1.5 s lead (plus tail and beat snap, ≤ 2.7 s when the chapter's last step ends within the standard 0.6 s tail; a long trailing `line: -1` delay stretches the tail further) |

For each language, narration audio durations are computed first; then chapter spans and step times are laid out on one clock. Therefore English and Chinese chapters have different durations and each language is **recorded separately** so actions always align with their own narration. A sentence line's subtitle span starts at its computed `start` and ends at `start + audio duration`; `check.py` verifies this against the SRT.

## Authoring a compelling demo

1. **Pick one user-visible story per chapter** (6–12 chapters, ~5–9 s each; target ~70–100 s). Intro names the product; outro restates value + repo URL. Middle chapters show one feature each with real interaction.
2. **Narration**: 1–2 short sentences per chapter, present tense, conversational. Mention the product name in the intro and outro. Put the action verb near the start of the sentence because actions are anchored to sentence starts.
3. **Action timing**: start the main click/upload 0.3–0.6 s after the line starts; open with a `camera` push-in 0–0.4 s after the line starts or immediately, and return to `full` at `line: -1`. Avoid actions on a sentence's last 0.3 s.
4. **Camera**:
   - Focus on one selector per shot; explicit `scale` 1.2–2.0 (2.0 keeps text sharp because source frames are 2×).
   - Keep target centers in the upper ~2/3 of the page; the renderer nudges the camera if the cursor is pushed into the subtitle band.
   - Don't move the camera in the middle of a sentence without a clear reason; end every chapter wide (`selector: "full"`).
5. **State restoration**:
   - Each chapter demonstrates a toggle or mode, then resets it at `line: -1` (`restore` or inverse click) before the next chapter starts. This keeps later chapters predictable.
   - Deliberately persistent state (e.g. edited label, uploaded logo, signature) should stay and be referenced by later narration ("edits included", "carries your name") and the outro.
   - When state must be restored, budget ~0.1–0.3 s between restore actions and keep them inside the chapter tail (recording extends the chapter automatically if needed via `STEP_PAD`).
6. **Callouts**: short 2–4 word phrases near the first pointer action (`Light ↔ Dark`, `Night mode`, `One click`). Keep one per chapter; leave empty for intro/outro.
7. **Speed and rhythm**: each chapter starts its first line 0.5 s after the chapter boundary; after the last line there is 0.6 s tail. If a feature feels rushed, add a short second line rather than stretching a single long line (subtitle cost). In the kinetic style content chapters open on a beat with a 1.2 s chapter card built from `badge`, and the first line starts 1.5 s after the chapter start — steps anchored to `line: 0` fire from there, and the 1.2 s card is silent (the beat-snapped boundary plus 3.0 s `MAX_GAP` keeps that legal). Keep content `badge` strings short and plain so they read as card titles. Switching chapters (callout or selector mentions theme/dark/light/lang/locale/i18n/mode/toggle/switch) flip in automatically; add `fx` on the chapter only when the automatic pick is wrong.

## Recorder mechanics and caching

- `record.py` drives headless Chromium at 1600×900 CSS px, `deviceScaleFactor: 2`. It opens the page from a local path (`file://` URI) or an `http(s)://` URL specified by `project.json → page` or `--url` / `--page`. Navigation uses Playwright `wait_until` (config `record.wait_until`: `load` default, `domcontentloaded`, `networkidle`, `commit`), timeout `record.timeout_ms` (default 30 s), then waits `record.settle_ms` (default 1.5 s) for fonts/first paint before starting the slowed clock. HTTP status ≥ 400 or navigation failures raise `RecordError` with the target address.
- CSS animations are slowed through CDP `Animation.setPlaybackRate(1/slow)`. DOM action timing, typing and scrolling are stretched by the same factor, and `scroll` and `type` steps **grab frames continuously while they animate the page** (every style), so scrolling and typing do not jump between sparse frames. `--slow` defaults to `auto` (measures capture rate and targets ≥ ~34 fps effective for a 30 fps output — e.g. 5.0 at ~7 fps capture with 2× frames — or ≥ ~64 fps for a 60 fps output such as a kinetic `auto` build, clamped to the 10.0 cap); pass `--slow 10` for heavy/animated pages or when capture fps is low, since effective fps ≈ real capture fps × slow must stay ≥ 30.
- Frames come from CDP `Page.captureScreenshot` with a 2× clip of the current viewport (3200×1800) and are saved as JPEG (quality 90) with video timestamps; `actions.json` records every pointer/camera event with point/box in page CSS pixels.
- Both languages reuse the same page and action list but are recorded separately against each language's timeline. A cached recording is reused only when `record.meta.json` matches the timeline hash, `slow` mode/factor, the capture target fps (`target_fps`: 34 or 64) and the source signature (URL, or local path plus mtime/size) and the last frame reaches the end of the timeline. Use `--from record` or `--force-record` after remote URL content changes that leave the timeline unchanged.
- `--from timeline|record|sound|compose` resumes at a stage; missing upstream caches produce a clear error telling you which earlier stage to run.

## Example

Complete, validated bilingual storyboards live in [projects/muse/storyboard.json](../projects/muse/storyboard.json) (11 chapters) and [projects/openalternative/storyboard.json](../projects/openalternative/storyboard.json). They demonstrate:

- real click/scroll/key/camera/restore steps;
- per-chapter state reset so later chapters stay predictable;
- camera push-ins with explicit scales and return-to-full per chapter;
- `tts` overrides where the written text needs a different spoken form.
