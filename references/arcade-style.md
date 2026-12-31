# Arcade-style visual, motion and audio spec

This is the exact spec implemented by `scripts/vlib/render.py`, `camera.py`, `sound.py` and `compose.py`. Project-specific branding comes from `project.json`; the remaining values are code constants.

## Output and encoding

| Item | Value |
|---|---|
| Output size / fps | 1920×1080, 30 fps |
| Video codec | H.264 (`libx264`, preset `slow`, profile `high`, `yuv420p`) |
| Quality | Frames go to a near-lossless master (`veryfast`, CRF 12, `.vproduce/cache/<lang>/master.mp4`); the delivery MP4 is a **two-pass** encode whose video bitrate fills 95% of `qa.max_mb` (default 10 MB) after audio, clamped to 300–8000 kbps (`maxrate` 2×, `bufsize` 4×). If the result still exceeds the budget, the bitrate is scaled down and the pass repeated (≤ 3 retries) |
| Audio codec | AAC 128 kbps, 48 kHz stereo, `-movflags +faststart`, `-shortest` |
| Source frames | Page rendered at 1600×900 CSS pixels, `deviceScaleFactor: 2` → 3200×1800 JPEG (quality 90) |
| Capture clock | Whole page and actions run `slow` times slower (`--slow auto` calibrates to ≥ ~34 effective fps; on a ~7 fps page it picks 5.0) so actions and CSS animations land on the real timeline while still yielding smooth effective fps (typically ~35–40 fps; pin `--slow 10` when capture is slow) |
| Subtitles | Burned into frames + matching `.srt` |
| Contact sheet | `contact-<lang>.jpg`: one frame every 6 s, 4 columns, 480 px wide thumbnails, JPEG quality 88 |

## Stage composition

