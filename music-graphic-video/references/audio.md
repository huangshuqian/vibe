# 音频参考

阶段 1（音频体检与衔接方案）、阶段 2/3（拍点映射与音效处理）、阶段 4（成片复测）用到的细节。命令均在仓库根目录用单行 `python` 执行（跨仓库使用时按目标仓库 `README.md` 调整路径）；`<SKILL_DIR>` 指 `music-graphic-video` skill 目录，约定见 SKILL.md。

---

## 1. 读 `audio_probe.py` 的报告与 JSON

```powershell
python <SKILL_DIR>/scripts/audio_probe.py music/A.mp3 music/B.mp3 --target 60 --fps 30 --out storyboard/<合成名>/bgm_probe.md --json storyboard/<合成名>/bgm_probe.json
```

脚本会自动创建 `--out` 与 `--json` 的父目录；单曲模式只传 1 个音频文件即可。

| 报告项 | 怎么读 |
|---|---|
| 综合响度（LUFS） | 整首歌平均响度。两首歌按它对齐：偏响的那首单向压低。 |
| True Peak（dBTP） | 采样间真实峰值。超过上限（[thresholds.md](thresholds.md) 第 5 节）时编码 AAC 易削波，脚本自动下压。 |
| BPM 与置信度 | 看拍点与起音贴合度（高 = 中位偏差 `≤ 20 ms`、命中率 `≥ 50%`、不漂移）。中/低须听辨。 |
| 半速 / 倍速 | `ambiguous` 非空或注明可能是半速时，跟着拍手用耳朵定。 |
| 小节首拍 | 按 4/4 取低频起音最强相位（`bar_phase`），最高/次高 `≥ 1.3` 为高，仍须在 Studio 听一遍。 |
| 能量走势 | 「级别」按本曲中位响度分（高 `≥ +1.5 LU`，低 `≤ -2.5 LU`）；「律动」区分密/疏。 |
| 段落变化 `changes[]` | 前后 4 秒响度差 `≥ 3 LU` 记为抬升或回落并吸附小节首拍。抬升宜作起播/爆点，回落宜作切出/收尾。 |
| 天然气口 `breaths[]` | 比周围低 `≥ 6 dB` 且低于局部底噪的凹陷或静音。「起点」用来切出/收尾，「下一句起点」用来接入。 |
| 结构化 `plan.remotion` | `bgm_probe.json` 自动导出单/双曲的 `tracks[]`（`from`、`trimBefore`、`durationInFrames`、`volume`、`fadeIn`/`fadeOut`）及 `bar_phase`、`ambiguous`，阶段 2/3 直接取用，无须人工抄 Markdown。 |

---

## 2. 起播点与两首歌衔接

- **起播点**：跳过开头静音；看「前 15 秒相对响度」（单曲与双曲 A 轨均自动计算 `hook_delta` / `a_hook_delta`）：低于 `-4 LU` 多为慢前奏，换到第一次抬升起播（`--a-start`），或在分镜里靠前 3 秒强画面撑住钩子。起播点落在小节首拍。
- **音量系数（只压不抬）**：偏响音轨压到较轻那首的响度，再检查 True Peak，两首系数均 `≤ 1`。公式：`系数 = 10^(增益dB / 20)`（`-3 dB ≈ 0.708`，`-6 dB ≈ 0.501`）。整片偏小声放到阶段 4 处理，不在混音时拉高。
- **切歌与等功率交叉淡化**：
  - A 在乐句末尾（气口）或段落回落切出（用 `--switch-at` 指定大致比例）；B 从段落抬升或气口下一句接入（避开 B 的慢前奏）。
  - 速度接近（差 `≤ 6%` 或 2:1）用 1 小节等功率交叉淡化；速度不同用 0.5～0.8 s 短淡化，必要时用转场音效遮挡。脚本会自动钳制 A 轨淡出不超过源曲总长，并保持 A 淡出与 B 淡入帧区间严格对齐。
  - 衔接处响度跳变超过 `±4 LU` 时，确认是想要的爆发，否则换 B 接入点。

### Remotion 等功率混音写法

先检查项目现有音频组件（`@remotion/media` 或 `remotion` 的 `<Audio>`）保持一致；参数直接取自 `bgm_probe.json` 的 `plan.remotion`：

