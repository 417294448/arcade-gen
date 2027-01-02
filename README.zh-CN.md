<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/arcadegen-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/arcadegen-logo-light.svg">
    <img src="assets/arcadegen-logo-light.svg" alt="ArcadeGen" width="440">
  </picture>
</p>

<p align="center"><b>从真实网页到可直接发布的 1080p 产品演示视频 —— 含旁白、动态图形与自动质量验收。</b></p>

<p align="center">
  <a href="https://agentskills.io/specification"><img alt="Agent Skills spec" src="https://img.shields.io/badge/Agent%20Skills-spec-6D5EF6"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&amp;logoColor=white">
  <img alt="212 tests passing" src="https://img.shields.io/badge/tests-212%20passing-3FA34D">
  <a href="https://github.com/417294448/arcade-gen/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/417294448/arcade-gen"></a>
  <a href="https://github.com/417294448/arcade-gen/actions/workflows/release.yml"><img alt="Release workflow" src="https://github.com/417294448/arcade-gen/actions/workflows/release.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2F6FEB"></a>
</p>

<p align="center"><a href="README.md">English</a> · 简体中文</p>

---

ArcadeGen 是面向 **Arcade 风格产品演示视频** 的自动化生产管线。把一个单页 Web 应用（本地 HTML 或 `http(s)` URL）交给它，它会产出一条 1920×1080 的 MP4 与 SRT 字幕：在无头 Chromium 中**真实操作**页面、以 2 倍分辨率采集页面帧，再在后处理中合成光标、镜头运动、胶囊标注、字幕、章节卡与动效场景。**页面从不造假**：点击、滚动、输入、上传都发生在真实 DOM 上。

