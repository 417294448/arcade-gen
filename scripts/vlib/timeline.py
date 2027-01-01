"""Lay out one language's chapters, narration lines and page actions on a single clock."""
import math

from vlib.config import BOOKEND_STYLES
from vlib.sound import BEAT

LEAD_IN = 0.5    # chapter start -> first line
GAP = 0.4        # between lines
TAIL = 0.6       # last line -> chapter end (room for restore actions)
STEP_PAD = 0.4   # a chapter never ends sooner than this after its last action
INTRO_MIN = 4.0
OUTRO_MIN = 6.0

# Cinematic-style intro/outro marks (seconds). The intro opens with a music-only logo sting before
# the first narration line; the outro ends on the same logo animation after the last line. The
# classic style uses none of these and lays out exactly as before (no "hook", no "stage" keys), so
# its timeline hash, and therefore existing recordings, stay valid.
INTRO_STING = 3.0    # intro start -> first narration line
LOGO_LOCK = 1.1      # logo reveal finishes (audio hit lands here)
HOOK_LEAD = 0.15     # hook headline starts this long before the first line
HIGHLIGHT_DELAY = 0.45
RISE = 0.9           # browser window rises over the last RISE seconds of the intro
OUTRO_LOGO = 2.6     # last outro line end -> video end (logo bookend)
OUTRO_LOGO_DELAY = 0.25

# Kinetic-style chapter cards: each content chapter opens on a beat with a card, then the first
# narration line follows CARD_LEAD later.
CARD = 1.2           # chapter card duration
CARD_LEAD = 1.5      # content chapter start -> first line
# Longest allowed gap between consecutive narration lines, per style.
MAX_GAP = {"classic": 1.2, "cinematic": 1.2, "kinetic": 3.0}


def beat_ceil(t):
    """Round t up to the next beat (in whole milliseconds)."""
    return round(math.ceil(t / BEAT - 1e-6) * BEAT, 3)


def max_transition_gap(style):
    return MAX_GAP.get(style, 1.2)


def stage_marks(chapters, lines, total):
    """Absolute times shared by the HTML stage, the renderer and the sound mix."""
    intro, outro = chapters[0], chapters[-1]
    intro_lines = [l for l in lines if l["chapter"] == intro["id"]]
    outro_lines = [l for l in lines if l["chapter"] == outro["id"]]
    first = intro_lines[0]["start"] if intro_lines else intro["start"] + INTRO_STING
    marks = {"intro": {"start": intro["start"], "end": intro["end"],
                       "logo_lock": round(intro["start"] + LOGO_LOCK, 3),
                       "hook_at": round(first - HOOK_LEAD, 3),
                       "highlight_at": round(first + HIGHLIGHT_DELAY, 3),
                       "rise_at": round(intro["end"] - RISE, 3)}}
    if len(chapters) > 1:
        # The page stays on screen for the first outro line when there are two or more.
        fade_at = outro_lines[0]["end"] if len(outro_lines) > 1 else outro["start"]
        last_end = outro_lines[-1]["end"] if outro_lines else outro["start"]
        logo_at = round(last_end + OUTRO_LOGO_DELAY, 3)
        marks["outro"] = {"start": round(fade_at, 3), "end": total, "logo_at": logo_at,
                          "logo_lock": round(logo_at + LOGO_LOCK, 3)}
    return marks


def build_timeline(sb, voice, lang, style="classic"):
    bookends = style in BOOKEND_STYLES
    kinetic = style == "kinetic"
    durations = {(v["chapter"], v["index"]): v for v in voice}
    chapters, lines, steps, cards = [], [], [], []
    t = 0.0
    last = len(sb["chapters"]) - 1
    content_total = max(last - 1, 0)
    for n, chapter in enumerate(sb["chapters"]):
        cid = chapter["id"]
        content = 0 < n < last
        if kinetic and content:
            # The chapter starts on a beat; the previous chapter stretches up to it.
            start = beat_ceil(chapters[-1]["end"])
            chapters[-1]["end"] = start
        else:
            start = t
        if n == 0 and bookends:
            lead = INTRO_STING
        elif kinetic and content:
            lead = CARD_LEAD
        else:
            lead = LEAD_IN
        cursor = start + lead
        spans = []
        for index, line in enumerate(chapter["lines"]):
            v = durations[(cid, index)]
            spans.append({"chapter": cid, "index": index, "start": round(cursor, 3),
                          "end": round(cursor + v["duration"], 3), "text": line[lang]["text"], "file": v["file"]})
            cursor += v["duration"] + GAP
        end = spans[-1]["end"] + (OUTRO_LOGO if bookends and n == last and n > 0 else TAIL)
        for step in chapter["steps"]:
            anchor = spans[-1]["end"] if step["line"] == -1 else spans[step["line"]]["start"]
            at = round(anchor + step.get("delay", 0.0), 3)
            steps.append(dict(step, t=at, chapter=cid))
            end = max(end, at + STEP_PAD)
        minimum = INTRO_MIN if n == 0 else OUTRO_MIN if n == last else 0.0
        end = round(max(end, start + minimum), 3)
        entry = {"id": cid, "start": round(start, 3), "end": end,
                 "badge": chapter["badge"][lang], "callout": chapter["callout"][lang]}
        if n == 0 and bookends:
            entry["hook"] = (chapter.get("hook") or {}).get(lang, "")
        chapters.append(entry)
        if kinetic and content:
            cards.append({"id": cid, "start": start, "end": round(start + CARD, 3),
                          "number": len(cards) + 1, "total": content_total, "title": chapter["badge"][lang]})
        lines.extend(spans)
        t = end
    steps.sort(key=lambda s: s["t"])
    total = round(t, 3)
    tl = {"lang": lang, "total": total, "chapters": chapters, "lines": lines, "steps": steps}
    if bookends:
        tl["stage"] = stage_marks(chapters, lines, total)
        if kinetic:
            tl["stage"]["cards"] = cards
    return tl
