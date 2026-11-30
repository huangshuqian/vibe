# 视觉与动效参考（v2.5 · 通用底线 Floor ＋ 创作上限 Ceiling）

阶段 2（分镜）和阶段 3（开发）用到的**风格无关**视觉与动效细则。核心原则：**底线靠规则锁死（Floor），上限靠创作放开（Ceiling）**——只封死廉价感、阅读障碍与审美疲劳，不锁死视觉风格与表现形式。

> 所有门禁数值只在 [thresholds.md](thresholds.md) 定义，本文只写规则与做法。`[脚本]` 表示有脚本自动拦截，`[人审]` 表示必须由人在接触表 / Studio 抽查中确认。视觉可读下限（字号、对比度、入场演出窗、资产边界）以 `remotion-motion-aesthetics` SKILL.md 的 Floor 为准。

> 需要「冷灰印刷手稿 + 血红批注 + 纸纹 + 行动便签 + 朱砂印章」风格时，额外参阅可选预设包 [preset-editorial-ink.md](preset-editorial-ink.md)；其他风格（暗黑科技、极简语录、现代信息图、杂志海报等）按当前项目参考图自由定义视觉系统。

---

## 1. 视觉系统（阶段 2 一页定稿）

写进分镜文档第 1 节，一页以内：

- **色板与基调极性**：主底色、反相备用底色（用于宏观反差）、主色、强调色、文字色。在 `timeline_manifest.json` 顶层声明 `"baseTone": "light" | "dark"`（决定重 Drop 能量骤升的默认反差方向）。文字对比度与压图文字的处理以 `remotion-motion-aesthetics` Floor #4 为准：背景过亮时压暗背景或光晕、把光场移离文字主轴、加平滑暗角或文字阴影，不给单行正文套实色矩形底框。
- **字体**：最多两款主字体（标题一款、正文一款，必要时加一款等宽数字字体），列出每款字重，每个字重对应真实离线字体文件，杜绝假粗体。
- **字号阶梯（按画面分工灵活适配）**：手机端可读的最小字号（横屏叙述字幕、竖屏正文/便签、辅助标注）统一以 `remotion-motion-aesthetics` Floor #2 为准，本节只给风格参考区间：
  - **文字主导画面**（排版/金句/章节封面）：竖屏 `1080×1920` 主金句通常 `76–144 px`；横屏 `1920×1080` 主金句 `72–156 px`；
  - **概念舞台主导画面**（Visual Essay 画面演戏、文字退居字幕）：字幕靠克制色相、字重和背景压暗退让，不靠把字缩小，也不加实色底板；章节页或“字即舞台”动态排版镜可随时放大。
- **材质与纵深底线**：禁止纯平死黑（`#000`）/ 死白（`#fff`）底配 1px 细线的廉价平面感；根据画风选择预渲染底纹、光影层次、色块对比或景深视差。
- **缓动与动效词汇**：全片 2～3 条统一物理阻尼曲线（禁无参 `spring()` 软弹），4～6 个基准动效原语（特定金句可原创定制并在阶段 2 标 `[创意动效]`）。
- **构图原型库**：列出全片轮换的视觉骨架代号并登记到 `timeline_manifest.json` 顶层 `prototypes` 数组（支持任意自定义名称，脚本仅校验拼写一致性，不设封闭枚举）。

每一镜的变化在统一系统内展开：换构图原型、换物理隐喻、换运镜与明暗反相，不破坏色板、字体与阻尼质感的一致性。

---

## 2. 视觉防疲劳、高光稀缺原则与单向视线动线

### 锁死下限（Floor）