它以开放的 [Agent Skill](https://agentskills.io/specification)（[`SKILL.md`](SKILL.md)）加根目录 [`AGENTS.md`](AGENTS.md) 的形式分发，而每个阶段都是独立的 Python CLI —— 因此可以在 Claude Code、Codex、Gemini CLI、GitHub Copilot、Cursor 以及任何能执行 shell 命令的 harness 中使用。

## 目录

- [演示视频](#演示视频)
- [核心亮点](#核心亮点)
- [工作原理](#工作原理)
- [快速开始](#快速开始)
- [在编码智能体中使用](#在编码智能体中使用)
- [命令行速查](#命令行速查)
- [效果风格](#效果风格)
- [项目工作区](#项目工作区)
- [验收门槛](#验收门槛)
- [示例项目](#示例项目)
- [仓库结构](#仓库结构)
- [测试](#测试)
- [发布版本](#发布版本)
- [文档](#文档)
- [贡献](#贡献)
- [许可证](#许可证)
- [第三方声明](#第三方声明)

## 演示视频

由 [`projects/muse`](#示例项目) 构建的示例成片 —— *LLM Selection & Scenario Guide* 站点的 kinetic 风格英文演示：

<p align="center">
  <a href="https://www.youtube.com/watch?v=im2-iJidvGY"><img src="https://img.youtube.com/vi/im2-iJidvGY/maxresdefault.jpg" alt="在 YouTube 观看 ArcadeGen 演示视频" width="720"></a>
</p>

<p align="center"><a href="https://www.youtube.com/watch?v=im2-iJidvGY">在 YouTube 观看</a></p>

## 核心亮点

- **真实页面采集，绝不造假** —— 1600×900 CSS 视口、`deviceScaleFactor: 2`（3200×1800 采集帧）；CSS 动画、输入与滚动统一按自动校准的 `--slow` 倍率时间拉伸，录制时钟与成片时间始终一致。
- **三种可选效果风格** —— `classic`、`cinematic`、`kinetic`，详见[效果风格](#效果风格)。
- **按内容自动生成的 kinetic 动效** —— 由 `vlib/fx.py` 依据分镜内容规划，从不写死在分镜里：
  - 片头/片尾关键词：短词**逐字翻牌**，整数**计数**；
  - 章节卡：上一章→本章**编号滚动**，切换类章节**翻转卡**（反色底板 / 另一语言标题），卡片期间窗口 **3D 透视倾斜**，带方向的退场；
  - 正文：logo **扫光**、高亮条扫光、字幕**逐词弹出**、胶囊**飞入**、点击**缩放脉冲**、章节**弧形擦除**转场、`restore` 动作的**前后对比擦除**。
- **跨系统一致的排版** —— 英文与数字用内置 Inter（SemiBold/Bold），中文用内置 Noto Sans SC 可变字体，均为 SIL OFL 许可，任何操作系统渲染结果一致。
- **内置音频方案** —— 逐句 `edge-tts` 旁白（默认中文，按需英文）、程序化 100 BPM 背景音乐（人声侧链闪避）、程序化音效（click / pop / hit / whoosh / riser / shimmer）、两遍响度归一（按风格目标 LUFS）。
- **自动验收 QA** —— `check.py` 在交付前校验格式、体积、响度、静音、转录相似度与 SRT 对齐（6/6 PASS）。
- **确定性缓存，可断点续跑** —— 各阶段产物缓存在 `.vproduce/cache/`，录像缓存由时间线哈希、slow 模式、目标帧率与页面签名共同决定；支持 `--from <stage>` 续跑。只改旁白文案不会触发重新录制。
- **为智能体而生** —— 符合开放规范的 skill 目录加 `AGENTS.md`，不绑定任何厂商。

## 工作原理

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

### 环境要求

| 依赖 | 说明 |
|---|---|
| Python 3.12 | 需安装 `edge-tts`、`playwright`、`numpy`、`pillow`、`faster-whisper` |
| Playwright Chromium | `python -m playwright install chromium` |
| `ffmpeg` / `ffprobe` | 需在 `PATH` 中 |
| 网络访问 | 用于 `edge-tts` 旁白合成与远程页面 |
| faster-whisper `base` 模型 | 仅 `check.py` 需要，它离线运行（`HF_HUB_OFFLINE=1`），模型须已缓存 |
| 操作系统 | 任何能运行上述依赖的平台（在 Windows 上开发与测试，脚本中没有平台相关分支） |

### 安装

```bash
git clone https://github.com/417294448/arcade-gen.git
cd arcade-gen
pip install edge-tts playwright numpy pillow faster-whisper
python -m playwright install chromium
```

也可以从 Release 包安装：在 [Releases](https://github.com/417294448/arcade-gen/releases/latest) 下载最新包 `arcade-gen-vX.Y.Z.zip`（当前版本：[arcade-gen-v0.1.0.zip](https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip)），解压后进入 `arcade-gen-<tag>/` 目录，执行同样的 `pip install` 与 Playwright 命令即可 —— 包内文件与仓库受版本控制文件一致。

或者让编码智能体帮你安装 —— 直接粘贴这句提示词：

```text
Install arcade-gen for me by reading https://raw.githubusercontent.com/417294448/arcade-gen/main/llms.txt
```

### 构建第一个视频

```bash
# 默认只出中文；仅在需要英文时加 --lang en 或 --lang all
python scripts/build.py --project projects/muse --style kinetic
python scripts/check.py projects/muse/out/muse-kinetic-zh.mp4 --project projects/muse
```

`projects/muse` 录制的是线上站点 `https://muse.cloudproduct.top/` —— 12 章、19 句旁白、50 个真实页面动作，含中英双语旁白（79 秒；加 `--lang en` 产出英文版）。从零构建 kinetic 约需 20 分钟，主要耗时在录制阶段。交付前请检查 `out/contact-*.jpg`（每 6 秒一帧）。

### 创建自己的项目

从 [`templates/`](templates) 新建项目：把 `project.json` 与 `storyboard.json` 复制到 `<project>/`，可选地把页面与素材放进 `<project>/source/`，然后：

```bash
python scripts/build.py --project <project> --validate-only
python scripts/preview.py --project <project>                              # 只做取景/胶囊检查
python scripts/build.py --project <project> --style cinematic              # 30 fps、10 MB、−14 LUFS
python scripts/build.py --project <project> --style kinetic --lang all     # 中英双语，预算允许时 60 fps
python scripts/build.py --project <project> --style kinetic --from compose # 只重新合成（不重录）
python scripts/build.py --project <project> --url https://example.com/app  # 单次运行覆盖页面地址
```

## 在编码智能体中使用

ArcadeGen 遵循开放的 [Agent Skills 规范](https://agentskills.io/specification)：`SKILL.md` 只使用规范定义的 frontmatter 字段，`scripts/`、`references/`、`assets/` 对应规范的可选目录。请把仓库安装为名为 **`arcadegen`** 的目录 —— 规范要求目录名与 skill 的 `name` 一致。

```bash
# 用户级：所有读取 ~/.agents/skills 的客户端都能用
git clone https://github.com/417294448/arcade-gen.git ~/.agents/skills/arcadegen
# 或仓库级
git clone https://github.com/417294448/arcade-gen.git .agents/skills/arcadegen
```

| 客户端 | 仓库级目录 | 用户级目录 |
|---|---|---|
| Claude Code | `.claude/skills/arcadegen/` | `~/.claude/skills/arcadegen/` |
| OpenAI Codex | `.agents/skills/arcadegen/` | `~/.agents/skills/arcadegen/` |
| Gemini CLI | `.gemini/skills/arcadegen/`、`.agents/skills/arcadegen/` | `~/.gemini/skills/arcadegen/`、`~/.agents/skills/arcadegen/` |
| VS Code / GitHub Copilot | `.github/skills/arcadegen/`、`.claude/skills/arcadegen/`、`.agents/skills/arcadegen/` | `~/.copilot/skills/arcadegen/`、`~/.claude/skills/arcadegen/`、`~/.agents/skills/arcadegen/` |
| Cursor | `.cursor/skills/arcadegen/`、`.claude/skills/arcadegen/` | `~/.cursor/skills/arcadegen/`、`~/.claude/skills/arcadegen/` |
| OpenCode | `.opencode/skills/arcadegen/`、`.claude/skills/arcadegen/`、`.agents/skills/arcadegen/` | `~/.config/opencode/skills/arcadegen/`、`~/.claude/skills/arcadegen/`、`~/.agents/skills/arcadegen/` |

直接向智能体提出"做一个产品演示视频"，它会自行激活该 skill；也可以显式调用（Claude Code 中 `/arcadegen`，Codex 与 Gemini CLI 中 `/skills`）。其他实现了该格式的客户端见 [agentskills.io/clients](https://agentskills.io/clients)。

不支持 skill 的 harness 也可以直接在本仓库中工作：[`AGENTS.md`](AGENTS.md) 说明了整条管线，而每个阶段都是可在任意工作目录下运行的普通 CLI。

## 命令行速查

| 脚本 | 用途 | 主要参数 |
|---|---|---|
| `scripts/build.py` | 一条命令跑完整个流水线 | `--project DIR` `--style classic\|cinematic\|kinetic` `--lang zh\|en\|all` `--fps 30\|60\|auto` `--slow auto\|N` `--from voice\|timeline\|record\|sound\|compose` `--validate-only` `--skip-preview` `--force-record` `--url/--page` |
| `scripts/preview.py` | 不录制的取景与胶囊预览 | `--project DIR` `--lang zh\|en` `--style` `--url/--page` `--strict` |
| `scripts/compose.py` | 只做帧渲染 + 编码 + SRT | `<lang> <cache> <out.mp4> <out.srt>` `--project DIR` `--style` |
| `scripts/check.py` | 成片验收 QA | `<mp4>` `--project DIR` `--lang zh\|en` `--style` |
| `scripts/tools/encode_ab.py` | 开发工具：kinetic 编码 A/B 标定 | 见 `--help` |

## 效果风格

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

`project.json` 的全部配置项见 [SKILL.md → 编写 `project.json`](SKILL.md#2-write-projectjson)，分镜 schema 见 [`references/storyboard.md`](references/storyboard.md)。

## 验收门槛

交付前 `check.py` 必须 6/6 PASS。

| 检查 | 目标 |
|---|---|
| 格式 | 1920×1080，帧率符合预期（30；kinetic `auto` 且码率预算达到 1528 kbps 时为 60），含音频流 |
| 体积 | ≤ `qa.max_mb`（默认 10 MB；kinetic 20 MB） |
| 响度 | 积分响度在 `audio.lufs` ±1 LU 内；真峰值 ≤ −1.0 dBTP |
| 静音 | 旁白段内无 > 0.9 s 静音；句间过渡 ≤ 1.2 s（kinetic 3.0 s） |
| 转录 | faster-whisper 相似度 ≥ `qa.min_similarity`（默认 0.85），无禁用词 |
| SRT | 每条旁白一条字幕，起始时间误差 ≤ 0.02 s |

## 示例项目

| 项目 | 页面 | 已跑风格 |
|---|---|---|
| `projects/muse` | 线上站点（`https://muse.cloudproduct.top/`） | `kinetic`（中/英）——完整动效展示 |
| `projects/openalternative` | `https://openalternative.co/` | `classic`（远程 URL、异步渲染） |

`projects/muse`（kinetic、英文）参考成片：79.4 秒、1920×1080 @ 60 fps、20.1 MB、6/6 验收通过。成片与缓存均被 git 忽略，请用上面的命令自行构建；可在 [YouTube](https://www.youtube.com/watch?v=im2-iJidvGY) 观看参考成片。

## 仓库结构

```
arcade-gen/
├── SKILL.md                  Agent Skill 定义与完整创作指南
├── AGENTS.md                 面向读取 AGENTS.md 的 harness 的说明
├── LICENSE                   MIT
├── llms.txt                  面向编码智能体的一句话安装说明
├── assets/                   logo（深色 / 浅色 SVG）
├── .github/workflows/
│   └── release.yml           v* 标签 → zip + sha256 + GitHub Release
├── scripts/
│   ├── build.py              voice → timeline → preview → record → sound → compose
│   ├── preview.py            取景 / 胶囊预览 CLI
│   ├── compose.py            帧渲染 + ffmpeg 编码 + SRT
│   ├── check.py              验收检查
│   ├── tools/encode_ab.py    开发用：kinetic 编码标定
│   └── vlib/                 配置、分镜、时间线、旁白、录制、镜头、运动、渲染、舞台、
│                             音频、SRT、动效规划、预览、取景、预算；stage.html /
│                             kinetic.html 模板；vendor/gsap；内置字体（Inter、Noto Sans SC）
├── references/
│   ├── arcade-style.md       视觉、动效、排版与音频规格
│   ├── storyboard.md         分镜 schema、动作、时序与创作规则
│   └── operations.md         运行手册、缓存、QA、调参、故障排查与案例
├── templates/                入门用 project.json 与 storyboard.json
├── projects/                 示例项目（muse、openalternative）
├── docs/superpowers/         设计规范与实施计划
└── tests/                    212 项单元与浏览器测试（unittest）
```

## 测试

```bash
python -m unittest discover -s tests -t .      # 212 项，约 1 分钟（需 Playwright 与上述 pip 包）
```

覆盖动效规划与校验器、时间线/镜头/音频数学、Chromium 中的舞台 HTML 渲染（片头/片尾/章节卡与 kinetic 场景效果）、合成层渲染（风格、字体、正文字动效）、录制器错误处理与验收检查。

## 发布版本

发布包见 [Releases](https://github.com/417294448/arcade-gen/releases) 页面；[最新版本](https://github.com/417294448/arcade-gen/releases/latest) 始终指向最新发布。每次发布包含：

- `arcade-gen-<tag>.zip` —— 该标签下的完整源码树（仅受版本控制的文件，不含 `.git`），解压后位于 `arcade-gen-<tag>/`；
- `arcade-gen-<tag>.zip.sha256` —— zip 的 SHA-256 校验值。

**当前版本 —— [`v0.1.0`](https://github.com/417294448/arcade-gen/releases/tag/v0.1.0)：**

- 下载地址：https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip （11.4 MB / 11,988,377 字节）
- 校验文件：https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip.sha256

命令行下载并校验：

```bash
curl -L -O https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip
curl -L -O https://github.com/417294448/arcade-gen/releases/download/v0.1.0/arcade-gen-v0.1.0.zip.sha256
sha256sum -c arcade-gen-v0.1.0.zip.sha256      # macOS: shasum -a 256 -c arcade-gen-v0.1.0.zip.sha256
```

发布由 [`.github/workflows/release.yml`](.github/workflows/release.yml) 自动完成：推送 `v*` 标签后，工作流用 `git archive` 打包并创建带自动生成说明的 GitHub Release。

```bash
git tag v0.2.0
git push origin v0.2.0
```

## 文档

- [`SKILL.md`](SKILL.md) —— 技能入口：工作流、`project.json` 与分镜编写、质量规则。
- [`references/arcade-style.md`](references/arcade-style.md) —— 精确的动效、排版、音频与风格参数。
- [`references/storyboard.md`](references/storyboard.md) —— 分镜 schema、动作、时序模型与创作指南。
- [`references/operations.md`](references/operations.md) —— 运行手册、缓存、调参、故障排查与案例。
- [`AGENTS.md`](AGENTS.md) —— 面向编码智能体的精简说明。

## 贡献

欢迎提交 issue 与 pull request。仓库是公开的，任何人都可以 fork 后向 `main`（或 `develop`）提 PR。

1. fork 仓库，从 `main`（或 `develop`）切出分支。
2. 保持改动聚焦，沿用历史提交的 Conventional Commits 风格（`feat:`、`fix:`、`docs:`、`ci:`）。
3. 提交 PR 前运行测试套件：`python -m unittest discover -s tests -t .`
4. 不要提交 `.vproduce/`、`out/` 或缓存帧 —— 它们已被 git 忽略。

`main` 与 `develop` 已受保护，禁止强制推送与删除分支。PR 支持 merge commit、squash 或 rebase 合并，已开启自动合并与更新分支。版本发布通过在 `main` 上推送 `v*` 标签完成 —— 见[发布版本](#发布版本)。

## 许可证

以 [MIT 许可证](LICENSE) 发布。

## 第三方声明

内置素材保留各自的许可证：

- **Inter** —— Copyright The Inter Project Authors，SIL Open Font License 1.1（`scripts/vlib/fonts/OFL.txt`）。
- **Noto Sans SC** —— Copyright Adobe（思源黑体 / Noto Sans SC），SIL Open Font License 1.1（`scripts/vlib/fonts/OFL-NotoSansSC.txt`）。
- **GSAP 3.15.1**（gsap、CustomEase、DrawSVGPlugin）—— 仅本地内联用于舞台渲染；GreenSock 标准许可，见 `scripts/vlib/vendor/gsap/README.md`。
