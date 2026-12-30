# Arcade-style visual, motion and audio spec

This is the exact spec implemented by `scripts/vlib/render.py`, `camera.py`, `sound.py` and `compose.py`. Project-specific branding comes from `project.json`; the remaining values are code constants.

## Output and encoding

| Item | Value |
|---|---|
| Output size / fps | 1920×1080, 30 fps |
| Video codec | H.264 (`libx264`, preset `slow`, profile `high`, `yuv420p`) |
| Quality | CRF 26 start; if file > `qa.max_mb` (default 10 MB), re-encode at CRF 28, 30, 32 |
| Audio codec | AAC 160 kbps, 48 kHz stereo, `-movflags +faststart`, `-shortest` |
| Source frames | Page rendered at 1600×900 CSS pixels, `deviceScaleFactor: 2` → 3200×1800 JPEG (quality 90) |
| Capture clock | Whole page and actions run `slow` times slower (`--slow auto` calibrates to ≥ ~34 effective fps; on a ~7 fps page it picks 5.0) so actions and CSS animations land on the real timeline while still yielding smooth effective fps (typically ~35–40 fps; pin `--slow 10` when capture is slow) |
| Subtitles | Burned into frames + matching `.srt` |
| Contact sheet | `contact-<lang>.jpg`: one frame every 6 s, 4 columns, 480 px wide thumbnails, JPEG quality 88 |

## Stage composition

- **Backdrop**: oversized vertical gradient (`background.top` → `background.bottom`, default `#0B0B1A` → `#1A1440`) with two soft radial brand-color glows (roughly 520–600 px radius, blurred). Each frame crops a slowly drifting window: `x = 80 + 60·sin(t/9)`, `y = 60 + 45·cos(t/11)`.
- **Browser window**: width 1652 px (~86% of frame), title bar 36 px (`#F3F4F8`), three traffic-light dots, centered mono `window_title` (default `output.html`), white content area, corner radius 16 px, soft shadow (blur 40, alpha 0.45). Centered in the 1920×1080 frame.
- **Source content**: the page frame is camera-cropped and scaled into the window content area (1652×929) with BICUBIC resampling from the 2× source frame (`SRC_SCALE = 2`).
- **Chapter badge**: for middle chapters (all except first and last), left side of the title bar shows `NN / TOTAL` in brand color plus `badge[lang]`; slides in over 0.4 s from 30 px left.
- **Callout**: pill near the first pointer action of the chapter (brand fill, white text, radius half height, 24 px text); delayed 0.3 s, fades/slides in 0.35 s, rise 12 px, then fades out over 0.25 s ending 0.4 s before chapter end; flips side if it would overflow the right edge or top bar.
- **Synthetic cursor**: white arrow with dark outline and soft shadow, height ~28 px; drawn in post at recorded page point transformed through the camera. Rests at page (1300, 760) until its first move; motion follows a quadratic Bézier arc that bows upward by 12% of the travel distance and starts 0.55 s before each pointer action. On `click`/`upload`, a brand-colored ring expands over 0.35 s and the cursor compresses slightly (scale factor `0.85 + 0.15·cameraScale`, times `1 − 0.08·press`).
- **Intro** (first chapter, minimum 4 s): logo fades/scales in over 0.8 s, holds until 1.6 s, fades out by 3.2 s while the browser window rises 120 px and fades in by 3.2 s. If no logo is configured, the window still rises.
- **Outro** (last chapter, minimum 6 s): when the first outro narration line ends, the window fades out over 0.6 s and scales to 0.92 while the end card fades in: half-size logo, `end_card[lang].title` (76 px), `.subtitle` (28 px), and a brand pill with `repo` when set.
- **Subtitle bar**: bottom-centered, 64 px above the bottom edge; dark plate `rgba(10, 10, 24, 190)` with 14 px radius, 56 px total horizontal padding (28 px per side) plus 30 px total vertical padding; white glyphs. English font size 40 px (UI semibold), Chinese 42 px (bold CJK), 0.3·size line gap. Fade in/out 0.12 s; each line appears 0.1 s before its narration starts. A camera adjustment lifts the camera when the cursor target would fall below page y = 860 while zoomed (`scale > 1.0`), keeping actions above the subtitle band.

## Camera

| Constant | Value |
|---|---|
| Page coordinate space | 1600×900 CSS pixels |
| Scale range | 1.0–2.0 |
| Transition | 0.8 s ease-in-out (`u²(3−2u)`) |
| Default target scale | `min(2.0, 0.6·1600 / boxW, 0.6·900 / boxH)`, clamped to [1.0, 2.0]; explicit `scale` on a `camera` step overrides |
| Clamp | Camera center is kept inside the frame so the visible crop never leaves the page |
| `selector: "full"` | Returns to center `(800, 450)` at scale 1.0 |

A new `camera` key interrupts an in-progress move at its current interpolated position (no jump). Camera targets are recorded from the real element bounding box at action time.

## Audio

- **Narration**: edge-tts, one call per sentence (uncached lines synthesised concurrently, `TTS_WORKERS = 5`); default voices `en-US-AndrewMultilingualNeural` (en) and `zh-CN-YunyangNeural` (zh); default `rate=-4%`, `pitch=-2Hz` (override in `project.json → voice`). Failures retry 3 times; audio < 1024 bytes is rejected. Per-sentence ffmpeg filter: trim leading/trailing silence below −45 dB, high-pass 70 Hz, +2 dB at 120 Hz, −2.5 dB at 250 Hz, compressor (threshold −20 dB, ratio 2.5, attack 8 ms, release 120 ms), loudnorm `I=-16:TP=-1.5:LRA=7`, 48 kHz mono. Cache hash covers text/tts, voice, rate, pitch and the filter chain.
- **BGM**: procedural numpy track, 48 kHz stereo, 100 BPM, four-chord pad progression (Am–F–C–G), soft 55 Hz pulse, intro low-pass opening over 3.2 s, 3 s fade-out, peak −6 dBFS. Generated to `.vproduce/cache/<lang>/audio/bgm.wav`; drop a licensed 48 kHz stereo WAV at the same path to replace it.
- **SFX**: procedural click (short 2.2 kHz tick), transition whoosh (0.6 s filtered noise sweep) and intro hit (low 55 Hz thump + transient), peak −6 dBFS.
- **Mix**: voice 0 dB; BGM −20 dB with sidechain ducking from voice; click −14 dB on click actions; whoosh −12 dB 0.25 s before each chapter after the intro; intro hit −8 dB at 1.6 s. Final `loudnorm=I=-16:TP=-2.0:LRA=7` at 48 kHz 16-bit.

## Acceptance thresholds (`check.py`)

| Check | Target |
|---|---|
| Format | 1920×1080, fps within 0.05 of 30, audio stream present |
| Size | ≤ `qa.max_mb` (default 10 MB) |
| Loudness | integrated −17…−15 LUFS; true peak ≤ −1.0 dBTP |
| Silence | no detected gap (`-35 dB`, ≥ 0.9 s) longer than 0.9 s inside narration spans; non-narration gaps ≤ 1.2 s |
| Transcript | faster-whisper `base` similarity ≥ `qa.min_similarity` (default 0.85) and no `qa.forbidden_transcripts` phrases |
| SRT | same entry count as narration lines; each starts within 0.02 s of `line.start − 0.1` |

Manual checks: text stays sharp at the deepest push-in; subtitles never cover the active control; what the narration says matches what the frame does; brand names are pronounced correctly (use `tts` overrides in storyboard lines).