1. **构图防重复**：
   - 长片须在顶层 `prototypes` 定义足够多种视觉骨架明显不同的构图原型（长片判定与最少种类见 [thresholds.md](thresholds.md) 第 4 节，`[脚本]`；`≤ 60 s` 短片按需精简）；禁止用「同一个卡片框换小组件」冒充多种版式。参考骨架（非封闭列表）：
     - `fullbleed_giant`（全屏满出血巨字）：超大字号靠字重与尺幅反差压迫视觉；
     - `inverted_impact`（明暗反色冲击屏）：突切高反差反相底色，专用于爆点与 `changes[]`；
     - `annotated_draft`（批注划改构图）：非对称错落排版 + 局部粗笔触划除或高亮；
     - `dualtone_split`（上下/斜切双色硬切对比）：画布硬切为高反差双色块，对照正反立场或主句/干货卡；
     - `geo_metaphor`（大尺度抽象几何物理隐喻）：占主视觉区的抽象几何物理机关与受力演化；
     - `concept_stage`（Visual Essay 概念舞台）：为单句核心论点定制的概念微剧场（人物与具象道具用外部素材或生图，几何、数据刻度与光影用代码），文字退居克制字幕位；
     - `chapter_world`（一章一世界观开章舞台）：紧扣章名主题的专属场景与材质切换（如幕布拉开、黑板粉笔、构成主义红黑斜切等）；
     - `void_spotlight`（极简留白聚光重置）：大面积呼吸留白中仅留锐利短句，用于音乐低谷或获批的 `[反差爆点]` 风暴眼。
   - **相邻非连击镜禁止复用同一 `layout`**（0.5–1.0 s 连击快切组须标同一 `comboGroup` 放行）。
2. **宏观视觉换气**（`[脚本]`，最大间隔见 [thresholds.md](thresholds.md) 第 4 节）：按间隔上限（或重大 `changes[]` 处）触发一次底色明暗反转（`bgTone` 切换）、尺幅剧变或极简留白重置（`macroShift: true` 或镜内 `bg_invert` / `macro_shift` / `scale_reset` 组合 cue）。
3. **单向视线动线（常规底线）**：同镜内文字与批注遵循 **「自上而下 / 先主后次 / 当前层闭环后再进下一层」**；严禁无叙事目的的装饰性视线反跳。清单 `cues` 标注 `zone: "top" | "mid" | "bottom" | "global"` 或 `layerOrder`（全局盖章/离场标 `zone: "global"` / `scope: "global"`）。

### 放开上限（Ceiling）

- **高光元素稀缺原则**：不设写死的印章次数、隐喻个数或 70%/30% 机械留白配额，高光元素仅留给结构锚点与收束；非常规视觉编排在阶段 2 标 **`[创意视觉]`** 交导演拍板（获批记 `custom-visual`）。
- **叙事性反转回溯**：后续内容在逻辑上要主动推翻、否定或划除前文时，允许打破单向视线回溯；阶段 2 标 **`[反转回溯]`**，获批后于清单写入 `creativeOverride: {"type": "reverse-strike", "reason": "..."}`。

---

## 3. 零伪数据 UI、零电报体与能量突变反差

### 锁死下限（Floor）

- **零伪数据 UI（区分真实导航）**：除非原文案含真实数字、比例、实验数据或时间轴，否则严禁编造假分数/指数（`LV.99`、`85 PT`、`LOAD 100%`）、假仪表盘/示波器或无意义装饰英文 HUD 标签（`STATUS: CRITICAL`、`DATA STREAM`）。**例外说明**：面向观众的多要点/多章节真实结构导航条（如 `01 排异 — 02 共享 … 02 / 05`）属于高价值信息架构，不属于伪数据 UI，干货盘点章节鼓励使用。
- **章节页单焦点底线**：章节启幕页默认只呈现「章名 + 副标」单一文字焦点，避免在同一短镜底部再叠大段正文叙述字幕导致双区抢眼（`[人审]`）；前 30 秒冷启动与核心钩子建议进一步放慢语速（建议值见 [thresholds.md](thresholds.md) 第 3 节）。
- **零电报体与内容公信力（永不豁免）**：严禁为控字数硬删「的/前/时/把」等虚词造成语病或残句，严禁生造加密三字缩写；干货/行动卡须保留「具体场景 + 具体动作」完整自然汉语（`[人审]`）；单镜全屏可见正文综合阅读速率不超过上限（`[脚本]` `check_beats.py`，上限与短过渡句豁免条件见 [thresholds.md](thresholds.md) 第 3 节；`combo` 连击豁免）。阶段 2 若发现原稿含明显过时或绝对化伪科学断言（如人类犁鼻器、绝对基因论），须主动标红建议改为温和实证措辞（如「有研究认为 / 有观点认为」）交导演确认。常规超字保底按「删副标 → 借拍/拆镜 → 自然口语微调」处理。
- **重 Drop 能量反差底线**（`[脚本]`，重 Drop 判定阈值见 [thresholds.md](thresholds.md) 第 4 节）：按顶层 `baseTone` 判断——浅底视频（`baseTone: "light"`）重 Drop 默认不得切入浅色/低密度屏；暗底视频（`baseTone: "dark"`）重 Drop 默认不得滞留平淡暗底（暗底切亮白/强强调色闪屏正常放行）；镜头中段触发 `bg_invert` 反转亦正常放行。

