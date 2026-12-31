# kinetic 第三种效果风格 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 vproduce 新增 `kinetic` 效果风格：以 GSAP 驱动片头/章节卡/片尾动效，借鉴 cinetic 的缓动、运动模糊与交付规格，在 20 MB 预算内输出更清晰、更有动感、中英文皆可用的 1920×1080 演示视频。

**Architecture:** 沿用现有"真实页面录制 → PIL 逐帧合成 → ffmpeg"管线。`kinetic` 与 `cinematic` 一样用 HTML 场景（新模板 `kinetic.html` + 本地内联 GSAP）逐帧 `seek(t)` 截透明 PNG 叠加；新增章节卡（踩 BGM 节拍）、对数缩放 + 快门采样运动模糊的镜头、弹性 callout；编码端改为按风格的预算/帧率/色彩规格。classic 与 cinematic 的输出行为保持不变。

**Tech Stack:** Python 3.12、Playwright Chromium、Pillow、numpy、ffmpeg/libx264、GSAP 3.15.1（gsap core + CustomEase + DrawSVGPlugin）、Inter 字体（OFL）。

**Spec:** 本文第 0 节「设计规格」（来源：2026-12-31 会话中的可行性分析与用户确认）。

---

## 0. 设计规格

用户已确认：
1. kinetic 体积预算 **20 MB**（classic/cinematic 仍按 `qa.max_mb`，默认 10 MB）。
2. **清晰度优先，帧率可提升**：只有当 60 fps 的清晰度不低于现有基线（30 fps @ 10 MB）时才输出 60 fps，否则 30 fps（码率翻倍换清晰度）。
3. **默认中文，必须支持英文**：kinetic 的所有元素在 `--lang zh` / `en` / `all` 下都可用。
4. 不需要竖屏。

kinetic 风格要素（逐条对应任务）：

| 要素 | 规格 | 任务 |
|---|---|---|
| 风格注册 | `STYLES` 增加 `kinetic`；响度 −14 LUFS；输出名 `<slug>-kinetic-<lang>.mp4` | 1 |
| 预算/帧率 | kinetic 强制 `qa.max_mb=20`、`video.fps="auto"`；可用 `styles.kinetic.*` 覆盖；auto 规则：`video_kbps ≥ FPS60_MIN_KBPS` 时 60 fps 否则 30 fps | 1、10 |
| 缓动 | 移植 cinetic 曲线：out(0.16,1,0.3,1)、soft(0.22,1,0.36,1)、in_out(0.87,0,0.13,1)、glide(0.76,0,0.24,1)、in(0.7,0,0.84,0)、back(0.34,1.36,0.64,1) | 2 |
| 镜头 | kinetic：0.9 s、glide 缓动、对数空间缩放；镜头运动期间快门采样运动模糊（快门 0.42 帧，2 px 间距，最多 8 次采样）；不加持续 creep（会吃码率） | 2、7 |
| 章节卡 | 每个内容章节开头 1.2 s 章节卡（编号滚动 + 标题遮罩上升 + 下划线），窗口同时缩到 0.88 并下移 70 px；内容章节起点吸附到 BGM 节拍（100 BPM，0.6 s）；首句旁白在章节起点 +1.5 s | 3、6、7 |
| 片头/片尾 | GSAP 时间轴：SVG logo 描边绘制（DrawSVG）→ 填充，`<text>` 用裁剪擦除；位图 logo 用遮罩擦除；无 logo 用文字标；hook 逐词遮罩上升，`[关键词]` 中的拉丁字符确定性"乱码解码"后上高亮条；片尾标题/副标题/URL 打字/书挡 logo/波纹 | 5、6 |
| Callout | back 缓动弹出（0.86→1.0 缩放） | 7 |
| 字体 | 英文 Inter（SemiBold/Bold，随仓库分发），中文沿用系统字体（Noto Sans SC 优先于雅黑于 HTML 中） | 5、7 |
| 音效 | 遵循 cinetic：去掉 riser/whoosh/shimmer；保留点击；每张章节卡一个干脆的 `pop`；片头/片尾 logo 锁定时 `hit` | 8 |
| 录制动态 | 所有风格：`scroll` / `type` 执行期间持续截帧（修复滚动、打字"跳变"）；kinetic 60 fps 时采集目标提升到 64 fps 有效帧率 | 4 |
| 编码 | kinetic：master 用 BT.709 矩阵转换并打色彩标记；交付两遍编码参数由 Task 10 实测选出 | 9、10 |
| QA | `check.py` 按风格校验帧率、体积、过渡静音阈值（kinetic 3.0 s） | 9 |

## Global Constraints

- 在新分支 `feature/kinetic-style`（从 `develop` 切出）上工作；每个任务结束提交一次，commit message 用简体中文并以 `Co-Authored-By: Claude <noreply@anthropic.com>` 结尾。
- classic 与 cinematic：timeline JSON、场景参数（`scene_key`）、渲染结果、音效 cue 列表、编码参数必须与改动前一致（现有测试全部保持通过）。唯一例外是 Task 4 的录制改进（对新录制生效，已有录制缓存仍然有效）。
- 渲染期间不得访问网络：GSAP 与 Inter 必须从仓库本地文件内联/加载。
- GSAP 只引入 `gsap.min.js`、`CustomEase.min.js`、`DrawSVGPlugin.min.js`（3.15.1，保留文件头版权与许可声明）；**不使用 ScrambleTextPlugin**（依赖 `Math.random`，乱序 seek 不确定）。
- HTML 场景中每一帧必须是时间 t 的纯函数：主时间轴 `gsap.timeline({paused: true})`，`window.seek(t)` 只调用 `tl.totalTime(t, true)` 和确定性派生函数。
- 语言仅 `zh`、`en`；默认 `--lang zh`。
- 输出固定 1920×1080；不做竖屏。
- 测试框架为 unittest，运行：`python -m unittest discover -s tests -t . -v`（仓库根目录）。

## Review Focus

1. **logo 形态各异**：PNG logo、缺失 logo、只含 `<text>` 的 SVG logo，kinetic 片头都应正常显示内容 → Task 6 测试 `test_logo_variants_reveal`。
2. **超长文案**：40+ 字符的英文章节标题/hook 应自动缩小字号、不越出画面 → Task 6 测试 `test_long_card_title_fits`。
3. **极简分镜**：只有 intro + outro（无内容章节）或只有一个章节时，kinetic timeline 不产生章节卡且不崩溃 → Task 3 测试 `test_kinetic_without_content_chapters`。
4. **乱序 seek 与缓存失效**：并行 worker / 续跑下 HTML 帧一致；帧率 30↔60 切换必须使场景缓存与录制缓存失效 → Task 6 `test_seek_is_deterministic`、Task 5 `test_scene_key_tracks_fps_and_style`、Task 4 `test_auto_cache_tracks_target_fps`。
5. **英文路径**：`--lang en` 下 hook、章节卡、片尾、字幕字体全部可用 → Task 5/6 测试同时覆盖 zh 与 en，Task 11 端到端构建 `--lang all`。

---

### Task 1: 风格注册、风格配置合并与预算/帧率规则

**Files:**
- Modify: `scripts/vlib/config.py:122-155`
- Create: `scripts/vlib/budget.py`
- Modify: `scripts/compose.py:19-23,128-131`（改为从 `vlib.budget` 导入并重新导出 `AUDIO_KBPS, MIN_VIDEO_KBPS, MAX_VIDEO_KBPS, SIZE_HEADROOM, video_kbps`）
- Modify: `scripts/build.py:135-136`（校验 `styles` 必须是对象）
- Test: `tests/test_config.py`、新建 `tests/test_budget.py`

