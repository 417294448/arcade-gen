# Arcade-style visual, motion and audio spec

This is the exact spec implemented by `scripts/vlib/render.py`, `camera.py`, `sound.py` and `compose.py`. Project-specific branding comes from `project.json`; the remaining values are code constants.

## Output and encoding

| Item | Value |
|---|---|
| Output size / fps | 1920×1080, 30 fps. Kinetic forces `video.fps: "auto"`: **60 fps** when the video bitrate budget reaches `FPS60_MIN_KBPS` (1528 kbps), else 30 fps — 20 MB over 96.2 s lands on 1528 kbps → 60 fps, 96.25 s+ falls back to 30 fps |
| Video codec | H.264 (`libx264`, preset `slow`, profile `high`, `yuv420p`). Kinetic master and delivery are tagged BT.709 (colour primaries, transfer, matrix); the kinetic master converts the RGB frames to BT.709 limited-range YUV (`scale=out_color_matrix=bt709:out_range=tv,setparams=…`) so master and delivery agree |
| Quality | Frames go to a near-lossless master (`veryfast`, CRF 12, `.vproduce/cache/[<style>/]<lang>/master.mp4`); the delivery MP4 is a **two-pass** encode whose video bitrate fills 95% of `qa.max_mb` (default 10 MB, **20 MB for kinetic**) after audio, clamped to 300–8000 kbps (`maxrate` 2×, `bufsize` 4×). If the result still exceeds the budget, the bitrate is scaled down and the pass repeated (≤ 3 retries) |
| Audio codec | AAC 128 kbps, 48 kHz stereo, `-movflags +faststart`, `-shortest` |
| Source frames | Page rendered at 1600×900 CSS pixels, `deviceScaleFactor: 2` → 3200×1800 JPEG (quality 90) |
| Capture clock | Whole page and actions run `slow` times slower (`--slow auto` calibrates to ≥ ~34 effective fps for a 30 fps output, or ≥ 64 fps for a 60 fps output; on the muse site it picks 6.0 at 30 fps — 35.9 fps effective — and hits the 10.0 cap at 60 fps — ~58–63 fps effective) so actions and CSS animations land on the real timeline while still yielding smooth effective fps (typically ~35–40 fps at 30 fps; pin `--slow 10` when capture is slow) |
| Subtitles | Burned into frames + matching `.srt` |
| Contact sheet | `contact-<lang>.jpg`: one frame every 6 s, 4 columns, 480 px wide thumbnails, JPEG quality 88 |

## Stage composition

