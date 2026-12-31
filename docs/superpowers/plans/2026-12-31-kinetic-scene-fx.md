# kinetic 场景化动效 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 kinetic 风格加入按内容自动选择的翻牌、计数、编号滚动、切换卡翻转和扫光。

**Architecture:** 纯函数 `vlib/fx.py:plan` 读时间线、分镜、配置，得出每个场景的效果方案；`stage.scenes` 把它作为 `fx` 参数下发；`kinetic.html` 只负责执行。时间线不变，不重录。

**Tech Stack:** Python 3、GSAP 3.15.1、Playwright Chromium、unittest。

**Spec:** `docs/superpowers/specs/2026-12-31-kinetic-scene-fx-design.md`

## Global Constraints

- 每帧只由 t 决定：动画挂在唯一的暂停时间线上或在 `derived(t)` 里计算；禁止 `Math.random`。
- 只用 2D 变换（`force3D:false`），不用 `rotateX/rotateY/perspective`。
- 不改 `timeline.py`，效果方案不写进 `timeline.json`。
- classic、cinematic 的场景参数与输出不变（`tests/test_stage.py::test_cinematic_params_unchanged`）。
- 居中行在翻牌、计数期间左边界变化 ≤ 1 px。
- 默认只构建中文；`参考项目/` 不动；不推送。
- 测试命令：`python -m unittest discover -s tests -t .`

## Review Focus

1. 复合数字 `24/7`、`9:41`、`10-20`、`3.5`、`1.05M`、`GPT-4`、`2026` 不计数（比 spec 5.1 多排除了数字之间的 `/ : - – ~`，理由是"不硬套"）。→ Task 1
2. 另一语言 `badge` 缺失时，`flip-lang` 退回 `plain`。→ Task 1
3. 项目里没有或读不了 `storyboard.json` 时，`stage.scenes` 不崩溃，按无覆盖处理。→ Task 2
4. 高亮段含 emoji 等非 BMP 字符时，数字区间仍对得上（Python 码点 ↔ JS `Array.from`）。→ Task 3
5. 带千分位的 `1,200` 是一个计数格，终值文本与宽度正确。→ Task 3

---

### Task 1: 效果方案 `vlib/fx.py` 与校验

**Files:**
- Create: `scripts/vlib/fx.py`, `tests/test_fx.py`
- Modify: `scripts/vlib/storyboard.py`（常量与 `validate`）, `scripts/build.py:147-156`

**Interfaces:**
- Produces:
  - `storyboard.KEYWORD_FX = ("auto","flap","count","glint","rise")`、`storyboard.CARD_FX = ("auto","flip-theme","flip-lang","plain")`
  - `fx.numbers(text: str) -> list[list[int]]`：可计数整数的 `[起始码点, 结束码点, 值]`
  - `fx.plan(tl, storyboard: dict | None, config, lang) -> dict`。`enabled: false` 时返回 `{}`，否则：

```python
{"intro": {"keyword": [{"effect": "flap", "numbers": []}], "glint": True},
 "outro": {"keyword": [...], "subtitle_numbers": [[0, 3, 470]], "glint": True},
 "cards": {"dark": {"number": "roll", "entrance": "flip-theme"},
           "language": {"number": "roll", "entrance": "flip-lang", "alt_title": "Bilingual"}},
 "warnings": []}
```