**Interfaces:**
- Produces（config.py）：
  - `STYLES = ("classic", "cinematic", "kinetic")`；`STYLE_LUFS["kinetic"] = -14.0`
  - `BOOKEND_STYLES = ("cinematic", "kinetic")` —— 使用 HTML 片头片尾的风格
  - `STYLE_FORCED = {"kinetic": {"qa": {"max_mb": 20}, "video": {"fps": "auto"}}}`
  - `apply_style(config: dict) -> dict`：返回新 dict = `_merge(_merge(config, STYLE_FORCED.get(style, {})), (config.get("styles") or {}).get(style, {}))`；幂等；不修改入参。
- Produces（budget.py）：
  - 常量 `AUDIO_KBPS=128, SIZE_HEADROOM=0.95, MIN_VIDEO_KBPS=300, MAX_VIDEO_KBPS=8000`（从 compose.py 迁入）、`FPS60_MIN_KBPS = 2500`（初值，Task 10 校准）
  - `video_kbps(max_bytes, duration, audio_kbps=AUDIO_KBPS, headroom=SIZE_HEADROOM) -> int`（原样迁入）
  - `max_bytes(config: dict) -> int`：`int(float(qa.max_mb 或 10) * 1024 * 1024)`
  - `output_fps(config: dict, total: float) -> int`：`video.fps` 为 30/60 时直接返回；`"auto"` 时 `60 if video_kbps(max_bytes(config), total) >= FPS60_MIN_KBPS else 30`；缺省 30。
  - `capture_target_fps(fps: int) -> float`：`34.0 if fps <= 30 else 64.0`

- [ ] **Step 0: 切分支** `git checkout -b feature/kinetic-style develop`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_config.py 追加
def test_kinetic_style_registered(self):
    self.assertEqual(style_of({"style": "kinetic"}), "kinetic")
    self.assertEqual(target_lufs({"style": "kinetic"}), -14.0)
    self.assertEqual(output_stem({"slug": "x", "style": "kinetic"}, "zh"), "x-kinetic-zh")
    self.assertEqual(cache_dir("/tmp/p", "zh", "kinetic"), Path("/tmp/p/.vproduce/cache/kinetic/zh"))

def test_apply_style_forces_kinetic_budget_but_styles_block_wins(self):
    base = {"style": "kinetic", "qa": {"max_mb": 10, "min_similarity": 0.85}}
    self.assertEqual(apply_style(base)["qa"], {"max_mb": 20, "min_similarity": 0.85})
    self.assertEqual(apply_style(base)["video"]["fps"], "auto")
    own = dict(base, styles={"kinetic": {"qa": {"max_mb": 15}}})
    self.assertEqual(apply_style(own)["qa"]["max_mb"], 15)
    self.assertEqual(apply_style(apply_style(own)), apply_style(own))   # 幂等
    self.assertEqual(apply_style({"qa": {"max_mb": 10}})["qa"]["max_mb"], 10)  # classic 不受影响
    self.assertEqual(base["qa"]["max_mb"], 10)                          # 不修改入参
```

```python
# tests/test_budget.py
from vlib.budget import capture_target_fps, max_bytes, output_fps, video_kbps, FPS60_MIN_KBPS
MB = 1024 * 1024
class BudgetTest(unittest.TestCase):
    def test_max_bytes(self):
        self.assertEqual(max_bytes({"qa": {"max_mb": 20}}), 20 * MB)
        self.assertEqual(max_bytes({}), 10 * MB)
    def test_output_fps_fixed_and_default(self):
        self.assertEqual(output_fps({}, 80.0), 30)
        self.assertEqual(output_fps({"video": {"fps": 60}}, 300.0), 60)
    def test_output_fps_auto_prefers_clarity(self):
        cfg = {"qa": {"max_mb": 20}, "video": {"fps": "auto"}}
        short = next(d for d in range(10, 200) if video_kbps(20 * MB, d) < FPS60_MIN_KBPS) - 1
        self.assertEqual(output_fps(cfg, short), 60)
        self.assertEqual(output_fps(cfg, short + 1), 30)
        self.assertEqual(output_fps(cfg, 90.0), 30)       # 典型 90 s 视频保持 30 fps、码率翻倍
    def test_capture_target(self):
        self.assertEqual((capture_target_fps(30), capture_target_fps(60)), (34.0, 64.0))
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_config tests.test_budget -v` → ImportError / AssertionError
- [ ] **Step 3: 实现** 上述 Interfaces；`compose.py` 删除本地常量与 `video_kbps`，改为 `from vlib.budget import AUDIO_KBPS, MAX_VIDEO_KBPS, MIN_VIDEO_KBPS, SIZE_HEADROOM, video_kbps`（`tests/test_compose.py` 不改仍通过）；`build.validate_project` 在 `styles` 存在且不是 dict 时报 `styles must be an object keyed by style name`。
- [ ] **Step 4: 全量测试通过** `python -m unittest discover -s tests -t . -v`
- [ ] **Step 5: 提交** `git commit -m "feat: 注册 kinetic 风格并加入按风格的预算与帧率规则"`

---

### Task 2: 缓动曲线、快门采样工具与镜头对数缩放

**Files:**
- Create: `scripts/vlib/motion.py`
- Modify: `scripts/vlib/camera.py:42-54`
- Test: 新建 `tests/test_motion.py`，追加 `tests/test_camera.py`

**Interfaces:**
- Produces（motion.py）：
  - `cubic_bezier(x1, y1, x2, y2) -> Callable[[float], float]`：输入夹到 [0,1]，f(0)=0、f(1)=1；用牛顿迭代 + 二分回退求 x(s)=u。
  - 预设函数：`ease_out`(0.16,1,0.3,1)、`soft`(0.22,1,0.36,1)、`in_out`(0.87,0,0.13,1)、`glide`(0.76,0,0.24,1)、`ease_in`(0.7,0,0.84,0)、`back`(0.34,1.36,0.64,1)
  - `SHUTTER = 0.42`、`BLUR_SPACING = 2.0`、`MAX_BLUR_SAMPLES = 8`
  - `shutter_times(t: float, fps: float, n: int, shutter=SHUTTER) -> tuple[float, ...]`：n==1 返回 `(t,)`；否则 `t + shutter * ((j + 0.5) / n - 0.5) / fps`，j=0..n-1。
  - `blur_samples(travel_px: float, spacing=BLUR_SPACING, cap=MAX_BLUR_SAMPLES) -> int`：`max(1, min(cap, ceil(travel_px / spacing)))`
- Produces（camera.py）：`camera_at(t, keys, move=CAMERA_MOVE, ease=ease_in_out, log_zoom=False)`；`log_zoom=True` 时缩放按 `exp(lerp(ln a, ln b, u))` 插值，中心点仍线性插值。默认参数行为与现在完全一致。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_motion.py
from vlib.motion import back, blur_samples, cubic_bezier, ease_in, ease_out, glide, in_out, shutter_times, soft
class EaseTest(unittest.TestCase):
    def test_endpoints(self):
        for f in (ease_out, soft, in_out, glide, ease_in, back):
            self.assertAlmostEqual(f(0.0), 0.0, places=6); self.assertAlmostEqual(f(1.0), 1.0, places=6)
            self.assertEqual(f(-1), f(0.0)); self.assertEqual(f(2), f(1.0))
    def test_symmetric_curve_midpoint(self):
        self.assertAlmostEqual(cubic_bezier(0.42, 0, 0.58, 1)(0.5), 0.5, places=4)
        self.assertAlmostEqual(glide(0.5), 0.5, places=4)
    def test_shapes(self):
        self.assertGreater(ease_out(0.1), 0.5)                  # expo-out：10% 时间走过一半以上
        self.assertLess(ease_in(0.5), 0.2)
        self.assertGreater(max(back(i / 100) for i in range(101)), 1.03)   # 约 6% 过冲
        vals = [glide(i / 50) for i in range(51)]
        self.assertEqual(vals, sorted(vals))                    # 单调
class ShutterTest(unittest.TestCase):
    def test_single_sample_is_frame_time(self):
        self.assertEqual(shutter_times(2.0, 60, 1), (2.0,))
    def test_samples_centered_within_shutter(self):
        ts = shutter_times(2.0, 60, 4)
        self.assertEqual(len(ts), 4)
        self.assertAlmostEqual(sum(ts) / 4, 2.0, places=9)
        self.assertAlmostEqual(ts[-1] - ts[0], 0.42 / 60 * 3 / 4, places=9)
    def test_blur_samples(self):
        self.assertEqual((blur_samples(0), blur_samples(3.1), blur_samples(500)), (1, 2, 8))
```