- **Effect style** (`project.json → style`, or `build.py --style`): `classic` (default), `cinematic` or `kinetic`. They share the browser window, cursor, badges, subtitles, theme and overall pipeline. Classic and cinematic differ only in the backdrop motion, the intro/outro and the audio accents described below (classic → *Classic intro/outro*; cinematic → *Cinematic intro/outro*); kinetic adds kinetic typography, chapter cards, a glide camera with motion blur, its own font, budget/frame-rate rules and BT.709 encoding (→ *Kinetic style*). Classic reproduces the original layout exactly, so existing recordings stay valid; cinematic and kinetic add 3 s up front, so their timings differ and each keeps its own cache (`.vproduce/cache/cinematic/<lang>/`, `.vproduce/cache/kinetic/<lang>/`). When a style is set explicitly, outputs are named `<slug>-<style>-<lang>.mp4` / `.srt` / `contact-<style>-<lang>.jpg`.
- **Theme** (`project.json → theme`): `dark` (default) or `light`. `background.top/bottom` override the theme gradient when set.
- **Backdrop**: oversized vertical gradient with two soft radial brand-color glows (blur 220). Dark: `#0B0B1A` → `#1A1440`, glows top-left (α 120) and bottom-right (α 95). Light: white blended 3% → 16% toward `brand_color`, a faint top-left glow (α 34) and a strong wash pooled bottom-right (α 110). Classic: each frame crops a slowly drifting window (`x = 80 + 60·sin(t/9)`, `y = 60 + 45·cos(t/11)`). Cinematic and kinetic: **static** (fixed crop at 80, 60) — a drifting backdrop changes every pixel every frame and wastes the size budget. The light theme blurs only the glow alpha (blurring RGBA would leave a grey ring).
- **Browser window**: width 1652 px (~86% of frame), title bar 36 px (`#F3F4F8`), three traffic-light dots, centered mono `window_title` (default `output.html`), white content area, corner radius 16 px, soft shadow (blur 40; dark theme black α 0.45, light theme brand-tinted navy α 0.22). Centered in the 1920×1080 frame.
- **Source content**: the page frame is camera-cropped and scaled into the window content area (1652×929) with BICUBIC resampling from the 2× source frame (`SRC_SCALE = 2`); kinetic uses LANCZOS.
- **Chapter badge**: for middle chapters (all except first and last), left side of the title bar shows `NN / TOTAL` in brand color plus `badge[lang]`; slides in over 0.4 s from 30 px left.
- **Callout**: pill near the first pointer action of the chapter (brand fill, white text, radius half height, 24 px text); delayed 0.3 s, fades/slides in 0.35 s, rise 12 px, then fades out over 0.25 s ending 0.4 s before chapter end; flips side if it would overflow the right edge or top bar. Kinetic: the entrance scales 0.86 → 1.0 with a `back` overshoot from the anchor-side corner (14 px pop) and flies up 20 px instead of sliding.
- **Synthetic cursor**: white arrow with dark outline and soft shadow, height ~28 px; drawn in post at recorded page point transformed through the camera. Rests at page (1300, 760) until its first move; motion follows a quadratic Bézier arc that bows upward by 12% of the travel distance and starts 0.55 s before each pointer action. On `click`/`upload`, a brand-colored ring expands over 0.35 s and the cursor compresses slightly (scale factor `0.85 + 0.15·cameraScale`, times `1 − 0.08·press`).
- **Classic intro/outro**: intro (min 4 s) — logo fades/scales in over 0.8 s, holds until 1.6 s, fades out by 3.2 s while the browser window rises 120 px and fades in by 3.2 s; narration starts at 0.5 s. Outro (min 6 s) — when the first outro line ends, the window fades out over 0.6 s and scales to 0.92 while the end card fades in: half-size logo, `end_card[lang].title` (76 px, `[...]` markup stripped), `.subtitle` (28 px), and a brand pill with `repo`. Light theme: dark end-card text, `logo_light` or a tinted logo.
- **Cinematic intro/outro** are an HTML scene (`scripts/vlib/stage.html`) rendered by `scripts/vlib/stage.py`: headless Chromium at 1920×1080, `window.seek(t)` per frame (every style is a pure function of `t`), transparent PNG screenshots cached under `.vproduce/cache/cinematic/<lang>/stage/{intro,outro}/` and re-rendered only when the template, scene parameters or duration change (~25–30 s for both scenes). The renderer composites them between the backdrop and the browser window. Timing comes from `timeline.json → stage` so visuals and audio accents share one clock. Colors: text white (dark) / `#0F1B2D` (light), highlight bar `brand_color`, highlighted glyphs white or dark by brand luminance. Fonts: the bundled Noto Sans SC (zh) and Inter (en) — same faces as every other style, see *Font* below.
- **Logo reveal** (shared by intro and outro): soft left-to-right mask wipe from 0.15 s to the lock at 1.1 s with 8 px → 0 blur and a 30 px drift, a light sweep across the logo shape right after the lock, and a slow continuous push from 1.06× to 1.0× for as long as it is on screen. Light themes use `logo_light` when set; otherwise a light-on-dark logo is tinted to the theme text color. No logo → `brand_name` (or `window_title` / `slug`) as a wordmark.
- **Cinematic intro** (first chapter): a **3.0 s music-only logo sting** (narration starts at 3.0 s); with a storyboard `hook`, the logo blurs out at `hook_at − 0.5` s and the hook headline (104 px zh / 96 px en, auto-shrunk to 1560 px wide) enters token by token (CJK per character, Latin per word; slide up + de-blur, 0.55 s each) 0.15 s before the first line; 0.45 s into the first line a brand bar sweeps behind the `[bracketed]` keyword. Over the last 0.9 s of the intro the headline blurs away while the browser window rises 120 px and fades in.
- **Cinematic outro** (last chapter): when the outro starts (or when its first line ends, if it has two or more lines) the window fades out over 0.6 s and scales to 0.92 above the end card: `end_card[lang].title` (88 / 84 px, `[keyword]` highlight sweep), `.subtitle` (34 px) and `repo` with an underline that draws in. 0.25 s after the last line the card blurs out and the **logo reveal replays** (bookend), with two brand rings rippling out at the lock, `repo` under the logo and the optional `legal` line (14 px) at the bottom. The video holds the logo for 2.6 s after the last line.
- **Subtitle** (`project.json → subtitle.style`): bottom-centered, 64 px above the bottom edge; each line appears 0.1 s before its narration, fades in/out 0.12 s, 0.3·size line gap. Kinetic pops the tokens in one after another on top of the fading plate (see *Body motion*).
  - `plate` (default): dark plate `rgba(10, 10, 24, 190)` with 14 px radius, 28 px side and 15 px vertical padding; white glyphs, English 40 px (UI semibold), Chinese 42 px (bold CJK).
  - `minimal`: no plate; white glyphs (34 px en / 36 px zh) with a 3 px dark outline and a soft drop shadow — lighter on screen, closer to broadcast captions.
  A camera adjustment lifts the camera when the cursor target would fall below page y = 860 while zoomed (`scale > 1.0`), keeping actions above the subtitle band.

