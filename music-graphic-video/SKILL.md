---
name: music-graphic-video
description: 无旁白、仅靠 BGM 推进的任意风格图文短视频 Remotion 制作流程（v2.5）。分四阶段确认门禁：音频体检与衔接、分镜与音效规划、隔离开发与预览（含代表镜接触表停机审批）、精修与成片导出，配套拍点构图质检、CC0 音效处理、字形与静止检测、阈值一致性校验。适用于纯音乐图文视频、BGM 卡点、响度分析、分镜脚本与成片渲染。
---

# 无旁白音乐图文视频（Remotion · v2.5）

本 Skill 只提供流程、标准与工具，不绑定特定画风（主题、文案、配色、视觉风格来自当前项目与用户）。默认路径对齐本仓约定（跨仓库使用时以目标仓库 `README.md` 为准）；仓库只读标杆参考：`src/compositions/skillbench30s/`（`SkillBench30s`，只读不改）。

> **核心原则：底线靠规则锁死（Floor），上限靠创作放开（Ceiling）。**
> - **Floor**：生理阅读时长、拍点同步、True Peak、零伪数据 UI、零电报体、资产边界与防审美疲劳。数值只在 [references/thresholds.md](references/thresholds.md) 定义，每条标明 `[脚本]`（脚本自动拦截）或 `[人审]`（必须由人确认）。
> - **Ceiling**：风格预设可插拔，支持「纯动力学排版」与「Visual Essay 概念短片（一镜一概念舞台 + 外部素材剪影与电影光影 + 字幕克制退让）」两种视觉范式，审美与动效细节配合 `remotion-motion-aesthetics`。阶段 2 可用 `[创意*]` 标签向导演提原创方案，导演拍板后才写入 `creativeOverride`。

**命令约定**：在仓库根目录用单行 `python` 执行（兼容 Windows PowerShell）。`<SKILL_DIR>` = 本 SKILL.md 所在目录（如 `.agents/skills/music-graphic-video`），同级 skill 写 `<SKILL_DIR>/../<skill 名>`。脚本按自身位置定位 skill 内资源；`sfx.csv` 引用自带素材写 `skill:<相对路径>`。

## 开工前

1. 读仓库 `README.md` 确认合成注册、素材、类型校验与渲染约定（本仓：`src/compositions/<slug>/`、`src/compositions/index.ts` 懒加载、`storyboard/<合成名>/`、`public/<slug>/`）。
2. 与用户确认缺失项（不要猜）：主题与文案来源、目标时长、目标平台与画幅（决定安全区）、BGM 文件（1～2 首）、视觉参考图与风格（可选印刷手稿预设见 [references/preset-editorial-ink.md](references/preset-editorial-ink.md)）。
3. 检查工具：`ffmpeg`、`ffprobe`、`python`、`numpy`（`python -m pip install numpy`）、`fonttools`（`python -m pip install fonttools`，`.woff2` 另装 `brotli`）。
4. 补充音效只用 CC0：优先用已安装的 `sound` skill；否则按 [references/audio.md](references/audio.md) 第 5 节手动检索。

---

## 四阶段人工门禁

每阶段结束落盘产物、汇报要点与待确认项，然后**停下来等用户确认**再进下一阶段（用户明确说「跳过/直接做」时在确认记录写明；上游变更则回到对应阶段重做）。阶段 3 第一步另有一次代表镜接触表停机审批。

| 阶段 | 产物（默认放 `storyboard/<合成名>/`） | 模板 |
|---|---|---|
| 1 | `<主题>_BGM分析与衔接方案.md`、`bgm_probe.md`、`bgm_probe.json` | [assets/audio-plan-template.md](assets/audio-plan-template.md) |
| 2 | `<主题>_分镜与制作文档.md`（含导演创意拍板表）、`beat_map.json`、`sfx.csv` | [assets/storyboard-template.md](assets/storyboard-template.md)、[assets/sfx-manifest-template.csv](assets/sfx-manifest-template.csv) |
| 3 | 代表镜接触表（第一步停机审批）；新合成代码、`src/compositions/<slug>/timeline_manifest.json`、`beatTimeline.ts` 与素材；全套自动质检通过、全片接触表并追加 Studio 抽查清单 | [assets/timeline-manifest-template.json](assets/timeline-manifest-template.json)、分镜模板第 8 节 |
| 4 | 成片 MP4；追加审片修改与成片复测，分镜改名为 `<主题>_最终版分镜与制作文档.md` | 分镜模板第 9、10 节 |

