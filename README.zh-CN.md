# arcade-gen · vproduce

[English](README.md) · **简体中文**

> 面向真实网页的 **Arcade 风格产品演示视频** 自动化生产管线 —— 从一个可访问的网页出发，产出带旁白、动态图形与自动质量验收的 1080p 成片。

`vproduce` 以 Claude Code 技能的形式分发，但每个阶段都是独立的 Python CLI。它在无头 Chromium 中**真实操作**单页应用（本地 HTML 或 `http(s)://` URL），以 2 倍分辨率采集页面帧，再在后处理中合成光标、镜头运动、胶囊标注、字幕、章节卡与动效场景。**页面从不造假**：点击、滚动、输入、上传都发生在真实 DOM 上。

---

## 核心亮点

- **真实页面采集** —— 1600×900 CSS 视口、`deviceScaleFactor: 2`（3200×1800 采集帧）；CSS 动画、输入与滚动统一按自动校准的 `--slow` 倍率时间拉伸，录制时钟与成片时间始终一致。
- **三种可选风格**
  - `classic` —— 还原原始版式：logo 淡入、窗口升起、静态片尾卡、缓慢漂移背景；30 fps、≤ 10 MB、−16 LUFS。
  - `cinematic` —— 3 秒动态图形 logo 片头、片头 `hook` 标题关键词高亮、书挡式片尾 logo 与片尾卡、riser/hit 音效；30 fps、≤ 10 MB、−14 LUFS。
  - `kinetic` —— GSAP 动态排版与按内容自动选择的效果、对齐节拍的 1.2 秒章节卡、带快门运动模糊的滑行镜头、BT.709 编码；20 MB 预算允许时 60 fps（否则 30 fps）、≤ 20 MB、−14 LUFS。
- **按内容自动生成的 kinetic 动效**（由 `vlib/fx.py` 规划，规则详见 `references/arcade-style.md`）
  - 片头/片尾关键词：短词**逐字翻牌**，整数**计数**；
  - 章节卡：上一章→本章**编号滚动**，切换类章节**翻转卡**（反色底板 / 另一语言标题），卡片期间窗口 **3D 透视倾斜**，带方向的退场；
  - logo **扫光**、高亮条扫光；字幕**逐词弹出**、胶囊**飞入**、点击**缩放脉冲**、章节**弧形擦除**转场、`restore` 动作的**前后对比擦除**。
- **跨系统一致的排版** —— 英文与数字用内置 Inter（SemiBold/Bold），中文用内置 Noto Sans SC 可变字体（SIL OFL），任何操作系统渲染结果一致。
- **内置音频方案** —— 逐句 `edge-tts` 旁白（默认中文，按需英文）、程序化 100 BPM 背景音乐（人声侧链闪避）、程序化音效（click / pop / hit / whoosh / riser / shimmer）、两遍响度归一（按风格目标 LUFS）。
- **自动验收 QA** —— `check.py` 交付前校验格式、体积、响度、静音、转录相似度与 SRT 对齐（6/6 PASS）。
- **确定性缓存** —— 各阶段产物缓存在 `.vproduce/cache/`，录像缓存由时间线哈希、slow 模式、目标帧率与页面签名共同决定；支持 `--from <stage>` 断点续跑。只改分镜文案不会触发重新录制。

## 生产流水线

```
project.json + storyboard.json
        │
        ▼
 voice ──▶ timeline ──▶ preview ──▶ record ──▶ sound ──▶ compose ──▶ check
 (旁白)     (排布)      (取景预览)   (2× 采集)   (音乐音效)  (渲染+编码)   (6 项验收)
```

| 阶段 | 做什么 | 缓存键要点 |
|---|---|---|
| `voice` | 逐句 `edge-tts` 合成旁白（重试、去静音、均衡、响度归一） | 文本 / 音色 / 语速 / 音调 |
| `timeline` | 在统一时钟上排布章节、台词、动作与舞台标记（kinetic 对齐 100 BPM 节拍） | 分镜 + 旁白时长 |
| `preview` | 在真实页面上复核每个镜头取景与胶囊位置（约 1 分钟，不采集帧） | 时间线哈希 + 页面签名 |
| `record` | 无头 Chromium 驱动真实页面，采集 2× JPEG 帧与动作日志 | 时间线哈希、slow、目标帧率、页面签名 |
| `sound` | 程序化 BGM + 音效 + 混音（人声 0 dB、侧链闪避、终混响度归一） | 时间线 + 音频配置 |
| `compose` | 多进程渲染每一帧（镜头裁切、光标、徽章、胶囊、字幕、舞台场景、正文字动效），两遍 H.264 编码，写出 SRT | 帧 + 模板 + 场景参数 |
| `check` | 对成片执行六项验收 | — |