- **Effect style** (`project.json → style`, or `build.py --style`): `classic` (default) or `cinematic`. They share the browser window, camera, cursor, callouts, badges, subtitles, theme and encoding, and differ only in the backdrop motion, the intro/outro and the audio accents described below (classic → *Classic intro/outro*; cinematic → *Cinematic intro/outro*). Classic reproduces the original layout exactly, so existing recordings stay valid; cinematic adds 3 s up front, so its timings differ and it keeps its own cache (`.vproduce/cache/cinematic/<lang>/`). When a style is set explicitly, outputs are named `<slug>-<style>-<lang>.mp4` / `.srt` / `contact-<style>-<lang>.jpg`.
- **Theme** (`project.json → theme`): `dark` (default) or `light`. `background.top/bottom` override the theme gradient when set.
- **Backdrop**: oversized vertical gradient with two soft radial brand-color glows (blur 220). Dark: `#0B0B1A` → `#1A1440`, glows top-left (α 120) and bottom-right (α 95). Light: white blended 3% → 16% toward `brand_color`, a faint top-left glow (α 34) and a strong wash pooled bottom-right (α 110). Classic: each frame crops a slowly drifting window (`x = 80 + 60·sin(t/9)`, `y = 60 + 45·cos(t/11)`). Cinematic: **static** (fixed crop at 80, 60) — a drifting backdrop changes every pixel every frame and wastes the size budget. The light theme blurs only the glow alpha (blurring RGBA would leave a grey ring).
- **Browser window**: width 1652 px (~86% of frame), title bar 36 px (`#F3F4F8`), three traffic-light dots, centered mono `window_title` (default `output.html`), white content area, corner radius 16 px, soft shadow (blur 40; dark theme black α 0.45, light theme brand-tinted navy α 0.22). Centered in the 1920×1080 frame.
- **Source content**: the page frame is camera-cropped and scaled into the window content area (1652×929) with BICUBIC resampling from the 2× source frame (`SRC_SCALE = 2`).
- **Chapter badge**: for middle chapters (all except first and last), left side of the title bar shows `NN / TOTAL` in brand color plus `badge[lang]`; slides in over 0.4 s from 30 px left.
- **Callout**: pill near the first pointer action of the chapter (brand fill, white text, radius half height, 24 px text); delayed 0.3 s, fades/slides in 0.35 s, rise 12 px, then fades out over 0.25 s ending 0.4 s before chapter end; flips side if it would overflow the right edge or top bar.
- **Synthetic cursor**: white arrow with dark outline and soft shadow, height ~28 px; drawn in post at recorded page point transformed through the camera. Rests at page (1300, 760) until its first move; motion follows a quadratic Bézier arc that bows upward by 12% of the travel distance and starts 0.55 s before each pointer action. On `click`/`upload`, a brand-colored ring expands over 0.35 s and the cursor compresses slightly (scale factor `0.85 + 0.15·cameraScale`, times `1 − 0.08·press`).
- **Classic intro/outro**: intro (min 4 s) — logo fades/scales in over 0.8 s, holds until 1.6 s, fades out by 3.2 s while the browser window rises 120 px and fades in by 3.2 s; narration starts at 0.5 s. Outro (min 6 s) — when the first outro line ends, the window fades out over 0.6 s and scales to 0.92 while the end card fades in: half-size logo, `end_card[lang].title` (76 px, `[...]` markup stripped), `.subtitle` (28 px), and a brand pill with `repo`. Light theme: dark end-card text, `logo_light` or a tinted logo.
- **Cinematic intro/outro** are an HTML scene (`scripts/vlib/stage.html`) rendered by `scripts/vlib/stage.py`: headless Chromium at 1920×1080, `window.seek(t)` per frame (every style is a pure function of `t`), transparent PNG screenshots cached under `.vproduce/cache/cinematic/<lang>/stage/{intro,outro}/` and re-rendered only when the template, scene parameters or duration change (~25–30 s for both scenes). The renderer composites them between the backdrop and the browser window. Timing comes from `timeline.json → stage` so visuals and audio accents share one clock. Colors: text white (dark) / `#0F1B2D` (light), highlight bar `brand_color`, highlighted glyphs white or dark by brand luminance. Fonts: Microsoft YaHei / PingFang / Noto Sans CJK (zh), Segoe UI / Inter / Helvetica (en).
- **Logo reveal** (shared by intro and outro): soft left-to-right mask wipe from 0.15 s to the lock at 1.1 s with 8 px → 0 blur and a 30 px drift, a light sweep across the logo shape right after the lock, and a slow continuous push from 1.06× to 1.0× for as long as it is on screen. Light themes use `logo_light` when set; otherwise a light-on-dark logo is tinted to the theme text color. No logo → `brand_name` (or `window_title` / `slug`) as a wordmark.
- **Cinematic intro** (first chapter): a **3.0 s music-only logo sting** (narration starts at 3.0 s); with a storyboard `hook`, the logo blurs out at `hook_at − 0.5` s and the hook headline (104 px zh / 96 px en, auto-shrunk to 1560 px wide) enters token by token (CJK per character, Latin per word; slide up + de-blur, 0.55 s each) 0.15 s before the first line; 0.45 s into the first line a brand bar sweeps behind the `[bracketed]` keyword. Over the last 0.9 s of the intro the headline blurs away while the browser window rises 120 px and fades in.
- **Cinematic outro** (last chapter): when the outro starts (or when its first line ends, if it has two or more lines) the window fades out over 0.6 s and scales to 0.92 above the end card: `end_card[lang].title` (88 / 84 px, `[keyword]` highlight sweep), `.subtitle` (34 px) and `repo` with an underline that draws in. 0.25 s after the last line the card blurs out and the **logo reveal replays** (bookend), with two brand rings rippling out at the lock, `repo` under the logo and the optional `legal` line (14 px) at the bottom. The video holds the logo for 2.6 s after the last line.
- **Subtitle** (`project.json → subtitle.style`): bottom-centered, 64 px above the bottom edge; each line appears 0.1 s before its narration, fades in/out 0.12 s, 0.3·size line gap.
  - `plate` (default): dark plate `rgba(10, 10, 24, 190)` with 14 px radius, 28 px side and 15 px vertical padding; white glyphs, English 40 px (UI semibold), Chinese 42 px (bold CJK).
  - `minimal`: no plate; white glyphs (34 px en / 36 px zh) with a 3 px dark outline and a soft drop shadow — lighter on screen, closer to broadcast captions.
  A camera adjustment lifts the camera when the cursor target would fall below page y = 860 while zoomed (`scale > 1.0`), keeping actions above the subtitle band.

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
- **BGM**: procedural numpy track, 48 kHz stereo, 100 BPM, four-chord pad progression (Am–F–C–G), soft 55 Hz pulse, intro low-pass opening over 3.2 s (it opens across the logo sting), 3 s fade-out, peak −6 dBFS. Generated to `.vproduce/cache/<lang>/audio/bgm.wav` with a `bgm.json` marker and regenerated whenever the video length changes; drop a licensed 48 kHz stereo WAV at the same path (and delete `bgm.json`) to replace it — a WAV without the marker is never overwritten.
- **SFX**: procedural click (short 2.2 kHz tick), transition whoosh (0.6 s filtered noise sweep), hit (low 55 Hz thump + transient), riser (1.0 s swelling noise band + upward tone glide peaking at its end) and shimmer (soft bright chime), peak −6 dBFS.
- **Mix**: voice 0 dB; BGM −20 dB with sidechain ducking from voice; click −14 dB on click actions; whoosh −12 dB 0.25 s before each chapter. Classic: intro hit −8 dB at 1.6 s. Cinematic: the first content chapter's whoosh lands 0.1 s before the window rise; intro riser −12 dB ending exactly at the logo lock with the hit −8 dB on it; shimmer −18 dB on the hook highlight (only with a `hook`); outro riser −15 dB into a −10 dB hit on the bookend logo lock. Final two-pass `loudnorm=I=<audio.lufs>:TP=-1.8:LRA=7` (default **−16 LUFS classic, −14 LUFS cinematic**) at 48 kHz 16-bit.

## Acceptance thresholds (`check.py`)

| Check | Target |
|---|---|
| Format | 1920×1080, fps within 0.05 of 30, audio stream present |
| Size | ≤ `qa.max_mb` (default 10 MB) |
| Loudness | integrated within ±1 LU of `audio.lufs` (default −16 classic / −14 cinematic); true peak ≤ −1.0 dBTP |
| Silence | no detected gap (`-35 dB`, ≥ 0.9 s) longer than 0.9 s inside narration spans; non-narration gaps ≤ 1.2 s |
| Transcript | faster-whisper `base` similarity ≥ `qa.min_similarity` (default 0.85) and no `qa.forbidden_transcripts` phrases |
| SRT | same entry count as narration lines; each starts within 0.02 s of `line.start − 0.1` |

Manual checks: text stays sharp at the deepest push-in; subtitles never cover the active control; what the narration says matches what the frame does; brand names are pronounced correctly (use `tts` overrides in storyboard lines).