### 阶段 1 · 音频体检与衔接方案

只做分析，不写合成代码、不下载音效。脚本自动创建输出父目录，并在 `bgm_probe.json` 导出结构化 `plan.remotion`、`bar_phase` 与 `ambiguous`：

```powershell
python <SKILL_DIR>/scripts/audio_probe.py music/A.mp3 music/B.mp3 --target 60 --fps 30 --out storyboard/<合成名>/bgm_probe.md --json storyboard/<合成名>/bgm_probe.json
```

向用户汇报并确认：音量系数（只压不抬）、A 起播点与前 15 秒相对响度、切歌与等功率交叉淡化（单曲可略）、乐句末尾收尾与淡出、需听辨的低置信 BPM/半倍速/小节首拍。细则见 [references/audio.md](references/audio.md)。

### 阶段 2 · 分镜脚本与音效规划

基于阶段 1 定稿的 `bgm_probe.json`（直接取 `plan.remotion` 帧参数），不写组件代码、不下载音效：

1. **先导出合成时间轴绝对帧表**。分镜里所有切镜与 `cue` 帧都取自 `beat_map.json`，不手填近似秒数（单曲去掉 `--track B:...`）：
   ```powershell
   python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --track A:from=<aFrom>,trim=<aTrim>,dur=<aDur> --track B:from=<bFrom>,trim=<bTrim>,dur=<bDur> --fps 30 --emit-beat-map storyboard/<合成名>/beat_map.json
   ```
2. **一页定视觉系统与构图原型库**：色板、顶层基调极性 `baseTone: "light" | "dark"`、离线字体与字号阶梯、材质层次、统一阻尼曲线、动效词汇与 `prototypes` 骨架清单（长片最少种类见 [thresholds.md](references/thresholds.md) 第 4 节；≤ 60 s 短片按需精简）。
3. **逐镜写分镜与创意提案**：
   - 按 [thresholds.md](references/thresholds.md) 第 3 节的阅读底线算最短时长，再向上吸附合法拍点；前 30 秒冷启动段与核心钩子按该节建议语速放慢；前 2 秒优先用反常识冲突/痛点句抓人；章节启幕页保持「章名 + 副标」单焦点。
   - 手动断好中文行；每个 `changes[]` 绑定切镜或反转/爆点/重置 `cue`；画面密度跟能量/律动走。
   - 原稿里明显过时或绝对化的生理/心理学断言（如人类犁鼻器、绝对基因论）标红，提议改用温和实证表述交导演拍板。
   - 非常规原创方案在分镜与「导演创意提案拍板表」标 `[创意*]`；需要人物/具象物体时填具象资产清单；规划 `sfx.csv` 与收尾。

### 阶段 3 · 隔离开发与本地预览

1. **代表镜接触表人工审批（第一步，停机门禁，来自 `remotion-motion-aesthetics` Floor #7）**：
   - 按第 2、3 步的隔离约定搭好合成骨架与 `timeline_manifest.json`，先只实现 6–8 个代表镜（开篇钩子、常规叙述句、反转/重拍句、核心视觉隐喻、高潮爆点、便签卡、结尾）。分镜需要人物/具象素材而 `public/assets/` 里没有时，先停下来交资产清单（`remotion-motion-aesthetics` Floor #5）。
   - 渲低清预览，生成 4×2 带时间戳接触表；含文字入场或后词推进的镜头再抽入场第 0 / 4 / 10 帧成对图：
     ```powershell
     npx remotion render <合成id> out/qa/<合成名>-gate1.mp4 --scale=0.5
     node <SKILL_DIR>/../remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/<合成名>-gate1.mp4 --frames <代表镜帧号,逗号分隔> --fps 30 --name gate1_keyshots
     ```
   - 按 `remotion-motion-aesthetics/references/review-checklist.md` A 表自检并返工，把接触表与自检结果写进分镜模板 8.1 节，然后**停下来等导演放行**。放行前不铺写其余镜头，也不渲全片。