## Camera

| Constant | Value |
|---|---|
| Page coordinate space | 1600×900 CSS pixels |
| Scale range | 1.0–2.0 |
| Transition | 0.8 s ease-in-out (`u²(3−2u)`). Kinetic: 0.9 s `glide` cubic-bezier(0.76, 0, 0.24, 1) with the scale interpolated in log space (centre linear) |
| Motion blur | Kinetic only, while the camera travels: open-shutter sampling, up to 8 crops averaged per frame (see *Kinetic style → Camera and motion blur*) |
| Default target scale | `min(2.0, 0.6·1600 / boxW, 0.6·900 / boxH)`, clamped to [1.0, 2.0]; explicit `scale` on a `camera` step overrides |
| Clamp | Camera center is kept inside the frame so the visible crop never leaves the page |
| `selector: "full"` | Returns to center `(800, 450)` at scale 1.0 |

A new `camera` key interrupts an in-progress move at its current interpolated position (no jump). Camera targets are recorded from the real element bounding box at action time.

## Kinetic style

The `kinetic` style keeps the browser window, cursor, badge, subtitle and timeline machinery, and replaces the intro/outro with a GSAP-driven motion-graphics scene (`scripts/vlib/kinetic.html`), adds a chapter card to every content chapter, gives the camera a glide-and-motion-blur feel, and encodes for 20 MB at 60 fps when the budget allows. Classic and cinematic are untouched by it.

### Stage scenes and determinism

- Intro, outro and one `card-<id>` scene per content chapter are rendered by `scripts/vlib/stage.py` into `.vproduce/cache/kinetic/<lang>/stage/{intro,outro,card-<id>}/*.png` at the **output fps** (60 fps kinetic builds cache 60 fps stage frames), transparent 1920×1080, cached by template + scene parameters + fps + duration.
- The template inlines GSAP 3.15.1 from `scripts/vlib/vendor/gsap/` (`gsap.min.js`, `CustomEase.min.js`, `DrawSVGPlugin.min.js` — no ScrambleTextPlugin, no network). Every frame is a pure function of `t`: one paused timeline, `window.seek(t)` sets `tl.totalTime(t, true)` plus deterministic derived state (card flips, counting, sheen positions and the typed URL), `force3D: false`, `gsap.ticker.lagSmoothing(0)`.
- Font: every style (classic, cinematic, kinetic) renders English and numerals with the bundled **Inter** (SemiBold 600 / Bold 700, `scripts/vlib/fonts/Inter-{SemiBold,Bold}.ttf`) and Chinese with the bundled **Noto Sans SC** variable font (`scripts/vlib/fonts/NotoSansSC-VF.ttf`, SIL OFL, `OFL-NotoSansSC.txt`) — in the stage templates (`@font-face` inlined into `stage.html` / `kinetic.html` at weights 400–700) and, for subtitles, callouts, badges and the classic end card, in the Pillow renderer (`zh` = weight 600 SemiBold for subtitles/callouts/badges/end-card subtitle, `zh-bold` = weight 700 for the classic end-card title; `en`/`en-bold` = Inter 600/700). OS fonts (Segoe UI, Microsoft YaHei, PingFang SC, Noto Sans CJK) are only fallbacks if a bundled file is removed, and `fonts.en` / `fonts.en-bold` / `fonts.zh` / `fonts.zh-bold` override any role.
- Text tokens (CJK per character, Latin per word) rise out of per-token overflow masks (`yPercent 110 → 0`, `kin.out`); `[keyword]` segments wrap their tokens in one inline block with a brand highlight bar behind them whose `scaleX` sweeps 0 → 1 (`kin.inOut`), flipping each highlighted token to the contrast text colour (`#0F1B2D` on bright brands, white otherwise) when the bar's leading edge crosses it. Lines auto-shrink in 2 px steps to fit 1560 px (floor 40 px).

