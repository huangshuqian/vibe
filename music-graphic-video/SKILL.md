---
name: music-graphic-video
description: 无旁白、仅靠 BGM 推进的任意风格图文短视频 Remotion 制作流程。分四阶段确认门禁：音频体检与衔接、分镜与音效规划、隔离开发与预览、精修与成片导出，配套拍点构图质检、音效处理、字形与静止检测。适用于纯音乐图文视频、BGM 卡点、响度分析、分镜脚本与成片渲染。
---

# 无旁白音乐图文视频（Remotion · v2.4）

本 Skill 只提供流程、标准与工具，不绑定特定画风（主题、文案、配色、视觉风格均来自当前项目与用户）。默认路径对齐本仓约定（跨仓库使用时以目标仓库 `README.md` 为准）；仓库只读标杆参考：`src/compositions/skillbench30s/`（`SkillBench30s`，只读不改）。

> **核心原则 · 底线靠规则锁死（Floor），上限靠创作放开（Ceiling）**：
> - **锁死下限**：守死生理阅读时长、拍点同步、True Peak、零伪数据 UI、零电报体、防软弹/禁劣质火柴人与防审美疲劳底线；
> - **放开上限**：取消写死的印章次数/隐喻配额，风格预设可插拔，支持「**纯动力学排版**」与「**Visual Essay 概念短片（一镜一概念舞台 + 外部素材剪影与电影光影 + 字幕克制退让）**」双视觉范式（审美与动效细节搭配 `remotion-motion-aesthetics` skill）；鼓励在阶段 2 用 6 类 **`[创意*]`** 标签向导演提出原创惊喜；仅获导演拍板后方可写入 `creativeOverride`（含 `reason`），**严禁 Agent 擅自写 `creativeOverride` 绕过报错**。

所有命令均在仓库根目录用单行 `python` 执行（兼容 Windows PowerShell，不使用多行续行符）。命令里的 `<SKILL_DIR>` 指本 SKILL.md 所在目录，按实际安装位置替换（例如 `.agents/skills/music-graphic-video`）；同级 skill 写作 `<SKILL_DIR>/../<skill 名>`。脚本按自身位置（`Path(__file__)`）定位 skill 内的资源，不依赖安装路径或当前工作目录；`sfx.csv` 里引用本 skill 自带素材时用 `skill:<相对路径>`（如 `skill:assets/sfx/sfx_marker.wav`）。

## 开工前

1. 读仓库 `README.md` 确认合成注册、素材、类型校验与渲染约定（本仓：`src/compositions/<slug>/`、`src/compositions/index.ts` 懒加载、`storyboard/<合成名>/`、`public/<slug>/`）。
2. 与用户确认缺失项（不要猜）：主题与文案来源、目标时长、目标平台与画幅（决定安全区）、BGM 文件（1～2 首）、视觉参考图与风格（可选印刷手稿预设见 [references/preset-editorial-ink.md](references/preset-editorial-ink.md)）。
3. 检查工具：`ffmpeg`、`ffprobe`、`python`、`numpy`（`python -m pip install numpy`）、`fonttools`（`python -m pip install fonttools`，`.woff2` 另装 `brotli`）。
4. 补充新 CC0 音效优先用已安装的 `sound` skill；否则按 [references/audio.md](references/audio.md) 手动检索 CC0。

---

## 四阶段人工门禁

每阶段结束必须落盘产物、汇报要点与待确认项，**停下来等用户确认**再进下一阶段（用户明确说「跳过/直接做」时在确认记录写明；上游变更则回到对应阶段重做）。阶段 3 第一步另有一次代表镜接触表停机审批。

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

向用户汇报并确认：音量系数（只压不抬，系数 ≤ 1）、A 起播点与前 15 秒相对响度、切歌与等功率交叉淡化（单曲可略）、乐句末尾收尾与淡出、需听辨的低置信 BPM/半倍速/小节首拍。细则见 [references/audio.md](references/audio.md)。

### 阶段 2 · 分镜脚本与音效规划

基于阶段 1 定稿的 `bgm_probe.json`（直接取 `plan.remotion` 帧参数），不写组件代码、不下载音效：