2. **铺写全片 · 隔离开发**：新建 `src/compositions/<Slug>.tsx` 与 `src/compositions/<slug>/`，只在 `src/compositions/index.ts` 追加一条 `lazyComponent` 懒加载记录（`timeline.ts` 不导入字体/组件）；素材放 `public/<slug>/`；用 `git status` / `git diff --stat` 复核没有改动无关合成。使用 `@fontsource/*` 时同步跑 `npm run glyphs -- src/compositions/<slug>`。
3. **Manifest-First 单源真相**：编写 `src/compositions/<slug>/timeline_manifest.json`（Remotion 组件与全部脚本共用），并补导出 `beatTimeline.ts`；只把阶段 2 导演已拍板的创意项写入 `creativeOverride`。
4. **音效入库（只接受 CC0；PDM 须人工核实后在 `pdm_verified` 列填 `true`）**：常驻 CC0 触觉池走 `passthrough=true` 直通复用，防二次劣化；`@remotion/sfx` 只用 [audio.md](references/audio.md) 第 5 节列出的 7 个 CC0 音效，`license` 填 `CC0`、`source_url` 填原始出处，其余梗音效不用：
   ```powershell
   python <SKILL_DIR>/scripts/prep_sfx.py --manifest storyboard/<合成名>/sfx.csv --out-dir public/<slug>/sfx
   ```
5. **四项自动门禁（任一红线不通过不交片预览）**：
   - **类型校验**：`npm run lint`（或 `npx tsc --noEmit`）。
   - **节拍、能量、构图与语速质检**：
     ```powershell
     python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --manifest src/compositions/<slug>/timeline_manifest.json --emit-ts src/compositions/<slug>/beatTimeline.ts --out storyboard/<合成名>/beat_audit.md
     ```
   - **离线字形扫描**（推荐传 `@fontsource` 字重 CSS，慎用裸目录混入未导入字重）：
     ```powershell
     python <SKILL_DIR>/scripts/check_glyphs.py --font @fontsource/noto-serif-sc/700.css --font @fontsource/noto-sans-sc/700.css src/compositions/<slug>
     ```
   - **静止画面检测**：动态纸纹或持续相机微泵会骗过检测，渲低清预览时用 `freezeCheckMode: true` 临时关掉（props 写法、`--allow` 手填豁免与长片分段见 [visual.md](references/visual.md) 第 8 节）：
     ```powershell
     npx remotion render <合成id> out/qa/<合成名>-preview.mp4 --scale=0.5 --props=out/qa/freeze-check.json
     python <SKILL_DIR>/scripts/check_freeze.py out/qa/<合成名>-preview.mp4 --manifest src/compositions/<slug>/timeline_manifest.json
     ```
6. **全片接触表与 Studio 预览**：全片拼装后用 `contact_sheet.mjs --video out/qa/<合成名>-preview.mp4 --every 2` 抽全片接触表（Floor #7 第二阶段，写进分镜模板 8.3 节），并对照 8.5 节逐项勾选 `[人审]` 清单；后台启动 `npm run dev`（不阻塞会话），附按帧抽查清单（钩子、运镜首末帧、触发前一帧、`changes[]`、`macroShift`、每项 `[INFO · 已批准创意]` 定向验收帧、切歌与结尾）。本阶段不渲正式成片，等用户审片。

### 阶段 4 · 精修与成片导出

1. 集中落实审片反馈并同步更新 `timeline_manifest.json`；按改动范围重跑 `check_beats.py` / `check_glyphs.py` / `check_freeze.py`。
2. **正式成片渲染**：`freezeCheckMode` 保持默认 `false`；渲染到新文件名 `out/<合成名>_<日期>.mp4`（注意 `remotion.config.ts` 的 `setOverwriteOutput(true)`）。
3. **成片复测**：
   ```powershell
   python <SKILL_DIR>/scripts/audio_probe.py out/<合成名>_<日期>.mp4 --master
   ```
   须同时通过 **True Peak 上限** 与**音视频时长差上限**（红线 5 ★，数值见 [thresholds.md](references/thresholds.md) 第 5 节）；再用 `ffprobe` 核对分辨率/帧率/时长。交付成片与复测摘要，分镜改名为最终版。

---

## 十条硬红线速查（Floor）

全部数值只在 [references/thresholds.md](references/thresholds.md) 定义。`[脚本]` = 有脚本自动拦截；`[人审]` = 没有脚本检查，必须在代表镜接触表、Studio 抽查或审片时由人确认。**脚本全部通过不等于下限全部守住**，`[人审]` 项在分镜模板 8.5 节逐项勾选。带 `★` 的条目永不豁免，任何 `creativeOverride` 都不能放行。