```python
# tests/test_camera.py 追加
def test_log_zoom_midpoint_is_geometric(self):
    from vlib.motion import cubic_bezier
    linear = cubic_bezier(0, 0, 1, 1)
    keys = camera_keys([{"t": 0.0, "do": "camera", "box": [700, 400, 200, 100], "scale": 2.0}])
    _, _, s = camera_at(0.4, keys, move=0.8, ease=linear, log_zoom=True)
    self.assertAlmostEqual(s, 2 ** 0.5, places=3)
    _, _, s_lin = camera_at(0.4, keys, move=0.8, ease=linear)
    self.assertAlmostEqual(s_lin, 1.5, places=3)
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_motion tests.test_camera -v`
- [ ] **Step 3: 实现** motion.py 与 `camera_at` 新参数（`camera.py` 从 `vlib.motion` 不需导入，`ease` 由调用方传入）。
- [ ] **Step 4: 全量测试通过**
- [ ] **Step 5: 提交** `git commit -m "feat: 新增 cinetic 缓动曲线、快门采样工具与镜头对数缩放"`

---

### Task 3: kinetic 时间线（书挡 + 踩拍章节卡）

**Files:**
- Modify: `scripts/vlib/timeline.py`
- Test: `tests/test_timeline.py`

**Interfaces:**
- Consumes: `BOOKEND_STYLES`（Task 1）；`vlib.sound.BEAT`（= 0.6）
- Produces:
  - 常量 `CARD = 1.2`（章节卡时长）、`CARD_LEAD = 1.5`（内容章节起点 → 首句）、`MAX_GAP = {"classic": 1.2, "cinematic": 1.2, "kinetic": 3.0}`
  - `beat_ceil(t: float) -> float`：`round(ceil(t / BEAT - 1e-6) * BEAT, 3)`
  - `max_transition_gap(style: str) -> float`：`MAX_GAP.get(style, 1.2)`
  - `build_timeline(sb, voice, lang, style="classic")`：
    - `style in BOOKEND_STYLES` 时走现有 cinematic 的书挡逻辑（INTRO_STING、OUTRO_LOGO、hook、`stage`）。
    - `style == "kinetic"` 额外：每个内容章节（0 < n < last）的起点吸附到 `beat_ceil`（把前一章的 `end` 延长到该点，保持章节连续）；首句在 `start + CARD_LEAD`；`tl["stage"]["cards"] = [{"id", "start", "end": start + CARD, "number": k, "total": N, "title": badge[lang]}]`，k 从 1 开始，N 为内容章节数。
    - classic / cinematic 输出与改动前逐字节一致。

- [ ] **Step 1: 写失败测试**（沿用文件内已有的 storyboard/voice fixture，按需构造 4 章：intro、a、b、outro）

```python
def test_kinetic_cards_land_on_beat(self):
    tl = build_timeline(SB4, VOICE4, "zh", "kinetic")
    cards = tl["stage"]["cards"]
    self.assertEqual([c["id"] for c in cards], ["a", "b"])
    self.assertEqual([(c["number"], c["total"]) for c in cards], [(1, 2), (2, 2)])
    self.assertEqual(cards[0]["title"], SB4["chapters"][1]["badge"]["zh"])
    for c in cards:
        self.assertAlmostEqual((c["start"] / 0.6) % 1, 0.0, delta=1e-3)
        self.assertAlmostEqual(c["end"] - c["start"], 1.2, places=3)
        first = next(l for l in tl["lines"] if l["chapter"] == c["id"])
        self.assertAlmostEqual(first["start"], c["start"] + 1.5, places=3)
    ch = tl["chapters"]
    self.assertTrue(all(a["end"] == b["start"] for a, b in zip(ch, ch[1:])))
    self.assertIn("intro", tl["stage"]); self.assertIn("outro", tl["stage"])

def test_kinetic_gaps_within_limit(self):
    tl = build_timeline(SB4, VOICE4, "en", "kinetic")
    for a, b in zip(tl["lines"], tl["lines"][1:]):
        self.assertLessEqual(b["start"] - a["end"], max_transition_gap("kinetic"))

def test_kinetic_without_content_chapters(self):
    two = {"chapters": [SB4["chapters"][0], SB4["chapters"][-1]]}
    self.assertEqual(build_timeline(two, VOICE4, "zh", "kinetic")["stage"]["cards"], [])
    one = {"chapters": [SB4["chapters"][0]]}
    self.assertEqual(build_timeline(one, VOICE4, "zh", "kinetic")["stage"]["cards"], [])

def test_classic_and_cinematic_unchanged_by_kinetic(self):
    self.assertNotIn("cards", build_timeline(SB4, VOICE4, "zh", "cinematic")["stage"])
    self.assertNotIn("stage", build_timeline(SB4, VOICE4, "zh", "classic"))
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_timeline -v`
- [ ] **Step 3: 实现**；把 `cinematic = style == "cinematic"` 拆为 `bookends`（书挡）与 `kinetic`（章节卡）两个布尔值。
- [ ] **Step 4: 全量测试通过**
- [ ] **Step 5: 提交** `git commit -m "feat: kinetic 时间线加入踩拍章节卡"`

---

### Task 4: 录制期间持续截帧 + 采集目标帧率

**Files:**
- Modify: `scripts/vlib/record.py:76-116,130-203`
- Modify: `scripts/build.py:54-75,153-160,162-215,237-264`
- Test: `tests/test_record.py`、`tests/test_config.py`

**Interfaces:**
- Consumes: `apply_style`（Task 1）、`output_fps` / `capture_target_fps`（Task 1）
- Produces:
  - `_perform(page, step, root, slow, capture=None)`：`capture: Callable[[], None] | None`。`scroll` 循环中每次迭代调用 `capture()` 代替 `time.sleep(0.03)`；`type` 改为逐字符 `page.keyboard.type(ch)`，每个字符后在 `TYPE_DELAY_MS * slow` 毫秒的墙钟窗口内反复 `capture()`（无 capture 时 sleep）。
  - `record(timeline, page_path, out, slow=None, root=None, wait_until="load", settle_ms=SETTLE_MS, timeout_ms=30000, target_fps=AUTO_TARGET_FPS)`；`slow=None` 时用 `slow_for_fps(fps, target_fps)`。主循环里的截帧逻辑抽成闭包 `capture()`，同时传给 `_perform`。
  - `build.record_is_current(cache, tl, slow, source=None, target_fps=AUTO_TARGET_FPS)`：`slow is None` 时额外要求 `meta.get("target_fps", AUTO_TARGET_FPS) == target_fps`（旧缓存无该字段视为 34，classic 缓存继续有效）。`record_needed(..., target_fps=AUTO_TARGET_FPS)` 透传。
  - `build.main`：设置 `--style` 后执行 `config = apply_style(config)`。
  - `build.run_lang`：timeline 之后计算 `fps = output_fps(config, tl["total"])`、`target = capture_target_fps(fps)`，传给 `record_needed` / `record`，并写入 `record.meta.json` 的 `"target_fps"`。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_record.py 追加
