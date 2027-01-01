"""Browser tests for kinetic.html: the GSAP-driven intro, chapter card and outro motion."""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

from vlib.stage import render_scene, scene_key, scenes

ROOT = Path(__file__).resolve().parent.parent
MUSE = ROOT / "projects" / "muse-p0"
FPS = 30

FLAPS = """() => Array.from(document.querySelectorAll('.flap')).map((e) => {
  const cs = getComputedStyle(e); const m = new DOMMatrixReadOnly(cs.transform);
  return {text: e.textContent, a: m.a, d: m.d, opacity: parseFloat(cs.opacity)};
})"""
COUNTS = """() => Array.from(document.querySelectorAll('.count')).map((e) => ({
  text: e.textContent, width: e.offsetWidth}))"""
ROLLS = """() => Array.from(document.querySelectorAll('.roll')).map((r) => {
  const box = r.parentElement.getBoundingClientRect();
  const mid = (box.top + box.bottom) / 2;
  const cells = Array.from(r.children).map((c) => {
    const b = c.getBoundingClientRect();
    return {dig: c.textContent, y: Math.abs((b.top + b.bottom) / 2 - mid)};
  });
  cells.sort((a, b) => a.y - b.y);
  return cells[0].dig;
})"""
FACES = """() => {
  const pick = (sel) => {
    const e = document.querySelector(sel);
    if (!e) return null;
    const cs = getComputedStyle(e); const m = new DOMMatrixReadOnly(cs.transform);
    const title = e.querySelector('.card-title');
    return {d: m.d, opacity: parseFloat(cs.opacity), title: title ? title.textContent : ''};
  };
  return {front: pick('.face.front'), back: pick('.face.back')};
}"""

TL = {
    "total": 20.0,
    "chapters": [{"id": "intro", "start": 0.0, "end": 6.0, "badge": "", "callout": "", "hook": ""},
                 {"id": "a", "start": 6.0, "end": 14.0, "badge": "A", "callout": ""},
                 {"id": "outro", "start": 14.0, "end": 20.0, "badge": "", "callout": ""}],
    "lines": [],
    "stage": {"intro": {"start": 0.0, "end": 6.0, "logo_lock": 1.1, "hook_at": 2.85, "highlight_at": 3.45, "rise_at": 5.1},
              "outro": {"start": 15.0, "end": 20.0, "logo_at": 17.0, "logo_lock": 18.1}},
}


def _diff_mask(a, b):
    """Pixels whose RGB differs noticeably between two RGBA frames (255 = differs)."""
    d = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    r, g, bl = d.split()
    l = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    return l.point(lambda v: 255 if v > 6 else 0)


def _config(logo, theme="light"):
    return {"logo": logo, "theme": theme, "brand_color": "#1F7A8A", "repo": "example.com", "brand_name": "muse",
            "legal": {"zh": "文中提及的模型名称与商标归各自厂商所有。",
                      "en": "All model names and trademarks belong to their respective owners."},
            "end_card": {"en": {"title": "", "subtitle": ""}, "zh": {"title": "", "subtitle": ""}}}


def _timeline(hook="", cards=None):
    tl = json.loads(json.dumps(TL))
    tl["chapters"][0]["hook"] = hook
    tl["stage"]["cards"] = cards or []
    return tl


def _empty_project(prefix):
    root = Path(tempfile.mkdtemp(prefix=f"kinetic-{prefix}-"))
    (root / "source").mkdir()
    return root


def intro_params(lang, logo="svg", hook=""):
    """Intro scene params for one logo variant: muse-p0's SVG, a PNG, a text-only SVG, or none."""
    if logo == "svg":
        project, cfg = MUSE, _config("source/logo-dark.svg")
    elif logo == "png":
        project = _empty_project("png")
        # Brand-coloured, not white: the glint is a white band clipped to the logo shape.
        Image.new("RGBA", (480, 120), (31, 122, 138, 255)).save(project / "source" / "logo.png")
        cfg = _config("source/logo.png", theme="dark")
    elif logo == "text_only_svg":
        project = _empty_project("text")
        (project / "source" / "logo.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 120" width="600" height="120">'
            '<text x="20" y="92" font-size="88" fill="#FFFFFF">muse</text></svg>', encoding="utf-8")
        cfg = _config("source/logo.svg", theme="dark")
    else:
        # Light theme: the wordmark is dark text, so the white glint band is observable.
        project, cfg = _empty_project("none"), _config("", theme="light")
    return scenes(_timeline(hook=hook), cfg, project, lang, style="kinetic", fps=FPS)["intro"]