### 放开上限（Ceiling）

- **锋利口语提炼（`[金句提炼]`）**：忠于原意前提下提供更锋利的自然口语精简版，在阶段 2 列出原文/提炼对照交导演二选一拍板。
- **风暴眼极简反差（`[反差爆点]`）**：最高潮或顿悟时刻允许重鼓瞬间切入极简留白 + 居中锐利小字（可配骤停/断带拟音），阶段 2 标 **`[反差爆点]`**，获批后于清单写入 `creativeOverride: {"type": "anti-drop", "reason": "..."}`。

---

## 4. 动效物理手感、默认保底参考武器库与 `freezeCheckMode`

### 一、三条保下限硬红线（Floor，均为 `[人审]`：代表镜接触表与 Studio 抽查）

1. **物理阻尼底线（禁软弹）**：严禁使用默认无参 `spring()` 制造果冻式软弹；运动曲线保持冷峻克制的物理阻尼与干脆刹停。
2. **图形审美与资产边界（以 `remotion-motion-aesthetics` Floor #5 为准）**：禁粗糙细线火柴人和扁平卡通表情包。人物与具象物体（剪影、手部、动物、家具、道具等）一律用外部精修素材或生图导入 `public/assets/`，Remotion 只负责视差、光影遮罩、裁切与运镜，不用 SVG/Canvas 手搓轮廓，也不用基础 3D 几何体拼具象物。代码直接负责的是规律几何与程序化图形（网格、迷宫、同心轨道、刻度、粒子）、光影、排版与运镜。分镜需要具象素材而 `public/assets/` 里没有时，阶段 3 停下来向导演提交资产清单（主体、视角、主光方向、背景色或透明通道），或经导演同意改成纯抽象方案。
3. **阅读稳固与节奏防腻底线**：核心阅读窗口内文字纹丝不动（**常态叙述段禁随每拍底鼓抖动或缩放**，严禁 Flex 后词挂载导致前词跳位）；相邻 2～3 镜禁复读完全相同的出字/转场套路；大比例镜头保持干净踩拍硬切或动机式 Match-Cut，退场克制不做成机械「开关抽屉」。

### 二、默认保底参考武器库（Ceiling 基准，非封闭列表）

1. **基准阻尼曲线与三段式节奏**：
   - **三段式动效**（与 `remotion-motion-aesthetics` Floor #3 的两段生命周期一致，窗长以 Floor #3 为准）：入场演出窗踩拍爆发 → 阅读稳固窗干脆刹停、像素稳固 → 微呼吸只作用于背景层，不牵连文字；
   - **冷峻急停**：`Easing.bezier(0.16, 1, 0.3, 1)`；
   - **微过冲重击**：`Easing.bezier(0.12, 0.95, 0.2, 1.04)`；
   - 若用 `spring()` 须显式传高阻尼（如 `config: { damping: 200 }`）。
