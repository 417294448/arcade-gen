"""Load and validate storyboard.json, and wrap subtitle text into rows."""
import json
from pathlib import Path

LANGS = ("en", "zh")
ROW_LIMIT = {"en": 42, "zh": 18}
MAX_ROWS = 2
ACTIONS = {"move", "click", "type", "key", "upload", "camera", "wait", "restore", "scroll"}
NEEDS_SELECTOR = {"move", "click", "upload", "camera", "restore", "scroll"}
ZH_BREAK_AFTER = "，、。；：？！）》」"
# Optional per-chapter "fx" overrides of the kinetic effect plan (vlib/fx.py).
KEYWORD_FX = ("auto", "flap", "count", "glint", "rise")     # intro chapter: hook keywords
CARD_FX = ("auto", "flip-theme", "flip-lang", "plain")      # content chapters: card entrance


def load_storyboard(path):
    sb = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    for chapter in sb["chapters"]:
        for line in chapter["lines"]:
            for lang in LANGS:
                line[lang].setdefault("tts", line[lang]["text"])
    return sb


def _candidates(text, lang):
    """Yield (index, penalty) break points; text[:i] and text[i:] become the two rows."""
    if lang == "en":
        for i, ch in enumerate(text):
            if ch == " ":
                yield i, 0 if text[i - 1] in ".,?!;:" else 20
        return
    for i in range(1, len(text)):
        prev, nxt = text[i - 1], text[i]
        if prev.isascii() and nxt.isascii() and (prev.isalnum() or nxt.isalnum()) and " " not in (prev, nxt):
            continue  # never split inside a Latin word such as HTML or my-skill
        yield i, 0 if prev in ZH_BREAK_AFTER else 20


def wrap(text, lang):
    limit = ROW_LIMIT[lang]
    if len(text) <= limit:
        return [text]
    best = None
    for i, penalty in _candidates(text, lang):
        head, tail = text[:i].rstrip(), text[i:].lstrip()
        if not head or not tail or len(head) > limit or len(tail) > limit:
            continue
        score = abs(len(head) - len(tail)) + penalty
        if best is None or score < best[0]:
            best = (score, [head, tail])
    if best is None:
        raise ValueError(f"subtitle needs more than {MAX_ROWS} rows ({lang}, limit {limit}): {text}")
    return best[1]


def marked_segments(text):
    """Split '[keyword]' highlight markup into (segment, highlighted) pairs; raise on bad brackets."""
    out, buf, inside = [], "", False
    for ch in text:
        if ch == "[":
            if inside:
                raise ValueError(f"nested '[' in: {text}")
            if buf:
                out.append((buf, False))
            buf, inside = "", True
        elif ch == "]":
            if not inside:
                raise ValueError(f"unmatched ']' in: {text}")
            if buf:
                out.append((buf, True))
            buf, inside = "", False
        else:
            buf += ch
    if inside:
        raise ValueError(f"unclosed '[' in: {text}")
    if buf:
        out.append((buf, False))
    return out


def validate(sb):
    errors = []
    chapters = sb.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        return ["storyboard has no chapters"]
    hook = chapters[0].get("hook")
    if hook is not None:
        if not isinstance(hook, dict):
            errors.append(f"{chapters[0].get('id', '?')}: 'hook' must be an object with en/zh strings")
        else:
            for lang in LANGS:
                try:
                    marked_segments(str(hook.get(lang, "")))
                except ValueError as exc:
                    errors.append(f"{chapters[0].get('id', '?')}: hook {lang}: {exc}")
    for index, chapter in enumerate(chapters):
        cid = chapter.get("id", "?")
        fx = chapter.get("fx")
        if fx is not None:
            allowed = ({"keyword": KEYWORD_FX} if index == 0 else
                       {} if index == len(chapters) - 1 else {"card": CARD_FX})
            if not isinstance(fx, dict):
                errors.append(f"{cid}: 'fx' must be an object")
            else:
                for key, value in fx.items():
                    if key not in allowed:
                        errors.append(f"{cid}: fx.{key} is not allowed in this chapter")
                    elif value not in allowed[key]:
                        errors.append(f"{cid}: fx.{key} must be one of {', '.join(allowed[key])}")
        for key in ("id", "badge", "callout", "lines", "steps"):
            if key not in chapter:
                errors.append(f"{cid}: missing '{key}'")
        lines = chapter.get("lines", [])
        if not lines:
            errors.append(f"{cid}: no narration lines")
        for n, line in enumerate(lines):
            for lang in LANGS:
                text = line.get(lang, {}).get("text", "")
                if not text.strip():
                    errors.append(f"{cid}: line {n} {lang} is empty")
                    continue
                try:
                    wrap(text, lang)
                except ValueError as exc:
                    errors.append(f"{cid}: line {n} {lang}: {exc}")
        for n, step in enumerate(chapter.get("steps", [])):
            where = f"{cid}: step {n}"
            do = step.get("do")
            if do not in ACTIONS:
                errors.append(f"{where}: unknown action '{do}'")
                continue
            line = step.get("line")
            if not isinstance(line, int) or not (line == -1 or 0 <= line < len(lines)):
                errors.append(f"{where}: line {line} out of range")
            if do in NEEDS_SELECTOR and not step.get("selector"):
                errors.append(f"{where}: '{do}' needs a selector")
            if do == "type" and not step.get("text"):
                errors.append(f"{where}: 'type' needs text")
            if do == "key" and not step.get("key"):
                errors.append(f"{where}: 'key' needs key")
            if do == "upload" and not step.get("file"):
                errors.append(f"{where}: 'upload' needs file")
    return errors
