"""Decide which kinetic effect each scene gets, from what the video actually says and does.

An effect appears only where the content calls for it; anything unclear keeps the plain motion.
`plan` is pure: no file access, and the result only travels in the stage scene params (never in the
timeline, so recordings stay valid)."""
import re

from vlib.storyboard import marked_segments

SHORT = {"zh": 6, "en": 18}          # longest keyword (non-space characters) that can flap
LOGO_HOLD = 0.8                      # a locked logo must stay this long to earn a glint

NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+|\d+", re.ASCII)   # ASCII only: the template tokenizer agrees
JOINERS = "/:：-–−~～,"               # between two digits these make a date, time, range or decimal

THEME_WORDS = {"theme", "dark", "light", "mode"}
LANG_WORDS = {"lang", "locale", "i18n"}
SWITCH_WORDS = THEME_WORDS | LANG_WORDS | {"toggle", "switch"}
THEME_TERMS = ("深色", "浅色", "夜间", "日间")
LANG_TERMS = ("中文", "英文", "双语", "语言")
SWITCH_MARKS = ("↔", "⇄", "切换", "switch", "toggle")


def _latin(ch):
    return ch.isascii() and ch.isalnum()


def _dict(value):
    return value if isinstance(value, dict) else {}


def _chapters(storyboard):
    """Storyboard chapters by id; a malformed structure counts as no storyboard at all."""
    if not isinstance(storyboard, dict) or not isinstance(storyboard.get("chapters"), list):
        return {}
    return {c.get("id"): c for c in storyboard["chapters"] if isinstance(c, dict) and c.get("id") is not None}


def numbers(text):
    """[start, end, value] (code point offsets) of the integers worth counting up: quantities only,
    never parts of names, decimals, years, dates, times or ranges."""
    out = []
    at = lambda i: text[i] if 0 <= i < len(text) else ""
    for m in NUMBER.finditer(text):
        start, end = m.span()
        before, before2, after, after2 = at(start - 1), at(start - 2), at(end), at(end + 1)
        if _latin(before) or _latin(after):
            continue
        if before == "." or (after == "." and after2.isdigit()):
            continue
        if before in ("-", "−") or (before and before in JOINERS and before2.isdigit()):
            continue
        if after and after in JOINERS and after2.isdigit():
            continue
        value = int(m.group().replace(",", ""))
        if len(m.group()) == 4 and 1900 <= value <= 2100:
            continue
        out.append([start, end, value])
    return out


def _words(text):
    """Lower-cased words of a selector or callout, with camelCase split (themeBtn -> theme, btn)."""
    out = set()
    for token in re.findall(r"[A-Za-z0-9]+", text):
        if token.lower() == "i18n":
            out.add("i18n")
            continue
        out.update(part.lower() for part in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", token))
    return out


def _switch_kind(callout, selectors):
    """"theme" or "lang" for a chapter that switches one of them, else None."""
    chosen = set().union(*(_words(s) for s in selectors))
    lowered = callout.lower()
    if not (any(mark in lowered for mark in SWITCH_MARKS) or chosen & SWITCH_WORDS):
        return None
    said = _words(callout)
    theme = bool(said & THEME_WORDS) or any(t in callout for t in THEME_TERMS)
    language = bool(said & LANG_WORDS) or any(t in callout for t in LANG_TERMS)
    if not theme and not language:
        theme, language = bool(chosen & THEME_WORDS), bool(chosen & LANG_WORDS)
    if theme == language:
        return None
    return "theme" if theme else "lang"


def _keywords(text, lang, override, used, scene, warnings):
    """One effect per [highlighted] segment; `used` carries the one-flap-per-video rule."""
    out = []
    for segment in (s for s, marked in marked_segments(text or "") if marked):
        found = numbers(segment)
        short = len(re.sub(r"\s", "", segment)) <= SHORT.get(lang, SHORT["en"])
        if override == "count" and not found:
            warnings.append(f"{scene}: fx 'count' needs a countable integer in [{segment}]; using 'rise'")
            effect = "rise"
        elif override != "auto":
            effect = override
        elif found:
            effect = "count"
        elif short:
            effect = "glint" if "flap" in used else "flap"
        else:
            effect = "rise"
        used.add(effect)
        out.append({"effect": effect, "numbers": found if effect == "count" else []})
    return out


def _card(card, chapter, source, lang, warnings):
    """Number and entrance motion of one chapter card; `source` is its storyboard chapter or {}."""
    out = {"number": "rise" if card["number"] == 1 else "roll", "entrance": "plain"}
    wanted = _dict(source.get("fx")).get("card", "auto")
    entrance = wanted
    if wanted == "auto":
        steps = source.get("steps") if isinstance(source.get("steps"), list) else []
        selectors = [str(s.get("selector") or "") for s in steps
                     if isinstance(s, dict) and s.get("do") in ("click", "restore")]
        kind = _switch_kind(chapter.get("callout") or "", selectors)
        entrance = f"flip-{kind}" if kind else "plain"
    if entrance == "flip-lang":
        other = "en" if lang == "zh" else "zh"
        alt = str(_dict(source.get("badge")).get(other) or "").strip()
        if not alt:
            if wanted == "flip-lang":
                warnings.append(f"{card['id']}: fx 'flip-lang' needs a {other} badge; using 'plain'")
            return out
        out["alt_title"] = alt
    out["entrance"] = entrance
    return out


def plan(tl, storyboard, config, lang):
    """Effect plan for every kinetic scene, or {} when project.json turns the effects off."""
    options = _dict(_dict(_dict(config.get("styles")).get("kinetic")).get("fx"))
    if options.get("enabled", True) is False:
        return {}
    marks = tl.get("stage") or {}
    source = _chapters(storyboard)
    chapters = {c["id"]: c for c in tl["chapters"]}
    first = tl["chapters"][0]
    glint = options.get("logo_glint", True) is not False
    warnings, used = [], set()

    hook = first.get("hook", "")
    override = _dict(_dict(source.get(first["id"])).get("fx")).get("keyword", "auto")
    intro = {"keyword": _keywords(hook, lang, override, used, "intro", warnings), "glint": False}
    if glint and marks.get("intro"):
        m = marks["intro"]
        leave = m["hook_at"] - 0.5 if hook else m["rise_at"]
        intro["glint"] = leave - m["logo_lock"] >= LOGO_HOLD - 1e-6

    end_card = config.get("end_card") or {}
    text = end_card.get(lang) or end_card.get("en") or {}
    outro = {"keyword": _keywords(text.get("title", ""), lang, options.get("end_keyword", "auto"), used,
                                  "outro", warnings),
             "subtitle_numbers": numbers(str(text.get("subtitle") or "")), "glint": False}
    if glint and marks.get("outro"):
        m = marks["outro"]
        outro["glint"] = m["end"] - m["logo_lock"] >= LOGO_HOLD - 1e-6

    cards = {c["id"]: _card(c, chapters.get(c["id"], {}), source.get(c["id"]) or {}, lang, warnings)
             for c in marks.get("cards") or []}
    return {"intro": intro, "outro": outro, "cards": cards, "warnings": warnings}
