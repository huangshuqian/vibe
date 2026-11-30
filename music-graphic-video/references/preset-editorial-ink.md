# 印刷手稿视觉预设包（Editorial Ink Preset · 可选）

本文件是**可选的默认风格预设包之一**，适用于认知拆解、思想手稿、法则/书单、硬核成长等强表达图文短视频。若当前项目是暗黑科技、极简语录、现代信息图、杂志海报或其他画风，**无需套用本预设**，只需遵守 [visual.md](visual.md) 的通用底线即可。

仓库只读标杆参考：`src/compositions/skillbench30s/`（单源清单 + 离线 `@fontsource` + 手稿原语）。

---

## 1. 三态高对比色板（均 ≥ 7:1）

`timeline_manifest.json` 顶层建议声明 `"baseTone": "light"`：

| 语义角色 | `bgTone` 代号 | 底色 | 主文字 / 次级文字 | 强调与批注色 | 适用场景 |
|---|---|---|---|---|---|
| 冷灰档案纸 | `paper` | `#D8D5CD`（行动便签纸 `#ECE8DF`） | 浓墨黑 `#141416` / 墨灰 `#4A4945` | 朱砂血红 `#B81D24` | 常规阐述、痛点划改、干货便签 |
| 血红极压 | `crimson` | `#9B161C` | 米白 `#F4F1EA` | 锐金扫刷 `#E0AE48` + 干刷黑墨 `#141416` | 重鼓 Drop（`changes[]` 抬升）、全片核心爆点 |
| 焦炭黑 | `obsidian` | `#121215` | 米白 `#F4F1EA` | 锐金 `#E0AE48` + 朱砂印章 `#B81D24` | 章节头、双色对比上栏、片尾终极定格 |

---

## 2. 字号与字体参考（竖屏 1080×1920）

- **字体组合**：标题/叙事主排 `Noto Serif SC`（`700` / `900`）+ 冲击强调/行动便签 `Noto Sans SC`（`700` / `900`）+ 必要序号 `Inter`（`700` / `900`）。全部走本地 `@fontsource/*` + `useLocalFonts`。
- **字号阶梯**（对齐 [visual.md](visual.md) 通用底线）：
  - 爆点 / 定格巨字：`108–144 px`
  - 第一层主金句：`76–98 px`
  - 多句正文阐述：`54–64 px`
  - 行动便签正文 / 红笔旁批：`44–54 px`（最小字号以 `remotion-motion-aesthetics` Floor #2 为准）

---

## 3. 材质活感、双速视差与手稿笔触

- **10 fps 动态纸纹（Boiling Texture）**：
  - 预生成 1 张高分辨率纤维噪点底图（例如 `1200×2160 px` 覆盖 `1.04×` 防露边预放大与 `1.05×` 视差推镜，不在每帧重算 `feTurbulence`）；
  - 通过 `Math.floor(frame / 3) % 4` 切换 4 组确定性微偏移与红笔 `1 px` 抖动，消除静态 PPT 感；
  - **QA 配合**：当 `freezeCheckMode === true`（仅限阶段 3 低清静止抽检）时，暂停 10 fps 偏移与微抖，以便 `check_freeze.py` 真实检出内容静止。
- **双速视差微推**：背景纸页按 `1.00 → 1.03` 慢推，前景行动便签与批注层按 `1.00 → 1.05` 略快推近，拉出手工贴纸景深。
- **粗粝笔触**：红笔划除、手绘红圈、延迟荧光横扫与双下划线保持 **`7–11 px`** 粗线宽，叠加 `mix-blend-mode: multiply` 融入底纸纹理。
- **撕纸行动便签**：采用暖米色纸底（`#ECE8DF`）、`-3° ~ +3°` 自然微倾、锯齿撕边与左侧粗红竖杠，6 帧干脆贴入刹停。

---

## 4. 朱砂印章稀缺指南与条件式页脚标尺

- **高光元素稀缺原则（不写死固定次数）**：朱砂印章与强版画隐喻仅留给结构锚点（如行动便签落地、章末收束、片尾终极定格），不滥盖以保持高辨识度；典型落印动效为 `4 帧` 重砸 `scale 1.65 → 1.00` + `rotate -16° → -5°`。
- **条件式手稿页脚标尺**：
  - 仅在浅底（`paper`）常规阐述屏的底部安全区静默垫底（如左侧极简进度点 + 右侧单线低频声波，高度 `≤ 44 px`、透明度 `~0.55`）；
  - 一进入深色爆点（`crimson` / `obsidian`）、章节头、上下双色分屏或片尾定格时**自动隐藏**。

---

## 5. 配套常驻手稿触觉拟音池（CC0）

Skill 目录 `.agents/skills/music-graphic-video/assets/sfx/` 已归档 5 枚归一化至 `-6 dBFS` 的 CC0 手稿触觉拟音（附 `tactile-sfx-manifest.csv` 与 `sfx-credits.csv`）：

1. `sfx_marker.wav`：粗记号笔扫纸（荧光横扫、版画粗线）
2. `sfx_pen_scratch.wav`：红笔疾划/打叉（划除旧念、红圈、斜切）
3. `sfx_paper_snap.wav`：便签弹出/纸张脆翻（行动便签、因果卡贴入）
4. `sfx_stamp_thud.wav`：重印章闷砸（朱砂印章落印）
5. `sfx_typewriter.wav`：机械打字机短击（痛点连击、短词砸出）

复用时**必须走直通模式**（不二次裁剪/淡出），单行命令直接拷贝并生成 `sfx-credits.csv`：

```powershell
python .agents/skills/music-graphic-video/scripts/prep_sfx.py --manifest .agents/skills/music-graphic-video/assets/sfx/tactile-sfx-manifest.csv --out-dir public/<slug>/sfx
```