TALL = """<!doctype html><html><body style="margin:0">
<div style="height:3000px;background:linear-gradient(#fff,#000)"></div>
<input id="q" style="position:absolute;left:100px;top:100px;width:300px">
<div id="s" style="position:absolute;top:2000px;height:50px;width:100px">s</div></body></html>"""

def test_scroll_is_captured_mid_motion(self):
    tmp = Path(tempfile.mkdtemp()); page = tmp / "tall.html"; page.write_text(TALL, encoding="utf-8")
    tl = {"total": 2.0, "steps": [{"t": 0.2, "chapter": "x", "do": "scroll", "selector": "#s"}]}
    frames, _, _ = record(tl, page, tmp / "rec", slow=2.0)
    during = [f for f in frames if 0.2 < f["t"] < 0.2 + 0.7]
    self.assertGreaterEqual(len(during), 3)

def test_typing_is_captured(self):
    tmp = Path(tempfile.mkdtemp()); page = tmp / "tall.html"; page.write_text(TALL, encoding="utf-8")
    tl = {"total": 1.6, "steps": [{"t": 0.1, "chapter": "x", "do": "click", "selector": "#q"},
                                  {"t": 0.3, "chapter": "x", "do": "type", "text": "hello world"}]}
    frames, _, _ = record(tl, page, tmp / "rec", slow=2.0)
    self.assertGreaterEqual(len([f for f in frames if 0.3 < f["t"] < 0.3 + 11 * 0.045]), 2)
```

```python
# tests/test_config.py 追加（复用该文件已有的缓存 fixture 写法）
def test_auto_cache_tracks_target_fps(self):
    # meta: {"timeline": h, "slow": 5.0, "slow_auto": True, "source": sig}（不含 target_fps）
    self.assertTrue(record_is_current(cache, tl, None, sig))                    # 旧缓存 = 34
    self.assertFalse(record_is_current(cache, tl, None, sig, target_fps=64.0))
    # 写入 "target_fps": 64.0 后
    self.assertTrue(record_is_current(cache, tl, None, sig, target_fps=64.0))
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_record tests.test_config -v`
- [ ] **Step 3: 实现** 上述 Interfaces。
- [ ] **Step 4: 全量测试通过**（`test_frames_json_monotonic` 等原有用例不得退化）
- [ ] **Step 5: 提交** `git commit -m "feat: 滚动与打字期间持续截帧，采集目标随输出帧率调整"`

---

### Task 5: 引入 GSAP 与 Inter，stage.py 支持多模板、帧率与章节卡场景

**Files:**
- Create: `scripts/vlib/vendor/gsap/gsap.min.js`、`CustomEase.min.js`、`DrawSVGPlugin.min.js`（从 `参考项目/GSAP-master/GSAP-master/dist/` 原样复制）、`scripts/vlib/vendor/gsap/README.md`（版本 3.15.1、来源、许可 https://gsap.com/standard-license 、"不用于与 Webflow 竞争的可视化搭建产品"的提醒）
- Create: `scripts/vlib/fonts/Inter-SemiBold.ttf`、`Inter-Bold.ttf`、`OFL.txt`（下载 https://github.com/rsms/inter/releases 的 v4.1 zip，取 `extras/ttf/` 下对应文件；下载失败则停止并报告，不要换用其他字体）
- Create: `scripts/vlib/kinetic.html`（本任务只放最小骨架：读取 `window.STAGE`、注入 GSAP 占位 `/*__GSAP__*/`、暴露 `window.ready` / `window.seek`；动效在 Task 6）
- Modify: `scripts/vlib/stage.py`
- Test: `tests/test_stage.py`

**Interfaces:**
- Consumes: `style_of`、`BOOKEND_STYLES`（Task 1）；`tl["stage"]["cards"]`、`CARD`（Task 3）
- Produces（stage.py）：
  - `TEMPLATES = {"cinematic": stage.html, "kinetic": kinetic.html}`；`VENDOR = Path(__file__).with_name("vendor") / "gsap"`；`GSAP_FILES = ("gsap.min.js", "CustomEase.min.js", "DrawSVGPlugin.min.js")`；`FONT_DIR = Path(__file__).with_name("fonts")`
  - `template_text(style: str) -> str`：cinematic 原样返回 stage.html；kinetic 返回把 `/*__GSAP__*/` 替换为三个 vendor 文件内容拼接后的 kinetic.html。
  - `inline_svg(path) -> str`：读取 SVG，去掉 `<?xml …?>` 与 `<!DOCTYPE …>`，其余原样返回；非 SVG 返回 `""`。
  - `scenes(tl, config, project, lang, style="cinematic", fps=FPS)`：cinematic 输出的参数与改动前**完全相同**（不新增键）。kinetic 在 base 中额外加入 `"style": "kinetic"`、`"fps": fps`、`"logo_svg": inline_svg(logo)`（tint 时也提供，由模板着色）、`"fonts": {"en": <Inter-SemiBold file URI>, "en_bold": <Inter-Bold file URI>}`；并为每张卡加入 `out[f"card-{id}"] = dict(base, mode="card", start, duration=CARD, number, total, title, marks={})`。
  - `scene_key(params)`：哈希 `template_text(params.get("style", "cinematic"))` + 参数。
  - `frame_count(params)`：`max(1, round(params["duration"] * params.get("fps", FPS)))`；`render_scene` 按 `params.get("fps", FPS)` 计算 seek 时间。
  - `ensure_stage(tl, config, project, lang, cache, fps=FPS)` → `{kind: {"dir", "start", "count", "fps"}}`；风格取 `style_of(config)`。

- [ ] **Step 1: 写失败测试**

```python
KTL = dict(TL, stage=dict(TL["stage"], cards=[{"id": "a", "start": 6.0, "end": 7.2, "number": 1, "total": 1, "title": "搜索"}]))

def test_kinetic_scenes_include_cards(self):
    root = project_dir()
    for lang in ("zh", "en"):
        out = scenes(KTL, {"logo": "source/logo.svg", "style": "kinetic"}, root, lang, style="kinetic", fps=60)
        card = out["card-a"]
        self.assertEqual((card["mode"], card["number"], card["total"], card["title"]), ("card", 1, 1, "搜索"))
        self.assertEqual(frame_count(card), round(1.2 * 60))
        self.assertTrue(out["intro"]["logo_svg"].startswith("<svg"))
        self.assertTrue(out["intro"]["fonts"]["en"].startswith("file:"))

def test_cinematic_params_unchanged(self):
    root = project_dir()
    out = scenes(TL, {"logo": "source/logo.svg"}, root, "en")
    for key in ("style", "fps", "logo_svg", "fonts"):
        self.assertNotIn(key, out["intro"])

def test_scene_key_tracks_fps_and_style(self):
    root = project_dir()
    a = scenes(KTL, {"logo": "source/logo.svg"}, root, "en", style="kinetic", fps=30)["intro"]
    b = scenes(KTL, {"logo": "source/logo.svg"}, root, "en", style="kinetic", fps=60)["intro"]
    c = scenes(KTL, {"logo": "source/logo.svg"}, root, "en")["intro"]
    self.assertEqual(len({scene_key(a), scene_key(b), scene_key(c)}), 3)

