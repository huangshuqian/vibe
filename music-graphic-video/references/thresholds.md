# 门禁阈值总表（唯一数值来源）

本表收录 `music-graphic-video` 全部通过/不通过判据的数值。SKILL.md、visual.md、audio.md、分镜模板只写规则名并链接到这里，不再重复写数值。

- **执行列**：`[脚本]` 表示由脚本自动拦截；`[人审]` 表示没有脚本检查，必须在代表镜接触表审批、Studio 抽查清单或审片时由人确认。**脚本全部通过不等于下限全部守住**，`[人审]` 项要在分镜模板第 8 节逐项勾掉。
- **常量列**：`脚本.常量名` 对应 `scripts/` 里“门禁阈值”常量块的同名常量，那里是代码侧唯一数值来源。改阈值时同时改常量和本表，`python <SKILL_DIR>/scripts/check_thresholds.py --selftest` 会逐项比对两边，并检查其他文档里有没有残留的重复数值。
- **不在本表的数值**：
  - 视觉可读下限（最小字号、正文对比度、文字入场演出窗长度、柔光归零与位图出血、代表镜数量）由 `remotion-motion-aesthetics` SKILL.md 的 Floor #2、#3、#4、#7 定义，本表第 6 节只做索引。
  - 分析启发式参数（BPM 置信度、能量级别划分、交叉淡化时长建议、起播点判断等）是脚本内部口径，见 [audio.md](audio.md)，不是门禁。
  - 创作默认值（分层混音音量、动效参数、字号风格区间等）是 Ceiling 参考，留在各自文档。

---

## 1. 节拍与时间轴（`check_beats.py`）

| 规则 | 常量 | 值 | 执行 |
|---|---|---|---|
| 切镜 / 镜内 cue 距最近拍点的容差（帧） | `check_beats.BEAT_TOL_FRAMES` | `2` | [脚本] 切镜脱拍、镜内动效脱拍 |
| 非 comboGroup 连续落弱拍（Beat 2/4）即报错的镜数 | `check_beats.WEAK_RUN_ERROR` | `2` | [脚本] 连续弱拍漂移 |
| 向上吸附到小节首拍 / 强拍允许的额外等待（秒） | `check_beats.SNAP_BAR_MAX_WAIT_SEC` | `1.2` | [脚本] 吸附建议；`beatTimeline.ts` 的 `snapUpToBeat` |
| 中高能段连续无切镜也无 cue 的小节数（警告） | `check_beats.DEAD_SCREEN_BARS` | `2.0` | [脚本] 高能段死屏风险（`role: "freeze"` 豁免） |

无数值的节拍规则：`chapter` / `impact` 的切镜或主爆发 cue 落小节首拍（容差同上）[脚本]；每个 `changes[]` 由切镜或反转/爆点/重置 cue 覆盖 [脚本]；无稳定鼓点（`rhythm: null`）时跳过拍点约束 [脚本]。

## 2. 画面静止（`check_freeze.py`）

| 规则 | 常量 | 值 | 执行 |
|---|---|---|---|
| 全片任意画面完全静止上限（秒） | `check_freeze.FREEZE_LIMIT_SEC` | `1.5` | [脚本] |
| 钩子区长度（秒，从片头起算） | `check_freeze.HOOK_WINDOW_SEC` | `15.0` | [脚本] |
| 钩子区静止上限（秒） | `check_freeze.HOOK_FREEZE_LIMIT_SEC` | `1.0` | [脚本] |
| `role: "freeze"` / `--allow` 区间放宽后的静止上限（秒） | `check_freeze.FREEZE_ALLOW_LIMIT_SEC` | `2.5` | [脚本] |
| freezedetect 判定“没动”的差异门限 | `check_freeze.FREEZE_NOISE` | `-55dB` | [脚本]（预览须用 `freezeCheckMode: true` 渲染） |

## 3. 阅读与停留（`check_beats.py` / `check_glyphs.py`）