def card_params(lang, number, total, title):
    return card_scene_params(lang, "a", number, total, title)


def card_scene_params(lang, card_id, number, total, title):
    cards = [{"id": card_id, "start": 6.0, "end": 7.2, "number": number, "total": total, "title": title}]
    return scenes(_timeline(cards=cards), _config("source/logo-dark.svg"), MUSE, lang,
                  style="kinetic", fps=FPS)[f"card-{card_id}"]


def outro_params(lang, title, url="example.com"):
    cfg = _config("source/logo-dark.svg")
    cfg["repo"] = url
    sub = "470+ models · 7 vendors · Bilingual" if lang == "en" else "470+ 模型 · 7 大厂商 · 中英双语"
    cfg["end_card"][lang] = {"title": title, "subtitle": sub}
    return scenes(_timeline(), cfg, MUSE, lang, style="kinetic", fps=FPS)["outro"]


class KineticStageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls._pw = sync_playwright().start()
        cls.browser = cls._pw.chromium.launch()
        cls.page = cls.browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        cls.tmp = Path(tempfile.mkdtemp(prefix="kinetic-frames-"))
        cls._scenes = {}
        cls._current = None
        cls._count = 0

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    @classmethod
    def load(cls, params):
        """Make the page show `params`: render_scene writes a single frame (the scene keeps its own
        duration — the card exit and the sheen deadlines are timed off it); a cached scene only
        needs navigating back."""
        key = scene_key(params)
        if key not in cls._scenes:
            out = cls.tmp / key
            short = dict(params, fps=1 / params["duration"])
            render_scene(short, out, cls.page)
            cls._scenes[key] = out
        elif cls._current != key:
            cls.page.goto((cls._scenes[key] / "scene.html").resolve().as_uri())
            cls.page.evaluate("() => window.ready")
        cls._current = key

    @classmethod
    def render(cls, params, t):
        """Render one transparent frame of `params` at time t."""
        cls.load(params)
        cls.page.evaluate("t => window.seek(t)", t)
        cls._count += 1
        path = cls.tmp / f"frame-{cls._count:04d}.png"
        cls.page.screenshot(path=str(path), omit_background=True)
        return Image.open(path).convert("RGBA")

    @classmethod
    def dom(cls, params, t, script):
        """Seek to t and evaluate `script` in the scene page."""
        cls.load(params)
        cls.page.evaluate("t => window.seek(t)", t)
        return cls.page.evaluate(script)

    shot = render

    def test_intro_transparent_at_start_and_logo_locked(self):
        for lang in ("zh", "en"):
            p = intro_params(lang, logo="svg")
            self.assertEqual(self.render(p, 0.0).getchannel("A").getextrema()[1], 0, lang)
            lock = self.render(p, p["marks"]["logo_lock"] + 0.3)
            self.assertGreater(lock.crop((760, 440, 1160, 640)).getchannel("A").getextrema()[1], 200, lang)
            self.assertEqual(lock.getpixel((20, 20))[3], 0, lang)

    def test_logo_variants_reveal(self):
        for variant in ("png", "text_only_svg", "none"):
            img = self.render(intro_params("en", logo=variant), 1.6)
            self.assertGreater(img.crop((460, 390, 1460, 690)).getchannel("A").getextrema()[1], 200, variant)

    def test_seek_is_deterministic(self):
        p = intro_params("en", logo="svg", hook="Pick the [right model].")
        t = p["marks"]["hook_at"] + 0.3                       # flip in progress
        a = self.shot(p, t)
        self.shot(p, t + 2.0)
        b = self.shot(p, t)
        self.assertEqual(a.tobytes(), b.tobytes())
        q = outro_params("zh", title="选型[不再纠结]。")
        t = 1.1                                               # subtitle counting in progress
        a = self.shot(q, t)
        self.shot(q, t + 1.5)
        b = self.shot(q, t)
        self.assertEqual(a.tobytes(), b.tobytes())

    def test_flap_keeps_headline_steady(self):
        """The centred hook line must not reflow sideways while the keyword flips cards."""
        for lang, hook in (("en", "Pick the [right model]."), ("zh", "选模型，[不再靠猜]。")):
            p = intro_params(lang, logo="svg", hook=hook)
            hook_at = p["marks"]["hook_at"]
            lefts = []
            for d in (0.25, 0.35, 0.45, 0.55, 0.65):          # flip window, then settled
                alpha = self.render(p, hook_at + d).crop((0, 400, 1920, 640)).getchannel("A")
                lefts.append(alpha.point(lambda v: 255 if v > 128 else 0).getbbox()[0])
            self.assertLessEqual(max(lefts) - min(lefts), 1, (lang, lefts))

    def test_flap_settles_on_keyword(self):
        for lang, hook, keyword in (("en", "Pick the [right model].", "rightmodel"),
                                    ("zh", "选模型，[不再靠猜]。", "不再靠猜")):
            p = intro_params(lang, logo="svg", hook=hook)
            hook_at = p["marks"]["hook_at"]
            before = self.dom(p, hook_at + 0.1, FLAPS)
            self.assertEqual(len(before), len(keyword), lang)
            self.assertTrue(all(f["opacity"] == 0 for f in before), (lang, before))
            mid = self.dom(p, hook_at + 0.3, FLAPS)
            self.assertNotEqual("".join(f["text"] for f in mid), keyword, lang)
            done = self.dom(p, p["marks"]["highlight_at"], FLAPS)
            self.assertEqual("".join(f["text"] for f in done), keyword, lang)
            for f in done:
                self.assertAlmostEqual(f["a"], 1, places=2, msg=lang)
                self.assertAlmostEqual(f["d"], 1, places=2, msg=lang)
                self.assertGreaterEqual(f["opacity"], 0.999, lang)

    def test_outro_subtitle_counts(self):
        for lang, title in (("zh", "选型[不再纠结]。"), ("en", "Choose [with confidence].")):
            p = outro_params(lang, title=title)
            late = self.dom(p, 2.0, COUNTS)
            early = self.dom(p, 0.8, COUNTS)
            self.assertEqual([c["text"] for c in late], ["470", "7"], lang)
            self.assertEqual([c["width"] for c in early], [c["width"] for c in late], lang)
            for e, l in zip(early, late):
                self.assertLess(int(e["text"].replace(",", "")), int(l["text"].replace(",", "")), lang)

    def test_count_thousands_and_emoji(self):
        p = intro_params("zh", logo="svg", hook="共 [1,200 个] 模型")
        counts = self.dom(p, p["marks"]["highlight_at"] + 0.2, COUNTS)
        self.assertEqual([c["text"] for c in counts], ["1,200"])
        q = intro_params("zh", logo="svg", hook="[🚀 470+]")
        counts = self.dom(q, q["marks"]["highlight_at"] + 0.2, COUNTS)
        self.assertEqual([c["text"] for c in counts], ["470"])

    def test_scene_without_fx_renders_plain(self):
        p = intro_params("en", logo="svg", hook="Pick the [right model].")
        p.pop("fx")
        img = self.render(p, p["marks"]["highlight_at"] + 0.3)
        self.assertGreater(img.crop((0, 400, 1920, 640)).getchannel("A").getextrema()[1], 200)
        none_js = "() => document.querySelectorAll('.flap, .count').length"
        self.assertEqual(self.dom(p, p["marks"]["highlight_at"], none_js), 0)
        q = outro_params("zh", title="选型[不再纠结]。")
        q.pop("fx")
        self.render(q, 2.0)
        self.assertEqual(self.dom(q, 2.0, none_js), 0)

    def test_card_renders_and_exits(self):
        for lang, title in (("zh", "搜索"), ("en", "Search")):
            p = card_params(lang, number=2, total=9, title=title)
            self.assertGreater(self.render(p, 0.6).crop((0, 60, 1920, 180)).getchannel("A").getextrema()[1], 200, lang)
            self.assertEqual(self.render(p, 1.2).getchannel("A").getextrema()[1], 0, lang)

    def test_long_card_title_fits(self):
        p = card_params("en", number=10, total=12, title="Compare every vendor side by side in one view")
        box = self.render(p, 0.7).getchannel("A").getbbox()
        self.assertGreaterEqual(box[0], 160)
        self.assertLessEqual(box[2], 1760)

    def test_outro_end_card_and_bookend(self):
        for lang in ("zh", "en"):
            title = "选型[不再纠结]。" if lang == "zh" else "Choose [with confidence]."
            p = outro_params(lang, title=title, url="example.com")
            self.assertGreater(self.render(p, 1.5).crop((360, 420, 1560, 520)).getchannel("A").getextrema()[1], 200, lang)
            self.assertGreater(self.render(p, p["marks"]["logo_lock"] + 0.3).crop((660, 420, 1260, 580))
                               .getchannel("A").getextrema()[1], 200, lang)

    def test_card_number_rolls(self):
        p = card_params("zh", number=2, total=9, title="快速选型")
        self.assertEqual(p["fx"]["number"], "roll")
        self.assertEqual(self.dom(p, 0.0, ROLLS), ["1"])        # tens digit 0 is unchanged and does not roll
        self.assertEqual(self.dom(p, 0.8, ROLLS), ["2"])
        q = card_params("zh", number=10, total=12, title="能力矩阵")
        self.assertEqual(self.dom(q, 0.0, ROLLS), ["0", "9"])
        self.assertEqual(self.dom(q, 0.9, ROLLS), ["1", "0"])
        r = card_params("zh", number=1, total=9, title="一页总览")
        self.assertEqual(r["fx"]["number"], "rise")
        self.assertEqual(self.dom(r, 0.6, ROLLS), [])

    def test_card_flip_theme(self):
        p = card_scene_params("zh", "dark", 6, 9, "深色模式")
        self.assertEqual(p["fx"]["entrance"], "flip-theme")
        early = self.dom(p, 0.15, FACES)
        self.assertAlmostEqual(early["front"]["d"], 1.0, places=2)
        self.assertGreater(early["front"]["opacity"], 0.99)
        self.assertAlmostEqual(early["back"]["d"], 0.0, places=2)
        self.assertEqual(early["front"]["title"], "深色模式")
        box = self.dom(p, 0.15, "() => { const r = document.querySelector('.face.front .card-row')"
                                ".getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }")
        px = self.render(p, 0.15).getpixel((int(box[0]) + 20, int((box[1] + box[3]) / 2)))
        self.assertGreater(px[3], 230)                           # plate: opaque dark pixels
        self.assertLess(sum(px[:3]), 120)
        late = self.dom(p, 0.66, FACES)
        self.assertAlmostEqual(late["front"]["d"], 0.0, places=2)
        self.assertAlmostEqual(late["back"]["d"], 1.0, places=2)
        self.assertEqual(late["back"]["title"], early["front"]["title"])

    def test_card_flip_front_holds_for_reading(self):
        """The front face must stay fully readable after the window clears (0.25 s) and before it folds."""
        p = card_scene_params("zh", "dark", 6, 9, "深色模式")
        for t in (0.12, 0.25, 0.38):
            f = self.dom(p, t, FACES)
            self.assertAlmostEqual(f["front"]["d"], 1.0, places=2, msg=t)
            self.assertGreater(f["front"]["opacity"], 0.99, t)
            self.assertAlmostEqual(f["back"]["d"], 0.0, places=2, msg=t)
        folding = self.dom(p, 0.48, FACES)                       # front folding
        self.assertLess(folding["front"]["d"], 0.95)
        self.assertGreater(folding["front"]["d"], 0.05)
        unfolding = self.dom(p, 0.55, FACES)                     # back unfolding
        self.assertGreater(unfolding["back"]["d"], 0.1)
        self.assertLess(unfolding["back"]["d"], 0.99)
        settled = self.dom(p, 0.64, FACES)
        self.assertAlmostEqual(settled["front"]["d"], 0.0, places=2)
        self.assertAlmostEqual(settled["back"]["d"], 1.0, places=2)

    def test_card_title_slides_and_number_pops(self):
        p = card_params("zh", number=2, total=9, title="快速选型")
        js = """() => ({
          title: Array.from(document.querySelectorAll('.card-title .t')).map((e) =>
            new DOMMatrixReadOnly(getComputedStyle(e).transform).e),
          num: (() => { const m = new DOMMatrixReadOnly(getComputedStyle(document.querySelector('.num')).transform);
                        return [m.a, m.f]; })(),
        })"""
        early = self.dom(p, 0.14, js)
        self.assertEqual(len(early["title"]), 4)
        self.assertLess(early["title"][0], -1)                 # even tokens slide in from the left
        self.assertGreater(early["title"][1], 1)               # odd tokens slide in from the right
        self.assertLess(early["title"][2], -1)
        self.assertGreater(early["title"][3], 1)
        self.assertGreater(early["num"][0], 1.02)              # number block pops with a scale-up
        self.assertGreater(early["num"][1], 0.5)
        done = self.dom(p, 0.82, js)
        for x in done["title"]:
            self.assertAlmostEqual(x, 0.0, places=1)
        self.assertAlmostEqual(done["num"][0], 1.0, places=2)
        self.assertAlmostEqual(done["num"][1], 0.0, places=1)

    def test_card_exit_is_directional(self):
        p = card_params("zh", number=2, total=9, title="快速选型")
        js = """() => {
          const rule = new DOMMatrixReadOnly(getComputedStyle(document.querySelector('.card-title .rule')).transform);
          const card = new DOMMatrixReadOnly(getComputedStyle(document.querySelector('.card')).transform);
          return {ruleA: rule.a, cardA: card.a, cardF: card.f};
        }"""
        mid = self.dom(p, 1.12, js)                            # exit 0.85-1.2 s
        self.assertLess(mid["ruleA"], 0.95)                    # rule wipes closed right to left
        self.assertLess(mid["cardA"], 1.0)                     # card lifts and shrinks slightly
        self.assertLess(mid["cardF"], -1.0)
        settled = self.dom(p, 0.82, js)
        self.assertAlmostEqual(settled["ruleA"], 1.0, places=1)
        q = card_scene_params("zh", "dark", 6, 9, "深色模式")
        rule_js = "() => new DOMMatrixReadOnly(getComputedStyle(document.querySelector('.face.back .rule')).transform).a"
        self.assertLess(self.dom(q, 1.12, rule_js), 0.95)      # flip card's back rule wipes closed too

    def test_card_flip_lang(self):
        js = """() => {
          const t = (sel) => document.querySelector(sel + ' .card-title');
          return {front: t('.face.front').textContent, cls: t('.face.front').className,
                  back: t('.face.back').textContent};
        }"""
        p = card_scene_params("zh", "language", 8, 9, "中英双语")
        self.assertEqual(p["fx"]["entrance"], "flip-lang")
        self.assertEqual(p["fx"]["alt_title"], "Bilingual")
        zh = self.dom(p, 0.15, js)
        self.assertEqual(zh["front"], "Bilingual")
        self.assertIn("en", zh["cls"].split())
        self.assertEqual(zh["back"], "中英双语")
        q = card_scene_params("en", "language", 8, 9, "Bilingual")
        en = self.dom(q, 0.15, js)
        self.assertEqual(en["front"], "中英双语")
        self.assertIn("zh", en["cls"].split())
        self.assertEqual(en["back"], "Bilingual")

    def test_card_fx_seek_is_deterministic(self):
        cases = [card_params("zh", 2, 9, "快速选型"),
                 card_scene_params("zh", "dark", 6, 9, "深色模式"),
                 card_scene_params("zh", "language", 8, 9, "中英双语")]
        for p in cases:
            for t in (0.45, 0.55):
                a = self.shot(p, t)
                self.shot(p, t + 0.5)
                b = self.shot(p, t)
                self.assertEqual(a.tobytes(), b.tobytes(), (p["fx"], t))
            self.assertEqual(self.render(p, 1.2).getchannel("A").getextrema()[1], 0, p["fx"])

    def test_logo_glint_stays_inside_logo(self):
        for variant in ("svg", "png", "none"):
            p = intro_params("en", logo=variant)
            self.assertTrue(p["fx"]["glint"], variant)
            off = dict(p, fx=dict(p["fx"], glint=False))
            t = p["marks"]["logo_lock"] + 0.35
            on_img, off_img = self.render(p, t), self.render(off, t)
            mask = _diff_mask(on_img, off_img)
            self.assertGreater(mask.histogram()[255], 50, variant)
            allowed = off_img.getchannel("A").point(lambda v: 255 if v > 0 else 0).filter(ImageFilter.MaxFilter(3))
            outside = ImageChops.subtract(mask, allowed)
            self.assertIsNone(outside.getbbox(), variant)

    def test_bookend_logo_glint_stays_inside_logo(self):
        p = outro_params("zh", title="选型[不再纠结]。")
        self.assertTrue(p["fx"]["glint"])
        off = dict(p, fx=dict(p["fx"], glint=False))
        t = p["marks"]["logo_lock"] + 0.35
        on_img, off_img = self.render(p, t), self.render(off, t)
        mask = _diff_mask(on_img, off_img)
        self.assertGreater(mask.histogram()[255], 50)
        allowed = off_img.getchannel("A").point(lambda v: 255 if v > 0 else 0).filter(ImageFilter.MaxFilter(3))
        self.assertIsNone(ImageChops.subtract(mask, allowed).getbbox())

    def test_bar_glint_stays_on_bar(self):
        base = outro_params("zh", title="选型[不再纠结]。")
        marks = dict(base["marks"], logo_at=3.0)             # card leaves after the glint so the glint has time to finish
        on = dict(base, marks=marks, fx=dict(base["fx"], keyword=[{"effect": "glint", "numbers": []}], glint=False))
        off = dict(on, fx=dict(on["fx"], keyword=[{"effect": "rise", "numbers": []}]))
        t = 0.74 + 0.5 + 0.55                                 # bar finishes at 1.24, glint midpoint at 1.79
        on_img, off_img = self.render(on, t), self.render(off, t)
        mask = _diff_mask(on_img, off_img)
        self.assertGreater(mask.histogram()[255], 50)
        rect = self.dom(on, t, "() => { const r = document.querySelector('.hl .bar').getBoundingClientRect();"
                               " return [r.left, r.top, r.right, r.bottom]; }")
        box = mask.getbbox()
        self.assertGreaterEqual(box[0], rect[0] - 2)
        self.assertGreaterEqual(box[1], rect[1] - 2)
        self.assertLessEqual(box[2], rect[2] + 2)
        self.assertLessEqual(box[3], rect[3] + 2)

    def test_bar_glint_sweeps_across(self):
        base = outro_params("zh", title="选型[不再纠结]。")
        marks = dict(base["marks"], logo_at=3.0)
        on = dict(base, marks=marks, fx=dict(base["fx"], keyword=[{"effect": "glint", "numbers": []}], glint=False))
        js = ("() => { const b = document.querySelector('.bar-sheen .band');"
              " return b ? new DOMMatrixReadOnly(getComputedStyle(b).transform).e : null; }")
        xs = [self.dom(on, t, js) for t in (1.60, 1.79, 1.98)]    # glint window 1.49-2.09
        self.assertTrue(all(x is not None for x in xs), xs)
        self.assertLess(xs[0], xs[1])
        self.assertLess(xs[1], xs[2])
        self.assertGreater(xs[1], 20)                             # midpoint has swept inside the bar

    def test_bar_glint_skipped_when_too_late(self):
        base = intro_params("zh", logo="svg", hook="选模型，[不再靠猜]。")
        marks = dict(base["marks"], rise_at=base["marks"]["highlight_at"] + 0.5 + 0.4)   # only 0.15 s left
        on = dict(base, marks=marks, fx=dict(base["fx"], keyword=[{"effect": "glint", "numbers": []}], glint=False))
        off = dict(on, fx=dict(on["fx"], keyword=[{"effect": "rise", "numbers": []}]))
        t = marks["rise_at"] - 0.05
        a, b = self.render(on, t), self.render(off, t)
        self.assertEqual(a.tobytes(), b.tobytes())

    def test_url_underline_tracks_typing(self):
        """While the end-card URL types (char i at 1.0 + i / TYPE_CPS), the underline must reach the
        glyphs already shown instead of trailing one character behind."""
        p = outro_params("en", title="Choose [with confidence].", url="muse.cloudproduct.top")
        cps = 28.0                                            # TYPE_CPS in kinetic.html
        for i in (2, 5, 9, 13, 16, 20):
            alpha = self.render(p, 1.0 + i / cps).convert("RGBA").getchannel("A")
            ink = alpha.crop((500, 628, 1500, 663)).point(lambda v: 255 if v > 128 else 0).getbbox()
            rule = alpha.crop((500, 664, 1500, 674)).point(lambda v: 255 if v > 128 else 0).getbbox()
            self.assertIsNotNone(ink, f"char {i}: no URL glyphs")
            self.assertIsNotNone(rule, f"char {i}: no underline")
            gap = rule[2] - ink[2]                            # underline end - last glyph ink end
            self.assertTrue(-2 <= gap <= 28, f"char {i}: underline trails by {gap}px (ink {ink}, rule {rule})")


if __name__ == "__main__":
    unittest.main()