def test_kinetic_template_inlines_gsap(self):
    text = template_text("kinetic")
    self.assertNotIn("/*__GSAP__*/", text)
    self.assertIn("GSAP 3.15.1", text)
    self.assertIn("DrawSVGPlugin", text)
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_stage -v`
- [ ] **Step 3: 复制 vendor 文件、下载字体**，校验：`python -c "from PIL import ImageFont; ImageFont.truetype('scripts/vlib/fonts/Inter-Bold.ttf', 40)"` 无报错。
- [ ] **Step 4: 实现** stage.py 改动与 kinetic.html 骨架（骨架中 `seek` 为空操作、`ready` 等待字体）。
- [ ] **Step 5: 全量测试通过**（`StageRenderTest` 等 cinematic 用例不变）
- [ ] **Step 6: 提交** `git commit -m "feat: 引入 GSAP 与 Inter 字体，场景渲染支持 kinetic 模板、帧率与章节卡"`

---

### Task 6: kinetic.html 动效（片头、章节卡、片尾）

**Files:**
- Modify: `scripts/vlib/kinetic.html`
- Test: 新建 `tests/test_kinetic_stage.py`（浏览器测试）

**Interfaces:**
- Consumes: Task 5 的 `window.STAGE` 字段（`mode`、`lang`、`colors`、`logo`、`logo_svg`、`logo_tint`、`logo_aspect`、`brand_name`、`marks`、`hook`、`title`、`subtitle`、`url`、`legal`、`number`、`total`、`fps`、`fonts`）
- Produces: `window.ready: Promise`、`window.seek(t: number): void`（t 为场景内秒数；纯函数）

**实现约束：**
- 启动时：`gsap.registerPlugin(CustomEase, DrawSVGPlugin)`；`gsap.ticker.lagSmoothing(0)`；`gsap.globalTimeline.pause()`；注册缓动 `kin.out`(.16,1,.3,1)、`kin.soft`(.22,1,.36,1)、`kin.inOut`(.87,0,.13,1)、`kin.in`(.7,0,.84,0)、`kin.back`(.34,1.36,.64,1)。
- 全部 DOM 与 tween 在 `ready` 内（`document.fonts.ready` 之后）一次建好，加入 `const tl = gsap.timeline({paused: true})`；`window.seek = t => { tl.totalTime(t, true); derived(t); }`，`derived` 只处理乱码与打字（由 t 计算）。
- 字体：`@font-face` 加载 `STAGE.fonts.en`（600）/ `en_bold`（700），族名 `Inter`；中文栈 `"Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif`；英文栈 `Inter, "Segoe UI", sans-serif`。
- 文本切分沿用 stage.html 的 `segments()` / `TOKEN` 规则（拉丁词整体、CJK 逐字、`[...]` 高亮），每个 token 包一层 `overflow:hidden` 的遮罩 span 做上升。宽度超过上限时每次减 2 px 直到 ≤ 上限或到 40 px。
- 乱码：只对高亮段中的拉丁字母/数字生效；字符池 `ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789`；第 i 个字符在帧 `f = floor(t * fps / 2)` 时取 `pool[hash(i, f) % 36]`（hash 为固定整数混合函数，不用 `Math.random`）；字符按进度从左到右定格为原字符。

**动效时序（时间均相对场景起点，`M` = `STAGE.marks`）：**

| 模式 | 元素 | 时序与缓动 |
|---|---|---|
| intro | SVG logo 形状（path/rect/circle/ellipse/line/polyline/polygon） | 描边色 `--fg`、`vector-effect: non-scaling-stroke`、宽 2 px；`drawSVG: "0%" → "100%"` 0.15 → `M.logo_lock - 0.25`，`kin.inOut`；填充透明度 0→原值、描边透明度→0 于 `M.logo_lock - 0.45` → `M.logo_lock` |
| intro | SVG `<text>` | `clip-path: inset(0 100% 0 0)` → `inset(0 0 0 0)`，0.35 → `M.logo_lock`，`kin.out`；同时 blur 8 px → 0 |
| intro | 位图 logo（`logo_svg` 为空）或 `logo_tint` 的着色 | 位图：移植 stage.html 的 `poseLogo` 遮罩擦除；着色：SVG 内所有图形 `fill/stroke` 设为 `--fg` |
| intro | 无 logo | `brand_name` 文字标按 token 遮罩上升，0.15 起，`kin.out` |
| intro | logo 锁定后 | 缩放 1.0 → 1.03 直到退场；退场于 `M.hook_at - 0.5`（无 hook 时 `M.rise_at`），0.45 s，透明度→0、y −30、blur 12，`kin.in` |
| intro | hook | 字号 zh 104 / en 96，上限宽 1560，中心 y 520；token `yPercent 110 → 0`，0.7 s `kin.out`，起点 `M.hook_at`，间隔 zh 0.04 / en 0.06 × `min(1, 14 / n)`；乱码 `M.hook_at` → `+0.5`；高亮条 `scaleX 0 → 1` 于 `M.highlight_at`，0.5 s `kin.inOut`，字色切到 `--hltext`；退场于 `M.rise_at`，0.6 s，y −40、透明度→0、blur 10，`kin.in` |
| card | 布局 | 中心 y = 118，整体水平居中：编号 `NN`（Inter 700，64 px，`--brand`，等宽数字）+ ` / TT`（Inter 600，30 px，`--fg2`）+ 间距 28 px + 标题（zh 字体 / Inter 600，56 px，`--fg`）；整行上限宽 1560 |
| card | 入场 | 编号每位数字为竖向数字条，`yPercent 100 → 0`，0.45 s `kin.out`，位间隔 0.06；标题 token 遮罩上升自 0.08，间隔 zh 0.03 / en 0.05，0.55 s `kin.out`；标题下 4 px `--brand` 下划线 `scaleX 0 → 1` 自 0.25，0.5 s `kin.inOut` |
| card | 退场 | `duration - 0.35` → `duration`：整体 y −24、透明度→0，`kin.in`；t ≥ duration 时完全透明 |
| outro | 标题/副标题 | 标题 zh 88 / en 84，中心 y 470（无副标题 500），token 遮罩上升自 0.2；高亮条在最后一个 token 入场后 +0.3；副标题 34 px，y 560，0.7 起淡入上移 16 px，`kin.out` |
| outro | URL | 34 px，y 650（无副标题 610）；从 1.0 起按 28 字符/秒逐字显示（`derived` 中按 t 截取），下划线 `scaleX` 同步 |
| outro | 卡片退场 / 书挡 | 卡片于 `M.logo_at - 0.45` 退场 0.45 s `kin.in`；书挡 logo（高 128、宽上限 640，中心 y 500 有 URL 时否则 540）沿用 intro 的 logo 揭示，起点 `M.logo_at`、锁定 `M.logo_lock`；两道波纹、第二个 URL、legal 行与 stage.html 时序一致 |

- [ ] **Step 1: 写失败测试**（`setUpClass` 启动一个 1920×1080 页面；辅助函数 `render(params, t) -> PIL.Image`：`render_scene` 时长设为 1 帧，再 `seek(t)` 截图）