- [ ] **Step 1: 写失败测试** `tests/test_fx.py`。用 muse-p0 的 `storyboard.json`、`project.json` 经 `build_timeline(sb, voice, lang, "kinetic")`（voice 每行给固定时长 2.0）做输入。
  - `numbers`：`"7大厂商"`→`[[0,1,7]]`；`"470+ 模型 · 7 大厂商"` 得 470、7；`"99%"`、`"1,200"`（值 1200）、`"We have 7."` 可计数；`GPT-4 v2 3D 1.05M 3.5 -5 −5 2026 24/7 9:41 10-20 3,5` 全部为 `[]`。
  - 规则顺序：muse zh → intro `flap`、outro `glint`；en 同样；hook 改 `[无需反复纠结与猜测]` → `rise` 且片尾短词 `flap`；`[470+]` → `count`；第二段短词 → `glint`。
  - 覆盖：hook `fx.keyword="rise"` → 片尾 `flap`；强制 `count` 无整数 → `rise` 且 `warnings` 非空；强制 `flip-lang` 而另一语言 `badge` 为空 → `plain` 且有警告；`styles.kinetic.fx.end_keyword="rise"` 生效。
  - 卡片：第 1 章 `number=="rise"`，其余 `"roll"`；zh/en 都是只有 `dark`→`flip-theme`、`language`→`flip-lang`（`alt_title` 为另一语言 badge），`legend` 为 `plain`；callout `"Switch"` 且无种类 → `plain`；callout 同时含主题词和语言词且选择器无法判断 → `plain`；callout `"Decode model names"` 不当作 `mode`。
  - 另一语言 `badge` 缺失时自动判定的语言章节为 `plain`。
  - logo 停留 ≥ 0.8 → `glint True`；`logo_lock` 改到退场前 0.5 s → `False`；`logo_glint:false` → 两处 `False`；`enabled:false` → `{}`。
  - 校验：`validate(sb)` 对首章 `fx={"card":"plain"}`、内容章 `fx={"card":"spin"}`、`fx="x"`、片尾章任意键各报一条错；`validate_project` 对 `styles.kinetic.fx` 为非对象、`enabled:"yes"`、`end_keyword:"spin"`、未知键各报错。
- [ ] **Step 2:** `python -m unittest tests.test_fx` 应失败（`No module named 'vlib.fx'`）。
- [ ] **Step 3: 实现。**
  - `numbers` 匹配 `\d{1,3}(?:,\d{3})+|\d+`，按邻接字符排除：前后为拉丁字母或数字；小数点（前邻 `.`，或后邻 `.数字`）；前邻 `- −`；两个数字之间的 `/ : - – ~ ,`；无逗号的 1900–2100 四位数。
  - 短词阈值：非空白字符 zh ≤ 6、en ≤ 18。
  - 切换识别与种类按 spec 5.4。callout 的识别词按子串，种类英文词按单词匹配；选择器先取 `[A-Za-z0-9]+`，再拆驼峰。取 `do` 为 `click`/`restore` 的步骤。
  - 配置读 `config["styles"]["kinetic"]["fx"]`（逐层容忍 `None`）。
  - logo 停留：片头退场时刻有 hook 为 `hook_at - 0.5`，否则 `rise_at`；片尾为 `outro.end - outro.logo_lock`。
- [ ] **Step 4:** `python -m unittest tests.test_fx tests.test_config` 通过。
- [ ] **Step 5:** 提交 `feat: kinetic 效果方案与 fx 覆盖校验`。

### Task 2: 场景参数下发

**Files:** Modify `scripts/vlib/stage.py:111-139`；Test `tests/test_fx.py`

**Interfaces:**
- Consumes: `fx.plan`
- Produces: kinetic 场景参数 `colors.bg`（`#RRGGBB`）与 `fx`：intro/outro 为上面对应子字典，`card-<id>` 为 `cards[id]`。方案为 `{}` 时不带 `fx` 键。

- [ ] **Step 1: 写失败测试**：muse kinetic `scenes` 中 `card-dark["fx"]["entrance"]=="flip-theme"`、`outro["fx"]["subtitle_numbers"]` 非空；cinematic 参数不含 `fx`、`colors` 无 `bg`；`background.top="#112233"` → `colors["bg"]=="#112233"`；空目录项目（无 storyboard）与内容为 `{` 的 storyboard 都能返回场景。
- [ ] **Step 2:** 运行确认失败。
- [ ] **Step 3: 实现**：仅 `style == "kinetic"` 时读 `project/storyboard.json`（`OSError`、`ValueError` → `None`），`bg` 取 `config.background.top`，否则 `render.theme_colors(theme_of(config), brand)[0]`；`warnings` 逐条 `print("  [warning] ...")`。
- [ ] **Step 4:** `python -m unittest tests.test_fx tests.test_stage` 通过。
- [ ] **Step 5:** 提交 `feat: kinetic 场景下发 fx 参数与背景色`。

### Task 3: 模板——翻牌与计数（删除乱码）