2. **`AudioReactiveCamera` 默认参数包（仅高潮震动原则）**：
   - 使用 `@remotion/media-utils` 的 `useAudioData` + `visualizeAudio`，严格按阶段 1 音轨偏移换算源音频帧（A 轨 `frame + trimBeforeA`，B 轨 `frame - fromB + trimBeforeB`，交叉淡化段等功率混合），顶部暴露 `export const SHAKE_INTENSITY = 1.0`；
   - **阅读稳固 × 仅高潮触发**：常态叙述段、轻节拍段**文字层与相机层 0 抖动、0 泵动**（低频能量仅可用于极其克制的背景氛围光呼吸，不牵连文字像素）；
   - **高潮 Drop 4～6 帧硬阻尼冲击 ＋ 可选高潮乐段强拍微震**：在真正的高潮能量跃升帧（重 Drop，判定阈值见 [thresholds.md](thresholds.md) 第 4 节；或导演指定爆点）触发硬震（`scale: 1.05–1.07 → 1.0`、`translateX/Y: ±10–16 px`、`rotate: ±0.5–0.7°` + 2 帧曝光瞬闪），5～6 帧内干脆刹停；若进入持续高能副歌段，可在小节强拍叠 `4 帧`克制微幅低频反馈（舞台 `±3.5–4.4 px`、文字 `±1.5–1.8 px` 且 `0°` 零旋转），既保留节拍触感又不破坏阅读稳固。
   - **分层视差防露边**：背景纹理/光场层预放大出血（≥ `1.05` 或 `144%` 居中锚定）防露黑边，前景装饰层高潮震幅为文字层的 **`1.5×`**。
   - **`freezeCheckMode` QA 安全锁（必接）**：合成根 props 接收可选 `freezeCheckMode?: boolean`（**默认必须为 `false`**）。当 `freezeCheckMode === true` 时临时关闭背景动态纹理抖动与持续低频微泵，仅供阶段 3 渲低清预览配合 `check_freeze.py` 做真实静止检测；**阶段 4 正式成片渲染严禁开启**。
3. **语义化出字范式**：
   - **裁切抽出（Baseline Mask Reveal）**：外层 `overflow: hidden`，文字沿基线从 `translateY(105%)` 抽至 `0%`（不加透明度渐变）；
   - **重压砸落（Letterpress Slam）**：`scale: 1.18 → 1.0` + 瞬时微模糊 `blur(4px) → 0`（在入场演出窗内收束），联动相机克制微震；
   - **延迟横扫批注（Semantic Delayed Sweep）**：单向视线流，整句读完后底层高亮条从左向右划过；
   - **机械棘轮步进（Mechanical Ratchet Step）**：`Math.floor(localFrame / 2)` 两帧一跳阶梯位移/展开。
4. **抽象几何物理机关灵感**：斜切错位黑块、厚重色块下压坍塌、四角裁切准星（`┌ ┐ └ ┘`）踩拍合拢锁死、反比双柱此消彼长、锯齿撕裂展开、毫米刻度尺步进锁止。
5. **空间长卷与转场手法**：同章 2～3 个连续短镜排布在共享长卷画布上用 `CameraRig` 踩拍推摇；快反问对子偶用 4 帧顺向抽离；正反对比处用线条/色块 Match-Cut 跨镜承接。
6. **跨风格词汇速查**：

| 风格 | 适合 | 慎用 |
|---|---|---|
| 印刷手稿 / 手账（详见 [preset-editorial-ink.md](preset-editorial-ink.md)） | 裁切抽出、铅字重砸、便签微倾贴入、朱砂印章、粗墨横扫、10 fps 动态纸纹 | 霓虹光效、玻璃拟态、3D 翻转、无参软弹 |
| 语录 / 金句 | 字重或字距变化、裁切抽出、光线扫过、大留白慢推、风暴眼留白 | 星芒、贴纸、卡通弹跳、频繁抖动 |
| 信息图 / 知识卡片 | 真实数字滚动、柱条与标尺步进、描边高亮、分屏对比、局部放大镜 | 大面积抖动、装饰粒子、无源假数据 |
| 海报 / 杂志 | 大字切入、版面错位、色块推移、Match-Cut 遮罩揭示、暗底闪白冲击 | 卡通弹跳、粗糙火柴人 |
| Visual Essay 概念短片 | 一章一世界观色板、一镜一概念舞台、外部素材剪影/道具 + 单向电影光影、数据刻度降维拉远、前 5 秒蒙太奇钩子、首尾母题回环、克制退让字幕 | 满屏巨字遮挡舞台、每拍全屏抖动、廉价彩光糊边、粗糙火柴人、代码手搓人物/具象 SVG |

### 三、原创协作机制（`[创意动效]`）