1. **先导出合成时间轴绝对帧表（严禁手填近似秒数）**：
   ```powershell
   python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --track A:from=<aFrom>,trim=<aTrim>,dur=<aDur> --track B:from=<bFrom>,trim=<bTrim>,dur=<bDur> --fps 30 --emit-beat-map storyboard/<合成名>/beat_map.json
   ```
   （单曲去掉 `--track B:...`；分镜所有切镜与 `cue` 帧必须取自 `beat_map.json`。）
2. **一页定视觉系统与构图原型库**：色板、顶层基调极性 `baseTone: "light" | "dark"`、离线字体与字号阶梯、材质层次、统一阻尼曲线、动效词汇与 `prototypes` 骨架清单（长片最少种类见 [thresholds.md](references/thresholds.md) 第 4 节；≤ 60 s 短片按需精简）。
3. **逐镜写分镜与创意提案**：按阅读底线算最短时长再**向上吸附**合法拍点（阅读底线公式见 [thresholds.md](references/thresholds.md) 第 3 节；前 30 秒冷启动段与核心钩子按该节建议语速进一步放慢，前 2 秒优先用反常识冲突/痛点句抓人，章节启幕页保持「章名 + 副标」单焦点不叠正文）；手动断好中文行；**若原稿含明显过时或绝对化的生理/心理学伪科学断言（如人类犁鼻器、绝对基因论），须主动标红提议改用温和实证表述交导演拍板**；每个 `changes[]` 必须绑定切镜或反转/爆点/重置 `cue`；画面密度跟能量/律动走；所有非常规原创惊喜在分镜与「导演创意提案拍板表」显式标出 **`[创意*]`** 交导演拍板；规划 `sfx.csv` 与收尾。

### 阶段 3 · 隔离开发与本地预览

1. **代表镜接触表人工审批（第一步，停机门禁，来自 `remotion-motion-aesthetics` Floor #7）**：
   - 按第 2、3 步的隔离约定搭好合成骨架与 `timeline_manifest.json`，先只实现 6–8 个代表镜（开篇钩子、常规叙述句、反转/重拍句、核心视觉隐喻、高潮爆点、便签卡、结尾）。分镜需要人物/具象素材而 `public/assets/` 里没有时，先停下来交资产清单（`remotion-motion-aesthetics` Floor #5）。
   - 渲低清预览，生成 4×2 带时间戳接触表；含文字入场或后词推进的镜头再抽入场第 0 / 4 / 10 帧成对图：
     ```powershell
     npx remotion render <合成id> out/qa/<合成名>-gate1.mp4 --scale=0.5
     node <SKILL_DIR>/../remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/<合成名>-gate1.mp4 --frames <代表镜帧号,逗号分隔> --fps 30 --name gate1_keyshots
     ```
   - 按 `remotion-motion-aesthetics/references/review-checklist.md` A 表自检并返工，把接触表与自检结果写进分镜模板 8.1 节，然后**停下来等导演放行**。放行前不铺写其余镜头，也不渲全片。
2. **铺写全片 · 隔离开发**：新建 `src/compositions/<Slug>.tsx` 与 `src/compositions/<slug>/`，仅在 `src/compositions/index.ts` 追加一条 `lazyComponent` 懒加载记录（`timeline.ts` 不导入字体/组件）；素材放 `public/<slug>/`；用 `git status` / `git diff --stat` 复核未改动无关合成。使用 `@fontsource/*` 时同步跑 `npm run glyphs -- src/compositions/<slug>`。
3. **Manifest-First 单源真相**：编写 `src/compositions/<slug>/timeline_manifest.json`（Remotion 组件与全部脚本共用），并补导出 `beatTimeline.ts`；仅将阶段 2 导演已拍板的创意项写入 `creativeOverride`。
4. **音效入库（只接受 CC0；PDM 须人工核实后在 `pdm_verified` 列填 `true`）**：常驻 CC0 触觉池走 `passthrough=true` 直通复用防二次劣化；`@remotion/sfx` 只用 [audio.md](references/audio.md) 第 5 节列出的 7 个 CC0 音效，`license` 填 `CC0`、`source_url` 填原始出处，其余梗音效不用：
   ```powershell
   python <SKILL_DIR>/scripts/prep_sfx.py --manifest storyboard/<合成名>/sfx.csv --out-dir public/<slug>/sfx
   ```
