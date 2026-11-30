# Sound Skill (v2.1 · Free Multi-Source Edition · CC0 only)

100% 免费、零 API Key、只用 CC0 的多源实录音效检索与声学体检技能（PDM 如实标注，须人工核实后才能入库），整合以下开源项目与公共 API：

- **离线核心 CC0 包 + 103 枚动效目录**：[`Barty-Bart/motion-graphics`](https://github.com/Barty-Bart/motion-graphics) (`skills/sound-effects/sfx`, CC0 1.0)
- **320 枚工作室 CC0 1.0 影院 WAV 目录**：[`wyzowl/sfx-kit`](https://github.com/wyzowl/sfx-kit) (`CC0 1.0 Universal`)
- **多源开放音频检索**：Freesound（免 Key 检索，仅 CC0）、Openverse CC Audio API（CC0 + PDM，灵感源自 [`Losera/soundfetch`](https://github.com/Losera/soundfetch)）、Internet Archive 公共领域音频 API（CC0 / PDM，授权由上传者自填）
- **内置 FFmpeg 声学体检**：`scripts/sfx.py inspect` 实测时长、前导静音、有效尾音、Peak 与 LUFS。

运行自测：

```powershell
python <SKILL_DIR>/scripts/sfx.py --selftest   # <SKILL_DIR> = 本 skill 目录，按实际安装位置替换
```