```python
def test_intro_transparent_at_start_and_logo_locked(self):     # zh 与 en 各跑一次
    p = intro_params(lang, logo="svg")
    self.assertEqual(render(p, 0.0).getchannel("A").getextrema()[1], 0)
    lock = render(p, p["marks"]["logo_lock"] + 0.3)
    self.assertGreater(lock.crop((760, 440, 1160, 640)).getchannel("A").getextrema()[1], 200)
    self.assertEqual(lock.getpixel((20, 20))[3], 0)

def test_logo_variants_reveal(self):
    for variant in ("png", "text_only_svg", "none"):
        img = render(intro_params("en", logo=variant), 1.6)
        self.assertGreater(img.crop((460, 390, 1460, 690)).getchannel("A").getextrema()[1], 200, variant)

def test_seek_is_deterministic(self):
    p = intro_params("en", logo="svg", hook="Pick the [right model].")
    t = p["marks"]["hook_at"] + 0.25                      # 乱码进行中
    a = shot(p, t); shot(p, t + 2.0); b = shot(p, t)
    self.assertEqual(a.tobytes(), b.tobytes())

def test_card_renders_and_exits(self):                    # zh「搜索」与 en "Search" 各跑一次
    p = card_params(lang, number=2, total=9, title=title)
    self.assertGreater(render(p, 0.6).crop((0, 60, 1920, 180)).getchannel("A").getextrema()[1], 200)
    self.assertEqual(render(p, 1.2).getchannel("A").getextrema()[1], 0)

def test_long_card_title_fits(self):
    p = card_params("en", number=10, total=12, title="Compare every vendor side by side in one view")
    box = render(p, 0.7).getchannel("A").getbbox()
    self.assertGreaterEqual(box[0], 160); self.assertLessEqual(box[2], 1760)

def test_outro_end_card_and_bookend(self):                # zh 与 en
    p = outro_params(lang, title="选型[不再纠结]。" if lang == "zh" else "Choose [with confidence].", url="example.com")
    self.assertGreater(render(p, 1.5).crop((360, 420, 1560, 520)).getchannel("A").getextrema()[1], 200)
    self.assertGreater(render(p, p["marks"]["logo_lock"] + 0.3).crop((660, 420, 1260, 580)).getchannel("A").getextrema()[1], 200)
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_kinetic_stage -v`
- [ ] **Step 3: 实现** kinetic.html（按上表）。
- [ ] **Step 4: 测试通过**，并人工检查：对 muse-p0 的 logo 用 zh/en 各渲染 intro、一张 card、outro 的若干帧到临时目录，用 Read 工具查看 PNG，确认无错位、无字体回退。
- [ ] **Step 5: 提交** `git commit -m "feat: 用 GSAP 实现 kinetic 片头、章节卡与片尾动效"`

---

### Task 7: 渲染器 kinetic 帧（章节卡窗口姿态、运动模糊镜头、弹性 callout、Inter 字体）

**Files:**
- Modify: `scripts/vlib/render.py`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `motion.glide / soft / ease_out / ease_in / in_out / back / shutter_times / blur_samples`（Task 2）；`camera_at(..., ease, log_zoom)`（Task 2）；`ensure_stage` 返回的 `{"dir","start","count","fps"}` 与 `card-<id>` 键（Task 5）；`tl["stage"]["cards"]`（Task 3）；`stage.FONT_DIR`（Task 5）
- Produces:
  - `Renderer(timeline, frames, actions, lang, cache, logo=None, stage=None, config=None, fps=30)`
  - 常量：`KINETIC_CAMERA_MOVE = 0.9`、`CARD_IN = 0.35`、`CARD_OUT = 0.35`、`CARD_SCALE = 0.12`（窗口缩到 0.88）、`CARD_DROP = 70`、`CALLOUT_POP = 0.14`（0.86 → 1.0）
  - `card_pose(t: float, card: dict) -> float`（模块级函数）：卡片区间外为 0；`ease_out((t - start) / CARD_IN)` 与 `in_out((end - t) / CARD_OUT)` 取较小值。
  - `Renderer.frame(t)`：`style == "kinetic"` 时分派到 `_frame_kinetic(t)`。
  - `_frame_kinetic(t)`：静态背景（同 cinematic 的固定裁剪）；intro 同 cinematic 但窗口上升用 `soft`；当前时间落在某张卡内时：先 `_draw_stage(canvas, f"card-{id}", t)`，再 `_place_window(..., dy=CARD_DROP * k, scale=1 - CARD_SCALE * k)`；outro 同 cinematic 但窗口淡出用 `ease_in`；最后画字幕。
  - kinetic 镜头：`_camera` 调用 `camera_at(t, keys, move=KINETIC_CAMERA_MOVE, ease=glide, log_zoom=True)`；其他风格调用保持原样。
  - 运动模糊：`_page_kinetic(t, cam)`。先用 `shutter_times(t, fps, 2)` 两端的镜头求位移 `travel = |Δcx|·kx + |Δcy|·ky + |ln(s1/s0)|·CONTENT_W/2`（kx、ky 取两端平均缩放下的 `s·CONTENT_W/PAGE_W`、`s·CONTENT_H/PAGE_H`），`n = blur_samples(travel)`；`n == 1` 走原 `_page`；否则对 `shutter_times(t, fps, n)` 每个时刻按 `self._camera(s)` 裁剪缩放（不经单项缓存），用 numpy float32 平均后转回 `Image`。配置 `video.motion_blur: false` 时关闭（默认开）。
  - kinetic 页面缩放滤镜用 `Image.LANCZOS`（其余风格保持 `BICUBIC`）。
  - kinetic callout：入场阶段缩放 `0.86 + CALLOUT_POP * back(u)`，`u = (t - t0) / CALLOUT_IN`，以气泡左下角（锚点侧）为原点缩放；其余时间同现有逻辑。
  - kinetic 字体：`configure_fonts({"en": FONT_DIR / "Inter-SemiBold.ttf", "en-bold": FONT_DIR / "Inter-Bold.ttf", **(config.fonts or {})})`。
  - `_draw_stage` 帧号用 `info.get("fps", STAGE_FPS)`。

- [ ] **Step 1: 写失败测试**

```python
KIN_TL = dict(STAGE_TL, stage=dict(STAGE_TL["stage"], cards=[{"id": "canvas", "start": 4.0, "end": 5.2,
                                                            "number": 1, "total": 1, "title": "Canvas"}]))

class KineticRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache, cls.frames = fake_cache([(0.0, (255, 0, 0))])
        cls.stage = {"intro": {"dir": stage_dir((0, 255, 0, 255)), "start": 0.0, "count": 3, "fps": 60},
                     "outro": {"dir": stage_dir((255, 255, 0, 255)), "start": 9.0, "count": 3, "fps": 60},
                     "card-canvas": {"dir": top_band_dir((0, 0, 255, 255)), "start": 4.0, "count": 72, "fps": 60}}
        cls.r = Renderer(KIN_TL, cls.frames, [], "en", cls.cache, stage=cls.stage,
                         config={"style": "kinetic"}, fps=60)

    def test_card_pose(self):
        card = KIN_TL["stage"]["cards"][0]
        self.assertEqual(card_pose(3.9, card), 0.0)
        self.assertAlmostEqual(card_pose(4.6, card), 1.0, places=3)
        self.assertEqual(card_pose(5.2, card), 0.0)

    def test_window_shrinks_and_card_shows_during_card(self):
        corner = (WIN_X + 8, WIN_Y + BAR_H + 8)               # 静止时属于页面（红色）
        self.assertTrue(near(self.r.frame(6.0).getpixel(corner), (255, 0, 0), 40))
        mid = self.r.frame(4.6)
        self.assertFalse(near(mid.getpixel(corner), (255, 0, 0), 40))   # 卡片期间窗口缩小下移
        self.assertTrue(near(mid.getpixel((960, 110)), (0, 0, 255), 40))  # 顶部卡片层可见

    def test_kinetic_backdrop_static(self):
        strip = (0, 300, 100, 800)
        self.assertEqual(self.r.frame(6.0).crop(strip).tobytes(), self.r.frame(7.5).crop(strip).tobytes())

    def test_motion_blur_only_while_camera_moves(self):
        cache, frames = striped_cache()                       # 3200×1800 黑白竖条纹（每条 8 px）
        acts = [{"t": 6.0, "do": "camera", "box": [700, 400, 200, 100], "scale": 2.0, "point": None}]
        blur = Renderer(TIMELINE, frames, acts, "en", cache, config={"style": "kinetic"}, fps=30)
        sharp = Renderer(TIMELINE, frames, acts, "en", cache,
                         config={"style": "kinetic", "video": {"motion_blur": False}}, fps=30)
        box = (WIN_X + 200, WIN_Y + 200, WIN_X + 600, WIN_Y + 500)
        grey = lambda img: list(img.crop(box).convert("L").getdata())   # noqa: E731
        mid_blur, mid_sharp = grey(blur.frame(6.45)), grey(sharp.frame(6.45))
        self.assertLess(sum(v in (0, 255) for v in mid_blur), sum(v in (0, 255) for v in mid_sharp))
        self.assertEqual(grey(blur.frame(7.5)), grey(sharp.frame(7.5)))  # 镜头静止时无差别

    def test_kinetic_uses_inter(self):
        Renderer(TIMELINE, self.frames, [], "en", self.cache, config={"style": "kinetic"})
        self.assertEqual(FONTS["en"].name, "Inter-SemiBold.ttf")
```