5. **四项强制自动门禁（任一红线不通过不得交片预览）**：
   - **类型校验**：`npm run lint`（或 `npx tsc --noEmit`）。
   - **节拍、能量、构图与语速质检**：
     ```powershell
     python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --manifest src/compositions/<slug>/timeline_manifest.json --emit-ts src/compositions/<slug>/beatTimeline.ts --out storyboard/<合成名>/beat_audit.md
     ```
   - **离线字形扫描**（推荐传 `@fontsource` 字重 CSS，慎用裸目录混入未导入字重）：
     ```powershell
     python <SKILL_DIR>/scripts/check_glyphs.py --font @fontsource/noto-serif-sc/700.css --font @fontsource/noto-sans-sc/700.css src/compositions/<slug>
     ```
   - **静止画面检测（含 `freezeCheckMode` QA 安全锁）**：若开启了动态纸纹或持续相机微泵，阶段 3 渲低清预览时通过 `freezeCheckMode: true` 临时关闭动态噪点与持续微泵防盲测（PowerShell 推荐传 JSON 文件 `--props=out/qa/freeze-check.json` 或转义 `--props='{\"freezeCheckMode\":true}'`），再用 `--manifest` 自动导入 `role: "freeze"` 区间（`--allow` 手填格式为秒区间如 `31.2-33.6`；超 2 分钟长片可用 `--frames=<起>-<止>` 分段抽检）：
     ```powershell
     npx remotion render <合成id> out/qa/<合成名>-preview.mp4 --scale=0.5 --props=out/qa/freeze-check.json
     python <SKILL_DIR>/scripts/check_freeze.py out/qa/<合成名>-preview.mp4 --manifest src/compositions/<slug>/timeline_manifest.json
     ```
6. **全片接触表与 Studio 预览**：全片拼装后用 `contact_sheet.mjs --video out/qa/<合成名>-preview.mp4 --every 2` 抽全片接触表（Floor #7 第二阶段，写进分镜模板 8.3 节）；后台启动 `npm run dev`（不阻塞会话），附按帧抽查清单（钩子、运镜首末帧、触发前一帧、`changes[]`、`macroShift`、每项 `[INFO · 已批准创意]` 定向验收帧、切歌与结尾 3 秒）；本阶段**不渲正式成片**，等用户审片。

### 阶段 4 · 精修与成片导出

1. 集中落实审片反馈并同步更新 `timeline_manifest.json`；按改动范围重跑 `check_beats.py` / `check_glyphs.py` / `check_freeze.py`。
2. **正式成片渲染（严禁开启 `freezeCheckMode`，必须保持默认 `false`）**：渲染到新文件名 `out/<合成名>_<日期>.mp4`（注意 `remotion.config.ts` 的 `setOverwriteOutput(true)`）。
3. **成片强制复测**：
   ```powershell
   python <SKILL_DIR>/scripts/audio_probe.py out/<合成名>_<日期>.mp4 --master
   ```
   须同时通过 **True Peak 上限（永不豁免）** 与**音视频时长差上限**（[thresholds.md](references/thresholds.md) 第 5 节）；再用 `ffprobe` 核对分辨率/帧率/时长。交付成片与复测摘要，分镜改名为最终版。

---

## 十条硬红线速查（Floor 锁死 ＋ Ceiling 放开）

全部数值只在 [references/thresholds.md](references/thresholds.md) 定义。`[脚本]` = 有脚本自动拦截；`[人审]` = 没有脚本检查，必须在代表镜接触表、Studio 抽查或审片时由人确认。**脚本全部通过不等于下限全部守住**，`[人审]` 项在分镜模板 8.5 节逐项勾选。