鼓励跳出参考库为独特文案隐喻定制动效：只要守住三条下限红线与单向视线动线，在阶段 2 分镜标注 **`[创意动效]`** 交导演拍板，获批后记 `creativeOverride: {"type": "custom-motion", "reason": "..."}` 供阶段 3 定向验收。

---

## 5. 音乐能量 → 画面密度

按阶段 1 报告「级别 / 律动」分配（获批 `[反差爆点]` 风暴眼除外）：

| 级别 / 律动 | 画面 |
|---|---|
| 低 / 疏 | 单焦点，慢推或漂移，元素少、留白多；保持微动 |
| 中 | 按拍揭示、按小节换镜 |
| 高 / 密 | 视觉连击、分屏对比、重拍冲击；同一时刻仍只有一个主焦点 |

每个乐句（4 或 8 小节）最多 1～2 次强冲击；爆点前留 1～2 拍「收」的动作（缩小、停顿、变暗），冲击才显重。

---

## 6. 安全区与运镜防裁切

- 竖屏 `1080×1920` 与横屏 `1920×1080` 的安全区尺寸见 [thresholds.md](thresholds.md) 第 6 节（`[人审]`）。装饰元素可越过安全区，核心文案和主体图形不可。
- 推拉平移、路径跟随、缩放倍率不设上限（Ceiling），只要焦点每一帧都通过下面的安全区核验。

运镜坐标核验（CSS `transform: translate(tx, ty) scale(s)`、`transform-origin: ox oy`）：

```ts
type Box = { x: number; y: number; w: number; h: number };
type Cam = { scale: number; tx: number; ty: number; ox: number; oy: number };

export const toScreen = (b: Box, c: Cam): Box => ({
  x: c.ox + c.tx + c.scale * (b.x - c.ox),
  y: c.oy + c.ty + c.scale * (b.y - c.oy),
  w: b.w * c.scale,
  h: b.h * c.scale,
});

export const inside = (b: Box, safe: Box) =>
  b.x >= safe.x && b.y >= safe.y && b.x + b.w <= safe.x + safe.w && b.y + b.h <= safe.y + safe.h;
```

- 焦点从出场第一帧到停留结束的每一帧均须满足 `inside(toScreen(焦点, 镜头), 安全区)`；大幅特写时无关大标题和边缘元素主动淡出/移出画外。
- 位图素材宽度下限见 [thresholds.md](thresholds.md) 第 6 节（文字和矢量不受影响）。

---

## 7. 中文排版、多句出字与便签停留时长

- 分镜中按语义手动断行（词组不拆开，不在「的、了、和」前断），代码用 `\n` 或数组逐行渲染。
- 行首不放 `，。、；：？！）」』》…—`；行尾不放 `（「『《`；不留单字成行；单行全角字数上限见 [thresholds.md](thresholds.md) 第 3 节（`[脚本]` `check_glyphs.py`；竖屏大字通常 8～12 字更佳）。
- 跳动数字使用 `font-variant-numeric: tabular-nums` 或等宽数字字体。

### 多句出字与行动便签动态停留（生理底线永不豁免）

- **锁死下限（Floor，全部 `[脚本]` `check_beats.py`，公式与数值见 [thresholds.md](thresholds.md) 第 3 节）**：
  1. **末句净停留 `T_last`**：按末句有效字数计算（剔除空白、标点与 `【】` 高亮标记）；
  2. **双句同屏首句前置间隔**：非 `parallel-beat` / `poster-sync` 的 2 句同屏镜头，第 1 句到第 2 句的间隔按首句有效字数计算（容差 `±tol`）；
  3. **干货 / 行动便签早出与净停留 `T_note`**：从**主句（或上方 `top`/`mid` 层最后一个非回溯 cue）完成帧**起约 1 拍内弹出；完全显现后的净停留按便签有效字数计算（扣除入场 settle 帧，向上吸附至合法拍点）。
- **放开上限（Ceiling）**：
  1. **3 句以上默认字数加权**：调用 `beatTimeline.ts` 自动导出的 `computeWeightedLineFrames`（锁死 `T_last`，剩余预算按前序有效字数占比分配并吸附拍点）；
  2. **短排比等拍快叠**：单句有效字数不超过上限时支持 `staggerMode: "parallel-beat"`；
  3. **海报瞬时齐出（`[海报齐出]`）**：极短强对比双句（合计字数建议上限见 thresholds.md）获导演批准后记 `creativeOverride: {"type": "poster-sync", "reason": "..."}` 放行同帧齐出（仍拒绝倒序帧号，且强检 `T_last`）。

