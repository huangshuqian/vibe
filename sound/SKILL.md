---
name: sound
description: 100% 免费、零 API Key、只用 CC0 的多源实录音效检索、下载与声学体检工具（v2.1）：内置人耳精选 CC0 离线核心包与 423 枚开源 CC0 索引（Barty-Bart + wyzowl/sfx-kit），支持 Freesound、Openverse 与 Internet Archive 免费多源检索（PDM 如实标注、须人工核实）、自动版权台账及 FFmpeg 声学时长/峰值体检，无缝衔接 music-graphic-video 的 prep_sfx.py。
---

# Sound — 多源免费实录音效技能（v2.1 · 零 API Key · 只用 CC0）

本技能专为视频与动态图形制作设计：**只用真实录制或工作室级 CC0 音源（拒绝廉价正弦波电子哔哔声）**，覆盖 6 个零门槛免费来源（`kit:` / `wz:` / `bb:` / `fs:` / `ov:` / `ia:`），并自带 FFmpeg 声学体检，避免“盲选音效翻车”。

> **授权口径**：只用 CC0。PDM（公共领域标记）须人工打开来源页核实后才能入库；CC-BY、BY-NC、Sampling+、MIT 及其他许可证一律不用。

> **与 `music-graphic-video` 协同约定**：下载到临时目录后，统一交给 `<SKILL_DIR>/../music-graphic-video/scripts/prep_sfx.py` 做峰值归一化与 48 kHz 立体声 WAV 入库，遵守 True Peak 混音底线（两项数值只在 `music-graphic-video/references/thresholds.md` 第 5 节定义）。

---

## 一、免费音源与选音优先级（Floor 底线）

按「速度最快 → 版权最干净 → 精准度最高」由上到下选用：

| 优先级 | Key 前缀 | 音源 | 数量与特点 | 版权 |
|---|---|---|---|---|
| **1** | `kit:` | 内置离线核心包（`assets/cc0-kit/`） | 6 枚人耳精选高频动效音：`whoosh / click / pop / riser / impact / tick`，零网络毫秒拷贝 | **CC0 1.0** |
| **2** | `wz:` | `wyzowl/sfx-kit` 工作室影院库 | **320 枚** 48 kHz 立体声 WAV，附带实测 `duration`、`sync@击打点`、LUFS 与适用/避坑说明，GitHub 直连秒下 | **CC0 1.0** |
| **3** | `bb:` | `Barty-Bart/motion-graphics` 精选库 | **103 枚**人耳筛选过的动效/环境/故障/打字 OGG，GitHub 直连 | **CC0 1.0** |
| **4** | `fs:` / `ov:` | **Freesound** + **Openverse** 实时检索 | 海量真实生活拟音（雨声、茶杯、翻书、钟表、火焰等），脚本只检索 CC0（Openverse 另含 PDM） | Freesound：CC0；Openverse：CC0 / PDM（PDM 须人工核实） |
| **5** | `ia:` | **Internet Archive** 公共领域库 | 真实环境底噪、复古实录与长段氛围音 | CC0 / PDM（授权由上传者自填，一律人工核实） |

---

## 二、常用单行命令（兼容 Windows PowerShell）

命令里的 `<SKILL_DIR>` 指本 SKILL.md 所在目录，按实际安装位置替换（例如 `.agents/skills/sound`）；同级 skill 写作 `<SKILL_DIR>/../<skill 名>`。脚本按自身位置定位内置素材与索引，不依赖安装路径或当前工作目录。

```powershell
# 1. 一键多源联合搜索（同时查本地核心包 + wyzowl 320 影院音 + Freesound + Openverse）
python <SKILL_DIR>/scripts/sfx.py search "whoosh transition"

# 2. 仅查离线精选库（0 网络延迟，秒出结果）
python <SKILL_DIR>/scripts/sfx.py kit
python <SKILL_DIR>/scripts/sfx.py wyzowl "impact soft"
python <SKILL_DIR>/scripts/sfx.py search "paper turn" --offline

# 3. 专项深挖生活拟音 / 环境音（加 --urls 输出试听链接）
python <SKILL_DIR>/scripts/sfx.py freesound "clock ticking" -n 8 --urls
python <SKILL_DIR>/scripts/sfx.py openverse "fireplace crackle" -n 8
python <SKILL_DIR>/scripts/sfx.py archive "rain city night" -n 6

# 4. 并行下载任意前缀音源，并合并写入版权台账 CSV（与 prep_sfx.py 同一套列，按 file 合并，不丢已有行和列）
python <SKILL_DIR>/scripts/sfx.py get downloads/sfx kit:whoosh wz:whoosh-fast-hard fs:123456 --credits downloads/sfx/sfx-credits.csv

# 5. 下载后必跑 FFmpeg 声学体检（核查真实时长、前导静音、有效尾音、峰值与 LUFS）
python <SKILL_DIR>/scripts/sfx.py inspect downloads/sfx/*.wav downloads/sfx/*.ogg downloads/sfx/*.mp3
```

---

## 三、选音与防翻车铁律（AI 听不见，靠数据与描述把关）

1. **先查 `kit:` / `wz:`，再搜生活实录 `fs:` / `ov:` / `ia:`**：通用转场/点击/冲击/扫光优先用 `wz:`（自带 `sync@s` 帧级对齐点，质量远稳于野生录音）。
2. **版权红线**：只用 CC0。结果标 `PDM` 的条目，人工打开来源页核实后才能交给 `prep_sfx.py`（在 `sfx.csv` 的 `pdm_verified` 列填 `true`，只能人工填写）；`ia:` 条目即使标 CC0 也要人工看一眼来源页。CC-BY、BY-NC、Sampling+、MIT 及其他许可证一律不用，脚本也不提供这些检索模式。
3. **读懂 Freesound 信号**：优先选**高下载量 + 评分人数多**的条目（`★4.4(380)` 远强于 `★4.9(6)`）；重点看描述里的拾音设备/真实音源（剔除 `built-in mic`、`made with my mouth` 等低质描述）。
4. **下载后必测 `inspect`**：别信标题里的 "short thud"——用 `sfx.py inspect` 核对 `dur`、`lead_sil`（前导静音）和 `active_end`（真实尾音位置），确认尾巴不会拖过下一镜切点。
5. **与 `music-graphic-video` 衔接**：选定后写入 `storyboard/<合成名>/sfx.csv` 并交由 `prep_sfx.py` 统一峰值归一化为 48 kHz WAV（目标峰值见 `music-graphic-video/references/thresholds.md` 第 5 节）；如需按 `wyzowl` 的 `sync@t` 对齐画面击打帧，提前 `round(sync_at * fps)` 帧触发音效。
6. **网络排障**：若 Freesound 超时，先改用 `--offline` / `wz:` / `openverse`。需要代理时由用户自己设置 `HTTPS_PROXY` 环境变量（脚本用 Python 标准库，会自动读取）；不要替用户改动本机代理或网络配置。