（`top_band_dir`：每帧透明 PNG，仅在 y 60–170 区域填色；`striped_cache`：同 `fake_cache` 但源帧为条纹图。两者在测试文件内实现。）

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_render -v`
- [ ] **Step 3: 实现** 上述 Interfaces；classic/cinematic 分支代码路径不改动。
- [ ] **Step 4: 全量测试通过**，并粗测性能：`python -c` 构造约 10 s 的 kinetic 时间线渲染 60 帧，记录单帧平均耗时（镜头运动帧 / 静止帧），写入提交说明。
- [ ] **Step 5: 提交** `git commit -m "feat: 渲染器支持 kinetic 章节卡、运动模糊镜头与弹性 callout"`

---

### Task 8: kinetic 音效策略

**Files:**
- Modify: `scripts/vlib/sound.py:18,219-226,271-291`
- Modify: `scripts/build.py:220`（`mix(..., style=style)`）
- Test: `tests/test_sound.py`

**Interfaces:**
- Produces:
  - `SFX_KINDS` 增加 `"pop"`；`_sfx_pop(sr) -> np.ndarray`：时长 0.12 s，正弦频率 1200 → 600 Hz 指数滑落，3 ms 起音、25 ms 指数衰减。
  - `sfx_cues(timeline, actions, style="classic")`：classic/cinematic 输出与现在完全一致；`kinetic`：点击 `("click", t, -14.0)`；每张卡 `("pop", card["start"], -13.0)`；`("hit", intro.logo_lock, -8.0)`、`("hit", outro.logo_lock, -10.0)`（存在时）；**不含** whoosh / riser / shimmer。
  - `mix(timeline, actions, cache, out_wav, lufs=-14.0, style="classic")` 透传 style。

- [ ] **Step 1: 写失败测试**

```python
def test_kinetic_cues_are_dry_transients(self):
    tl = dict(STAGE_TIMELINE, stage=dict(STAGE_TIMELINE["stage"],
              cards=[{"id": "a", "start": 6.0, "end": 7.2, "number": 1, "total": 1, "title": "A"}]))
    cues = sfx_cues(tl, [{"do": "click", "t": 8.0}], style="kinetic")
    kinds = {k for k, _, _ in cues}
    self.assertEqual(kinds, {"click", "pop", "hit"})
    self.assertIn(("pop", 6.0, -13.0), cues)
    self.assertIn(("hit", tl["stage"]["intro"]["logo_lock"], -8.0), cues)

def test_pop_is_short_and_front_loaded(self):
    path = Path(tempfile.mkdtemp()) / "pop.wav"
    make_sfx("pop", path)
    data = read_wav(path)
    self.assertAlmostEqual(len(data) / SR, 0.12, delta=0.01)
    peak = int(np.argmax(np.abs(data[:, 0])))
    self.assertLess(peak / SR, 0.012)
```

（`STAGE_TIMELINE` 为 `test_stage_cues` 已用的时间线；若未提取成模块常量，先提取。）

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_sound -v`
- [ ] **Step 3: 实现**
- [ ] **Step 4: 全量测试通过**（`test_stage_cues` 不变）
- [ ] **Step 5: 提交** `git commit -m "feat: kinetic 音效改为干脆的点击、章节卡 pop 与 logo 锁定重音"`

---

### Task 9: 按风格的编码（帧率、BT.709、x264 参数）与 QA

**Files:**
- Modify: `scripts/compose.py`
- Modify: `scripts/check.py:11-13,88-128`
- Modify: `scripts/build.py`（新增 `--fps {30,60,auto}`；`run_lang` 调 `ensure_stage` 由 compose 负责，无需改）
- Test: `tests/test_compose.py`、新建 `tests/test_check.py`

**Interfaces:**
- Consumes: `apply_style`、`BOOKEND_STYLES`（Task 1）；`max_bytes`、`output_fps`、`video_kbps`（Task 1）；`ensure_stage(..., fps)`（Task 5）；`Renderer(..., fps)`（Task 7）；`max_transition_gap`（Task 3）
- Produces（compose.py）：
  - `COLOR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]`
  - `CLASSIC_X264 = ["-preset", "slow"]`；`KINETIC_X264 = ["-preset", "slower"]`（初值，Task 10 校准）
  - `master_args(config) -> list[str]`：kinetic 返回 `["-vf", "scale=out_color_matrix=bt709:out_range=tv", *COLOR_TAGS]`，其余 `[]`。
  - `x264_args(config) -> list[str]`：kinetic 返回 `KINETIC_X264 + COLOR_TAGS`，其余 `CLASSIC_X264`。
  - `encode(lang, cache, master, project, config) -> tuple[dict, int]`：返回 `(tl, fps)`；`fps = output_fps(config, tl["total"])`；`style_of(config) in BOOKEND_STYLES` 时 `ensure_stage(..., fps=fps)`；worker 初始化与 `_render_chunk` 使用该 fps；ffmpeg 输入 `-r fps`。
  - `two_pass(master, mix, out_mp4, kbps, passlog, x264=CLASSIC_X264)`：用 `x264` 替换写死的 `-preset slow`。
  - `compose(...)` 开头 `config = apply_style(config)`；预算用 `max_bytes(config)`。
  - `main()` 中加载配置后同样 `apply_style`。
- Produces（check.py）：
  - `format_ok(video: dict | None, audio, fps: float, expected_fps: int) -> bool`：1920×1080、`abs(fps - expected_fps) < 0.05`、有音轨。
  - `check()`：设定 style 后 `config = apply_style(config)`；体积上限 `max_bytes(config)`；期望帧率 `output_fps(config, tl["total"])`；无旁白静音上限 `max_transition_gap(style_of(config))`（替换写死的 1.2）。