**Files:** Modify `scripts/vlib/kinetic.html`；Test `tests/test_kinetic_stage.py`

**Interfaces:**
- Consumes: `S.fx.keyword[i] = {effect, numbers}`（第 i 个高亮段）、`S.fx.subtitle_numbers`
- Produces: DOM 类 `.flap`（翻牌格）、`.count`（计数格）；`S.fx` 缺失时等同全部 `rise`。

- [ ] **Step 1: 改模板前抽对照帧。** 按 `.vproduce/cache/kinetic/zh/timeline.json` 的时刻，用 ffmpeg 从 `projects/muse-p0/out/muse-p0-kinetic-zh.mp4` 抽：hook 翻牌中（3.2 s 附近）、高亮后、02 号卡 +0.35、`dark` 卡 +0.32、`language` 卡 +0.32、片尾副标题 +1.1、片尾高亮扫光中点、两处 logo 扫光中点。存到 `projects/muse-p0/out/fx-compare/before-*.png`（该目录不入库），时刻记到 `times.json`。
- [ ] **Step 2: 写失败测试**（中英文）：
  - 用 `test_flap_keeps_headline_steady` 替换 `test_scramble_keeps_headline_steady`：en 与 zh hook 在翻牌窗口多个时刻左边界差 ≤ 1 px。
  - 翻牌中与 `count` 中各做一次乱序 seek，`tobytes()` 相等。
  - 翻牌结束后 `.flap` 文本拼起来等于关键词；窗口起点之前这些格子不可见。muse zh/en 在 `highlight_at` 时全部落定。
  - `outro` 副标题 t=2.0 时 `.count` 文本为 `470`、`7`；t=0.8 时数值更小；两时刻 `offsetWidth` 相同。
  - hook `"共 [1,200 个] 模型"` 终值文本 `1,200`，单个 `.count`；`"[🚀 470+]"` 的 `.count` 为 `470`。
  - 去掉 `fx` 的参数正常渲染，且页面没有 `.flap`、`.count`。
- [ ] **Step 3: 实现**（spec 6.1、6.2）：
  - 删 `SCRAMBLE_DUR`、`scramble` 参数和 `.c` 乱码拆分；`hash` 保留。
  - `TOKEN` 前加千分位分支，使一个数字落在同一 token 内；计数格 `display:inline-block`、终值定宽、右对齐、`tabular-nums`，数值 `round(v * kin.out(p))`，时长 `min(0.8, 高亮条开始 - 起始)`。
  - 翻牌 token 不参与 `rise`（序号照算）。窗口 = 段首 token 升起时刻 → 高亮条开始；`stagger = max(0.015, min(zh 0.06 / en 0.04, (窗口 - 0.26) / (n-1)))`；单字时长 `min(0.26, max(0.182, 窗口 - (n-1)*stagger))`，两次翻页按 0.06:0.07 缩放。
  - 过渡牌取本行其它非空白非标点字符（en 限拉丁字母数字），`hash(i, k)` 选，不与目标或上一张相同；无候选则直接用目标字；宽于格子时 `scaleX` 压到格宽。
  - 翻转时 `opacity = 0.55 + 0.45 * scaleY`。
- [ ] **Step 4:** `python -m unittest tests.test_kinetic_stage` 通过。
- [ ] **Step 5:** 提交 `feat: kinetic 高亮词翻牌与数字计数，替换乱码`。

### Task 4: 模板——编号滚动与切换卡翻转

**Files:** Modify `scripts/vlib/kinetic.html`；Test `tests/test_kinetic_stage.py`

**Interfaces:**
- Consumes: 卡片 `S.fx = {number, entrance, alt_title?}`、`C.bg`、`S.number`
- Produces: DOM `.roll`（滚动列）、`.face.front` / `.face.back`

- [ ] **Step 1: 写失败测试**：
  - 2 号卡 `number:"roll"`：读 `.roll` 在 t=0 与 t=0.8 时遮罩内可见的数字，分别为 `1`、`2`；十位没有 `.roll`。10 号卡两位都有。
  - `flip-theme`：t=0.15 只见 `.front`（底板区域有不透明的深色像素，light 主题），t=0.6 只见 `.back`；两面标题文本相同。
  - `flip-lang`：`.front` 标题为 `alt_title`（zh 场景时其元素带 `en` 类），`.back` 为本语言标题。
  - 三种卡片在 t=0.3、0.38 乱序 seek 逐字节一致；t=1.2 全透明。