| # | 维度 | 锁死下限（Floor） | 放开上限（Ceiling · 自由创作空间） |
|---|---|---|---|
| 1 | 节奏拍点与完播 | 阅读时长向上吸附 `beat_map.json` `[脚本]`；切镜/cue 对齐拍点 `[脚本]`；`chapter`/`impact` 落 Beat 1 `[脚本]`；非 `comboGroup` 不连续落弱拍 `[脚本]`；全部 `changes[]` 由切镜或反转/爆点/重置 cue 覆盖 `[脚本]`；全片与钩子区画面静止不超上限 `[脚本]` `check_freeze.py`；片头强钩子与片尾时长 `[人审]` | `role: "freeze"` 自动豁免高能死屏警告；无鼓点曲目（`rhythm: null`）跳过拍点约束，按能量与气口对齐 |
| 2 | 运镜与安全区 | 核心文案与主体全过程在目标平台安全区内无裁切 `[人审]`；特写时无关大标题主动退让 `[人审]`；位图宽度够最大放大倍数 `[人审]` | 推拉平移、路径跟随、缩放倍率不设上限（核验写法见 [visual.md](references/visual.md) 第 6 节） |
| 3 | 视觉防穿帮 | 分步揭示触发前进度为 0（`interpolate` 两端 clamp、圆头描边 0 时隐藏、揭晓元素未触发不挂载）`[人审]`；真实数字与图形同源进度 `[人审]` | 自由设计揭示层次与机关节奏 |
| 4 | 性能与离线字体 | 100% 离线字体（`@fontsource/* + useLocalFonts` 或 `@remotion/fonts`），无假粗体、无远程字体、无缺字 `[脚本]` `check_glyphs.py`；重底纹/SVG 滤镜预渲染静态图 `[人审]` | 自由选择适配画风的字族与静态材质 |
| 5 | 能量反差与拟音 | True Peak 上限与音画时长一致，永不豁免 `[脚本]` `audio_probe.py --master`；音源只用 CC0 `[脚本]` `prep_sfx.py`（PDM 须人工核实 `[人审]`，MIT/CC-BY 等一律不用）；音效尾巴不越切点 `[人审]`；重 Drop 按 `baseTone` 不落平淡基调/低密度屏（镜头中段 `bg_invert` 放行）`[脚本]` | 默认分层混音（见 [audio.md](references/audio.md) 第 5 节）；高潮/顿悟可用电影级极简留白风暴眼（`[反差爆点]` + `anti-drop`） |
| 6 | 防疲劳与零伪 UI | 零伪数据 UI（无真数字时不编造假分数/假仪表盘/无意义英文 HUD；**真实章节/要点进度导航如 `02 / 05` 不属伪 UI**）`[人审]`；章节启幕页单焦点（默认不同屏叠正文）`[人审]`；相邻非 `comboGroup` 不复用同 `layout` `[脚本]`；长片构图原型数量够并登记顶层 `prototypes` `[脚本]`；按间隔上限宏观换气 `[脚本]`；单镜综合语速不超上限 `[脚本]` | 不设印章次数/隐喻个数/留白比例等写死配额，按「高光稀缺原则」编排；多要点干货章推荐顶部结构化进度导航；交替使用字幕退让与画面一体动态字打破盒状模板；非常规布局提 **`[创意视觉]`**；印刷手稿风见 [preset-editorial-ink.md](references/preset-editorial-ink.md) |
| 7 | 零电报体与公信力 | 永不豁免：不硬删虚词造残句、不造三字加密缩写；行动/干货卡保留「具体场景 + 具体动作」完整自然汉语 `[人审]`；阶段 2 排查并标红原稿中易遭质疑的伪科学/绝对化断言 `[人审]` | 忠于原意前提下可用 **`[金句提炼]`** 给出锋利口语或温和实证版交导演二选一 |
| 8 | 单向视线动线 | 同镜默认「自上而下 / 先主后次 / 当前层闭环再进下一层」：manifest 的 `zone` / `layerOrder` 声明 `[脚本]`，画面实际动线 `[人审]`（全局盖章标 `global`） | 逻辑主动否定/划除前文时允许叙事回溯（**`[反转回溯]`** + `reverse-strike`） |
| 9 | 多句出字与便签 | 生理底线永不豁免：末句 `T_last`、双句首句前置间隔、便签约 1 拍内弹出与净停留 `T_note` `[脚本]`（公式见 thresholds.md 第 3 节） | 3 句以上默认 `computeWeightedLineFrames` 加权出字；短排比支持 `parallel-beat`；极短对比双句可提 **`[海报齐出]`**（`poster-sync`，仍拒倒序并强检 `T_last`） |
| 10 | 动效物理与资产边界 | 不用无参 `spring()` 软弹 `[人审]`；不用劣质细线火柴人与廉价卡通简笔画 `[人审]`；人物与具象物体用外部素材/生图，不用代码 SVG 手搓（缺素材停机，见 `remotion-motion-aesthetics` Floor #5）`[人审]`；文字入场演出窗与阅读稳固窗分离，阅读窗内文字稳固 `[人审]`；相邻 2～3 镜不复读同一套路 `[人审]` | 曲线、语义出字、几何机关、**Visual Essay 概念舞台（具象部分用外部素材）**与仅高潮触发的 `AudioReactiveCamera` 均放开创作（详见 [visual.md](references/visual.md) 与 `remotion-motion-aesthetics`）；鼓励提 **`[创意动效]`** 原创惊喜 |