### Scene effects (`fx`)

Per-scene motion is planned in Python by `scripts/vlib/fx.py` (`plan` is pure) from the timeline, the storyboard and `project.json`, and travels as the `fx` field of each kinetic stage scene — never in `timeline.json`, so recordings stay valid. An effect appears only where the content calls for it, unclear cases keep plain motion, and `fx` missing or `{}` (e.g. `styles.kinetic.fx.enabled: false`) means everything stays plain.

- **Highlight keywords** (`hook`, then `end_card.title`), first matching rule wins:
  1. contains a countable integer → `count`. Countable: a digit run (commas allowed, `1,200`) not adjacent to Latin letters, digits or a decimal point, with no leading `-`/`−`, not a 1900–2100 year and not between digits (so `GPT-4`, `v2`, `3D`, `1.05M`, `3.5`, `2026`, `24/7`, `9:41`, `10-20` never count; `7大厂商`, `470+`, `99%` do);
  2. short (≤ 6 zh / ≤ 18 en non-space characters) → `flap` — every short keyword flips, the earlier one-flap-per-video cap is gone;
  3. otherwise → `rise` (plain rise + highlight bar). `glint` is no longer picked automatically for keywords; it stays available as an explicit override (`fx.keyword` / `styles.kinetic.fx.end_keyword`).