| 规则 | 常量 | 值 | 执行 |
|---|---|---|---|
| 单镜全屏可见正文综合阅读速率上限（字/秒） | `check_beats.READ_RATE_MAX` | `5.5` | [脚本] 综合阅读速率超限 |
| 阅读速率豁免：短过渡句有效字数上限 | `check_beats.READ_RATE_EXEMPT_CHARS` | `6` | [脚本] |
| 阅读速率豁免：短过渡句最短镜长（秒） | `check_beats.READ_RATE_EXEMPT_MIN_SEC` | `0.8` | [脚本] |
| `T_last` / `T_note` 最低净停留（秒） | `check_beats.DWELL_FLOOR_SEC` | `1.2` | [脚本] |
| `T_last` / `T_note` 字数换算速率（字/秒） | `check_beats.DWELL_CHARS_PER_SEC` | `5.0` | [脚本] |
| `T_last` 基础时长（秒） | `check_beats.T_LAST_BASE_SEC` | `0.5` | [脚本] 末句停留不足 |
| `T_note` 基础时长（秒，含视线切换缓冲） | `check_beats.T_NOTE_BASE_SEC` | `0.6` | [脚本] 行动便签停留不足 |
| 双句首句前置间隔下限（秒） | `check_beats.FIRST_LINE_FLOOR_SEC` | `0.5` | [脚本] 双句首句停留过短 |
| 双句首句前置间隔字数换算速率（字/秒） | `check_beats.FIRST_LINE_CHARS_PER_SEC` | `6.0` | [脚本] |
| 便签入场 settle 扣除时长（秒） | `check_beats.NOTE_SETTLE_SEC` | `0.133` | [脚本] |
| 便签弹出最大延迟的下限（秒） | `check_beats.NOTE_MAX_DELAY_MIN_SEC` | `0.6` | [脚本] 行动便签出场过晚 |
| `staggerMode: "parallel-beat"` 单句有效字数上限 | `check_beats.PARALLEL_BEAT_MAX_CHARS` | `8` | [脚本] 排比等拍豁免超字数 |
| `poster-sync` 海报齐出合计字数建议上限（超出为警告） | `check_beats.POSTER_SYNC_MAX_CHARS` | `12` | [脚本] 海报齐出字数偏多 |
| 单行最多全角字符数（超出且未手动断行时警告） | `check_glyphs.MAX_LINE_CHARS` | `16` | [脚本] |

公式（有效字数剔除空白、标点与 `【】` 高亮标记；任何 `creativeOverride` 都不豁免）：

- **末句净停留**：`T_last ≥ max(DWELL_FLOOR_SEC, T_LAST_BASE_SEC + 末句有效字数 / DWELL_CHARS_PER_SEC)`。
- **双句首句前置间隔**（非 `parallel-beat` / `poster-sync`）：`≥ max(FIRST_LINE_FLOOR_SEC, 首句有效字数 / FIRST_LINE_CHARS_PER_SEC)`，容差 ±`BEAT_TOL_FRAMES` 帧。
- **便签净停留**：`T_note ≥ max(DWELL_FLOOR_SEC, T_NOTE_BASE_SEC + 便签有效字数 / DWELL_CHARS_PER_SEC)`，扣除 `NOTE_SETTLE_SEC × fps` 的入场帧。
- **便签弹出时机**：从主句（或上方 `top`/`mid` 层最后一个非回溯 cue）完成帧起，`max(NOTE_MAX_DELAY_MIN_SEC, 1 拍) + 容差` 内弹出。

| 规则 | 值 | 执行 |
|---|---|---|
| 前 30 秒冷启动段与核心钩子的建议语速 | `3.0–4.0` 字/秒（建议值，非门禁） | [人审] |

## 4. 构图与宏观节奏（`check_beats.py`）