## 快速开始

前置条件：Python 3.12、`PATH` 中可用 `ffmpeg`/`ffprobe`、可联网调用 `edge-tts`，以及 `check.py` 所需的 faster-whisper `base` 离线模型缓存（`HF_HUB_OFFLINE=1`）。

```bash
pip install edge-tts playwright numpy pillow faster-whisper
python -m playwright install chromium

# 默认只出中文；仅在需要时加 --lang en 或 --lang all
python scripts/build.py --project projects/muse-p0 --style kinetic
python scripts/check.py projects/muse-p0/out/muse-p0-kinetic-zh.mp4 --project projects/muse-p0
```

从 [`templates/`](templates) 新建项目：把 `project.json` 与 `storyboard.json` 复制到 `<project>/`，可选地把页面与素材放进 `<project>/source/`，然后：

```bash
python scripts/build.py --project <project> --validate-only
python scripts/preview.py --project <project>                              # 只做取景/胶囊检查
python scripts/build.py --project <project> --style cinematic              # 30 fps、10 MB、−14 LUFS
python scripts/build.py --project <project> --style kinetic --lang all     # 中英双语，预算允许时 60 fps
python scripts/build.py --project <project> --style kinetic --from compose # 只重新合成（不重录）
python scripts/build.py --project <project> --url https://example.com/app  # 单次运行覆盖页面地址
```

## 命令行速查

| 脚本 | 用途 | 主要参数 |
|---|---|---|
| `scripts/build.py` | 一条命令跑完整个流水线 | `--project DIR` `--style classic\|cinematic\|kinetic` `--lang zh\|en\|all` `--fps 30\|60\|auto` `--slow auto\|N` `--from voice\|timeline\|record\|sound\|compose` `--validate-only` `--skip-preview` `--force-record` `--url/--page` |
| `scripts/preview.py` | 不录制的取景与胶囊预览 | `--project DIR` `--strict` |
| `scripts/compose.py` | 只做帧渲染 + 编码 + SRT | `--project DIR` |
| `scripts/check.py` | 成片验收 QA | `<mp4>` `--project DIR` `[--lang]` |
| `scripts/tools/encode_ab.py` | 开发工具：kinetic 编码 A/B 标定 | 见脚本帮助 |

## 风格对比

| | `classic` | `cinematic` | `kinetic` |
|---|---|---|---|
| 片头 / 片尾 | logo 淡入、窗口升起、静态片尾卡 | 3 秒 logo 动画 + `hook` 标题、书挡式片尾 logo | GSAP 场景：描边 logo、翻牌/计数关键词、扫光、副标题计数 |
| 章节卡 | — | — | 每章 1.2 秒对齐节拍的卡片；编号滚动、翻转卡、3D 窗口倾斜、方向性退场 |
| 镜头 | 0.8 秒缓入缓出推拉 | 同上 | 0.9 秒 `glide` 对数变焦 + 快门采样运动模糊 |
| 正文动效 | 光标、胶囊、徽章、字幕 | + 胶囊弹性弹出 | + 字幕逐词弹出、胶囊飞入、点击缩放脉冲、章节弧形擦除、`restore` 前后对比擦除 |
| 字体 | Inter + Noto Sans SC | Inter + Noto Sans SC | Inter + Noto Sans SC |
| 视频规格 | 30 fps、≤ 10 MB、−16 LUFS | 30 fps、≤ 10 MB、−14 LUFS | 预算允许时 60 fps（否则 30）、≤ 20 MB、−14 LUFS、BT.709 |

三种风格共用同一套录制、光标、字幕、主题、缓存与验收机制；未选中 classic/cinematic 时其行为保持逐字节不变。

## 项目工作区