---

## 8. Remotion 开发写法

### 分步揭示与 `freezeCheckMode` 接口

```tsx
const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const CRISP_STOP = Easing.bezier(0.16, 1, 0.3, 1);

export type CompositionProps = {
  /** 仅限阶段 3 低清静止抽检临时开启；正式成片渲染必须保持默认 false */
  freezeCheckMode?: boolean;
};

const p = interpolate(frame, [trigger, trigger + 10], [0, 1], { ...CLAMP, easing: CRISP_STOP });
const s = frame < trigger ? 0 : spring({ frame: frame - trigger, fps, config: { damping: 200 } });
```

- `interpolate` 两端必须 clamp；圆头描边（`strokeLinecap="round"`）在 `p === 0` 时加 `opacity={p > 0 ? 1 : 0}`；揭晓元素触发前不挂载（`<Sequence from={trigger}>`）或透明度为 `0`。

### 低清预览与静止检测（阶段 3 第 5 步）

- 开启了动态纸纹或持续相机微泵时，freezedetect 会被背景微动骗过。渲低清预览时传 `freezeCheckMode: true` 临时关闭动态噪点与持续微泵。PowerShell 推荐把 props 写进 JSON 文件（`--props=out/qa/freeze-check.json`，内容 `{"freezeCheckMode": true}`），或转义成 `--props='{\"freezeCheckMode\":true}'`。
- `check_freeze.py --manifest` 自动导入 `role: "freeze"` 区间；手填豁免用 `--allow 31.2-33.6`（秒区间，可重复）。超过 2 分钟的长片可用 Remotion 的 `--frames=<起>-<止>` 分段渲染抽检。
- 清单里有较长的 `role: "freeze"` 定格、视频却检出 0 段静止时，脚本会输出防盲测警告，多半是忘了开 `freezeCheckMode`。
- 阶段 4 正式成片保持 `freezeCheckMode` 默认 `false`。
- 仅在原文案含真实数字/时间轴时，用同一个 `p` 驱动数字与图形：`const value = Math.round(p * target)`。
- **浅底页与长定格卡过 `check_freeze.py` 实操**：在浅底（宣纸/米白/象牙）镜头或超过定格放宽上限的片尾收藏卡中，仅靠极弱透明度呼吸在 `freezeCheckMode: true` 下容易低于 freezedetect 变动门限（两项数值见 [thresholds.md](thresholds.md) 第 2 节）；可通过一条克制的斜向日光扫移、缓慢升腾的暖色浮尘微粒，或片尾卡顶缘的一道轻金箔扫光保持真实微动，既克制高级又稳过静止检测。

### 离线字体加载（两种推荐方式，严禁远程字体）

1. **本仓标准方式（`@fontsource/*` + `src/shared` 的 `useLocalFonts`）**：在合成内导入所需字重 CSS（例如 `import "@fontsource/noto-serif-sc/700.css"`），跑 `npm run glyphs -- src/compositions/<slug>` 生成 `glyphs.ts`，组件内调用 `useLocalFonts(...)`（避免模块顶层副作用）。质检时直接把对应的 `@fontsource` 字重 CSS 传给 `check_glyphs.py`。
2. **独立字体文件方式（`@remotion/fonts`）**：字体放 `public/<slug>/fonts/`，通过 `loadFont({ family, url: staticFile(...), weight })` 加载。

### 性能

- 纸纹、颗粒、噪点、复杂 SVG 滤镜（`feTurbulence`、大半径模糊）预先生成静态图并用 `<Img src={staticFile(...)} />` 引用；动态颗粒预生成 3～4 张或偏移轮换（`freezeCheckMode` 为 `true` 时冻结轮换）。
- 大面积 `filter: blur()`、`backdrop-filter` 能预渲染就预渲染（仅铅字重砸允许在入场演出窗内瞬时 `blur(4px) → 0`）。