| 规则 | 常量 | 值 | 执行 |
|---|---|---|---|
| 长片判定（秒） | `check_beats.LONG_FILM_SEC` | `150.0` | [脚本] |
| 长片最少构图原型种类 | `check_beats.MIN_LAYOUTS_LONG` | `5` | [脚本] 构图原型不足 |
| 宏观视觉换气最大间隔（秒） | `check_beats.MAX_MACRO_GAP_SEC` | `45.0` | [脚本] 宏观反差缺失（分镜规划建议每 30 秒到这个上限之间安排一次） |
| 重 Drop 判定：能量骤升阈值（LU） | `check_beats.HEAVY_DROP_LU` | `3.0` | [脚本] 按 `baseTone` 拦截重 Drop 切入平淡屏 |

| 规则 | 值 | 执行 |
|---|---|---|
| 强钩子窗口 | 片头前 `3` 秒 | [人审] |
| 片尾时长 | 最后一句（含爆点定格）结束后 `≤ 3` 秒（含关注引导） | [人审] |

无数值的构图规则：相邻非 `comboGroup` 镜不复用同一 `layout` [脚本]；单向视线 [脚本] 只校验 manifest 里声明的 `zone` / `layerOrder`，画面实际视线动线 [人审]。

## 5. 音频（`audio_probe.py` / `prep_sfx.py`）

| 规则 | 常量 | 值 | 执行 |
|---|---|---|---|
| True Peak 上限（dBTP，永不豁免） | `audio_probe.TP_CEILING_DBTP` | `-1.0` | [脚本] `audio_probe.py --master` |
| 成片音视频时长差上限（帧） | `audio_probe.AV_MAX_DIFF_FRAMES` | `1` | [脚本] `audio_probe.py --master` |
| 成片综合响度参考值（LUFS，只用于提示） | `audio_probe.TARGET_LUFS` | `-14.0` | 提示，非门禁 |
| 音效峰值归一化目标（dBFS） | `prep_sfx.SFX_PEAK_DBFS` | `-6.0` | [脚本] |

| 规则 | 值 | 执行 |
|---|---|---|
| BGM 音量系数 | `≤ 1`（只压不抬） | [脚本] `audio_probe.py` 只产出 ≤ 1 的系数；阶段 1 [人审] 确认 |
| 音效授权 | 只接受 CC0；PDM 须人工核实后 `pdm_verified=true` | [脚本] `prep_sfx.py` 白名单；PDM 核实 [人审] |
| 音效尾巴 | 不越过下一镜切点 | [人审]（`sfx.py inspect` 的 `active_end` 辅助判断） |
| 同一帧叠加冲击 | 最多 1 枚主冲击 + 1 枚轻触觉 | [人审] |

## 6. 版式、安全区与视觉下限索引

| 规则 | 值 | 执行 |
|---|---|---|
| 竖屏 `1080×1920` 安全区 | 核心文案与主体避开上 `10%`、下 `25%`、左右各 `6%`；画面高度 `45%` 以下右侧按钮列再避开 `15%`。投放广告或更严口径参考 [Shotstack TikTok 安全区实测](https://shotstack.io/learn/vertical-video-safe-zones/)（顶 `240 px`、底 `660 px`、两侧 `120 px`、`840 px` 以下右侧 `300 px`） | [人审] 运镜首末帧抽查，核验写法见 [visual.md](visual.md) 第 6 节 |
| 横屏 `1920×1080` 安全区 | 四周各 `5%` | [人审] |
| 位图素材宽度 | `≥ 显示宽度 × 最大放大倍数`（文字和矢量不受限） | [人审] |
| 最小字号、正文对比度 | 见 `remotion-motion-aesthetics` Floor #2、#4 | [人审] 接触表 |
| 文字入场演出窗长度 | 见 `remotion-motion-aesthetics` Floor #3 | [人审] 接触表入场 0 / 4 / 10 帧成对图 |
| 柔光渐变归零、位图出血 | 见 `remotion-motion-aesthetics` Floor #4 | [人审] 接触表 |
| 代表镜接触表镜头数 | 见 `remotion-motion-aesthetics` Floor #7（阶段 3 第一步） | [人审] 导演审批 |