| # | 维度 | 锁死下限 |
|---|---|---|
| 1 | 节奏拍点与完播 | 阅读时长向上吸附 `beat_map.json` `[脚本]`；切镜/cue 对齐拍点 `[脚本]`；`chapter`/`impact` 落 Beat 1 `[脚本]`；非 `comboGroup` 不连续落弱拍 `[脚本]`；全部 `changes[]` 由切镜或反转/爆点/重置 cue 覆盖 `[脚本]`；全片与钩子区画面静止不超上限 `[脚本]` `check_freeze.py`；片头强钩子与片尾时长 `[人审]` |
| 2 | 运镜与安全区 | 核心文案与主体全过程在目标平台安全区内无裁切 `[人审]`；特写时无关大标题主动退让 `[人审]`；位图宽度够最大放大倍数 `[人审]` |
| 3 | 视觉防穿帮 | 分步揭示触发前进度为 0（`interpolate` 两端 clamp、圆头描边 0 时隐藏、揭晓元素未触发不挂载）`[人审]`；真实数字与图形同源进度 `[人审]` |
| 4 | 性能与离线字体 | 100% 离线字体（`@fontsource/* + useLocalFonts` 或 `@remotion/fonts`），无假粗体、无远程字体、无缺字 `[脚本]` `check_glyphs.py`；重底纹/SVG 滤镜预渲染静态图 `[人审]` |
| 5 | 能量反差与拟音 | ★ True Peak 上限与音画时长一致 `[脚本]` `audio_probe.py --master`；音源只用 CC0 `[脚本]` `prep_sfx.py`（PDM 须人工核实 `[人审]`，MIT/CC-BY 等一律不用）；音效尾巴不越切点 `[人审]`；重 Drop 按 `baseTone` 不落平淡基调/低密度屏（镜头中段 `bg_invert` 放行）`[脚本]` |
| 6 | 防疲劳与零伪 UI | 零伪数据 UI（无真数字时不编造假分数/假仪表盘/无意义英文 HUD；**真实章节/要点进度导航如 `02 / 05` 不属伪 UI**）`[人审]`；章节启幕页单焦点（默认不同屏叠正文）`[人审]`；相邻非 `comboGroup` 不复用同 `layout` `[脚本]`；长片构图原型数量够并登记顶层 `prototypes` `[脚本]`；按间隔上限宏观换气 `[脚本]`；单镜综合语速不超上限 `[脚本]` |
| 7 | 零电报体与公信力 | ★ 不硬删虚词造残句、不造三字加密缩写；行动/干货卡保留「具体场景 + 具体动作」完整自然汉语 `[人审]`；阶段 2 排查并标红原稿中易遭质疑的伪科学/绝对化断言 `[人审]` |
| 8 | 单向视线动线 | 同镜默认「自上而下 / 先主后次 / 当前层闭环再进下一层」：manifest 的 `zone` / `layerOrder` 声明 `[脚本]`，画面实际动线 `[人审]`（全局盖章标 `global`） |
| 9 | 多句出字与便签 | ★ 生理底线：末句 `T_last`、双句首句前置间隔、便签约 1 拍内弹出与净停留 `T_note` `[脚本]`（公式见 thresholds.md 第 3 节） |
| 10 | 动效、资产与文字呈现 | 压图文字不套实色矩形黑底框，靠压暗背景/暗角/阴影保对比度（`remotion-motion-aesthetics` Floor #4）`[人审]`；不用无参 `spring()` 软弹 `[人审]`；不用劣质细线火柴人与廉价卡通简笔画 `[人审]`；人物与具象物体用外部素材/生图，不用代码 SVG 手搓（缺素材停机，见 `remotion-motion-aesthetics` Floor #5）`[人审]`；文字入场演出窗与阅读稳固窗分离，阅读窗内文字稳固 `[人审]`；相邻 2～3 镜不复读同一套路 `[人审]` |

### 放开上限（Ceiling）

可选创作空间，不是配额，细节在 references：