```tsx
import { Audio, Easing, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";

const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

const A = { trimBefore: 0, duration: 1110, volume: 1.0, fadeOut: [1092, 1110] as const };
const B = { from: 1092, trimBefore: 454, duration: 1157, volume: 0.495, fadeIn: [1092, 1110] as const, fadeOut: [2191, 2248] as const };

export const Bgm: React.FC = () => {
  const f = useCurrentFrame(); // 位于合成根部，f 为绝对帧
  // Easing.sin = 1 - cos(πt/2) → [1,0] 得 cos(πt/2)；Easing.out(Easing.sin) = sin(πt/2)
  const aOut = interpolate(f, [A.fadeOut[0], A.fadeOut[1]], [1, 0], { ...CLAMP, easing: Easing.sin });
  const bIn = interpolate(f, [B.fadeIn[0], B.fadeIn[1]], [0, 1], { ...CLAMP, easing: Easing.out(Easing.sin) });
  const bOut = interpolate(f, [B.fadeOut[0], B.fadeOut[1]], [1, 0], { ...CLAMP, easing: Easing.sin });
  return (
    <>
      <Sequence durationInFrames={A.duration} layout="none">
        <Audio src={staticFile("<slug>/bgm-a.mp3")} trimBefore={A.trimBefore} volume={A.volume * aOut} />
      </Sequence>
      <Sequence from={B.from} durationInFrames={B.duration} layout="none">
        <Audio src={staticFile("<slug>/bgm-b.mp3")} trimBefore={B.trimBefore} volume={B.volume * bIn * bOut} />
      </Sequence>
    </>
  );
};
```

---

## 3. 合成时间轴拍点映射与质检（`check_beats.py`）

阶段 1 定稿音轨参数后，**阶段 2 立即导出绝对帧表**（严禁手填近似秒数），**阶段 3 补导出 TS 并在开发后跑全套质检**：

```powershell
# 阶段 2：按 bgm_probe.json 的 plan.remotion 参数导出合成时间轴绝对帧表
python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --track A:from=0,trim=2,dur=3414 --track B:from=3390,trim=4,dur=4074 --fps 30 --emit-beat-map storyboard/<合成名>/beat_map.json

# 阶段 3：导出 beatTimeline.ts，并校验 timeline_manifest.json
python <SKILL_DIR>/scripts/check_beats.py --probe storyboard/<合成名>/bgm_probe.json --manifest src/compositions/<slug>/timeline_manifest.json --emit-ts src/compositions/<slug>/beatTimeline.ts --out storyboard/<合成名>/beat_audit.md
```

- **换算公式**：`compFrame = track.from + round(t * fps) - track.trimBefore`；双曲交叉淡化重叠段以新接管的音轨 B 为拍点归属。
- **向上吸附（只增不减）**：先按阅读底线算最短结束帧，再调用 `beatTimeline.ts` 导出的 `snapUpToBeat(minEndFrame, 'bar')` 向上吸附到小节首拍（额外等待上限见 [thresholds.md](thresholds.md) 第 1 节）或强拍/常规拍点。
- **脚本核心质检口径**（支持任意 fps 动态换算；全部数值见 [thresholds.md](thresholds.md) 第 1、3、4 节）：
  - **结构完整性**：起止帧合法、相邻无重叠/断档、`cue` 不越界、`totalFrames` 与末镜一致、`layout` 登记在 `prototypes`；
  - **卡点与强拍**：常规切镜与镜内 cue 对齐拍点（容差 `BEAT_TOL_FRAMES`）；`chapter`/`impact` 切镜或主爆发 cue 落 Beat 1；非 `comboGroup` 连续落弱拍达到 `WEAK_RUN_ERROR` 镜即报错；无稳定鼓点曲目（`rhythm: null`）自动跳过拍点强约束；
  - **能量突变覆盖与重 Drop 反差**：每个 `changes[]` 必须由切镜或主视觉反转/爆点/重置 cue 覆盖（轻 cue 如 `underline` 不算覆盖，片尾仅算覆盖回落）；重 Drop 按 `baseTone: "light" | "dark"` 拦截切入平淡基调/低密度屏（镜头中段 `bg_invert` 或获批 `anti-drop` 放行）；
  - **高能段死屏**：中高能/密律动连续 `DEAD_SCREEN_BARS` 小节无视觉事件发出警告，`role: "freeze"` 自动豁免。

---

## 4. 收尾