---

## 创意提案与 `creativeOverride` 白名单机制（导演拍板纪律）

- **唯一合法流程**：阶段 2 分镜中用下表标签提出创意意图 → 导演在「导演创意提案拍板表」明确批准 → 阶段 3 写入镜头或 `cue` 的 `creativeOverride: {"type": "<枚举>", "reason": "阶段 2 导演已拍板说明"}` → `check_beats.py` 精准放行并回显 `[INFO · 已批准创意]`。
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

每个脚本均带 `--selftest`（详细 CLI 参数见 `--help`）：

| 脚本 | 核心用途 | 依赖 |
|---|---|---|
| `scripts/audio_probe.py` | 1～2 首 BGM 体检与衔接（输出 `bgm_probe.json` 含 `plan.remotion`）；`--master` 复测成片（True Peak 与音画时长一致） | ffmpeg、numpy |
| `scripts/check_beats.py` | 导出 `beat_map.json` / `beatTimeline.ts`；校验结构完整性、拍点/首拍、`changes[]` 与 `baseTone` 重 Drop、构图与宏观反差、综合语速、便签锚点与 `T_note`、单向视线、多句加权与 `T_last`、`creativeOverride` 白名单 | Python 标准库 |
| `scripts/prep_sfx.py` | 音效批量/单文件预处理（CC0 白名单 + PDM 人工核实门禁、`--passthrough` 直通防劣化、`skill:` 引用常驻池、`https://` 样本缓存、`sfx-credits.csv` 合并写入） | ffmpeg |
| `scripts/check_glyphs.py` | 离线缺字、假粗体、加载方式与中文断行（支持 `@fontsource` 字重 CSS 自动合并分片、跳过 `glyphs.ts`/`beatTimeline.ts`） | fontTools（`.woff2` 加 `brotli`） |
| `scripts/check_freeze.py` | 静止画面检测（支持 `--manifest` 导入 `role: "freeze"` 并在 0 检出时输出防动态噪点盲测警告） | ffmpeg |
| `scripts/check_thresholds.py` | 校验 `thresholds.md` 与各脚本“门禁阈值”常量一致、常量全部登记，并检查其他文档没有残留写死的门禁数值；改阈值或改文档后必跑 | Python 标准库 |

- [references/thresholds.md](references/thresholds.md)：全部门禁数值的唯一来源，逐项标注 `[脚本]` / `[人审]` 与对应脚本常量。
- [references/audio.md](references/audio.md)：音频体检解读、等功率切歌代码、`check_beats.py` 映射规则、SFX 直通与 HTTPS 缓存、成片复测与 loudnorm。
- [references/visual.md](references/visual.md)：风格无关的视觉/动效双层体系、`AudioReactiveCamera` 与 `freezeCheckMode`、多句/便签公式、安全区计算与 Remotion 写法。
- [references/preset-editorial-ink.md](references/preset-editorial-ink.md)：可选的「印刷手稿」风格预设包（三态色板、10 fps 纸纹、粗红笔触、行动便签视差、朱砂印章、条件式页脚标尺与常驻 CC0 触觉池）。