- **`flap`** (per-character card flip): each non-space character of the keyword becomes a fixed-width cell (the target glyph's width, measured after `fitWidth`) that appears in place — no rise, though it still counts in the token stagger order — showing a transition card drawn from the line's other non-space, non-punctuation characters by `hash(charIndex, k)` (English: Latin letters/digits only; never the target or the previous card; no candidate → the target at once). Two 2D flips per cell (down `kin.in`, up `kin.out`, 0.06 : 0.07) with `scaleY` about the cell centre and `opacity = 0.55 + 0.45 · scaleY`; a transition glyph wider than the cell is compressed with `scaleX`. Window: the segment's first token rise time → the highlight bar start; stagger `max(0.015, min(zh 0.06 / en 0.04, (window − 0.26) / (n − 1)))`, cell duration `min(0.26, max(0.182, window − (n − 1) · stagger))` — all cells settle by `highlight_at`.
- **`count`**: each planned integer becomes a `.count` cell (inline-block, fixed to the final value's width, right-aligned, `tabular-nums`, thousands commas kept). Value `round(v · kin.out(p))`; starts with its token's rise and lasts `min(0.8 s, bar start − start)`. End-card subtitle numbers start at 0.7 s and count for 0.8 s.
- **`roll`** (card number): every chapter after the first; each changed digit becomes a `.roll` column (previous digit, current digit) inside a one-line mask, scrolling `yPercent 0 → −50` from 0.12 s over 0.45 s `kin.out`, 0.06 s apart; unchanged digits stand still. Chapter 1 keeps the rise (`fx.number: "rise"`).
- **`flip-theme` / `flip-lang`** (card entrance): a chapter is a switch when its callout contains `↔ ⇄ 切换 switch toggle` or a `click`/`restore` selector contains a theme/lang word (`theme dark light lang locale i18n mode toggle switch` as a word or camelCase part, so `#themeBtn` hits and `#legendBtn` does not). The kind comes from the callout first, else from the selectors; ambiguous or neither → no flip. `flip-theme`: the front is the same number + title row on a negated plate (`background: fg; color: bg`, padding 16 × 36 px, radius 16 px, number stays brand). `flip-lang`: the front is the other language's `badge` title (from the storyboard; the `.en`/`.zh` font class). Both faces are static rows around (960, 118); timing is under *Chapter cards*.
- **`glint`** (sheen): a soft white band (tilted 20°, width 35%, peak ≤ 0.5) — on the logo from `lock + 0.05 s` for 0.6 s `kin.inOut`, clipped to the logo shape (`mask-image: url(S.logo)` for SVG/bitmap, `background-clip: text` for a wordmark); on a `glint` highlight bar 0.25 s after the bar finishes, for 0.6 s, `mix-blend-mode: screen`, peak 0.45. Deadlines: intro logo at its exit (`hook_at − 0.5`, or `rise_at`), hook bar at `rise_at`, end-card title bar at `logo_at − 0.45`, bookend logo at the scene end. Under 0.6 s available → compressed; under 0.3 s → skipped. A logo also needs to stay locked ≥ 0.8 s.
- **Overrides** (win over the automatic choice; the one-flap rule follows the overridden result): storyboard chapter `fx.keyword` (intro) / `fx.card` (content) — [storyboard.md](storyboard.md); `project.json → styles.kinetic.fx` (`enabled`, `end_keyword`, `logo_glint`) — [SKILL.md](../SKILL.md). A forced `count` with no integer falls back to `rise`; a forced `flip-lang` without the other language's badge falls back to `plain`; each prints one `[warning]` line at compose.

### Easing curves

Mirrored in `scripts/vlib/motion.py` and as GSAP `CustomEase`s in `kinetic.html`:

| Name | cubic-bezier | Used for |
|---|---|---|
| `out` | `0.16, 1, 0.3, 1` (expo out) | token rises, logo draw/settle, card in, rings, callout/subtitle fades |
| `soft` | `0.22, 1, 0.36, 1` | kinetic intro window rise, logo slow push (1.0 → 1.03) |
| `in_out` | `0.87, 0, 0.13, 1` (expo in-out) | highlight bars, underlines, SVG silhouette draw, card exit pose |
| `glide` | `0.76, 0, 0.24, 1` (quart in-out) | kinetic camera moves (Python side only) |
| `in` | `0.7, 0, 0.84, 0` (expo in) | logo, headline and end-card exits; kinetic outro window fade |
| `back` | `0.34, 1.36, 0.64, 1` (~4% overshoot) | kinetic callout pop |

### Intro timing (first chapter, 3.0 s music-only logo sting)

Shared marks come from `timeline.json → stage.intro` (`INTRO_STING` 3.0 s, `LOGO_LOCK` 1.1 s, `HOOK_LEAD` 0.15 s, `HIGHLIGHT_DELAY` 0.45 s, `RISE` 0.9 s), so the logo lock lands on the audio hit and the hook on the first narration line.

- **Logo** (centred at y = 540, height cap 170 px, width cap 880 px): SVG logo → every paint shape draws on as a 2 px text-colour outline with `DrawSVGPlugin` from +0.15 s to lock − 0.25 s (`kin.inOut`), then from lock − 0.45 s over 0.45 s the artwork settles in (`kin.out`): fills fade to their original opacity, strokes restore their original colour/width (shapes without an original stroke fade the outline out); SVG `<text>` is wiped in with `clipPath inset(0 100% 0 0) → inset(0 0 0 0)` and `blur 8 → 0 px` from +0.35 s to lock. Bitmap logo → soft left-to-right mask wipe (blur 8 → 0 px, 30 px → 0 drift) from +0.15 s to lock. No logo → `brand_name` wordmark rising out of its mask (0.7 s from +0.15 s). After lock it pushes 1.0 → 1.03 (`kin.soft`) until exit; a `glint` sheen sweeps across the logo from lock + 0.05 s (see *Scene effects*).
- **Exit of the logo**: at `hook_at − 0.5` s (or `rise_at` without a hook): opacity → 0, y −30 px, `blur 12 px`, 0.45 s `kin.in`.
- **Hook headline** (storyboard `hook`, 104 px zh / 96 px en Inter Bold, centred at y = 520): tokens rise 0.7 s (`kin.out`) at `hook_at` with stagger `0.04 s zh / 0.06 s en` × `min(1, 14 / tokenCount)`. The `<bar>` highlight sweeps in 0.5 s `kin.inOut` at `highlight_at` (first line + 0.45 s). The highlighted `[keyword]` gets its effect from the scene effect plan — per-character card flips, counting, bar glint, or the plain rise (see *Scene effects*); flip cells keep the target glyph's width so the centred line never reflows. Over the last 0.9 s of the intro (`rise_at`) the headline blurs away (opacity → 0, y −40 px, blur 10 px, 0.6 s `kin.in`) while the browser window rises 120 px and fades in (both position and opacity on the `soft` curve).
- Without a `hook` the logo simply exits at `rise_at`.

### Chapter cards

- Each content chapter opens with a **1.2 s card** (`CARD`). Content chapter starts are snapped **up to the next 100 BPM beat** (`BEAT = 0.6 s`, same grid as the BGM pulse): the previous chapter is stretched to the beat, so the card and its `pop` land on the pulse. Only chapter boundaries move; steps stay anchored to their narration lines as usual.
- The first narration line of a content chapter starts **1.5 s after the chapter start** (`CARD_LEAD`) — 0.3 s after the card is gone. Intro keeps the 3.0 s sting and the outro's 0.5 s lead.
- Card layout (top area, centred at y = 118 px, row must fit 1560 px: title shrinks 56 → 40 px, then the number 64 → 40 px): `NN / TT` in Inter (number 64 px Bold brand, `/ TT` 30 px SemiBold muted; chapter 1 rises each digit `yPercent 100 → 0` in 0.45 s `kin.out`, 0.06 s stagger; later chapters **roll** only the digits that changed from the previous chapter's digit — a two-digit column inside a one-line mask, scrolling `yPercent 0 → −50` from 0.12 s over 0.45 s `kin.out`, 0.06 s apart, unchanged digits standing still; the whole number block **pops** out at 0.04 s: `scale 1.16 → 1`, `y 10 → 0`, 0.5 s `kin.back`) + chapter `badge` as the title (56 px SemiBold, each token **slides in from alternating sides of its mask** — `xPercent ∓110 → 0`, 0.55 s `kin.out` from 0.08 s, stagger 0.04 s zh / 0.06 s en) + a 4 px brand rule under the title (`scaleX 0 → 1`, 0.5 s `kin.inOut` from 0.25 s; `[keyword]` in the title is highlighted the same way). The card leaves **directionally** over its last 0.35 s: opacity → 0, y −32 px, scale → 0.985 (`kin.in`), while the title rule wipes closed from the right (`scaleX → 0`, 0.28 s `kin.in`).
- **Switching chapters flip in** (`fx.entrance: flip-theme` or `flip-lang`, see *Scene effects*): two full-page faces turn around (960, 118), each already laid out and static inside: the front fades in 0–0.08 s, **holds until 0.40 s** (the shrinking window uncovers it by 0.25 s, so the plate / alternate title stays readable ~0.3 s), folds away (`scaleY 1 → 0`, 0.10 s `kin.in`, brightness → 0.75) at 0.40 s, the back unfolds (`scaleY 0 → 1`, 0.12 s `kin.out`, brightness 0.75 → 1) at 0.50 s, and the back's rule and title highlight draw from 0.62 s over 0.28 s (`kin.inOut`, as the directional exit starts: the card lifts −32 px and shrinks to 0.985 while the rule wipes closed from the right). `flip-theme`'s front is the card on a negated plate (`background: var(--fg)`, `color: var(--bg)`, 16 × 36 px padding, radius 16 px, number stays brand); `flip-lang`'s front is the other language's badge title in that language's font stack.
- While the card plays (0.25 s in, 0.35 s out) the browser window **shrinks to 0.88 and drops 70 px**; the pose eases in with `ease_out` and out with `in_out`. The card is drawn on the backdrop behind the window, in the top band the shrunken window vacates.
- No cards for intro/outro, and none when the storyboard has no content chapters.

### Outro timing

Marks (`timeline.json → stage.outro`): `start` = first outro line end (or outro start when the outro has a single line), `logo_at` = last line end + 0.25 s (`OUTRO_LOGO_DELAY`), `logo_lock` = `logo_at` + 1.1 s; the video ends 2.6 s after the last line (`OUTRO_LOGO`), or later when the 6 s outro minimum (`OUTRO_MIN`) binds.

- The window fades out over 0.6 s and scales to 0.92 (`ease_in`) above the end card.
- **End card**: title (`end_card.title` with `[keyword]`) masked headline 88 px zh / 84 px en centred at y = 470 (500 without subtitle), tokens rise at 0.2 s with the hero stagger, highlight bar 0.5 s `kin.inOut` after the last token lands + 0.3 s, and the highlighted keyword gets its effect from the scene effect plan (card flips / counting / bar glint / plain — see *Scene effects*); subtitle (`end_card.subtitle`) plain 34 px line fading/sliding up 16 px over 0.6 s at 0.7 s (y 560), its integers counting from 0.7 s for 0.8 s (`count`, fixed-width cells); `repo` URL typed character by character at **28 chars/s** from 1.0 s with a brand underline whose end follows the glyphs already shown and grows toward the next one, glyph by glyph (y 650, or 610 without a subtitle; 34 px SemiBold). The card leaves at `logo_at − 0.45` (opacity → 0, y −24 px, 0.45 s `kin.in`).
- **Bookend logo**: the intro logo reveal replays starting at `logo_at` and locking at `logo_lock` (centred at y = 500 with URL, 540 without; height cap 128 px, width cap 640 px) — same SVG draw/settle, bitmap wipe or wordmark as the intro, with the same `glint` sheen after lock. At lock − 0.05 s and + 0.2 s two brand rings ripple out from 0.55× the logo width to +1500 px over 1.5 s (`kin.out`, opacity 0 → 0.55 in 0.06 s then → 0). Under the logo the URL (30 px, fade 0.5 s from lock − 0.1 s, underline 0.6 s `kin.inOut` from lock + 0.1 s) and the optional `legal` line (14 px at the bottom, opacity 0.75, 0.6 s from `logo_at + 0.3`) appear.

### Body motion (kinetic only, composed in the Pillow renderer, no re-record)

- **Subtitles pop in token by token**: the plate fades in as a whole (0.12 s envelope) while each token — CJK per character with Latin/digit words whole (zh), per word (en) — rises 14 px and fades in over 0.16 s `kin.out`, staggered 0.03 s (zh) / 0.035 s (en). The exit stays the shared 0.12 s fade.
- **Callout** flies up 20 px while the existing `back` pop scales it 0.86 → 1.0 from the anchor-side corner.
- **Chapter wipe**: in the 0.30 s before every content chapter starts, a brand-coloured band (tilted 20°, 560 px thick, light leading edge, α 240) sweeps across the whole frame, ending as the chapter card comes in. Drawn over the window, under the subtitles.
- **Click zoom pulse**: for 0.36 s after each `click`/`upload`, the page crop zooms `1 + 0.045 · sin(πu)` around the click point — a pure function of `t`, so frames stay seek-order independent.

### Camera and motion blur

- Moves take 0.9 s (`KINETIC_CAMERA_MOVE`) on the `glide` curve; scale is interpolated in log space, centre linearly; keys, clamps, default scale, interruption and the subtitle-band nudge are shared with the other styles. No continuous creep.
- **Motion blur** (only while the camera travels): `SHUTTER = 0.42` frame of open shutter. Two probe samples at the shutter ends give the travel; estimated window-pixel travel = pan x + pan y + `|ln(s1 / s0)| · CONTENT_W / 2`. Sample count `n = clamp(ceil(travel / 2 px), 1, 8)` (`BLUR_SPACING = 2`, `MAX_BLUR_SAMPLES = 8`); `n == 1` uses the sharp crop, otherwise the frame averages `n` camera crops at shutter times `t + 0.42 · ((j + 0.5)/n − 0.5) / fps` (effectively ~4 px between samples for the full 8-sample case). Still frames reuse one cached LANCZOS page crop. `video.motion_blur: false` (or `styles.kinetic.video.motion_blur`) turns the sampling off.
- The kinetic page crop is resampled with LANCZOS (classic/cinematic use BICUBIC).

### Audio

- **SFX** follow the dry, beat-tight set: click (−14 dB on click actions), a short **pop** (sine blip 1200 → 600 Hz, 0.12 s) at every chapter card start (−13 dB), a **hit** on the intro logo lock (−8 dB) and on the outro bookend logo lock (−10 dB). No whooshes, riser or shimmer.
- BGM is unchanged (procedural 100 BPM pad; its 3.2 s intro filter opening spans the logo sting). Loudness target **−14 LUFS** (the same as cinematic).

### Encoding and QA

- The master converts to BT.709 limited-range YUV and both master and delivery carry `bt709` colour primaries/transfer/matrix (`ffprobe`: `color_space`, `color_primaries`, `color_transfer` = `bt709`).
- Delivery is the same two-pass x264 rate control as classic with `-preset slow` (the calibrated preset: `slower` gains < 0.001 SSIM — see [operations.md → Kinetic encode calibration](operations.md#kinetic-encode-calibration)) and BT.709 output tags.
- Budget 20 MB (`qa.max_mb` forced to 20; override with `styles.kinetic.qa.max_mb`), `video.fps` forced to `"auto"` (override with `styles.kinetic.video.fps` or `build.py --fps 30|60|auto`). The auto rule: `video_kbps(max_bytes, total) ≥ 1528 kbps` → 60 fps, else 30 fps. A 60 fps build records with capture target 64 fps effective (`capture_target_fps`: 34 fps for 30 fps output).
- `check.py` derives the expected fps with the same rule (`output_fps(config, timeline.total)`), so run it against a build made with the project's own fps setting (not a one-off `--fps` override).

## Audio

- **Narration**: edge-tts, one call per sentence (uncached lines synthesised concurrently, `TTS_WORKERS = 5`); default voices `en-US-AndrewMultilingualNeural` (en) and `zh-CN-YunyangNeural` (zh); default `rate=-4%`, `pitch=-2Hz` (override in `project.json → voice`). Failures retry 3 times; audio < 1024 bytes is rejected. Per-sentence ffmpeg filter: trim leading/trailing silence below −45 dB, high-pass 70 Hz, +2 dB at 120 Hz, −2.5 dB at 250 Hz, compressor (threshold −20 dB, ratio 2.5, attack 8 ms, release 120 ms), loudnorm `I=-16:TP=-1.5:LRA=7`, 48 kHz mono. Cache hash covers text/tts, voice, rate, pitch and the filter chain.
- **BGM**: procedural numpy track, 48 kHz stereo, 100 BPM, four-chord pad progression (Am–F–C–G), soft 55 Hz pulse, intro low-pass opening over 3.2 s (it opens across the logo sting), 3 s fade-out, peak −6 dBFS. Generated to `.vproduce/cache/<lang>/audio/bgm.wav` with a `bgm.json` marker and regenerated whenever the video length changes; drop a licensed 48 kHz stereo WAV at the same path (and delete `bgm.json`) to replace it — a WAV without the marker is never overwritten.
- **SFX**: procedural click (short 2.2 kHz tick), transition whoosh (0.6 s filtered noise sweep), hit (low 55 Hz thump + transient), riser (1.0 s swelling noise band + upward tone glide peaking at its end), shimmer (soft bright chime) and pop (0.12 s sine blip gliding 1200 → 600 Hz for kinetic chapter cards), peak −6 dBFS.
- **Mix**: voice 0 dB; BGM −20 dB with sidechain ducking from voice; click −14 dB on click actions; whoosh −12 dB 0.25 s before each chapter. Classic: intro hit −8 dB at 1.6 s. Cinematic: the first content chapter's whoosh lands 0.1 s before the window rise; intro riser −12 dB ending exactly at the logo lock with the hit −8 dB on it; shimmer −18 dB on the hook highlight (only with a `hook`); outro riser −15 dB into a −10 dB hit on the bookend logo lock. Kinetic: click −14 dB, pop −13 dB at each chapter card start, intro logo-lock hit −8 dB, outro bookend logo-lock hit −10 dB; no whoosh, riser or shimmer. Final two-pass `loudnorm=I=<audio.lufs>:TP=-1.8:LRA=7` (default **−16 LUFS classic, −14 LUFS cinematic and kinetic**) at 48 kHz 16-bit.

## Acceptance thresholds (`check.py`)

| Check | Target |
|---|---|
| Format | 1920×1080, fps within 0.05 of the expected rate — 30 fps, or 60 fps for a kinetic `video.fps: "auto"` build whose bitrate budget reaches 1528 kbps (same `output_fps` rule as the encoder); audio stream present |
| Size | ≤ `qa.max_mb` (default 10 MB; 20 MB for kinetic) |
| Loudness | integrated within ±1 LU of `audio.lufs` (default −16 classic / −14 cinematic and kinetic); true peak ≤ −1.0 dBTP |
| Silence | no detected gap (`-35 dB`, ≥ 0.9 s) longer than 0.9 s inside narration spans; non-narration gaps ≤ 1.2 s (kinetic 3.0 s, to allow the 1.2 s chapter card + 1.5 s card lead) |
| Transcript | faster-whisper `base` similarity ≥ `qa.min_similarity` (default 0.85) and no `qa.forbidden_transcripts` phrases |
| SRT | same entry count as narration lines; each starts within 0.02 s of `line.start − 0.1` |

Manual checks: text stays sharp at the deepest push-in; subtitles never cover the active control; what the narration says matches what the frame does; brand names are pronounced correctly (use `tts` overrides in storyboard lines).