- [ ] **Step 2:** 运行确认失败。
- [ ] **Step 3: 实现**（spec 6.3、6.4）：卡片行构建抽成一个函数供两面复用（标题先缩、编号后缩的规则不变）；`.face` 为满屏层、`transform-origin: 960px 118px`，对它做 `scaleY` 和 `brightness`（翻折时 0.75）。正面去掉 `[ ]`，`flip-theme` 底板 `background: fg; color: bg; padding: 16px 36px; border-radius: 16px`。时序：正面淡入 0–0.08；0.22 正面收起 0.10 s；0.32 背面展开 0.12 s；0.44 细线与高亮 0.35 s；出场不变。非翻转卡动作不变，仅编号按 `roll` 从 0.12 s 起 0.45 s、各位间隔 0.06 s。
- [ ] **Step 4:** `python -m unittest tests.test_kinetic_stage` 通过。
- [ ] **Step 5:** 提交 `feat: kinetic 章节编号滚动与切换卡翻转`。

### Task 5: 模板——扫光

**Files:** Modify `scripts/vlib/kinetic.html`；Test `tests/test_kinetic_stage.py`

**Interfaces:**
- Consumes: `S.fx.glint`（logo）、`S.fx.keyword[i].effect == "glint"`
- Produces: DOM `.sheen`（带光带的遮罩容器）

- [ ] **Step 1: 写失败测试**：
  - svg、png、纯品牌名三种标志：锁定 + 0.35 s 时，开与关 `glint` 两帧有差异，且差异像素全部落在关闭帧 alpha>0 处（允许 1 px 抗锯齿膨胀）；书挡同理测 svg。
  - 高亮条：`glint` 段在条画完后 0.55 s 时与 `rise` 帧有差异，差异在高亮条范围内。
  - `rise_at` 调到高亮画完后 0.4 s（可用时间 < 0.3 s）时两帧一致。
- [ ] **Step 2:** 运行确认失败。
- [ ] **Step 3: 实现**（spec 6.5）：光带位置在 `derived(t)` 里算，区间外 `display:none`。logo：起点 `lock + 0.05`，时长 0.6 s，倾斜 20°，宽 35%，峰值 0.5，SVG/位图用 `mask-image: url(S.logo)`，品牌名用 `background-clip:text`。高亮条：画完后 0.25 s 起 0.6 s，`mix-blend-mode: screen`，峰值 0.45。截止时刻：hook `rise_at`，片尾标题 `logo_at - 0.45`，片头 logo 为其退场时刻，书挡为场景时长；可用 < 0.6 s 压缩，< 0.3 s 不做。
- [ ] **Step 4:** `python -m unittest discover -s tests -t .` 全部通过。
- [ ] **Step 5:** 提交 `feat: kinetic logo 与高亮条扫光`。

### Task 6: 文档与端到端验收

**Files:** Modify `references/arcade-style.md`, `references/storyboard.md`, `SKILL.md`, `references/operations.md`

- [ ] **Step 1: 文档**：`arcade-style.md` 改写 hook 乱码描述并加"场景化动效"规则与动作；`storyboard.md` 加 `fx` 字段；`SKILL.md` 更新 kinetic 描述与 `styles.kinetic.fx`；`operations.md` 加调参位置与排查。用 Grep 搜 `scramble|乱码` 确认无残留。
- [ ] **Step 2:** `python scripts/build.py --project projects/muse-p0 --style kinetic --from compose`（默认 zh）；日志里不得出现重新录制。
- [ ] **Step 3:** `python scripts/check.py`（按其现有参数指向 muse-p0 kinetic zh），6/6 PASS。
- [ ] **Step 4:** 按 `times.json` 抽 `after-*.png`，与 `before-*.png` 并排拼成 `fx-compare/compare.jpg`，自己逐格核对后交给用户。
- [ ] **Step 5:** 提交 `docs: kinetic 场景化动效说明`。