- Produces（build.py）：`--fps` 选项，设置 `config.setdefault("styles", {}).setdefault(style, {}).setdefault("video", {})["fps"] = 30|60|"auto"`（在 `apply_style` 之前写入，保证优先于强制值）。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_compose.py 追加
def test_style_specific_encoder_args(self):
    self.assertEqual(x264_args({}), ["-preset", "slow"])
    self.assertEqual(master_args({}), [])
    kin = {"style": "kinetic"}
    self.assertIn("bt709", x264_args(kin))
    self.assertIn("scale=out_color_matrix=bt709:out_range=tv", master_args(kin))

def test_kinetic_master_is_60fps_bt709(self):
    # 用 test_render 的 fake_cache 思路构造 1.0 s、无 stage 的极简 kinetic 工程（timeline/frames/actions JSON）
    tl, fps = encode("en", cache, cache / "master.mp4", project, apply_style({"style": "kinetic", "video": {"fps": 60}}))
    info = ffprobe_stream(cache / "master.mp4")            # 测试内 ffprobe 辅助函数
    self.assertEqual((fps, info["avg_frame_rate"], info["color_space"]), (60, "60/1", "bt709"))
```

说明：极简工程的 timeline 只有一个章节（无 `stage` 键），因此 kinetic 分支不调用 `ensure_stage`——实现时按 `tl.get("stage")` 是否存在决定是否渲染场景。

```python
# tests/test_check.py
from check import format_ok
class FormatTest(unittest.TestCase):
    def test_expected_fps(self):
        v = {"width": 1920, "height": 1080}
        self.assertTrue(format_ok(v, {"codec_type": "audio"}, 60.0, 60))
        self.assertFalse(format_ok(v, {"codec_type": "audio"}, 30.0, 60))
        self.assertFalse(format_ok(v, None, 30.0, 30))
        self.assertFalse(format_ok({"width": 1280, "height": 720}, {}, 30.0, 30))
```

- [ ] **Step 2: 运行确认失败** `python -m unittest tests.test_compose tests.test_check -v`
- [ ] **Step 3: 实现**
- [ ] **Step 4: 全量测试通过**
- [ ] **Step 5: 提交** `git commit -m "feat: 按风格的编码帧率、BT.709 色彩与 QA 校验"`

---

### Task 10: 编码参数与 60 fps 门槛的实测校准

**Files:**
- Create: `scripts/tools/encode_ab.py`（开发工具，不进入构建流程）
- Modify: `scripts/vlib/budget.py`（`FPS60_MIN_KBPS`）、`scripts/compose.py`（`KINETIC_X264`）
- Modify: `references/operations.md`（新增"kinetic 编码校准"小节记录结果表）

**Interfaces:**
- Produces: `python scripts/tools/encode_ab.py <master60.mp4> --kbps 1500,2000,2500,3000,4000 --presets slow,slower,slower+aq3`
  - 对每个 (preset, fps∈{30,60}, kbps) 做两遍编码（30 fps 变体在编码时加 `-r 30` 从 60 fps master 抽帧，参考帧同样抽帧），用 ffmpeg `ssim` 滤镜求 Y 通道 SSIM 均值，打印表格：`preset, fps, kbps, ssim_y, size_mb`。
  - 另输出基线行：`preset slow, 30 fps, kbps = video_kbps(10 MB, duration)`（即现有 classic 的清晰度）。
  - `slower+aq3` 表示 `-preset slower -x264-params aq-mode=3`。

**判定规则（写死在本任务中，执行者不自行改变）：**
1. `KINETIC_X264` = 在 `30 fps、kbps = video_kbps(20 MB, duration)` 下 SSIM 最高的预设；SSIM 差 < 0.001 时选更快的预设。
2. `FPS60_MIN_KBPS` = 在选定预设下，60 fps 的 SSIM ≥ 基线 SSIM 的最小测试码率；若 4000 kbps 仍达不到，则设为 `MAX_VIDEO_KBPS`（等于 kinetic 永远 30 fps），并在报告中说明。

- [ ] **Step 1: 生成 60 fps master**：`python scripts/build.py --project projects/muse-p0 --style kinetic --fps 60`（会完整录制，约 15 分钟；页面为远程 URL，需要网络。不可达时改用 `projects/openalternative`），master 位于 `projects/muse-p0/.vproduce/cache/kinetic/zh/master.mp4`。
- [ ] **Step 2: 实现 encode_ab.py 并运行**，把完整输出表保存到 `references/operations.md`。
- [ ] **Step 3: 按判定规则更新** `FPS60_MIN_KBPS` 与 `KINETIC_X264`；同步更新 Task 1 的 `test_output_fps_auto_prefers_clarity`（若断言依赖具体时长）。
- [ ] **Step 4: 全量测试通过**
- [ ] **Step 5: 提交** `git commit -m "chore: 实测校准 kinetic 编码预设与 60 fps 码率门槛"`

---

### Task 11: 端到端验收与文档

**Files:**
- Modify: `SKILL.md`（description 与 style 说明加入 kinetic；`--fps`；`styles.<style>` 覆盖块；kinetic 默认 20 MB / −14 LUFS / 帧率规则）
- Modify: `references/arcade-style.md`（新增 "kinetic style" 小节：缓动表、镜头、运动模糊、章节卡时序、片头片尾时序、音效、编码规格）
- Modify: `references/storyboard.md`（kinetic 下 `badge` 即章节卡标题、内容章节踩拍与 1.5 s 首句延迟、建议 badge ≤ 12 个汉字 / 28 个英文字符）
- Modify: `references/operations.md`（kinetic 构建耗时、缓存目录 `.vproduce/cache/kinetic/<lang>/`、录制时长 ≈ 时长 × slow 在 60 fps 下约翻倍、故障排查）

- [ ] **Step 1: 构建中英文**：`python scripts/build.py --project projects/muse-p0 --style kinetic --lang all`
- [ ] **Step 2: 验收检查**，两条都必须全部 PASS：
  - `python scripts/check.py projects/muse-p0/out/muse-p0-kinetic-zh.mp4 --project projects/muse-p0`
  - `python scripts/check.py projects/muse-p0/out/muse-p0-kinetic-en.mp4 --project projects/muse-p0`
- [ ] **Step 3: 人工画面检查**：用 Read 查看 `out/contact-kinetic-zh.jpg`、`contact-kinetic-en.jpg`；再用 ffmpeg 抽取以下时刻的单帧并逐张查看：logo 锁定 +0.3 s、hook 高亮后、每张章节卡中点、一次镜头推进中点、最深缩放帧、片尾标题、书挡 logo。核对：文字锐利、章节卡不被窗口遮挡、字幕不盖住操作目标、英文版无中文残留。
- [ ] **Step 4: 回归检查**：`python scripts/build.py --project projects/muse-p0 --style cinematic --from compose` 能复用缓存完成，`check.py` 全部 PASS（证明 cinematic 未受影响）。
- [ ] **Step 5: 更新文档**（上列 4 个文件），并运行全量测试。
- [ ] **Step 6: 提交** `git commit -m "docs: 补充 kinetic 风格规范、运行手册与验收结果"`

---

## 自检记录

- 规格覆盖：设计规格表每一行均有对应任务（见表中"任务"列）；用户 4 项确认分别落在 Task 1/10（20 MB、帧率规则）、Task 5/6/11（中英文）、Global Constraints（无竖屏）。
- 类型一致性：`apply_style`、`output_fps`、`capture_target_fps`、`max_bytes`、`BOOKEND_STYLES`、`CARD`、`card-<id>` 场景键、`{"dir","start","count","fps"}` 结构、`Renderer(..., fps)`、`sfx_cues(..., style)`、`encode -> (tl, fps)` 在定义任务与使用任务中名称一致。
- 未决参数仅两项且由 Task 10 的固定判定规则决定：`FPS60_MIN_KBPS`、`KINETIC_X264`。