```
<project>/
├── project.json      品牌、页面路径/URL、主题、旁白、QA 与录制配置
├── storyboard.json   章节、台词、页面动作、镜头运动与可选 fx 覆盖
├── source/           可选：本地页面 HTML 与素材（logo、上传文件）
├── .vproduce/cache/  分阶段中间产物（已忽略）
└── out/              <slug>[-<style>]-<lang>.mp4 / .srt / contact-*.jpg（已忽略）
```

## 仓库结构

```
arcade-gen/
├── SKILL.md                  技能入口：完整工作流与创作指南
├── scripts/
│   ├── build.py              voice → timeline → preview → record → sound → compose
│   ├── preview.py            取景 / 胶囊预览 CLI
│   ├── compose.py            帧渲染 + ffmpeg 编码 + SRT
│   ├── check.py              验收检查
│   └── vlib/                 配置、分镜、时间线、旁白、录制、镜头、运动、渲染、舞台、
│                             音频、SRT、动效规划；stage.html / kinetic.html 模板；
│                             vendor/gsap；内置字体（Inter、Noto Sans SC）
├── references/
│   ├── arcade-style.md       视觉、动效、排版与音频规格
│   ├── storyboard.md         分镜 schema、动作、时序与创作规则
│   └── operations.md         运行手册、缓存、QA、调参、故障排查与案例
├── templates/                入门用 project.json 与 storyboard.json
├── projects/                 示例项目（muse、muse-p0、openalternative）
├── docs/superpowers/         设计规范与实施计划
└── tests/                    211 项单元与浏览器测试（unittest）
```

## 验收门槛（`check.py`）

| 检查 | 目标 |
|---|---|
| 格式 | 1920×1080，帧率符合预期（30；kinetic `auto` 且码率预算达到 1528 kbps 时为 60），含音频流 |
| 体积 | ≤ `qa.max_mb`（默认 10 MB；kinetic 20 MB） |
| 响度 | 积分响度在 `audio.lufs` ±1 LU 内；真峰值 ≤ −1.0 dBTP |
| 静音 | 旁白段内无 > 0.9 s 静音；句间过渡 ≤ 1.2 s（kinetic 3.0 s） |
| 转录 | faster-whisper 相似度 ≥ `qa.min_similarity`（默认 0.85），无禁用词 |
| SRT | 每条旁白一条字幕，起始时间误差 ≤ 0.02 s |

## 测试

```bash
python -m unittest discover -s tests -t .      # 211 项，约 1 分钟（需 Playwright 与上述 pip 包）
```

覆盖动效规划与校验器、时间线/镜头/音频数学、Chromium 中的舞台 HTML 渲染（片头/片尾/章节卡与 kinetic 场景效果）、合成层渲染（风格、字体、正文字动效）、录制器错误处理与验收检查。

## 示例项目

| 项目 | 页面 | 已跑风格 |
|---|---|---|
| `projects/muse-p0` | 线上站点（`https://muse.cloudproduct.top/`） | `classic`、`cinematic`、`kinetic`（中/英）——完整动效展示 |
| `projects/muse` | 线上站点 | `classic` |
| `projects/openalternative` | `https://openalternative.co/` | `classic`（远程 URL、异步渲染） |

内置样例成片：`muse-p0-kinetic-zh.mp4` —— 96.23 秒、60 fps、20 MB、6/6 PASS。

## 文档

- [`SKILL.md`](SKILL.md) —— 技能入口：工作流、`project.json` 与分镜编写、质量规则。
- [`references/arcade-style.md`](references/arcade-style.md) —— 精确的动效、排版、音频与风格参数。
- [`references/storyboard.md`](references/storyboard.md) —— 分镜 schema、动作、时序模型与创作指南。
- [`references/operations.md`](references/operations.md) —— 运行手册、缓存、调参、故障排查与案例。

## 第三方声明

- **Inter** —— Copyright The Inter Project Authors，SIL Open Font License 1.1（`scripts/vlib/fonts/OFL.txt`）。
- **Noto Sans SC** —— Copyright Adobe（思源黑体 / Noto Sans SC），SIL Open Font License 1.1（`scripts/vlib/fonts/OFL-NotoSansSC.txt`）。
- **GSAP 3.15.1**（gsap、CustomEase、DrawSVGPlugin）—— 仅本地内联用于舞台渲染；GreenSock 标准许可，见 `scripts/vlib/vendor/gsap/README.md`。