- **节奏与运镜**：`role: "freeze"` 豁免高能死屏；无鼓点曲目按能量与气口对齐；推拉、路径跟随、缩放倍率不设上限，过安全区核验即可（[audio.md](references/audio.md) 第 3 节、[visual.md](references/visual.md) 第 6 节）。
- **构图与文案**：不设印章/隐喻/留白配额，按「高光稀缺原则」编排；真实进度导航、字幕退让与动态字交替、风暴眼 `[反差爆点]`、`[金句提炼]`、`[反转回溯]`、加权出字、`parallel-beat`、`[海报齐出]`（[visual.md](references/visual.md) 第 2、3、7 节；印刷手稿风见 [preset-editorial-ink.md](references/preset-editorial-ink.md)）。
- **动效与混音**：语义出字、几何机关、Visual Essay 概念舞台（具象部分用外部素材）、仅高潮触发的 `AudioReactiveCamera`、`[创意动效]` / `[创意视觉]`；默认轻重分层混音（[visual.md](references/visual.md) 第 4 节、`remotion-motion-aesthetics`、[audio.md](references/audio.md) 第 5 节）。

---

## 创意提案与 `creativeOverride` 白名单（导演拍板纪律）

- **唯一合法流程**：阶段 2 分镜里用下表标签提出创意 → 导演在「导演创意提案拍板表」明确批准 → 阶段 3 在镜头或 `cue` 上写 `creativeOverride: {"type": "<枚举>", "reason": "阶段 2 导演已拍板说明"}` → `check_beats.py` 精准放行并回显 `[INFO · 已批准创意]`。
- **三条铁律**：① **Agent 不得擅自写 `creativeOverride` 消报错**；② 生理停留底线（`T_last` / `T_note` / 综合阅读速率）、拍点严重脱拍与 True Peak 上限**永不豁免**；③ 改稿后未触发的残留 `creativeOverride` 只输出 Warning 提醒清理。

| 阶段 2 创意标签 | 阶段 3 `creativeOverride.type` | 用途与放行范围 |
|---|---|---|
| `[反差爆点]` | `anti-drop` | 放行重 Drop 切入极简留白/同基调风暴眼反差 |
| `[反转回溯]` | `reverse-strike` | 放行后续内容主动推翻/划除前文的叙事性视线回溯 |
| `[海报齐出]` | `poster-sync` | 放行极短强对比双句同帧齐出（合计字数建议上限见 thresholds.md；仍拒倒序且强检 `T_last`） |
| `[创意动效]` | `custom-motion` | 登记跳出默认参考库的原创定制动效（仅 `[INFO]` 定向验收，不豁免红线） |
| `[创意视觉]` | `custom-visual` | 登记非常规构图或留白节奏编排（仅 `[INFO]` 定向验收，不豁免红线） |
| `[金句提炼]` | —（仅阶段 2 文本确认） | 忠于原意提供更锋利的自然口语精简版交导演二选一 |

---

## 脚本与参考索引

每个脚本都带 `--selftest`（详细 CLI 参数见 `--help`）：

| 脚本 | 核心用途 | 依赖 |
|---|---|---|
| `scripts/audio_probe.py` | BGM 体检与衔接方案（`bgm_probe.json` 含 `plan.remotion`）；`--master` 复测成片 | ffmpeg、numpy |
| `scripts/check_beats.py` | 导出 `beat_map.json` / `beatTimeline.ts`；校验拍点、`changes[]`、构图与换气、语速与停留、视线、`creativeOverride` 白名单 | Python 标准库 |
| `scripts/prep_sfx.py` | 音效预处理：CC0 白名单 + PDM 核实门禁、直通、`skill:` 常驻池、HTTPS 缓存、`sfx-credits.csv` 合并写入 | ffmpeg |
| `scripts/check_glyphs.py` | 离线缺字、假粗体、字体加载方式与中文断行 | fontTools（`.woff2` 加 `brotli`） |
| `scripts/check_freeze.py` | 静止画面检测（`--manifest` 导入 `role: "freeze"`，0 检出时提示防盲测） | ffmpeg |
| `scripts/check_thresholds.py` | 校验 `thresholds.md` 与脚本门禁常量一致，并扫描其他文档里写死的门禁数值；改阈值或文档后必跑 | Python 标准库 |

- [references/thresholds.md](references/thresholds.md)：全部门禁数值的唯一来源（`[脚本]` / `[人审]` 与对应常量）。
- [references/audio.md](references/audio.md)：音频体检解读、等功率切歌、拍点映射、CC0 授权白名单与 `@remotion/sfx` CC0 清单、音效入库与混音、成片复测。
- [references/visual.md](references/visual.md)：视觉/动效双层体系、`AudioReactiveCamera` 与 `freezeCheckMode`、低清预览与静止检测、安全区核验与 Remotion 写法。
- [references/preset-editorial-ink.md](references/preset-editorial-ink.md)：可选「印刷手稿」风格预设包。