- 优先选乐句末尾（气口）或段落回落收尾，淡出 1 小节（1.5～3 s）或 2 s。
- 最后一句文案（含爆点定格）结束后的片尾时长上限见 [thresholds.md](thresholds.md) 第 4 节（含关注引导，`[人审]`）；裁掉空尾奏。

---

## 5. 开源音效体系、HTTPS 缓存、直通池与分层混音

### 三类合法音源获取与入库规范

1. **常驻本地 CC0 触觉池（手稿预设配套，直通复用防劣化）**：
   - `<SKILL_DIR>/assets/sfx/` 已存放 5 枚按 `SFX_PEAK_DBFS` 峰值归一化的 CC0 成品 WAV（`sfx_marker` / `sfx_pen_scratch` / `sfx_paper_snap` / `sfx_stamp_thud` / `sfx_typewriter`）。
   - **禁止二次走裁剪/淡出**！复用时在 `sfx.csv` 里把 `src` 写成 `skill:assets/sfx/<文件名>.wav`（按脚本位置解析，不依赖安装路径）并设 `passthrough=true`（或直接对 `tactile-sfx-manifest.csv` 跑 `prep_sfx.py`），脚本会零劣化直通复制、实测时长与峰值，并合并写入 `sfx-credits.csv`。
2. **`@remotion/sfx` 中的 CC0 音效（HTTPS 离线缓存）**：
   - `@remotion/sfx` 包只导出 `https://remotion.media/*.wav` 远程 URL 字符串，不内置本地音频。包代码是 MIT，**但 MIT 不覆盖音频本身**：[Remotion 文档](https://www.remotion.dev/docs/sfx)要求逐个查看每个音效页面的授权。
   - 截至 2026-11-30，32 个音效里只有下表 7 个是 CC0。`sfx.csv` 里 `license` 填 `CC0`，`source_url` 填原始出处（不是 remotion.media 地址）：

     | `src`（`sfx.csv`） | 原始素材 | 作者 | `source_url`（原始出处） |
     |---|---|---|---|
     | `https://remotion.media/page-turn.wav` | Draw Knife 1（Kenney RPG Audio） | Kenney | `https://kenney.nl/assets/rpg-audio` |
     | `https://remotion.media/switch.wav` | UI Audio - Switch 35（Kenney UI Audio） | Kenney | `https://kenney.nl/assets/ui-audio` |
     | `https://remotion.media/mouse-click.wav` | Mouse Click Sound.mp3 | Pixeliota | `https://freesound.org/s/678248/` |
     | `https://remotion.media/shutter-modern.wav` | DSLR Shutter fast 006.wav | ristooooo1 | `https://freesound.org/s/539136/` |
     | `https://remotion.media/shutter-old.wav` | Werra.wav | hmilleo | `https://freesound.org/s/409093/` |
     | `https://remotion.media/whip.wav` | SWSH_Badminton Racquet_Recording_01_JW Audio | JW_Audio | `https://freesound.org/s/838766/` |
     | `https://remotion.media/whoosh.wav` | Woosh | 1bob | `https://freesound.org/s/831936/` |

   - 其余 25 个（`vine-boom`、`bruh`、`ding`、`record-scratch`、`spongebob-fail`、`minecraft-hurt`、`price-is-right-fail`、`windows-xp-error`、`wilhelm-scream` 等梗音效）Remotion 页面明确写着“没有以 CC0 等自由协议发布”，**一律不用**。
   - `prep_sfx.py` 会先过许可证门禁再下载到临时目录，归一化后落盘到 `public/<slug>/sfx/`。本地缓存后运行时不依赖 `@remotion/sfx` 包或外网。Remotion 新增音效时，先查对应页面的授权再加进上表。
3. **补充新 CC0 音效**：优先用已安装的 `sound` skill 检索 CC0，或选用经协议核验的开源 CC0 音效库（如 Kenney.nl CC0 Audio、GitHub [`wyzowl/sfx-kit`](https://github.com/wyzowl/sfx-kit) `CC0 1.0 Universal` 影院转场/冲击/拟音合集）；Pixabay、Mixkit、MIT、CC-BY 都不是 CC0，不入库。

### 授权白名单（`prep_sfx.py` 强制）

- **只接受 CC0**。MIT、CC-BY、BY-NC、Sampling+、Pixabay/Mixkit 等许可证一律拒绝，没有放行开关。
- **PDM（公共领域标记）需人工核实**：PDM 只是“认为已进入公共领域”的标注，不是作者的 CC0 放弃声明。人工打开来源页确认后，在 `sfx.csv` 的 `pdm_verified` 列填 `true`（单文件模式加 `--pdm-verified`）；未填的 PDM 行会被拒绝。`pdm_verified` 只能由人工填写，Agent 不得自行填写。Internet Archive 的授权字段由上传者自填，即使标 CC0 也要人工看一眼来源页。

### 批量与单文件处理命令

```powershell
# 批量处理（同时支持本地文件、passthrough=true 常驻池直通、https:// 远程样本）
python <SKILL_DIR>/scripts/prep_sfx.py --manifest storyboard/<合成名>/sfx.csv --out-dir public/<slug>/sfx

# 单文件补充处理并同步更新 sfx-credits.csv
python <SKILL_DIR>/scripts/prep_sfx.py downloads/hit.wav -o public/<slug>/sfx/sfx_boom.wav --max 0.80 --license CC0 --source https://freesound.org/s/222517/ --credits public/<slug>/sfx/sfx-credits.csv
```

`sfx-credits.csv` 统一列为 `name,file,duration,peak_dbfs,license,source_url,author,title,key,src,note`。`prep_sfx.py`（入库台账）与 `sound` skill 的 `sfx.py get --credits`（下载台账）都按 `file` 列合并写入：已有行和未知列保留，同一文件只用新的非空值覆盖，指向同一个 CSV 也不会丢列。

各类动作参考长度：打字机/点击 `0.12–0.20 s`，记号笔/划线 `0.25–0.35 s`，便签/翻页 `0.30–0.50 s`，印章 `0.30–0.45 s`，重转场/Boom `0.50–0.85 s`。

### 轻重分层拟音混音（True Peak 上限永不豁免，见 [thresholds.md](thresholds.md) 第 5 节）

| 分层 | 对应动作与典型样本 | 相对归一化样本（`SFX_PEAK_DBFS`）的衰减 / Remotion `volume` |
|---|---|---|
| **重冲击层** | 切歌空气感、章节大转场 `pageTurn`、低音冲击 `sfx_boom`、硬切 `whip`、风暴眼骤停/断带 | **`-6 ~ -9 dB`**（约 `volume 0.35–0.50`） |
| **轻触觉层** | 记号笔 `sfx_marker`、红笔 `sfx_pen_scratch`、便签 `sfx_paper_snap`、印章 `sfx_stamp_thud`、打字机 `sfx_typewriter`、节点 `uiSwitch`、快闪 `shutterModern` | **`-14 ~ -18 dB`**（约 `volume 0.13–0.20`） |

- 音效尾巴不拖过下一镜切点，同一帧叠加冲击不超过上限（防低频撞顶）；两项都是 `[人审]`，见 [thresholds.md](thresholds.md) 第 5 节。

---

## 6. 成片复测（阶段 4）

```powershell
python <SKILL_DIR>/scripts/audio_probe.py out/<合成名>_<日期>.mp4 --master
```

- **硬门禁（`[脚本]`，任一失败即返回非 0）**：True Peak 不超过上限，**且**音视频时长差不超过上限（两项数值见 [thresholds.md](thresholds.md) 第 5 节）。
- True Peak 超限时按报告时间段压低对应音效或音轨系数，不整体加限幅了事。
- 若综合响度比参考值（`TARGET_LUFS`）低 2 LU 以上且用户同意，可做两遍线性 `loudnorm`（`TP` 仍取 True Peak 上限，必须 `-ar 48000` 转回）：

```powershell
# 第一遍测量，记下 input_i / input_tp / input_lra / input_thresh / target_offset
ffmpeg -i out/<成片>.mp4 -af loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json -f null -

# 第二遍线性抬升（替换尖括号实测值）
ffmpeg -i out/<成片>.mp4 -c:v copy -af "loudnorm=I=-14:TP=-1.0:LRA=11:measured_I=<input_i>:measured_TP=<input_tp>:measured_LRA=<input_lra>:measured_thresh=<input_thresh>:offset=<target_offset>:linear=true" -ar 48000 -c:a aac -b:a 320k out/<成片>_loudnorm.mp4
```

处理后必须重跑 `--master` 复验。
