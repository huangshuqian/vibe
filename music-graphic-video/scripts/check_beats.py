#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""节拍对齐、能量突变覆盖与构图防重复质检脚本（Manifest-First）。

用法：
  # 1. 根据 bgm_probe.json 和阶段 1 定稿的音轨参数，导出合成时间轴绝对帧表
  python check_beats.py --probe storyboard/<合成名>/bgm_probe.json --track A:from=0,trim=2,dur=3414 --track B:from=3390,trim=4,dur=4074 --fps 30 --emit-beat-map storyboard/<合成名>/beat_map.json --emit-ts src/compositions/<slug>/beatTimeline.ts

  # 2. 质检结构化分镜清单（timeline_manifest.json）或现有 TS 时间轴（timeline.ts）
  python check_beats.py --probe storyboard/<合成名>/bgm_probe.json --manifest src/compositions/<slug>/timeline_manifest.json [--track A:from=0,trim=2,dur=3414] [--fps 30] [--tol 2] [--max-macro-gap 45]

  # 3. 用已知答案的合成用例自检本脚本
  python check_beats.py --selftest

检查红线（任一项报错即返回退出码 1）。数值阈值统一定义在下方“门禁阈值”常量块（唯一数值来源，
文档侧见 references/thresholds.md，由 check_thresholds.py 校验一致），本说明只写常量名：
  1. 切镜与镜内关键动效（cues）拍点误差：距合成时间轴最近拍点超过 ±tol（默认 BEAT_TOL_FRAMES）即报错，
     同时统计全片“小节首拍命中率”“强拍命中率”与“拍点总命中率”。
  2. 强拍硬约束（role 角色校验）：
     - role 为 "chapter" 或 "impact" 的镜头，其切镜点或镜内主爆发 cue（impact/boom/burst/peak/climax/bg_invert/macro_shift）
       必须落在本小节 Beat 1（小节首拍 ±tol 帧内），否则红线报错；
     - 非 comboGroup 连续 ≥ WEAK_RUN_ERROR 镜切镜落在弱拍（Beat 2/4）直接红线报错。
  3. 能量突变点（changes[]）覆盖与重 Drop 同向检测：
     - 有效音轨播放区间内的每个能量抬升/回落点 ±tol 帧内，必须存在一次切镜或主视觉反转/爆点/重置 cue，不再把 underline/step 等轻 cue 误算覆盖；
     - 重 Drop（能量骤升 ≥ +HEAVY_DROP_LU）切入平淡基调色（按顶层可选 baseTone="light"|"dark" 判断，默认 "light"）或低密度留白屏且无镜内 bg_invert 反转时默认红线报错，除非标注经导演批准的 creativeOverride: {"type": "anti-drop", "reason": "..."}。
  4. 高能段死屏检测（警告，role="freeze" 自动豁免）：在中高能或密律动区间，若连续跨过 ≥ DEAD_SCREEN_BARS 个完整小节既无切镜也无 cue，发出警告；
     对 role="freeze" 的定格镜自动豁免，不破坏定格留白。
  5. 构图防重复、宏观反差与结构完整性：
     - 校验镜头起止帧合法、相邻无重叠/无断档、cue 不越界、顶层 totalFrames 与 prototypes（存在时）一致（不限死自定义版式名）；
     - 相邻两镜（非同一 comboGroup）禁止复用同一 layout；
     - 长片（≥ LONG_FILM_SEC）至少包含 MIN_LAYOUTS_LONG 种不同构图原型；
     - 连续超过 --max-macro-gap（默认 MAX_MACRO_GAP_SEC）未触发底色明暗反转、大尺幅剧变或极简留白重置（含镜内 bg_invert+impact 组合 cue）即报错。
  6. 行动便签 / 干货卡动态净停留与 1 拍早出 + 综合阅读速率校验（生理底线，任何 creativeOverride 均不可豁免）：
     - 分步弹出便签（note_snap / action_note / takeaway / card_snap / note_in 等 cue）须在主句（或上方 top/mid 层最后一个 cue）闭环后
       max(NOTE_MAX_DELAY_MIN_SEC, 1 拍) + tol 内弹出，否则报红线错误；
     - 便签完全显现后的净停留时长（扣除入场 settle 帧，默认按 NOTE_SETTLE_SEC×fps 换算）须满足
       T_note >= max(DWELL_FLOOR_SEC, T_NOTE_BASE_SEC + 便签有效字数 / DWELL_CHARS_PER_SEC)；
     - 单镜全屏可见正文综合阅读速率 ≤ READ_RATE_MAX（豁免 combo 与 ≤ READ_RATE_EXEMPT_CHARS 字且 ≥ READ_RATE_EXEMPT_MIN_SEC 的短过渡句）。
  7. 同镜内 cue 单向视线动线校验（支持 cues 标注 zone: "top"|"mid"|"bottom"|"global" 或 layerOrder: number）：
     - 同镜内后触发的 cue 不得指向比先前已触发 cue 更靠上的已读层级（结尾全局统一盖章/整屏离场标 zone="global" 或 scope="global" 豁免），否则直接报红线错误；
     - 叙事性反转否定/划除前文若获导演拍板，标注 creativeOverride: {"type": "reverse-strike", "reason": "..."} 精准豁免。
  8. 同屏多句分步出字校验（自动识别含 ≥ 2 句 lines 的常规镜头，支持 lineFrames 与 staggerMode: "weighted"|"parallel-beat"）：
     - 禁止第 0 帧全部同时亮出（经导演批准的海报瞬时齐出标注 creativeOverride: {"type": "poster-sync", "reason": "..."} 精准豁免齐出检测，但仍拒绝倒序帧号）；
     - 锁死末句最低收尾净停留 T_last >= max(DWELL_FLOOR_SEC, T_LAST_BASE_SEC + 末句有效字数 / DWELL_CHARS_PER_SEC)（任何 creativeOverride 均不可豁免）；
     - 双句同屏校验首句前置阅读间隔 >= max(FIRST_LINE_FLOOR_SEC, 首句字数 / FIRST_LINE_CHARS_PER_SEC)；三句以上校验按前面各句有效字数占比分配相邻间隔；
     - staggerMode="parallel-beat" 豁免仅限单句有效字数 ≤ PARALLEL_BEAT_MAX_CHARS 的排比短句/节奏连击。
  9. creativeOverride 白名单豁免与 [INFO · 已批准创意] 回显（v2.3）：
     - 支持在镜头或 cue 上声明 creativeOverride: {"type": "reverse-strike|anti-drop|poster-sync|custom-motion|custom-visual", "reason": "..."}（兼容字符串/数组简写）；
     - 声明但未触发的残留 creativeOverride 输出 Warning（不阻断），且永远不可豁免 T_last / T_note 生理停留时长与拍点严重脱拍。

依赖：仅 Python 3.8+ 标准库（零第三方依赖）。
退出码：0 通过；1 存在红线错误（--strict 时警告也算）；2 参数或文件读取错误。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field


class BeatCheckError(Exception):
    pass


# ----------------------------------------------------------------------------
# 基础数据结构与工具
# ----------------------------------------------------------------------------

def fmt_tc(frame: int, fps: int) -> str:
    sec = frame / fps
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def nearest_in(sorted_frames: list[int], target: int) -> int | None:
    if not sorted_frames:
        return None
    lo, hi = 0, len(sorted_frames) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_frames[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    best = sorted_frames[lo]
    if lo > 0 and abs(sorted_frames[lo - 1] - target) < abs(best - target):
        best = sorted_frames[lo - 1]
    return best


def snap_up(sorted_frames: list[int], min_frame: int) -> int | None:
    """向上吸附：返回 >= min_frame 的最近帧（绝不缩减阅读时长）。"""
    for f in sorted_frames:
        if f >= min_frame:
            return f
    return sorted_frames[-1] if sorted_frames else None


def suggest_upward_beat(min_frame: int, bars: list[int], strong: list[int], beats: list[int],
                        max_bar_extra: int | None = None, fps: int = 30) -> tuple[int | None, str]:
    """按阅读时长共存规则向上吸附：优先小节首拍（额外等待不超过 SNAP_BAR_MAX_WAIT_SEC），其次强拍，再其次常规拍点。"""
    if max_bar_extra is None:
        max_bar_extra = int(round(SNAP_BAR_MAX_WAIT_SEC * fps))
    b_bar = snap_up(bars, min_frame)
    if b_bar is not None and b_bar - min_frame <= max_bar_extra:
        return b_bar, "小节首拍"
    b_str = snap_up(strong, min_frame)
    if b_str is not None and b_str - min_frame <= max_bar_extra:
        return b_str, "强拍/半小节"
    b_any = snap_up(beats, min_frame)
    return b_any, "常规拍点"


@dataclass
class TrackPlacement:
    id: str
    track_index: int
    start_frame: int      # Remotion Sequence `from`
    trim_before: int      # Remotion Audio `trimBefore` (or `startFrom`)
    duration_in_frames: int


@dataclass
class CreativeOverrideSpec:
    kind: str         # "reverse-strike" | "anti-drop" | "poster-sync" | "custom-motion" | "custom-visual"
    reason: str = ""  # 阶段 2 导演已拍板的简短说明


@dataclass
class CueSpec:
    frame: int
    kind: str
    exempt_beat: str | None = None
    zone: str | None = None           # "top" | "mid" | "bottom" | "global"
    layer_order: float | None = None  # 数值越小越靠上/越先读
    global_scope: bool = False        # 结尾全局统一盖章/离场豁免视线回溯
    creative_overrides: list[CreativeOverrideSpec] = field(default_factory=list)


VALID_ROLES = {"chapter", "impact", "body", "combo", "freeze"}
VALID_ZONES = {"top", "mid", "middle", "bottom", "global"}
ZONE_ORDER = {"top": 0.0, "mid": 1.0, "middle": 1.0, "bottom": 2.0}
VALID_STAGGER_MODES = {"weighted", "parallel-beat", "single-phrase"}
VALID_CREATIVE_OVERRIDES = {
    "reverse-strike",
    "anti-drop",
    "poster-sync",
    "custom-motion",
    "custom-visual",
}
VALID_BASE_TONES = {"light", "dark"}
LIGHT_BG_TONES = {"paper", "light", "white", "cream", "beige", "ivory"}
DARK_BG_TONES = {"dark", "obsidian", "black", "charcoal", "navy", "midnight"}
LOW_DENSITY_LAYOUTS = {"void_spotlight", "minimal_void", "blank", "quiet_note", "empty_void"}
PRIMARY_BURST_CUE_TOKENS = (
    "impact", "boom", "burst", "peak", "climax", "drop", "hit", "bg_invert", "macro_shift",
)
CHANGE_COVER_CUE_TOKENS = PRIMARY_BURST_CUE_TOKENS + (
    "scale_reset", "void_reset", "anti_drop", "macro", "invert", "contrast", "fade_out", "flash", "slam", "split_drop",
)
MACRO_SHIFT_CUE_TOKENS = ("macro_shift", "bg_invert", "scale_reset")
INVERT_CUE_TOKENS = ("bg_invert", "macro_shift", "invert")
ACTION_NOTE_CUE_TOKENS = (
    "note_snap", "action_note", "takeaway", "card_snap", "note_in", "note_pop",
)
GLOBAL_EXEMPT_CUE_TOKENS = (
    "global", "outro", "exit", "fade_out", "final_stamp", "stamp_all", "scene_out",
)
_LINE_REVEAL_TOKEN_RE = re.compile(
    r"^(?:line|stack|text|sentence|formula|split_drop|reveal)(?:_?\d+)?$"
)
_READABLE_STRIP_RE = re.compile(
    r"[\s【】·—…，。、；：？！「」『』“”‘’\"'（）()\[\]<>《》×→⇄/\\\-.,;:!?~|+`]+"
)

# ── 门禁阈值（唯一数值来源）──────────────────────────────────────────────────────
# references/thresholds.md 逐项登记这些常量；check_thresholds.py 校验文档与此处数值一致。
# 改阈值只改这里，再同步 thresholds.md（否则 check_thresholds.py --selftest 失败）。
BEAT_TOL_FRAMES = 2              # 切镜 / 镜内 cue 距最近拍点的容差（帧；--tol 默认值）
WEAK_RUN_ERROR = 2               # 非 comboGroup 连续落弱拍达到该镜数即报错
SNAP_BAR_MAX_WAIT_SEC = 1.2      # 向上吸附到小节首拍 / 强拍允许的额外等待（秒）
DEAD_SCREEN_BARS = 2.0           # 中高能段连续无切镜也无 cue 的小节数（警告）
HEAVY_DROP_LU = 3.0              # 重 Drop 判定：能量骤升阈值（LU）
LONG_FILM_SEC = 150.0            # 长片判定（秒）
MIN_LAYOUTS_LONG = 5             # 长片最少构图原型种类（--min-layouts 默认值）
MAX_MACRO_GAP_SEC = 45.0         # 宏观视觉换气最大间隔（秒；--max-macro-gap 默认值）
READ_RATE_MAX = 5.5              # 单镜全屏可见正文综合阅读速率上限（字/秒）
READ_RATE_EXEMPT_CHARS = 6       # 短过渡句豁免：有效字数上限
READ_RATE_EXEMPT_MIN_SEC = 0.8   # 短过渡句豁免：最短镜长（秒）
DWELL_FLOOR_SEC = 1.2            # T_last / T_note 的最低净停留（秒）
DWELL_CHARS_PER_SEC = 5.0        # T_last / T_note 的字数换算速率（字/秒）
T_LAST_BASE_SEC = 0.5            # T_last = max(DWELL_FLOOR_SEC, T_LAST_BASE_SEC + 末句字数 / DWELL_CHARS_PER_SEC)
T_NOTE_BASE_SEC = 0.6            # T_note = max(DWELL_FLOOR_SEC, T_NOTE_BASE_SEC + 便签字数 / DWELL_CHARS_PER_SEC)
FIRST_LINE_FLOOR_SEC = 0.5       # 双句首句前置间隔 = max(FIRST_LINE_FLOOR_SEC, 首句字数 / FIRST_LINE_CHARS_PER_SEC)
FIRST_LINE_CHARS_PER_SEC = 6.0
NOTE_SETTLE_SEC = 0.133          # 便签入场 settle 扣除时长（秒；--note-settle-frames 未指定时按 fps 换算）
NOTE_MAX_DELAY_MIN_SEC = 0.6     # 便签弹出最大延迟 = max(NOTE_MAX_DELAY_MIN_SEC, 1 拍) + tol
PARALLEL_BEAT_MAX_CHARS = 8      # staggerMode="parallel-beat" 单句有效字数上限
POSTER_SYNC_MAX_CHARS = 12       # poster-sync 海报齐出合计字数建议上限（超出给警告）


def parse_creative_overrides(raw: object, owner_label: str) -> list[CreativeOverrideSpec]:
    """解析镜头或 cue 的 creativeOverride（支持对象 {type, reason}、数组或单个枚举值）。"""
    if raw is None:
        return []
    out: list[CreativeOverrideSpec] = []

    def _add_types(raw_type: object, reason: str) -> None:
        if isinstance(raw_type, list):
            for t in raw_type:
                _add_types(t, reason)
            return
        if not isinstance(raw_type, str) or not raw_type.strip():
            raise BeatCheckError(
                f"{owner_label} 的 creativeOverride.type 非法：{raw_type!r}，允许值：{sorted(VALID_CREATIVE_OVERRIDES)}"
            )
        for tok in re.split(r"[|,\s]+", raw_type.strip().lower()):
            if not tok:
                continue
            if tok not in VALID_CREATIVE_OVERRIDES:
                raise BeatCheckError(
                    f"{owner_label} 的 creativeOverride='{tok}' 非法，允许值：{sorted(VALID_CREATIVE_OVERRIDES)}"
                )
            out.append(CreativeOverrideSpec(kind=tok, reason=reason.strip()))

    if isinstance(raw, str):
        _add_types(raw, "")
    elif isinstance(raw, dict):
        reason = str(raw.get("reason") or "").strip()
        raw_t = raw.get("type") if "type" in raw else raw.get("types")
        if raw_t is None and "kind" in raw:
            raw_t = raw.get("kind")
        _add_types(raw_t, reason)
    elif isinstance(raw, list):
        for item in raw:
            out.extend(parse_creative_overrides(item, owner_label))
    else:
        raise BeatCheckError(
            f"{owner_label} 的 creativeOverride 格式错误（须为对象/字符串/数组）：{raw!r}"
        )
    return out


def find_override(
    overrides: list[CreativeOverrideSpec],
    kind: str,
) -> CreativeOverrideSpec | None:
    for ov in overrides:
        if ov.kind == kind:
            return ov
    return None


def is_primary_burst_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(any(p in tok for p in PRIMARY_BURST_CUE_TOKENS) for tok in tokens)


def is_change_cover_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    if any(any(p in tok for p in CHANGE_COVER_CUE_TOKENS) for tok in tokens):
        return True
    return any(ov.kind in ("anti-drop", "custom-visual", "custom-motion") for ov in cue.creative_overrides)


def is_macro_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(any(p in tok for p in MACRO_SHIFT_CUE_TOKENS) for tok in tokens)


def is_invert_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(any(p in tok for p in INVERT_CUE_TOKENS) for tok in tokens)


def extract_shot_visible_chars(meta: dict) -> int:
    """统计单镜全屏可见正文有效字数（lines + actionNote + stackItems，不含水印/印章/标徽等装饰）。"""
    if not isinstance(meta, dict):
        return 0
    total = 0
    raw_lines = meta.get("lines")
    if isinstance(raw_lines, list):
        for x in raw_lines:
            if isinstance(x, str):
                total += count_readable_chars(x)
    elif isinstance(raw_lines, str):
        total += count_readable_chars(raw_lines)
    note_text = extract_action_note_text(meta)
    if note_text:
        total += count_readable_chars(note_text)
    stack_items = meta.get("stackItems")
    if isinstance(stack_items, list):
        for x in stack_items:
            if isinstance(x, str):
                total += count_readable_chars(x)
    return total


def is_action_note_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(any(p in tok for p in ACTION_NOTE_CUE_TOKENS) for tok in tokens)


def is_global_exempt_cue(cue: "CueSpec") -> bool:
    if cue.global_scope or (cue.zone is not None and cue.zone.lower() == "global"):
        return True
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(any(p in tok for p in GLOBAL_EXEMPT_CUE_TOKENS) for tok in tokens)


def cue_layer_rank(cue: "CueSpec") -> tuple[float, str] | None:
    """解析 cue 的视线动线层级（值越小越靠上/越先读）；全局豁免或未标注层级返回 None。"""
    if is_global_exempt_cue(cue):
        return None
    if cue.layer_order is not None:
        return float(cue.layer_order), f"layerOrder={cue.layer_order:g}"
    if cue.zone is not None:
        z = cue.zone.lower()
        if z in ZONE_ORDER:
            return ZONE_ORDER[z], f"zone={z}"
    return None


def is_line_reveal_cue(cue: "CueSpec") -> bool:
    tokens = [t.strip().lower() for t in re.split(r"[+,|/\s]+", cue.kind) if t.strip()]
    return any(_LINE_REVEAL_TOKEN_RE.match(tok) for tok in tokens)


def count_readable_chars(text: str) -> int:
    """统计有效阅读字数（剔除空白、高亮标记与常见标点符号）。"""
    return len(_READABLE_STRIP_RE.sub("", text))


def extract_action_note_text(meta: dict) -> str:
    """从镜头元数据提取行动便签 / 干货卡正文（忽略 badge 徽标文字）。"""
    if not isinstance(meta, dict):
        return ""
    for key in ("actionNote", "takeawayCard", "takeaway", "dryGoodsCard"):
        val = meta.get(key)
        if not val:
            continue
        if isinstance(val, str):
            return val.strip()
        if isinstance(val, list):
            return "".join(str(x) for x in val if isinstance(x, str)).strip()
        if isinstance(val, dict):
            lines = val.get("lines")
            if isinstance(lines, list):
                return "".join(str(x) for x in lines if isinstance(x, str)).strip()
            if isinstance(lines, str):
                return lines.strip()
            for sub_key in ("text", "content", "body"):
                sub_val = val.get(sub_key)
                if isinstance(sub_val, str) and sub_val.strip():
                    return sub_val.strip()
    return ""


def min_action_note_dwell_sec(char_count: int) -> float:
    """行动便签 / 干货卡动态净停留 T_note = max(DWELL_FLOOR_SEC, T_NOTE_BASE_SEC + 有效字数 / DWELL_CHARS_PER_SEC) 秒。"""
    return max(DWELL_FLOOR_SEC, T_NOTE_BASE_SEC + char_count / DWELL_CHARS_PER_SEC)


def min_last_line_dwell_sec(char_count: int) -> float:
    """同屏多句末句最低收尾净停留 T_last = max(DWELL_FLOOR_SEC, T_LAST_BASE_SEC + 末句有效字数 / DWELL_CHARS_PER_SEC) 秒。"""
    return max(DWELL_FLOOR_SEC, T_LAST_BASE_SEC + char_count / DWELL_CHARS_PER_SEC)


def t_last_formula(chars: str = "末句有效字数") -> str:
    return f"max({DWELL_FLOOR_SEC}, {T_LAST_BASE_SEC} + {chars} / {DWELL_CHARS_PER_SEC})"


def t_note_formula(chars: str = "有效字数") -> str:
    return f"max({DWELL_FLOOR_SEC}, {T_NOTE_BASE_SEC} + {chars} / {DWELL_CHARS_PER_SEC})"


def compute_weighted_line_frames(
    start_frame: int,
    end_frame: int,
    lines: list[str],
    fps: int,
    beats: list[int],
) -> list[int]:
    """同屏多句按字数加权分步出字算法（锁死末句缓冲 T_last，剩余时间按前序有效字数占比分配并吸附拍点）。"""
    n = len(lines)
    if n <= 0:
        return []
    if n == 1:
        return [start_frame]
    counts = [max(1, count_readable_chars(x)) for x in lines]
    t_last_sec = min_last_line_dwell_sec(counts[-1])
    min_last_frames = int(math.ceil(t_last_sec * fps - 1e-9))
    max_last_start = max(start_frame, end_frame - min_last_frames)
    budget_frames = max(0.0, float(end_frame - start_frame) - t_last_sec * fps)
    prefix_counts = counts[:-1]
    prefix_total = float(sum(prefix_counts))

    result = [start_frame]
    for k in range(1, n):
        rem = n - 1 - k
        cum_ratio = sum(prefix_counts[:k]) / prefix_total
        ideal = start_frame + int(round(budget_frames * cum_ratio))
        cands = [b for b in beats if result[-1] < b <= max_last_start]
        if len(cands) > rem:
            cands = cands[:len(cands) - rem]
        if cands:
            chosen = min(cands, key=lambda b: (abs(b - ideal), b))
        else:
            lo_bound = result[-1] + 1
            if lo_bound <= end_frame - 1:
                hi_bound = max(lo_bound, min(max_last_start, end_frame - 1 - rem))
                chosen = min(end_frame - 1, min(hi_bound, max(lo_bound, ideal)))
            else:
                chosen = result[-1]
        result.append(chosen)
    return result


@dataclass
class ShotItem:
    id: str
    start_frame: int
    end_frame: int
    layout: str
    role: str = "body"    # "chapter" | "impact" | "body" | "combo" | "freeze"
    bg_tone: str = "dark"
    macro_shift: bool = False
    combo_group: str | None = None
    exempt_beat: str | None = None
    cues: list[CueSpec] = field(default_factory=list)
    creative_overrides: list[CreativeOverrideSpec] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------
# 参数与文件解析（支持 bgm_probe.json、timeline_manifest.json、现有 timeline.ts）
# ----------------------------------------------------------------------------

def parse_track_arg(spec: str, default_idx: int) -> TrackPlacement:
    """解析 --track A:from=0,trim=2,dur=3414（支持 index/id、trim/trimBefore、dur/durationInFrames）。"""
    if ":" in spec:
        label, rest = spec.split(":", 1)
        label = label.strip()
    else:
        label, rest = chr(ord("A") + default_idx), spec
    if label.isdigit():
        t_idx = int(label)
        t_id = chr(ord("A") + t_idx)
    elif len(label) == 1 and label.upper() in "ABCDEFGH":
        t_id = label.upper()
        t_idx = ord(t_id) - ord("A")
    else:
        t_id = label
        t_idx = default_idx
    kv = {}
    for part in rest.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        kv[k.strip().lower()] = v.strip()
    try:
        t_from = int(kv.get("from", "0"))
        t_trim = int(kv.get("trim", kv.get("trimbefore", kv.get("startfrom", "0"))))
        t_dur = int(kv.get("dur", kv.get("duration", kv.get("durationinframes", "0"))))
        if "index" in kv or "trackindex" in kv:
            t_idx = int(kv.get("index", kv.get("trackindex")))
    except ValueError as e:
        raise BeatCheckError(f"--track 参数格式错误（{spec}）：{e}") from e
    if t_dur <= 0:
        raise BeatCheckError(f"--track 缺少有效 dur/durationInFrames：{spec}")
    return TrackPlacement(id=t_id, track_index=t_idx, start_frame=t_from,
                          trim_before=t_trim, duration_in_frames=t_dur)


def _strip_ts_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _extract_balanced_block(text: str, open_pos: int, open_ch: str, close_ch: str) -> tuple[str, int]:
    depth = 0
    in_str = None
    esc = False
    for i in range(open_pos, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[open_pos:i + 1], i + 1
    raise BeatCheckError(f"无法闭合的括号 {open_ch}...{close_ch}")


def _extract_ts_tracks(clean_ts: str) -> list[TrackPlacement]:
    """从 TS 文件里的 BGM_PLAN / BGM_CONFIG 提取音轨放置参数。"""
    m = re.search(r"\b(?:BGM_PLAN|BGM_CONFIG)\b[^=]*=\s*\{", clean_ts)
    if not m:
        return []
    blk, _ = _extract_balanced_block(clean_ts, m.end() - 1, "{", "}")
    tracks: list[TrackPlacement] = []
    idx = 0
    for km in re.finditer(r"\b([A-Za-z0-9_]+)\s*:\s*\{", blk):
        key = km.group(1)
        sub, _ = _extract_balanced_block(blk, km.end() - 1, "{", "}")
        m_dur = re.search(r"\bdurationInFrames\s*:\s*(\d+)", sub)
        if not m_dur:
            continue
        m_from = re.search(r"\bfrom\s*:\s*(\d+)", sub)
        m_trim = re.search(r"\b(?:trimBefore|startFrom)\s*:\s*(\d+)", sub)
        t_id = key.upper() if len(key) == 1 else key
        tracks.append(TrackPlacement(
            id=t_id,
            track_index=idx,
            start_frame=int(m_from.group(1)) if m_from else 0,
            trim_before=int(m_trim.group(1)) if m_trim else 0,
            duration_in_frames=int(m_dur.group(1)),
        ))
        idx += 1
    return tracks


def _parse_ts_cues(obj_str: str) -> list[CueSpec]:
    cues: list[CueSpec] = []
    mc = re.search(r"\bcues\s*:\s*\[", obj_str)
    if mc:
        arr, _ = _extract_balanced_block(obj_str, mc.end() - 1, "[", "]")
        for cm in re.finditer(r"\{[^{}]*\}", arr):
            cb = cm.group(0)
            mf = re.search(r"\bframe\s*:\s*(\d+)", cb)
            mk = re.search(r"\bkind\s*:\s*['\"]([^'\"]+)['\"]", cb)
            me = re.search(r"\bexemptBeat\s*:\s*['\"]([^'\"]+)['\"]", cb)
            mz = re.search(r"\bzone\s*:\s*['\"]([^'\"]+)['\"]", cb)
            ml = re.search(r"\blayerOrder\s*:\s*(-?\d+(?:\.\d+)?)", cb)
            ms = re.search(r"\bscope\s*:\s*['\"]([^'\"]+)['\"]", cb)
            mg = re.search(r"\bglobal\s*:\s*(true|false)", cb)
            if mf:
                z_val = mz.group(1).strip().lower() if mz else None
                cues.append(CueSpec(
                    frame=int(mf.group(1)),
                    kind=mk.group(1) if mk else "cue",
                    exempt_beat=me.group(1) if me else None,
                    zone=z_val,
                    layer_order=float(ml.group(1)) if ml else None,
                    global_scope=(
                        (ms is not None and ms.group(1).strip().lower() == "global")
                        or (mg is not None and mg.group(1) == "true")
                        or z_val == "global"
                    ),
                ))
    # 兼容未显式写 cues 数组的旧版 TS（自动采集 revealAt / impactFrame，同帧合并避免重复计数）
    def _merge_cue(frame_val: int, kind_val: str) -> None:
        for existing in cues:
            if existing.frame == frame_val:
                if kind_val not in existing.kind.split("+"):
                    existing.kind = f"{existing.kind}+{kind_val}"
                return
        cues.append(CueSpec(frame=frame_val, kind=kind_val))

    m_rev = re.search(r"\brevealAt\s*:\s*(\d+)", obj_str)
    if m_rev:
        _merge_cue(int(m_rev.group(1)), "reveal")
    m_imp = re.search(r"\bimpactFrame\s*:\s*(\d+)", obj_str)
    if m_imp:
        _merge_cue(int(m_imp.group(1)), "impact")
    return sorted(cues, key=lambda c: c.frame)


def load_manifest(path: str) -> tuple[list[ShotItem], list[TrackPlacement], dict]:
    """读取标准 timeline_manifest.json 或现有 TS 时间轴（timeline.ts）。"""
    if not os.path.isfile(path):
        raise BeatCheckError(f"找不到分镜清单：{path}")
    with open(path, "r", encoding="utf-8-sig") as fh:
        raw = fh.read()
    ext = os.path.splitext(path)[1].lower()
    meta = {"source": path, "format": ext, "inferred_layout": False}

    if ext == ".json":
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise BeatCheckError(f"JSON 解析失败（{path}）：{e}") from e
        tracks: list[TrackPlacement] = []
        raw_tracks = data.get("tracks") or []
        for idx, t in enumerate(raw_tracks):
            tracks.append(TrackPlacement(
                id=str(t.get("id") or chr(ord("A") + idx)),
                track_index=int(t.get("trackIndex", idx)),
                start_frame=int(t.get("from", t.get("startFrame", 0))),
                trim_before=int(t.get("trimBefore", t.get("startFrom", 0))),
                duration_in_frames=int(t["durationInFrames"]),
            ))
        shots: list[ShotItem] = []
        for s in data.get("shots", []):
            sf = int(s.get("startFrame", s.get("from", 0)))
            ef = int(s.get("endFrame", s.get("to", sf)))
            cues = []
            for c in (s.get("cues") or []):
                raw_zone = c.get("zone")
                norm_zone = str(raw_zone).strip().lower() if raw_zone is not None else None
                if norm_zone is not None and norm_zone not in VALID_ZONES:
                    raise BeatCheckError(
                        f"镜头 {s.get('id')} 的 cue zone='{raw_zone}' 非法，允许值：{sorted(VALID_ZONES)}"
                    )
                raw_lo = c.get("layerOrder")
                lo_val: float | None = None
                if raw_lo is not None:
                    try:
                        lo_val = float(raw_lo)
                    except (TypeError, ValueError) as exc:
                        raise BeatCheckError(
                            f"镜头 {s.get('id')} 的 cue layerOrder='{raw_lo}' 必须为数字"
                        ) from exc
                scope_val = str(c.get("scope") or "").strip().lower()
                is_global = bool(c.get("global", False)) or scope_val == "global" or norm_zone == "global"
                cue_ovs = parse_creative_overrides(
                    c.get("creativeOverride"),
                    f"镜头 {s.get('id')} cue@{c.get('frame')}",
                )
                cues.append(CueSpec(
                    frame=int(c["frame"]),
                    kind=str(c.get("kind", "cue")),
                    exempt_beat=c.get("exemptBeat") or None,
                    zone=norm_zone,
                    layer_order=lo_val,
                    global_scope=is_global,
                    creative_overrides=cue_ovs,
                ))
            raw_stagger = s.get("staggerMode")
            if raw_stagger is not None:
                norm_stagger = str(raw_stagger).strip().lower()
                if norm_stagger not in VALID_STAGGER_MODES:
                    raise BeatCheckError(
                        f"镜头 {s.get('id')} 的 staggerMode='{raw_stagger}' 非法，允许值：{sorted(VALID_STAGGER_MODES)}"
                    )
            if "revealAt" in s and s["revealAt"] is not None:
                rf = int(s["revealAt"])
                if not any(c.frame == rf for c in cues):
                    cues.append(CueSpec(frame=rf, kind="reveal"))
            if "impactFrame" in s and s["impactFrame"] is not None:
                imf = int(s["impactFrame"])
                if not any(c.frame == imf for c in cues):
                    cues.append(CueSpec(frame=imf, kind="impact"))
            raw_role = str(s.get("role") or ("combo" if s.get("comboGroup") else "body")).strip().lower()
            if raw_role not in VALID_ROLES:
                raise BeatCheckError(
                    f"镜头 {s.get('id')} 的 role='{raw_role}' 非法，允许值：{sorted(VALID_ROLES)}"
                )
            shot_ovs = parse_creative_overrides(
                s.get("creativeOverride"),
                f"镜头 {s.get('id')}",
            )
            shots.append(ShotItem(
                id=str(s["id"]),
                start_frame=sf,
                end_frame=ef,
                layout=str(s.get("layout") or s.get("kind") or "unknown"),
                role=raw_role,
                bg_tone=str(s.get("bgTone") or "dark"),
                macro_shift=bool(s.get("macroShift", False)),
                combo_group=s.get("comboGroup") or None,
                exempt_beat=s.get("exemptBeat") or None,
                cues=sorted(cues, key=lambda c: c.frame),
                creative_overrides=shot_ovs,
                meta=s,
            ))
        if "fps" in data:
            meta["fps"] = int(data["fps"])
        if "totalFrames" in data:
            meta["totalFrames"] = int(data["totalFrames"])
        if isinstance(data.get("prototypes"), list):
            meta["prototypes"] = [str(x).strip() for x in data["prototypes"] if isinstance(x, str) and str(x).strip()]
        if "baseTone" in data and data["baseTone"] is not None:
            bt = str(data["baseTone"]).strip().lower()
            if bt not in VALID_BASE_TONES:
                raise BeatCheckError(f"顶层 baseTone='{data['baseTone']}' 非法，允许值：{sorted(VALID_BASE_TONES)}")
            meta["baseTone"] = bt
        return shots, tracks, meta

    # TS 时间轴兼容模式（提取 BGM_PLAN 与 SHOTS / SCENES）
    clean = _strip_ts_comments(raw)
    tracks = _extract_ts_tracks(clean)
    m_arr = re.search(r"\b(?:SHOTS|SCENES|TIMELINE_SHOTS)\b[^=]*=\s*\[", clean)
    if not m_arr:
        raise BeatCheckError(f"在 TS 文件里未找到 SHOTS/SCENES 数组：{path}")
    arr_str, _ = _extract_balanced_block(clean, m_arr.end() - 1, "[", "]")

    shots = []
    pos = 1
    while pos < len(arr_str):
        brace = arr_str.find("{", pos)
        if brace == -1:
            break
        obj_str, next_pos = _extract_balanced_block(arr_str, brace, "{", "}")
        pos = next_pos
        m_id = re.search(r"\bid\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_sf = re.search(r"\b(?:startFrame|from)\s*:\s*(\d+)", obj_str)
        m_ef = re.search(r"\b(?:endFrame|to)\s*:\s*(\d+)", obj_str)
        if not (m_id and m_sf and m_ef):
            continue
        m_lay = re.search(r"\blayout\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_role = re.search(r"\brole\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_kind = re.search(r"\bkind\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_align = re.search(r"\balign\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_bg = re.search(r"\bbgTone\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_macro = re.search(r"\bmacroShift\s*:\s*(true|false)", obj_str)
        m_combo = re.search(r"\bcomboGroup\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        m_exempt = re.search(r"\bexemptBeat\s*:\s*['\"]([^'\"]+)['\"]", obj_str)
        k = m_kind.group(1) if m_kind else "unknown"
        if m_lay:
            layout = m_lay.group(1)
        else:
            meta["inferred_layout"] = True
            al = m_align.group(1) if m_align else ""
            layout = f"{k}({al})" if al else k
        if m_role:
            role = m_role.group(1).strip().lower()
        else:
            # 旧版 TS 未显式写 role 时，按 kind 代理映射角色，便于直接反测
            if k == "chapter":
                role = "chapter"
            elif k in ("boom", "hook_hit"):
                role = "impact"
            elif k == "final_boom":
                role = "freeze"
            elif m_combo:
                role = "combo"
            else:
                role = "body"
        shots.append(ShotItem(
            id=m_id.group(1),
            start_frame=int(m_sf.group(1)),
            end_frame=int(m_ef.group(1)),
            layout=layout,
            role=role,
            bg_tone=m_bg.group(1) if m_bg else "dark",
            macro_shift=(m_macro.group(1) == "true") if m_macro else False,
            combo_group=m_combo.group(1) if m_combo else None,
            exempt_beat=m_exempt.group(1) if m_exempt else None,
            cues=_parse_ts_cues(obj_str),
        ))
    return shots, tracks, meta


# ----------------------------------------------------------------------------
# 合成时间轴拍点映射（Beat Map Builder）
# ----------------------------------------------------------------------------

def build_beat_map(probe: dict, tracks_cfg: list[TrackPlacement], fps: int) -> dict:
    """将 bgm_probe.json 的源秒数映射到合成时间轴绝对帧号。"""
    raw_tracks = probe.get("tracks") or []
    if not raw_tracks:
        raise BeatCheckError("bgm_probe.json 里没有 tracks 数据")

    if not tracks_cfg:
        # 兜底：若只测单曲且未传 --track，按源曲从第 0 帧完整铺开
        tracks_cfg = [
            TrackPlacement(
                id="A",
                track_index=0,
                start_frame=0,
                trim_before=int(round(raw_tracks[0].get("lead_silence", 0.0) * fps)),
                duration_in_frames=int(round(raw_tracks[0]["duration"] * fps)),
            )
        ]

    ordered = sorted(tracks_cfg, key=lambda t: t.start_frame)
    total_frames = max(t.start_frame + t.duration_in_frames for t in ordered)

    bars_all: list[int] = []
    strong_all: list[int] = []
    beats_all: list[int] = []
    changes_all: list[dict] = []
    breaths_all: list[dict] = []
    energy_all: list[dict] = []
    track_summaries: list[dict] = []

    for idx, tr in enumerate(ordered):
        if tr.track_index >= len(raw_tracks):
            raise BeatCheckError(
                f"音轨 {tr.id} 指定 trackIndex={tr.track_index}，但 bgm_probe.json 只有 {len(raw_tracks)} 首"
            )
        src = raw_tracks[tr.track_index]
        rhythm = src.get("rhythm") or {}
        dom_start = tr.start_frame
        full_end = tr.start_frame + tr.duration_in_frames
        dom_end = ordered[idx + 1].start_frame if idx + 1 < len(ordered) else full_end
        is_last = idx == len(ordered) - 1

        def to_comp(t_sec: float) -> int:
            return tr.start_frame + int(round(t_sec * fps)) - tr.trim_before

        def in_dom(f: int) -> bool:
            return (dom_start <= f <= dom_end) if is_last else (dom_start <= f < dom_end)

        src_beats = [float(x) for x in (rhythm.get("beats") or [])]
        src_bars = [float(x) for x in (rhythm.get("bars") or [])]
        bar_set_sec = set(round(x, 3) for x in src_bars)

        # 确定 4/4 小节相位偏移，从而准确识别 Beat 1（小节首拍）与 Beat 3（次强拍/半小节）
        if isinstance(rhythm.get("bar_phase"), int):
            bar_phase = int(rhythm["bar_phase"]) % 4
        else:
            bar_phase = 0
            for bi, bt in enumerate(src_beats[:8]):
                if any(abs(bt - br) <= 0.03 for br in src_bars[:4]):
                    bar_phase = bi % 4
                    break

        tr_bars: list[int] = []
        tr_strong: list[int] = []
        tr_beats: list[int] = []

        for bi, bt in enumerate(src_beats):
            cf = to_comp(bt)
            if not in_dom(cf):
                continue
            tr_beats.append(cf)
            phase = (bi - bar_phase) % 4
            if phase == 0 or round(bt, 3) in bar_set_sec:
                tr_bars.append(cf)
                tr_strong.append(cf)
            elif phase == 2:
                tr_strong.append(cf)

        # 补齐 src_bars 里可能因四舍五入漏掉的首拍
        for br in src_bars:
            cf = to_comp(br)
            if in_dom(cf) and cf not in tr_bars:
                tr_bars.append(cf)
                if cf not in tr_strong:
                    tr_strong.append(cf)
                if cf not in tr_beats:
                    tr_beats.append(cf)

        tr_bars.sort()
        tr_strong.sort()
        tr_beats.sort()
        bars_all.extend(tr_bars)
        strong_all.extend(tr_strong)
        beats_all.extend(tr_beats)

        # 能量突变点 changes[]
        for c in (src.get("changes") or []):
            t_snap = float(c.get("snap", c.get("t", 0.0)))
            cf = to_comp(t_snap)
            if dom_start <= cf <= (dom_end if is_last else dom_end - 1):
                changes_all.append({
                    "track": tr.id,
                    "sourceSec": round(t_snap, 3),
                    "frame": cf,
                    "timecode": fmt_tc(cf, fps),
                    "deltaLu": round(float(c.get("delta", 0.0)), 2),
                    "kind": "抬升" if float(c.get("delta", 0.0)) >= 0 else "回落",
                    "snapKind": c.get("snap_kind", ""),
                })

        # 天然气口 breaths[]
        for b in (src.get("breaths") or []):
            sf_b = to_comp(float(b["start"]))
            ef_b = to_comp(float(b["end"]))
            pf_b = to_comp(float(b.get("phrase", b["end"])))
            if dom_start <= sf_b < dom_end:
                breaths_all.append({
                    "track": tr.id,
                    "startFrame": sf_b,
                    "endFrame": ef_b,
                    "phraseFrame": pf_b,
                    "depthDb": round(float(b.get("depth", 0.0)), 1),
                    "kind": b.get("kind", ""),
                })

        # 能量走势 energy[]
        for e in (src.get("energy") or []):
            f0 = max(dom_start, to_comp(float(e["t0"])))
            f1 = min(dom_end, to_comp(float(e["t1"])))
            if f1 > f0:
                energy_all.append({
                    "track": tr.id,
                    "startFrame": f0,
                    "endFrame": f1,
                    "label": e.get("label", "中"),
                    "groove": e.get("groove_label", "中"),
                    "delta": e.get("delta"),
                })

        track_summaries.append({
            "id": tr.id,
            "file": os.path.basename(src.get("file", "")),
            "trackIndex": tr.track_index,
            "from": tr.start_frame,
            "trimBefore": tr.trim_before,
            "durationInFrames": tr.duration_in_frames,
            "dominantRange": [dom_start, dom_end],
            "bpm": round(float(rhythm.get("bpm", 0.0)), 2),
            "beatFrames": round(float(rhythm.get("beat_period", 0.5)) * fps, 2),
            "barFrames": round(float(rhythm.get("bar_period", 2.0)) * fps, 2),
            "barPeriodSec": round(float(rhythm.get("bar_period", 2.0)), 3),
        })

    return {
        "fps": fps,
        "totalFrames": total_frames,
        "tracks": track_summaries,
        "bars": sorted(set(bars_all)),
        "strongBeats": sorted(set(strong_all)),
        "beats": sorted(set(beats_all)),
        "changes": sorted(changes_all, key=lambda x: x["frame"]),
        "breaths": sorted(breaths_all, key=lambda x: x["startFrame"]),
        "energy": energy_all,
    }


def emit_ts_beat_timeline(beat_map: dict, out_path: str) -> None:
    """导出可直接被 Remotion 合成导入的 beatTimeline.ts。"""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    lines = [
        "// 由 check_beats.py 根据 bgm_probe.json 与阶段 1 定稿音轨参数自动生成——严禁手填近似秒数",
        f"export const BEAT_FPS = {beat_map['fps']};",
        f"export const TOTAL_FRAMES = {beat_map['totalFrames']};",
        "",
        f"export const TRACK_MAP = {json.dumps(beat_map['tracks'], ensure_ascii=False, indent=2)} as const;",
        "",
        f"export const BAR_FRAMES: readonly number[] = {json.dumps(beat_map['bars'])};",
        f"export const STRONG_BEAT_FRAMES: readonly number[] = {json.dumps(beat_map['strongBeats'])};",
        f"export const BEAT_FRAMES: readonly number[] = {json.dumps(beat_map['beats'])};",
        "",
        f"export const ENERGY_CHANGES = {json.dumps(beat_map['changes'], ensure_ascii=False, indent=2)} as const;",
        "",
        "/** 阅读时长与拍点共存：给定最短所需帧 minFrame，向上吸附到最近合法拍点（优先小节首拍，其次强拍/拍点） */",
        "export const snapUpToBeat = (",
        "  minFrame: number,",
        "  prefer: 'bar' | 'strong' | 'beat' = 'bar',",
        f"  maxBarWait = Math.round({SNAP_BAR_MAX_WAIT_SEC} * BEAT_FPS),",
        "): number => {",
        "  const pick = (arr: readonly number[]) => arr.find((f) => f >= minFrame);",
        "  if (prefer === 'bar') {",
        "    const b = pick(BAR_FRAMES);",
        "    if (b !== undefined && b - minFrame <= maxBarWait) return b;",
        "    const s = pick(STRONG_BEAT_FRAMES);",
        "    if (s !== undefined && s - minFrame <= maxBarWait) return s;",
        "  } else if (prefer === 'strong') {",
        "    const s = pick(STRONG_BEAT_FRAMES);",
        "    if (s !== undefined && s - minFrame <= maxBarWait) return s;",
        "  }",
        "  return pick(BEAT_FRAMES) ?? BEAT_FRAMES[BEAT_FRAMES.length - 1] ?? minFrame;",
        "};",
        "",
        f"/** 同屏多句按字数加权分步出字：先锁死末句最低停留 T_last >= max({DWELL_FLOOR_SEC}, {T_LAST_BASE_SEC} + 末句有效字数/{DWELL_CHARS_PER_SEC}) s，剩余时间按前序有效字数占比分配并吸附合法拍点 */",
        "export const computeWeightedLineFrames = (",
        "  startFrame: number,",
        "  endFrame: number,",
        "  lineCharCounts: readonly number[],",
        "  fps = BEAT_FPS,",
        "): number[] => {",
        "  const n = lineCharCounts.length;",
        "  if (n <= 0) return [];",
        "  if (n === 1) return [startFrame];",
        "  const counts = lineCharCounts.map((c) => Math.max(1, c));",
        f"  const tLastSec = Math.max({DWELL_FLOOR_SEC}, {T_LAST_BASE_SEC} + counts[n - 1] / {DWELL_CHARS_PER_SEC});",
        "  const minLastFrames = Math.ceil(tLastSec * fps - 1e-9);",
        "  const maxLastStart = Math.max(startFrame, endFrame - minLastFrames);",
        "  const budgetFrames = Math.max(0, endFrame - startFrame - tLastSec * fps);",
        "  const prefixTotal = counts.slice(0, -1).reduce((a, b) => a + b, 0);",
        "  const out = [startFrame];",
        "  let cum = 0;",
        "  for (let k = 1; k < n; k++) {",
        "    cum += counts[k - 1];",
        "    const rem = n - 1 - k;",
        "    const ideal = startFrame + Math.round((budgetFrames * cum) / prefixTotal);",
        "    let cands = BEAT_FRAMES.filter((b) => b > out[out.length - 1] && b <= maxLastStart);",
        "    if (cands.length > rem) cands = cands.slice(0, cands.length - rem);",
        "    if (cands.length > 0) {",
        "      let best = cands[0];",
        "      for (const b of cands) {",
        "        if (Math.abs(b - ideal) < Math.abs(best - ideal)) best = b;",
        "      }",
        "      out.push(best);",
        "    } else {",
        "      const lo = out[out.length - 1] + 1;",
        "      if (lo <= endFrame - 1) {",
        "        const hi = Math.max(lo, Math.min(maxLastStart, endFrame - 1 - rem));",
        "        out.push(Math.min(endFrame - 1, Math.min(hi, Math.max(lo, ideal))));",
        "      } else {",
        "        out.push(out[out.length - 1]);",
        "      }",
        "    }",
        "  }",
        "  return out;",
        "};",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


# ----------------------------------------------------------------------------
# 四大核心质检规则
# ----------------------------------------------------------------------------

def _bar_period_at(beat_map: dict, frame: int) -> float:
    for tr in beat_map["tracks"]:
        a, b = tr["dominantRange"]
        if a <= frame <= b:
            return float(tr["barFrames"])
    return float(beat_map["tracks"][0]["barFrames"]) if beat_map["tracks"] else 60.0


def _beat_period_at(beat_map: dict, frame: int) -> float:
    for tr in beat_map["tracks"]:
        a, b = tr["dominantRange"]
        if a <= frame <= b:
            return float(tr["beatFrames"])
    return float(beat_map["tracks"][0]["beatFrames"]) if beat_map["tracks"] else 15.0


def _high_energy_info(beat_map: dict, f0: int, f1: int) -> dict | None:
    """判定区间 [f0, f1] 是否主要处于中高能或密律动段。"""
    span = max(1, f1 - f0)
    high_frames = 0
    best = None
    for e in beat_map["energy"]:
        ov = max(0, min(f1, e["endFrame"]) - max(f0, e["startFrame"]))
        if ov <= 0:
            continue
        is_hi = (
            e["label"] == "高"
            or e["groove"] == "密"
            or (e["label"] == "中" and e["delta"] is not None and float(e["delta"]) >= 0.3)
        )
        if is_hi:
            high_frames += ov
            if best is None or e["label"] == "高" or e["groove"] == "密":
                best = e
    if high_frames / span >= 0.55 and best is not None:
        return best
    return None


def audit_manifest(beat_map: dict, shots: list[ShotItem], tol: int, max_macro_gap: float,
                   min_layouts: int = MIN_LAYOUTS_LONG, note_settle_frames: int | None = None,
                   meta: dict | None = None) -> dict:
    fps = beat_map["fps"]
    total_frames = beat_map["totalFrames"]
    bars = beat_map["bars"]
    strong = beat_map["strongBeats"]
    beats = beat_map["beats"]
    meta = meta or {}
    base_tone = str(meta.get("baseTone") or "light").strip().lower()
    if base_tone not in VALID_BASE_TONES:
        base_tone = "light"
    has_rhythm = bool(beats)
    has_bars = bool(bars)

    errors: list[dict] = []
    warnings: list[dict] = []
    creative_infos: list[dict] = []
    seen_creative_keys: set[tuple[str, int, str]] = set()
    used_overrides: set[int] = set()

    def _record_creative(shot_id: str, frame_val: int, ov: CreativeOverrideSpec, effect: str) -> None:
        key = (shot_id, frame_val, ov.kind)
        if key in seen_creative_keys:
            return
        seen_creative_keys.add(key)
        creative_infos.append({
            "tag": "[INFO · 已批准创意]",
            "shot": shot_id,
            "frame": frame_val,
            "timecode": fmt_tc(frame_val, fps),
            "type": ov.kind,
            "reason": ov.reason or "（未填写导演拍板说明）",
            "effect": effect,
        })

    ordered = sorted(shots, key=lambda s: s.start_frame)
    if not ordered:
        raise BeatCheckError("分镜清单里没有任何镜头（shots 为空）")

    # ── 0. 登记全部已声明的 creativeOverride（校验 reason，并预先输出 custom-motion / custom-visual 定向验收提示） ──
    for s in ordered:
        for ov in s.creative_overrides:
            if not ov.reason:
                warnings.append({
                    "rule": "创意豁免缺少拍板说明",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": f"creativeOverride='{ov.kind}' 未填写 reason（仅限阶段 2 获导演确认后写入并附简短说明）",
                    "suggest": f'改为 {{"type": "{ov.kind}", "reason": "阶段 2 导演已拍板的简短说明"}}',
                })
            if ov.kind in ("custom-motion", "custom-visual"):
                used_overrides.add(id(ov))
                _record_creative(
                    s.id,
                    s.start_frame,
                    ov,
                    "阶段 3 导演定向验收（仅提示，不豁免红线）",
                )
        for c in s.cues:
            for ov in c.creative_overrides:
                if not ov.reason:
                    warnings.append({
                        "rule": "创意豁免缺少拍板说明",
                        "shot": s.id,
                        "frame": c.frame,
                        "timecode": fmt_tc(c.frame, fps),
                        "detail": f"cue[{c.kind}] creativeOverride='{ov.kind}' 未填写 reason（仅限阶段 2 获导演确认后写入）",
                        "suggest": f'改为 {{"type": "{ov.kind}", "reason": "阶段 2 导演已拍板的简短说明"}}',
                    })
                if ov.kind in ("custom-motion", "custom-visual"):
                    used_overrides.add(id(ov))
                    _record_creative(
                        s.id,
                        c.frame,
                        ov,
                        f"cue[{c.kind}] 阶段 3 导演定向验收（仅提示，不豁免红线）",
                    )

    # ── 0b. Manifest 结构完整性校验（起止帧合法、无重叠/无断档、cue 不越界、totalFrames 与 prototypes 一致） ──
    declared_protos = meta.get("prototypes")
    proto_set = set(declared_protos) if isinstance(declared_protos, list) and declared_protos else None
    for s in ordered:
        if s.end_frame <= s.start_frame:
            errors.append({
                "rule": "镜头起止帧非法",
                "shot": s.id,
                "frame": s.start_frame,
                "timecode": fmt_tc(s.start_frame, fps),
                "detail": f"镜头 {s.id} 的 endFrame={s.end_frame} <= startFrame={s.start_frame}",
                "suggest": "修正起止帧，保证 endFrame > startFrame",
            })
        if proto_set is not None and s.layout not in proto_set:
            errors.append({
                "rule": "未登记构图原型",
                "shot": s.id,
                "frame": s.start_frame,
                "timecode": fmt_tc(s.start_frame, fps),
                "detail": f"镜头 {s.id} 的 layout='{s.layout}' 未出现在顶层 prototypes 列表（{sorted(proto_set)}）",
                "suggest": f"若是拼写错误请修正；若是自定义创意版式，请将其登记到顶层 prototypes 数组",
            })
        for c in s.cues:
            if c.frame < s.start_frame or c.frame > s.end_frame:
                errors.append({
                    "rule": "cue 帧号越界",
                    "shot": s.id,
                    "frame": c.frame,
                    "timecode": fmt_tc(c.frame, fps),
                    "detail": (
                        f"cue[{c.kind}] frame={c.frame} 超出所属镜头 {s.id} 区间 [{s.start_frame}, {s.end_frame}]"
                    ),
                    "suggest": f"修正 cue.frame 至 [{s.start_frame}, {s.end_frame}] 内或移至对应镜头",
                })
    for prev, cur in zip(ordered, ordered[1:]):
        if cur.start_frame < prev.end_frame:
            errors.append({
                "rule": "镜头时间轴重叠",
                "shot": f"{prev.id}↔{cur.id}",
                "frame": cur.start_frame,
                "timecode": fmt_tc(cur.start_frame, fps),
                "detail": (
                    f"{prev.id} 结束于 {prev.end_frame}，但 {cur.id} 开始于 {cur.start_frame}（重叠 {prev.end_frame - cur.start_frame} 帧）"
                ),
                "suggest": f"对齐 {prev.id}.endFrame 与 {cur.id}.startFrame",
            })
        elif cur.start_frame > prev.end_frame:
            errors.append({
                "rule": "镜头时间轴断档",
                "shot": f"{prev.id}→{cur.id}",
                "frame": prev.end_frame,
                "timecode": fmt_tc(prev.end_frame, fps),
                "detail": (
                    f"{prev.id} 结束于 {prev.end_frame}，下一镜 {cur.id} 开始于 {cur.start_frame}（存在 {cur.start_frame - prev.end_frame} 帧黑屏空档）"
                ),
                "suggest": f"延长 {prev.id}.endFrame 或提前 {cur.id}.startFrame 消除断档",
            })
    if "totalFrames" in meta and meta["totalFrames"] is not None:
        mf_total = int(meta["totalFrames"])
        if ordered[-1].end_frame != mf_total:
            errors.append({
                "rule": "总帧数不一致",
                "shot": ordered[-1].id,
                "frame": ordered[-1].end_frame,
                "timecode": fmt_tc(ordered[-1].end_frame, fps),
                "detail": f"末镜 {ordered[-1].id} endFrame={ordered[-1].end_frame} 与顶层 totalFrames={mf_total} 不一致",
                "suggest": f"同步修正末镜 endFrame 或顶层 totalFrames（当前音轨总长 {total_frames} 帧）",
            })

    # ── 1. 切镜拍点误差 + 镜内二级动效（cues）拍点误差 ──
    checked_cuts = 0
    bar_hits = 0
    strong_hits = 0
    beat_hits = 0
    exempt_cuts = 0
    combo_sub_cuts = 0

    checked_cues = 0
    cue_hits = 0

    if not has_rhythm:
        warnings.append({
            "rule": "无稳定节拍",
            "shot": "全片",
            "frame": 0,
            "timecode": "00:00.00",
            "detail": "BGM 探针未检出稳定节拍（rhythm 为空），已跳过切镜/cue 拍点与首拍强约束，仅校验能量突变、构图与阅读时长",
            "suggest": "纯环境音/无打击乐曲目按能量突变点 changes[] 与气口对齐即可",
        })
    else:
        for i, s in enumerate(ordered):
            prev = ordered[i - 1] if i > 0 else None
            is_combo_sub = bool(s.combo_group and prev and prev.combo_group == s.combo_group)

            if s.start_frame == 0:
                # 第 0 帧天然对齐起点
                checked_cuts += 1
                bar_hits += 1
                strong_hits += 1
                beat_hits += 1
            elif s.exempt_beat:
                exempt_cuts += 1
            elif is_combo_sub:
                combo_sub_cuts += 1
            else:
                checked_cuts += 1
                nb = nearest_in(beats, s.start_frame)
                nbar = nearest_in(bars, s.start_frame)
                nstr = nearest_in(strong, s.start_frame)
                if nb is not None and abs(s.start_frame - nb) <= tol:
                    beat_hits += 1
                    if abs(s.start_frame - nb) > 1:
                        warnings.append({
                            "rule": "切镜亚精度偏差",
                            "shot": s.id,
                            "frame": s.start_frame,
                            "timecode": fmt_tc(s.start_frame, fps),
                            "detail": (
                                f"startFrame={s.start_frame} 距最近拍点 {nb} 偏差 {s.start_frame - nb:+d} 帧"
                                f"（在容差 ±{tol} 帧内，但超过推荐 ≤ 1 帧精度）"
                            ),
                            "suggest": f"微调至 {nb}（{fmt_tc(nb, fps)}）",
                        })
                if nstr is not None and abs(s.start_frame - nstr) <= tol:
                    strong_hits += 1
                if nbar is not None and abs(s.start_frame - nbar) <= tol:
                    bar_hits += 1
                if nb is not None and abs(s.start_frame - nb) > tol:
                    up_f, up_kind = suggest_upward_beat(s.start_frame, bars, strong, beats, fps=fps)
                    errors.append({
                        "rule": "切镜脱拍",
                        "shot": s.id,
                        "frame": s.start_frame,
                        "timecode": fmt_tc(s.start_frame, fps),
                        "detail": (
                            f"startFrame={s.start_frame}（{fmt_tc(s.start_frame, fps)}）距最近拍点 "
                            f"{nb}（{fmt_tc(nb, fps)}）偏差 {s.start_frame - nb:+d} 帧（上限 ±{tol} 帧）"
                        ),
                        "suggest": (
                            f"最近拍点 {nb}；向上吸附建议 {up_f}（{fmt_tc(up_f, fps)}，{up_kind}）"
                            if up_f is not None else f"吸附至 {nb}"
                        ),
                    })

            # 镜内二级动作 cues
            cue_bar_wait = int(round(0.8 * fps))
            for cue in s.cues:
                if cue.exempt_beat or cue.frame == s.start_frame:
                    continue
                if cue.frame < s.start_frame or cue.frame > s.end_frame:
                    continue
                checked_cues += 1
                nb = nearest_in(beats, cue.frame)
                if nb is not None and abs(cue.frame - nb) <= tol:
                    cue_hits += 1
                elif nb is not None:
                    up_f, up_kind = suggest_upward_beat(cue.frame, bars, strong, beats, max_bar_extra=cue_bar_wait, fps=fps)
                    errors.append({
                        "rule": "镜内动效脱拍",
                        "shot": s.id,
                        "frame": cue.frame,
                        "timecode": fmt_tc(cue.frame, fps),
                        "detail": (
                            f"cue[{cue.kind}]={cue.frame}（{fmt_tc(cue.frame, fps)}）距最近拍点 "
                            f"{nb}（{fmt_tc(nb, fps)}）偏差 {cue.frame - nb:+d} 帧（上限 ±{tol} 帧）"
                        ),
                        "suggest": (
                            f"绑定至最近拍点 {nb} 或向上吸附 {up_f}（{fmt_tc(up_f, fps)}，{up_kind}）"
                            if up_f is not None else f"绑定至 {nb}"
                        ),
                    })

    # ── 1a. 强拍硬约束：chapter / impact 镜头的切镜点或主爆发 cue 必须落本小节 Beat 1（首拍） ──
    checked_key_roles = 0
    key_role_bar_hits = 0
    if has_rhythm and has_bars:
        for s in ordered:
            if s.role not in ("chapter", "impact") or s.exempt_beat:
                continue
            checked_key_roles += 1
            cut_bar = nearest_in(bars, s.start_frame)
            cut_on_bar = (s.start_frame == 0) or (cut_bar is not None and abs(s.start_frame - cut_bar) <= tol)
            burst_on_bar = False
            for cue in s.cues:
                if not is_primary_burst_cue(cue):
                    continue
                cb = nearest_in(bars, cue.frame)
                if cb is not None and abs(cue.frame - cb) <= tol:
                    burst_on_bar = True
                    break
            if cut_on_bar or burst_on_bar:
                key_role_bar_hits += 1
            else:
                up_bar = snap_up(bars, s.start_frame)
                bars_inside = [b for b in bars if s.start_frame < b < s.end_frame]
                bar_hint = (
                    f"或在镜内小节首拍 {bars_inside[0]}（{fmt_tc(bars_inside[0], fps)}）绑定主爆发 cue（impact/boom/bg_invert）"
                    if bars_inside else "或调整起止帧使其包含主爆发小节首拍"
                )
                diff_str = f"{s.start_frame - cut_bar:+d} 帧" if cut_bar is not None else "无匹配"
                errors.append({
                    "rule": "重要镜头未落首拍",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": (
                        f"role={s.role} 镜头切镜 startFrame={s.start_frame}（{fmt_tc(s.start_frame, fps)}）"
                        f"及镜内主爆发 cue 均未落小节首拍 Beat 1（最近小节首拍 {cut_bar}，偏差 {diff_str}）"
                    ),
                    "suggest": (
                        f"将切镜向上吸附至小节首拍 {up_bar}（{fmt_tc(up_bar, fps)}），{bar_hint}"
                        if up_bar is not None else bar_hint
                    ),
                })

    # ── 1b. 强拍硬约束：非 comboGroup 连续 ≥ WEAK_RUN_ERROR 镜落在弱拍（Beat 2/4）升格为红线报错 ──
    weak_run: list[ShotItem] = []

    def _flush_weak_run() -> None:
        if len(weak_run) >= WEAK_RUN_ERROR:
            first, last = weak_run[0], weak_run[-1]
            up_f, up_k = suggest_upward_beat(first.start_frame, bars, strong, beats, fps=fps)
            errors.append({
                "rule": "连续弱拍漂移",
                "shot": f"{first.id}..{last.id}",
                "frame": first.start_frame,
                "timecode": f"{fmt_tc(first.start_frame, fps)}–{fmt_tc(last.start_frame, fps)}",
                "detail": (
                    f"非 comboGroup 连续 {len(weak_run)} 镜（{', '.join(x.id for x in weak_run)}）切镜全部落在弱拍"
                    f"（Beat 2/4），触发强拍红线约束（上限 1 镜）"
                ),
                "suggest": (
                    f"从 {first.id} 起将切镜向上吸附至 {up_f}（{fmt_tc(up_f, fps)}，{up_k}）拉回强拍相位"
                    if up_f is not None else "将起首镜头向上吸附回小节首拍或强拍"
                ),
            })
        weak_run.clear()

    if has_rhythm:
        for s in ordered:
            if s.start_frame == 0 or s.exempt_beat or s.combo_group or s.role == "combo":
                _flush_weak_run()
                continue
            nb = nearest_in(beats, s.start_frame)
            nstr = nearest_in(strong, s.start_frame)
            on_weak = (
                nb is not None and abs(s.start_frame - nb) <= tol
                and nstr is not None and abs(s.start_frame - nstr) > tol
            )
            if on_weak:
                weak_run.append(s)
            else:
                _flush_weak_run()
        _flush_weak_run()

    # ── 2. 能量突变点 changes[] 覆盖（仅切镜或主视觉反转/爆点/重置类 cue 算覆盖；片尾仅算覆盖回落） ──
    all_visual_events: list[tuple[int, str]] = []
    change_cover_events: list[tuple[int, str]] = []
    for s in ordered:
        all_visual_events.append((s.start_frame, f"切镜 {s.id}"))
        change_cover_events.append((s.start_frame, f"切镜 {s.id}"))
        for c in s.cues:
            all_visual_events.append((c.frame, f"{s.id}.{c.kind}"))
            if is_change_cover_cue(c):
                change_cover_events.append((c.frame, f"{s.id}.{c.kind}"))
    if ordered:
        all_visual_events.append((ordered[-1].end_frame, f"片尾 {ordered[-1].id}"))
    all_visual_events.sort(key=lambda x: x[0])
    change_cover_events.sort(key=lambda x: x[0])

    change_rows = []
    for ch in beat_map["changes"]:
        cf = ch["frame"]
        delta_lu = float(ch.get("deltaLu", 0.0))
        cands = list(change_cover_events)
        if delta_lu < 0 and ordered:
            cands.append((ordered[-1].end_frame, f"片尾 {ordered[-1].id}"))
        hit = min(cands, key=lambda x: abs(x[0] - cf)) if cands else None
        covered = hit is not None and abs(hit[0] - cf) <= tol
        straddle = next((s for s in ordered if s.start_frame < cf < s.end_frame), None)
        drop_shot = next((s for s in ordered if abs(s.start_frame - cf) <= tol), None) or straddle
        anti_drop_exempt = False
        drop_tone_ok = True

        if not covered:
            where = (
                f"横跨在 {straddle.id}（{straddle.start_frame}–{straddle.end_frame}）内部"
                if straddle else "附近无对应镜头"
            )
            errors.append({
                "rule": "漏掉能量突变点",
                "shot": straddle.id if straddle else "—",
                "frame": cf,
                "timecode": fmt_tc(cf, fps),
                "detail": (
                    f"音轨 {ch['track']} 能量{ch['kind']} {delta_lu:+.1f} LU @ {cf} 帧"
                    f"（{fmt_tc(cf, fps)}），±{tol} 帧内无切镜或主视觉反转/爆点 cue（{where}）"
                ),
                "suggest": f"在 {cf} 帧处切镜，或为 {straddle.id if straddle else '对应镜'} 绑定主视觉反转/爆点 cue（frame={cf}）",
            })

        # ── 2b. 重 Drop（能量骤升 ≥ +HEAVY_DROP_LU）禁止默认切入平淡基调色/低密度屏（按 baseTone 判断，支持镜内中段反色 cue 与 anti-drop 豁免） ──
        if delta_lu >= HEAVY_DROP_LU and drop_shot is not None:
            # 仅当重 Drop 落在镜头中段（非切镜首帧）且挂了 bg_invert/macro_shift 时，才视为镜内反色免误杀；
            # 若重 Drop 落在切镜首帧，shot.bgTone 即为切入后的底色，不能靠首帧 bg_invert 绕过。
            in_shot_invert = (
                abs(drop_shot.start_frame - cf) > tol
                and any(abs(c.frame - cf) <= tol and is_invert_cue(c) for c in drop_shot.cues)
            )
            tone_l = drop_shot.bg_tone.strip().lower()
            lay_l = drop_shot.layout.strip().lower()
            is_flat_tone = (tone_l in LIGHT_BG_TONES) if base_tone == "light" else (tone_l in DARK_BG_TONES)
            is_sparse = lay_l in LOW_DENSITY_LAYOUTS
            if (is_flat_tone or is_sparse) and not in_shot_invert:
                anti_ov = find_override(drop_shot.creative_overrides, "anti-drop")
                if anti_ov is None:
                    for c in drop_shot.cues:
                        if abs(c.frame - cf) <= tol:
                            anti_ov = find_override(c.creative_overrides, "anti-drop")
                            if anti_ov is not None:
                                break
                if anti_ov is not None:
                    anti_drop_exempt = True
                    used_overrides.add(id(anti_ov))
                    _record_creative(
                        drop_shot.id,
                        cf,
                        anti_ov,
                        f"已豁免重 Drop（{delta_lu:+.1f} LU）切平淡基调/低密度屏检测（风暴眼反差）",
                    )
                else:
                    drop_tone_ok = False
                    rule_name = "重Drop切浅纸" if base_tone == "light" else "重Drop切平淡底"
                    tone_hint = (
                        "高反差深黑/血红爆点（obsidian/crimson）"
                        if base_tone == "light" else "高反差亮白/强强调色爆点或镜内 bg_invert 反转"
                    )
                    errors.append({
                        "rule": rule_name,
                        "shot": drop_shot.id,
                        "frame": cf,
                        "timecode": fmt_tc(cf, fps),
                        "detail": (
                            f"音轨 {ch['track']} 重 Drop 能量骤升 {delta_lu:+.1f} LU @ {cf} 帧"
                            f"（{fmt_tc(cf, fps)}），镜头 {drop_shot.id} 在 baseTone={base_tone} 下切入平淡基调/低密度画面"
                            f"（bgTone={drop_shot.bg_tone} / layout={drop_shot.layout}）且未获 anti-drop 创意豁免"
                        ),
                        "suggest": (
                            f"默认改为{tone_hint}；若系阶段 2 导演已拍板的电影级「风暴眼（Anti-Drop）」留白反差，"
                            '请标注 creativeOverride: {"type": "anti-drop", "reason": "..."}'
                        ),
                    })

        change_rows.append({
            **ch,
            "covered": covered,
            "dropToneOk": drop_tone_ok,
            "rowOk": covered and drop_tone_ok,
            "antiDropExempt": anti_drop_exempt,
            "matched": (
                f"{hit[1]} @ {hit[0]}（Δ{hit[0] - cf:+d}f"
                f"{' · anti-drop 豁免' if anti_drop_exempt else ''}"
                f"{' · 重Drop平淡底报错' if not drop_tone_ok else ''}）"
                if covered and hit else "未覆盖"
            ),
            "straddle": straddle.id if straddle else "—",
        })

    # ── 3. 高能段死屏检测（警告；role="freeze" 定格镜自动豁免） ──
    freeze_exempt_spans = 0
    event_frames = sorted(set([0, total_frames] + [x[0] for x in all_visual_events]))
    for a, b in zip(event_frames, event_frames[1:]):
        if b <= a:
            continue
        bar_f = _bar_period_at(beat_map, (a + b) // 2)
        if (b - a) < round(DEAD_SCREEN_BARS * bar_f) - tol:
            continue
        hi = _high_energy_info(beat_map, a, b)
        if hi is None:
            continue
        owner = next((s for s in ordered if s.start_frame <= (a + b) // 2 < s.end_frame), None)
        if owner is not None and owner.role == "freeze":
            freeze_exempt_spans += 1
            continue
        bars_spanned = (b - a) / max(1.0, bar_f)
        warnings.append({
            "rule": "高能段死屏风险",
            "shot": owner.id if owner else "—",
            "frame": a,
            "timecode": f"{fmt_tc(a, fps)}–{fmt_tc(b, fps)}",
            "detail": (
                f"区间 {a}–{b} 帧（{(b - a) / fps:.2f} s，跨越 {bars_spanned:.1f} 小节）处于"
                f"「{hi['label']}/{hi['groove']}」高能段，期间既无切镜也无 cue"
            ),
            "suggest": f"在中间小节首拍插入二级视觉 cue（高亮横扫/图形跳变）或拆镜（若系刻意截屏定格，标记 role: \"freeze\" 豁免）",
        })

    # ── 4. 构图防重复与宏观视觉反差检测 ──
    # 4a. 相邻同 layout
    for i in range(1, len(ordered)):
        prev, cur = ordered[i - 1], ordered[i]
        same_combo = bool(cur.combo_group and cur.combo_group == prev.combo_group)
        if not same_combo and cur.layout == prev.layout:
            errors.append({
                "rule": "相邻构图重复",
                "shot": f"{prev.id}→{cur.id}",
                "frame": cur.start_frame,
                "timecode": fmt_tc(cur.start_frame, fps),
                "detail": (
                    f"{prev.id} 与 {cur.id} 连续复用相同构图原型「{cur.layout}」"
                    f"（{cur.start_frame} 帧 / {fmt_tc(cur.start_frame, fps)}）"
                ),
                "suggest": f"为 {cur.id} 轮换至另一种构图原型（或若确属 0.5–1.0 s 连击，标注同一 comboGroup）",
            })

    # 4b. 长片构图原型数量 >= 5
    unique_layouts = sorted({s.layout for s in ordered if s.layout.lower() not in ("outro", "outro(center)")})
    total_sec = total_frames / fps
    if total_sec >= LONG_FILM_SEC and len(unique_layouts) < min_layouts:
        errors.append({
            "rule": "构图原型不足",
            "shot": "全片",
            "frame": 0,
            "timecode": "00:00.00",
            "detail": (
                f"片长 {total_sec:.1f} s（≥ 150 s），但全片仅检测到 {len(unique_layouts)} 种构图原型"
                f"（要求 ≥ {min_layouts} 种）：{', '.join(unique_layouts)}"
            ),
            "suggest": "至少设计 5 种视觉骨架明显不同的构图原型（如满出血巨字、明暗反色冲击、批注手稿、上下双色硬切、大尺度几何隐喻）",
        })

    # 4c. 超过 max_macro_gap 秒无宏观视觉反差（支持组合 cue，记录实际 cue.frame 且含首镜内反差）
    macro_frames = [0]
    for i, s in enumerate(ordered):
        prev = ordered[i - 1] if i > 0 else None
        tone_flip = prev is not None and s.bg_tone != prev.bg_tone
        if (s.macro_shift or tone_flip) and s.start_frame > 0:
            macro_frames.append(s.start_frame)
        for c in s.cues:
            if is_macro_cue(c) and c.frame > 0 and s.start_frame <= c.frame <= s.end_frame:
                macro_frames.append(c.frame)
    macro_frames = sorted(set(macro_frames + [total_frames]))
    max_gap_frames = int(round(max_macro_gap * fps))
    margin_frames = int(round(1.0 * fps))

    for a, b in zip(macro_frames, macro_frames[1:]):
        if b - a > max_gap_frames:
            span_shots = [s.id for s in ordered if a <= s.start_frame < b]
            ch_in = [c for c in beat_map["changes"] if a + margin_frames <= c["frame"] <= b - margin_frames]
            hint = (
                "推荐在能量突变点 " + " / ".join(f"{c['frame']}({c['timecode']})" for c in ch_in[:3]) + " 处触发"
                if ch_in else f"建议在 {(a + b) // 2} 帧附近小节首拍触发"
            )
            errors.append({
                "rule": "宏观反差缺失",
                "shot": f"{span_shots[0]}..{span_shots[-1]}" if span_shots else "—",
                "frame": a,
                "timecode": f"{fmt_tc(a, fps)}–{fmt_tc(b, fps)}",
                "detail": (
                    f"连续 {(b - a) / fps:.1f} s（{fmt_tc(a, fps)}–{fmt_tc(b, fps)}）未触发"
                    f"底色明暗反转、大尺幅剧变或极简留白重置（上限 {max_macro_gap:g} s）"
                ),
                "suggest": f"{hint}底色反相或大尺幅重置，并在清单标注 macroShift: true / bgTone 切换",
            })

    # ── 5. 行动便签 / 干货卡动态净停留与 1 拍早出校验（从主句/上方层闭环帧起算） ──
    checked_action_notes = 0
    action_note_hits = 0
    action_note_rows: list[dict] = []
    settle_f = max(0, int(round(NOTE_SETTLE_SEC * fps)) if note_settle_frames is None else int(note_settle_frames))
    for s in ordered:
        note_text = extract_action_note_text(s.meta)
        if not note_text:
            continue
        char_count = count_readable_chars(note_text)
        if char_count <= 0:
            continue
        checked_action_notes += 1
        note_cue = next((c for c in s.cues if is_action_note_cue(c)), None)
        if note_cue is not None and (note_cue.frame < s.start_frame or note_cue.frame > s.end_frame):
            # 越界错误已在 0b 报错，此处记为未通过且不静默回退到 startFrame
            action_note_rows.append({
                "shot": s.id,
                "startFrame": s.start_frame,
                "anchorFrame": s.start_frame,
                "revealFrame": note_cue.frame,
                "endFrame": s.end_frame,
                "delayFrames": note_cue.frame - s.start_frame,
                "maxDelayFrames": max(int(round(NOTE_MAX_DELAY_MIN_SEC * fps)), int(round(_beat_period_at(beat_map, s.start_frame)))) + tol,
                "chars": char_count,
                "reqSec": min_action_note_dwell_sec(char_count),
                "netSec": 0.0,
                "delayOk": False,
                "dwellOk": False,
                "ok": False,
            })
            continue
        reveal_frame = note_cue.frame if note_cue is not None else s.start_frame

        # 计算主句/上方层闭环锚点（仅取 note_snap 之前且非 reverse-strike 的主句或上方 cue）
        anchor_cands = [s.start_frame]
        raw_lf = s.meta.get("lineFrames")
        if isinstance(raw_lf, list):
            for lf in raw_lf:
                try:
                    lf_i = int(lf)
                except (TypeError, ValueError):
                    continue
                if s.start_frame <= lf_i <= reveal_frame:
                    anchor_cands.append(lf_i)
        for c in s.cues:
            if c is note_cue or not (s.start_frame <= c.frame < reveal_frame):
                continue
            if find_override(c.creative_overrides, "reverse-strike"):
                continue
            if is_global_exempt_cue(c) or (c.zone and c.zone.lower() == "bottom"):
                continue
            is_upper_zone = bool(c.zone and c.zone.lower() in ("top", "mid", "middle"))
            is_upper_layer = (
                note_cue is not None
                and note_cue.layer_order is not None
                and c.layer_order is not None
                and c.layer_order < note_cue.layer_order
            )
            if is_upper_zone or is_upper_layer or is_line_reveal_cue(c):
                anchor_cands.append(c.frame)
        anchor_frame = max(anchor_cands)

        delay_frames = reveal_frame - anchor_frame
        beat_f = _beat_period_at(beat_map, anchor_frame)
        # 允许主句/上方批注闭环后 max(NOTE_MAX_DELAY_MIN_SEC, 1 拍) + tol 内弹出
        max_delay_frames = max(int(round(NOTE_MAX_DELAY_MIN_SEC * fps)), int(round(beat_f))) + tol
        delay_ok = delay_frames <= max_delay_frames

        req_sec = min_action_note_dwell_sec(char_count)
        net_frames = s.end_frame - reveal_frame - settle_f
        net_sec = net_frames / fps
        dwell_ok = net_sec >= req_sec - 1e-6

        shot_ok = delay_ok and dwell_ok
        if shot_ok:
            action_note_hits += 1

        action_note_rows.append({
            "shot": s.id,
            "startFrame": s.start_frame,
            "anchorFrame": anchor_frame,
            "revealFrame": reveal_frame,
            "endFrame": s.end_frame,
            "delayFrames": delay_frames,
            "maxDelayFrames": max_delay_frames,
            "chars": char_count,
            "reqSec": req_sec,
            "netSec": net_sec,
            "delayOk": delay_ok,
            "dwellOk": dwell_ok,
            "ok": shot_ok,
        })

        if not delay_ok:
            target_reveal = snap_up(beats, anchor_frame + int(round(beat_f))) if has_rhythm else None
            hint_reveal = (
                f"将便签弹出 cue 提前至主句闭环后第 1 拍 {target_reveal}（{fmt_tc(target_reveal, fps)}，+{target_reveal - anchor_frame} 帧）"
                if target_reveal is not None else f"将便签弹出提前至 anchor({anchor_frame})+{int(round(beat_f))} 帧附近"
            )
            errors.append({
                "rule": "行动便签出场过晚",
                "shot": s.id,
                "frame": reveal_frame,
                "timecode": fmt_tc(reveal_frame, fps),
                "detail": (
                    f"便签在主句闭环锚点({anchor_frame})+{delay_frames} 帧（{delay_frames / fps:.2f} s）才弹出，"
                    f"超过 1 拍上限（≤ {max_delay_frames} 帧，当前单拍约 {beat_f:.1f} 帧）"
                ),
                "suggest": hint_reveal,
            })

        if not dwell_ok:
            min_end_frame = reveal_frame + settle_f + int(math.ceil(req_sec * fps - 1e-9))
            up_f, up_k = suggest_upward_beat(min_end_frame, bars, strong, beats, fps=fps) if has_rhythm else (None, "")
            errors.append({
                "rule": "行动便签停留不足",
                "shot": s.id,
                "frame": s.end_frame,
                "timecode": fmt_tc(s.end_frame, fps),
                "detail": (
                    f"便签有效字数 {char_count} 字，按动态公式 {t_note_formula(str(char_count))} 需净停留 ≥ {req_sec:.2f} s，"
                    f"实际完全显现后仅 {net_sec:.2f} s（reveal={reveal_frame}，settle={settle_f}f，end={s.end_frame}）"
                ),
                "suggest": (
                    f"建议提前便签弹出或同章借拍拉长切镜至 {up_f}（{fmt_tc(up_f, fps)}，{up_k}）"
                    if up_f is not None else f"需至少延长 endFrame 至 {min_end_frame} 帧并向上吸附拍点"
                ),
            })

    # ── 5b. 单镜全屏综合阅读速率校验（≤ READ_RATE_MAX；豁免 combo 与短过渡句） ──
    checked_rate_shots = 0
    rate_hits = 0
    for s in ordered:
        if s.role == "combo" or s.combo_group or s.end_frame <= s.start_frame:
            continue
        vis_chars = extract_shot_visible_chars(s.meta)
        if vis_chars <= 0:
            continue
        shot_sec = (s.end_frame - s.start_frame) / fps
        if vis_chars <= READ_RATE_EXEMPT_CHARS and shot_sec >= READ_RATE_EXEMPT_MIN_SEC - 1e-6:
            continue
        checked_rate_shots += 1
        rate = vis_chars / shot_sec
        if rate <= READ_RATE_MAX + 1e-6:
            rate_hits += 1
        else:
            min_end = s.start_frame + int(math.ceil((vis_chars / READ_RATE_MAX) * fps - 1e-9))
            up_f, up_k = suggest_upward_beat(min_end, bars, strong, beats, fps=fps) if has_rhythm else (None, "")
            errors.append({
                "rule": "综合阅读速率超限",
                "shot": s.id,
                "frame": s.start_frame,
                "timecode": fmt_tc(s.start_frame, fps),
                "detail": (
                    f"全屏可见正文 {vis_chars} 字 / {shot_sec:.2f} s = {rate:.2f} 字/秒，超过硬底线 ≤ {READ_RATE_MAX:.2f} 字/秒"
                ),
                "suggest": (
                    f"删副标/拆镜，或向上吸附切镜延长至 {up_f}（{fmt_tc(up_f, fps)}，{up_k}）"
                    if up_f is not None else f"延长本镜至 ≥ {vis_chars / READ_RATE_MAX:.2f} s（endFrame ≥ {min_end}）或拆镜"
                ),
            })

    # ── 6. 同镜内 cue 单向视线动线回溯检测（支持 zone / layerOrder，全局盖章/离场豁免） ──
    checked_gaze_shots = 0
    gaze_flow_hits = 0
    for s in ordered:
        ranked_by_frame: dict[int, list[tuple[CueSpec, float, str]]] = {}
        for c in s.cues:
            rk = cue_layer_rank(c)
            if rk is None:
                continue
            ranked_by_frame.setdefault(c.frame, []).append((c, rk[0], rk[1]))
        if len(ranked_by_frame) < 2:
            continue
        checked_gaze_shots += 1
        shot_gaze_ok = True
        max_rank: float | None = None
        max_ref: tuple[int, str, str] | None = None
        for fr in sorted(ranked_by_frame.keys()):
            group = ranked_by_frame[fr]
            for c, rk_val, rk_lbl in group:
                if max_rank is not None and rk_val < max_rank and max_ref is not None:
                    rev_ov = (
                        find_override(c.creative_overrides, "reverse-strike")
                        or find_override(s.creative_overrides, "reverse-strike")
                    )
                    if rev_ov is not None:
                        used_overrides.add(id(rev_ov))
                        _record_creative(
                            s.id,
                            c.frame,
                            rev_ov,
                            f"已豁免同镜视线回溯检测（cue[{c.kind}] @ {rk_lbl} 叙事性反转回溯）",
                        )
                    else:
                        shot_gaze_ok = False
                        prev_fr, prev_kind, prev_lbl = max_ref
                        errors.append({
                            "rule": "视线动线回溯",
                            "shot": s.id,
                            "frame": c.frame,
                            "timecode": fmt_tc(c.frame, fps),
                            "detail": (
                                f"cue[{c.kind}] @ {c.frame}（{rk_lbl}）触发晚于更靠下层级 "
                                f"cue[{prev_kind}] @ {prev_fr}（{prev_lbl}），违反单向视线动线原则（下方新信息显现后禁止无叙事目的回溯上方已读区抢焦点）"
                            ),
                            "suggest": (
                                f"将 {c.kind} 提前至 {prev_fr} 帧之前完成当前层闭环，或调整为向下顺行层级；"
                                f"若系阶段 2 导演已拍板的叙事性反转否定/划除前文，请标注 creativeOverride: "
                                '{"type": "reverse-strike", "reason": "..."}（全局统一盖章/离场标注 zone="global"）'
                            ),
                        })
            for c, rk_val, rk_lbl in group:
                if max_rank is None or rk_val >= max_rank:
                    max_rank = rk_val
                    max_ref = (c.frame, c.kind, rk_lbl)
        if shot_gaze_ok:
            gaze_flow_hits += 1

    # ── 7. 同屏多句分步出字算法校验（按字数加权 + 双句首句前置停留 + 末句缓冲，parallel-beat / poster-sync 豁免） ──
    checked_stagger_shots = 0
    stagger_hits = 0
    for s in ordered:
        raw_lines = s.meta.get("lines")
        if not isinstance(raw_lines, list) or len(raw_lines) < 2:
            continue
        str_lines = [str(x) for x in raw_lines if isinstance(x, str)]
        if len(str_lines) < 2:
            continue
        stagger_mode = str(s.meta.get("staggerMode") or "").strip().lower()
        if stagger_mode == "single-phrase":
            continue
        if s.role in ("combo", "chapter", "freeze") and "lineFrames" not in s.meta and not stagger_mode:
            continue

        checked_stagger_shots += 1
        shot_stagger_ok = True
        counts = [max(1, count_readable_chars(x)) for x in str_lines]
        beat_f = _beat_period_at(beat_map, s.start_frame)
        rec_frames = compute_weighted_line_frames(s.start_frame, s.end_frame, str_lines, fps, beats)

        line_frames: list[int] | None = None
        if "lineFrames" in s.meta and isinstance(s.meta["lineFrames"], list):
            try:
                line_frames = [int(x) for x in s.meta["lineFrames"]]
            except (TypeError, ValueError):
                line_frames = None
            if line_frames is None or len(line_frames) != len(str_lines):
                shot_stagger_ok = False
                errors.append({
                    "rule": "多句出场帧数量不匹配",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": (
                        f"lines 共 {len(str_lines)} 句，但 lineFrames 数量为 "
                        f"{len(line_frames) if line_frames is not None else 0}"
                    ),
                    "suggest": f"按字数加权出字算法建议 lineFrames={rec_frames}",
                })
                continue
        else:
            rev_frames = sorted({c.frame for c in s.cues if is_line_reveal_cue(c) and c.frame > s.start_frame})
            if len(rev_frames) >= len(str_lines) - 1:
                line_frames = [s.start_frame] + rev_frames[:len(str_lines) - 1]

        # 7a-pre. 拒绝倒序 lineFrames（即使标了 poster-sync 也绝不放行倒序）
        if line_frames is not None and any(line_frames[k] < line_frames[k - 1] for k in range(1, len(line_frames))):
            shot_stagger_ok = False
            errors.append({
                "rule": "多句出场帧倒序",
                "shot": s.id,
                "frame": s.start_frame,
                "timecode": fmt_tc(s.start_frame, fps),
                "detail": f"lineFrames={line_frames} 存在倒序帧号（后句早于前句）",
                "suggest": f"按时间单调排列 lineFrames（参考 {rec_frames}；海报齐出请全填 [{s.start_frame}, ...]）",
            })
            continue

        # 7a. 禁止第 0 帧全部同时亮出（经导演批准的 poster-sync 豁免同帧齐出，但仍强检 7c 末句生理停留底线）
        poster_ov = find_override(s.creative_overrides, "poster-sync")
        is_non_increasing = (
            line_frames is None
            or any(line_frames[k] <= line_frames[k - 1] for k in range(1, len(line_frames)))
        )
        poster_sync_applied = False
        if is_non_increasing:
            if poster_ov is not None:
                poster_sync_applied = True
                used_overrides.add(id(poster_ov))
                _record_creative(
                    s.id,
                    s.start_frame,
                    poster_ov,
                    f"已豁免多句同帧齐出检测（海报齐出，共 {sum(counts)} 字；仍强检 T_last 生理停留）",
                )
                if sum(counts) > POSTER_SYNC_MAX_CHARS:
                    warnings.append({
                        "rule": "海报齐出字数偏多",
                        "shot": s.id,
                        "frame": s.start_frame,
                        "timecode": fmt_tc(s.start_frame, fps),
                        "detail": f"poster-sync 海报齐出合计 {sum(counts)} 字（建议 ≤ {POSTER_SYNC_MAX_CHARS} 字极短强对比双句）",
                        "suggest": f"精简文案至 ≤ {POSTER_SYNC_MAX_CHARS} 字或改回字数加权分步出字",
                    })
                if line_frames is None:
                    line_frames = [s.start_frame] * len(str_lines)
            else:
                shot_stagger_ok = False
                errors.append({
                    "rule": "多句同屏齐出",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": (
                        f"共 {len(str_lines)} 句同屏但未提供严格递增的分步出场帧（禁止第 0 帧全部同时亮出形成静态 PPT 感）"
                    ),
                    "suggest": (
                        f"按字数加权算法配置 lineFrames={rec_frames}（排比 ≤ 8 字可标 staggerMode=\"parallel-beat\"；"
                        '若系阶段 2 导演已拍板的极短海报瞬时齐出，标注 creativeOverride: {"type": "poster-sync", "reason": "..."}）'
                    ),
                })
                # 即使齐出报错，若总时长连末句生理底线都不满足也一并拦截
                t_last_req_pre = min_last_line_dwell_sec(counts[-1])
                t_last_actual_pre = (s.end_frame - s.start_frame) / fps
                if t_last_actual_pre < t_last_req_pre - 1e-6:
                    errors.append({
                        "rule": "末句停留不足",
                        "shot": s.id,
                        "frame": s.start_frame,
                        "timecode": fmt_tc(s.start_frame, fps),
                        "detail": (
                            f"末句有效字数 {counts[-1]} 字，按生理底线 T_last >= {t_last_formula(str(counts[-1]))} 需净停留 ≥ {t_last_req_pre:.2f} s，"
                            f"实际整镜仅 {t_last_actual_pre:.2f} s"
                        ),
                        "suggest": f"拉长本镜使净停留 ≥ {t_last_req_pre:.2f} s 并向上吸附拍点",
                    })
                continue

        # 7b. lineFrames[1:] 若未同步写在 cues 里，也核验其拍点吸附（拍点对齐永不豁免）
        if has_rhythm:
            cue_frame_set = {c.frame for c in s.cues}
            for line_idx, lf in enumerate(line_frames[1:], start=2):
                if lf in cue_frame_set or (poster_sync_applied and lf == s.start_frame):
                    continue
                nb = nearest_in(beats, lf)
                if nb is not None and abs(lf - nb) > tol:
                    shot_stagger_ok = False
                    errors.append({
                        "rule": "多句出字脱拍",
                        "shot": s.id,
                        "frame": lf,
                        "timecode": fmt_tc(lf, fps),
                        "detail": (
                            f"第 {line_idx} 句出场帧 lineFrames[{line_idx - 1}]={lf}（{fmt_tc(lf, fps)}）"
                            f"距最近拍点 {nb} 偏差 {lf - nb:+d} 帧（上限 ±{tol} 帧）"
                        ),
                        "suggest": f"吸附至最近拍点 {nb}（整体参考 lineFrames={rec_frames}）",
                    })

        # 7c. 锁死末句最低收尾净停留 T_last（min_last_line_dwell_sec；生理底线，任何 creativeOverride 均不可豁免）
        t_last_req = min_last_line_dwell_sec(counts[-1])
        t_last_actual = (s.end_frame - line_frames[-1]) / fps
        if t_last_actual < t_last_req - 1e-6:
            shot_stagger_ok = False
            min_end = line_frames[-1] + int(math.ceil(t_last_req * fps - 1e-9))
            up_f, up_k = suggest_upward_beat(min_end, bars, strong, beats, fps=fps) if has_rhythm else (None, "")
            errors.append({
                "rule": "末句停留不足",
                "shot": s.id,
                "frame": line_frames[-1],
                "timecode": fmt_tc(line_frames[-1], fps),
                "detail": (
                    f"末句有效字数 {counts[-1]} 字，按公式 T_last >= {t_last_formula(str(counts[-1]))} 需净停留 ≥ {t_last_req:.2f} s，"
                    f"实际仅 {t_last_actual:.2f} s（末句出场 {line_frames[-1]}，切镜 {s.end_frame}；生理底线不可豁免）"
                ),
                "suggest": (
                    f"提前末句出场至 rec={rec_frames}，或向上吸附切镜至 {up_f}（{fmt_tc(up_f, fps)}，{up_k}）"
                    if up_f is not None else f"提前末句出场至 rec={rec_frames} 或拉长本镜"
                ),
            })

        # 7d. 排比等拍豁免校验 vs 双句首句前置阅读间隔 vs 三句以上字数加权占比校验
        if poster_sync_applied:
            pass
        elif stagger_mode == "parallel-beat":
            over_lines = [(idx + 1, c) for idx, c in enumerate(counts) if c > PARALLEL_BEAT_MAX_CHARS]
            if over_lines:
                shot_stagger_ok = False
                over_desc = "、".join(f"第{i}句({c}字)" for i, c in over_lines)
                errors.append({
                    "rule": "排比等拍豁免超字数",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": (
                        f"标记 staggerMode=\"parallel-beat\"，但存在超过 8 字的句子：{over_desc}"
                        f"（仅单句 ≤ {PARALLEL_BEAT_MAX_CHARS} 字的排比短句/节奏连击可豁免等拍堆叠）"
                    ),
                    "suggest": f"移除 parallel-beat 豁免并改用字数加权出字 lineFrames={rec_frames}",
                })
        elif len(str_lines) == 2:
            gap_sec = (line_frames[1] - line_frames[0]) / fps
            min_first_sec = max(FIRST_LINE_FLOOR_SEC, counts[0] / FIRST_LINE_CHARS_PER_SEC)
            if gap_sec < min_first_sec - tol / fps - 1e-6:
                shot_stagger_ok = False
                min_line2 = line_frames[0] + int(math.ceil(min_first_sec * fps - 1e-9))
                up2 = snap_up(beats, min_line2) if has_rhythm else min_line2
                errors.append({
                    "rule": "双句首句停留过短",
                    "shot": s.id,
                    "frame": line_frames[1],
                    "timecode": fmt_tc(line_frames[1], fps),
                    "detail": (
                        f"第 1 句有效字数 {counts[0]} 字，需前置阅读间隔 ≥ {min_first_sec:.2f} s，"
                        f"但第 2 句在 +{line_frames[1] - line_frames[0]} 帧（{gap_sec:.2f} s）即抢出"
                    ),
                    "suggest": f"延后第 2 句出场至 {up2} 帧附近（或短排比 ≤ 8 字标注 parallel-beat）",
                })
        elif len(str_lines) >= 3:
            actual_span = line_frames[-1] - line_frames[0]
            prefix_counts = counts[:-1]
            prefix_total = float(sum(prefix_counts))
            intervals = [line_frames[k + 1] - line_frames[k] for k in range(len(str_lines) - 1)]
            max_dev = max(int(round(beat_f * 0.75)), int(round(0.4 * fps))) + tol
            max_err = max(
                abs(line_frames[k] - (line_frames[0] + actual_span * sum(prefix_counts[:k]) / prefix_total))
                for k in range(1, len(str_lines) - 1)
            )
            inverted = any(
                (
                    prefix_counts[a] >= prefix_counts[b] + 4
                    and prefix_counts[a] / prefix_counts[b] >= 1.5
                    and intervals[a] <= intervals[b]
                )
                for a in range(len(prefix_counts))
                for b in range(len(prefix_counts))
                if a != b
            )
            if max_err > max_dev or inverted:
                shot_stagger_ok = False
                errors.append({
                    "rule": "多句出字未按字数加权",
                    "shot": s.id,
                    "frame": line_frames[1],
                    "timecode": fmt_tc(line_frames[1], fps),
                    "detail": (
                        f"前 {len(prefix_counts)} 句有效字数={prefix_counts}，但相邻出场间隔={intervals} 帧"
                        f"（偏离按字数占比分配最大 {max_err:.1f} 帧，存在不看字数硬均分或长短倒挂）"
                    ),
                    "suggest": f"按字数加权出字算法建议 lineFrames={rec_frames}",
                })

        if shot_stagger_ok:
            stagger_hits += 1

    # ── 8. 检查未生效的残留 creativeOverride（仅 Warning，不阻断） ──
    for s in ordered:
        for ov in s.creative_overrides:
            if ov.kind in ("anti-drop", "reverse-strike", "poster-sync") and id(ov) not in used_overrides:
                warnings.append({
                    "rule": "未生效的创意豁免",
                    "shot": s.id,
                    "frame": s.start_frame,
                    "timecode": fmt_tc(s.start_frame, fps),
                    "detail": f"镜头 {s.id} 声明了 creativeOverride='{ov.kind}'，但当前分镜未触发该项豁免（可能是改稿残留）",
                    "suggest": "确认无须该豁免时清理掉，保持清单整洁",
                })
        for c in s.cues:
            for ov in c.creative_overrides:
                if ov.kind in ("anti-drop", "reverse-strike", "poster-sync") and id(ov) not in used_overrides:
                    warnings.append({
                        "rule": "未生效的创意豁免",
                        "shot": s.id,
                        "frame": c.frame,
                        "timecode": fmt_tc(c.frame, fps),
                        "detail": f"镜头 {s.id} cue[{c.kind}]@{c.frame} 声明了 creativeOverride='{ov.kind}'，但未实际触发该项豁免",
                        "suggest": "确认无须该豁免时清理掉，保持清单整洁",
                    })

    stats = {
        "totalShots": len(ordered),
        "hasRhythm": has_rhythm,
        "hasBars": has_bars,
        "baseTone": base_tone,
        "checkedCuts": checked_cuts,
        "exemptCuts": exempt_cuts,
        "comboSubCuts": combo_sub_cuts,
        "barHits": bar_hits,
        "strongHits": strong_hits,
        "beatHits": beat_hits,
        "barHitRate": (bar_hits / checked_cuts * 100.0) if checked_cuts else 100.0,
        "strongHitRate": (strong_hits / checked_cuts * 100.0) if checked_cuts else 100.0,
        "beatHitRate": (beat_hits / checked_cuts * 100.0) if checked_cuts else 100.0,
        "checkedCues": checked_cues,
        "cueHits": cue_hits,
        "cueHitRate": (cue_hits / checked_cues * 100.0) if checked_cues else 100.0,
        "checkedKeyRoles": checked_key_roles,
        "keyRoleBarHits": key_role_bar_hits,
        "freezeExemptSpans": freeze_exempt_spans,
        "uniqueLayouts": unique_layouts,
        "macroShiftCount": max(0, len(macro_frames) - 2),
        "changesTotal": len(change_rows),
        "changesCovered": sum(1 for r in change_rows if r["covered"]),
        "checkedActionNotes": checked_action_notes,
        "actionNoteHits": action_note_hits,
        "noteSettleFrames": settle_f,
        "checkedRateShots": checked_rate_shots,
        "rateHits": rate_hits,
        "checkedGazeShots": checked_gaze_shots,
        "gazeFlowHits": gaze_flow_hits,
        "checkedStaggerShots": checked_stagger_shots,
        "staggerHits": stagger_hits,
        "creativeOverrideCount": len(creative_infos),
    }
    return {
        "stats": stats,
        "changes": change_rows,
        "actionNotes": action_note_rows,
        "creativeInfos": creative_infos,
        "errors": errors,
        "warnings": warnings,
    }


# ----------------------------------------------------------------------------
# Markdown 报告输出
# ----------------------------------------------------------------------------

def render_report(manifest_path: str, beat_map: dict, res: dict, meta: dict, tol: int, max_macro_gap: float) -> str:
    st = res["stats"]
    L = [f"# 节拍对齐与构图质检报告：{os.path.basename(manifest_path)}", ""]
    L.append(
        f"帧率 {beat_map['fps']} fps ｜ 总长 {beat_map['totalFrames']} 帧"
        f"（{fmt_tc(beat_map['totalFrames'], beat_map['fps'])}）｜ 拍点容差 ±{tol} 帧 ｜ 宏观反差上限 {max_macro_gap:g} s"
    )
    if meta.get("inferred_layout"):
        L.append("")
        L.append("> 注意：当前输入为旧版 TS 文件（未显式声明 `layout` / `role` / `macroShift` / `bgTone`），脚本已按 `kind(align)` 代理构图原型、`chapter`/`boom`/`final_boom` 代理镜头角色进行审计；新合成请迁移至标准 `timeline_manifest.json`。")
    L.append("")
    L.append("## 1. 核心指标总览")
    L.append("")
    L.append("| 指标 | 结果 | 判定 |")
    L.append("|---|---|---|")
    if not st.get("hasRhythm", True):
        L.append("| 节拍与首拍对齐 | 不适用（BGM 无稳定节拍） | 跳过 |")
    else:
        L.append(f"| 小节首拍命中率（Beat 1） | {st['barHits']}/{st['checkedCuts']}（**{st['barHitRate']:.1f}%**） | 参考 |")
        L.append(f"| 强拍命中率（Beat 1 & 3） | {st['strongHits']}/{st['checkedCuts']}（**{st['strongHitRate']:.1f}%**） | 参考 |")
        cut_ok = st["beatHits"] == st["checkedCuts"] and not any(e["rule"] == "连续弱拍漂移" for e in res["errors"])
        L.append(f"| 切镜拍点命中率（±{tol} 帧） | {st['beatHits']}/{st['checkedCuts']}（**{st['beatHitRate']:.1f}%**；豁免 {st['exemptCuts']}、连击内切 {st['comboSubCuts']}） | {'通过' if cut_ok else '不通过'} |")
        key_ok = st["keyRoleBarHits"] == st["checkedKeyRoles"]
        L.append(f"| `chapter`/`impact` 首拍命中 | {st['keyRoleBarHits']}/{st['checkedKeyRoles']} | {'通过' if key_ok else '不通过'} |")
        cue_ok = st["cueHits"] == st["checkedCues"]
        L.append(f"| 镜内动效 cue 拍点命中率 | {st['cueHits']}/{st['checkedCues']}（**{st['cueHitRate']:.1f}%**） | {'通过' if cue_ok else '不通过'} |")
    chg_ok = st["changesCovered"] == st["changesTotal"] and not any(
        e["rule"] in ("重Drop切浅纸", "重Drop切平淡底") for e in res["errors"]
    )
    L.append(f"| 能量突变点 `changes[]` 覆盖 | {st['changesCovered']}/{st['changesTotal']} | {'通过' if chg_ok else '不通过'} |")
    L.append(f"| 构图原型种类 / 宏观反差次数 | {len(st['uniqueLayouts'])} 种 / {st['macroShiftCount']} 次 | {'通过' if not any(e['rule'] in ('相邻构图重复', '构图原型不足', '宏观反差缺失', '未登记构图原型') for e in res['errors']) else '不通过'} |")
    if st.get("checkedRateShots", 0) > 0:
        rate_ok = st["rateHits"] == st["checkedRateShots"]
        L.append(
            f"| 单镜综合阅读速率（≤ {READ_RATE_MAX} 字/秒） | {st['rateHits']}/{st['checkedRateShots']} | {'通过' if rate_ok else '不通过'} |"
        )
    if st.get("checkedActionNotes", 0) > 0:
        note_ok = st["actionNoteHits"] == st["checkedActionNotes"]
        L.append(
            f"| 行动便签/干货卡动态净停留 | {st['actionNoteHits']}/{st['checkedActionNotes']} "
            f"（`≥ max({DWELL_FLOOR_SEC}, {T_NOTE_BASE_SEC} + 字数/{DWELL_CHARS_PER_SEC}) s` 且 ≤ 1 拍弹出） | {'通过' if note_ok else '不通过'} |"
        )
    if st.get("checkedGazeShots", 0) > 0:
        gaze_ok = st["gazeFlowHits"] == st["checkedGazeShots"]
        L.append(
            f"| 同镜单向视线动线（无回溯） | {st['gazeFlowHits']}/{st['checkedGazeShots']} | {'通过' if gaze_ok else '不通过'} |"
        )
    if st.get("checkedStaggerShots", 0) > 0:
        stagger_ok = st["staggerHits"] == st["checkedStaggerShots"]
        L.append(
            f"| 同屏多句分步出字（字数加权+末句缓冲） | {st['staggerHits']}/{st['checkedStaggerShots']} | {'通过' if stagger_ok else '不通过'} |"
        )
    if st["freezeExemptSpans"] > 0:
        L.append(f"| `role=\"freeze\"` 定格死屏豁免 | 已自动豁免 {st['freezeExemptSpans']} 处高能段定格留白 | 豁免 |")
    if st.get("creativeOverrideCount", 0) > 0:
        L.append(f"| `[INFO · 已批准创意]` 豁免/定向验收 | 共 {st['creativeOverrideCount']} 项（仅限阶段 2 导演已拍板） | 提示 |")
    L.append("")

    sec_num = 2
    if res["changes"]:
        L.append(f"## {sec_num}. 能量突变点 `changes[]` 逐点核查")
        sec_num += 1
        L.append("")
        L.append("| 音轨 | 视频时间 / 帧 | 源曲位置 | 变化量 | 覆盖状态 | 对应事件 / 横跨镜头 |")
        L.append("|---|---|---|---|---|---|")
        for c in res["changes"]:
            row_ok = c.get("rowOk", c["covered"])
            if not c["covered"]:
                status_lbl = "报错"
                info = f"❌ 未覆盖（横跨 {c['straddle']}）"
            elif not c.get("dropToneOk", True):
                status_lbl = "报错（重Drop）"
                info = f"❌ {c['matched']}"
            else:
                status_lbl = "通过"
                info = c["matched"]
            L.append(
                f"| {c['track']} | {c['timecode']} / `{c['frame']}` | {c['sourceSec']:.2f} s | "
                f"{c['kind']} {c['deltaLu']:+.1f} LU | {status_lbl} | {info} |"
            )
        L.append("")

    if res.get("actionNotes"):
        L.append(f"## {sec_num}. 行动便签 / 干货卡动态净停留核查")
        sec_num += 1
        L.append("")
        L.append(
            f"公式：`净停留时长 ≥ {t_note_formula('有效字数')} s`（含 `{T_NOTE_BASE_SEC} s` 视线切换缓冲，扣除入场 settle `{st.get('noteSettleFrames', 4)}` 帧）；"
            f"弹出时机要求在主句出现后 1 拍内。"
        )
        L.append("")
        L.append("| 镜号 | 起止帧 / 时长 | 弹出时机 | 有效字数 | 公式下限 | 实际净停留 | 判定 |")
        L.append("|---|---|---|---|---|---|---|")
        fps = beat_map["fps"]
        for r in res["actionNotes"]:
            dur_s = (r["endFrame"] - r["startFrame"]) / fps
            delay_str = f"`+{r['delayFrames']}f`（≤ {r['maxDelayFrames']}f）"
            status_str = "通过" if r["ok"] else "❌ 报错"
            L.append(
                f"| `{r['shot']}` | `{r['startFrame']}–{r['endFrame']}`（{dur_s:.2f} s） | "
                f"{delay_str} | {r['chars']} 字 | ≥ {r['reqSec']:.2f} s | **{r['netSec']:.2f} s** | {status_str} |"
            )
        L.append("")

    if res.get("creativeInfos"):
        L.append(f"## {sec_num}. 已批准创意与豁免清单（`[INFO · 已批准创意]` · {len(res['creativeInfos'])} 项）")
        sec_num += 1
        L.append("")
        for ci in res["creativeInfos"]:
            L.append(
                f"- {ci['tag']} `{ci['shot']}` @ {ci['timecode']} / `{ci['frame']}` "
                f"[`{ci['type']}`] — {ci['effect']}｜导演拍板说明：{ci['reason']}"
            )
        L.append("")

    if res["errors"]:
        L.append(f"## {sec_num}. 红线错误（{len(res['errors'])} 项，必须修复）")
        sec_num += 1
        L.append("")
        L.append("| 规则 | 镜号 | 时间 / 帧 | 问题描述 | 修改建议 |")
        L.append("|---|---|---|---|---|")
        for e in res["errors"]:
            L.append(f"| {e['rule']} | `{e['shot']}` | {e['timecode']} / `{e['frame']}` | {e['detail']} | {e['suggest']} |")
        L.append("")

    if res["warnings"]:
        L.append(f"## {sec_num}. 警告（{len(res['warnings'])} 项，建议优化）")
        sec_num += 1
        L.append("")
        L.append("| 规则 | 镜号 | 区间 / 帧 | 说明 | 建议 |")
        L.append("|---|---|---|---|---|")
        for w in res["warnings"]:
            L.append(f"| {w['rule']} | `{w['shot']}` | {w['timecode']} / `{w['frame']}` | {w['detail']} | {w['suggest']} |")
        L.append("")

    if not res["errors"] and not res["warnings"]:
        L.append("全部红线与警告项均通过。")
    elif not res["errors"]:
        L.append(f"全部红线通过（存在 {len(res['warnings'])} 项建议优化警告）。")
    else:
        L.append(f"未通过：共 {len(res['errors'])} 项红线错误、{len(res['warnings'])} 项警告。")
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------
# 自检（用已知答案的合成探针与清单验算全部 5 项能力）
# ----------------------------------------------------------------------------

def selftest() -> int:
    fps = 30
    # 构造双曲 probe：A 120 BPM（1拍=15帧，1小节=60帧），B 100 BPM（1拍=18帧，1小节=72帧）
    probe = {
        "tracks": [
            {
                "file": "A.mp3",
                "duration": 20.0,
                "rhythm": {
                    "bpm": 120.0,
                    "beat_period": 0.5,
                    "bar_period": 2.0,
                    "beats": [round(i * 0.5, 3) for i in range(40)],
                    "bars": [round(i * 2.0, 3) for i in range(10)],
                },
                "changes": [{"t": 6.0, "snap": 6.0, "delta": 5.5, "snap_kind": "小节首拍"}],
                "breaths": [],
                "energy": [
                    {"t0": 0.0, "t1": 6.0, "label": "低", "groove_label": "疏", "delta": -4.0},
                    {"t0": 6.0, "t1": 20.0, "label": "高", "groove_label": "密", "delta": 2.0},
                ],
            },
            {
                "file": "B.mp3",
                "duration": 60.0,
                "rhythm": {
                    "bpm": 100.0,
                    "beat_period": 0.6,
                    "bar_period": 2.4,
                    "beats": [round(i * 0.6, 3) for i in range(100)],
                    "bars": [round(i * 2.4, 3) for i in range(25)],
                },
                "changes": [{"t": 12.0, "snap": 12.0, "delta": 4.2, "snap_kind": "小节首拍"}],
                "breaths": [],
                "energy": [
                    {"t0": 0.0, "t1": 60.0, "label": "中", "groove_label": "密", "delta": 1.0},
                ],
            },
        ]
    }
    tracks = [
        TrackPlacement("A", 0, start_frame=0, trim_before=0, duration_in_frames=315),
        TrackPlacement("B", 1, start_frame=300, trim_before=0, duration_in_frames=1620),
    ]
    bmap = build_beat_map(probe, tracks, fps)
    results = []

    def check(name: str, ok: bool, detail: str):
        results.append(ok)
        print(f"{'✓' if ok else '✗'} {name}：{detail}")

    # 1. 双曲映射检查：A change 6.0s -> 180f；B change 12.0s -> 300+360=660f
    ch_frames = [c["frame"] for c in bmap["changes"]]
    check("双曲拍点与能量点映射", ch_frames == [180, 660] and 300 in bmap["bars"] and 372 in bmap["bars"],
          f"changes={ch_frames}，B 前两小节首拍含 300/372")

    # 2. 向上吸附、行动便签动态公式与多句加权出字算法检查
    up_f, up_k = suggest_upward_beat(160, bmap["bars"], bmap["strongBeats"], bmap["beats"])
    check("阅读时长向上吸附", up_f == 180 and up_k == "小节首拍", f"min=160 → {up_f}（{up_k}）")
    check("行动便签动态净停留公式",
          abs(min_action_note_dwell_sec(2) - 1.2) < 1e-6 and abs(min_action_note_dwell_sec(12) - 3.0) < 1e-6,
          f"2字→{min_action_note_dwell_sec(2):.2f}s，12字→{min_action_note_dwell_sec(12):.2f}s")
    sample_lines = ["如果你把所有逃避的借口全部堵死", "行动就会变快", "结果替你说话"]
    w_frames = compute_weighted_line_frames(0, 150, sample_lines, fps, bmap["beats"])
    check("多句按字数加权出字算法（含末句 T_last 锁死）",
          len(w_frames) == 3 and w_frames[0] == 0 and (w_frames[1] - w_frames[0]) > (w_frames[2] - w_frames[1])
          and (150 - w_frames[2]) / fps >= min_last_line_dwell_sec(6) - 1e-6,
          f"15/6/6字 → lineFrames={w_frames}（间隔 {w_frames[1]-w_frames[0]}f vs {w_frames[2]-w_frames[1]}f，末句 {(150-w_frames[2])/fps:.2f}s）")

    # 3. 完美合规清单应零报错零警告（含 chapter/impact 落首拍、行动便签动态净停留、单向视线动线、多句加权/排比出字、freeze 豁免）
    s09_lines = ["如果你把所有逃避的借口全部堵死", "行动就会变快", "结果替你说话"]
    s09_line_frames = compute_weighted_line_frames(660, 1200, s09_lines, fps, bmap["beats"])
    good_shots = [
        ShotItem("S01", 0, 120, "fullbleed_giant", role="chapter", bg_tone="dark", cues=[CueSpec(60, "reveal")]),
        ShotItem("S02", 120, 150, "split_contrast", role="body", bg_tone="dark"),
        ShotItem("S03", 150, 240, "inverted_flash", role="impact", bg_tone="crimson", macro_shift=True,
                 cues=[CueSpec(180, "impact")]),  # 切镜在 Beat 3，但主爆发 cue 落 Bar 4=180 且覆盖 A change=180
        ShotItem("S04", 240, 300, "annotated_draft", role="body", bg_tone="dark"),
        ShotItem("S05", 300, 372, "geo_metaphor", role="chapter", bg_tone="dark"),
        ShotItem("S06", 372, 444, "fullbleed_giant", role="body", bg_tone="dark",
                 cues=[CueSpec(390, "line_2", zone="mid"), CueSpec(408, "line_3", zone="bottom")],
                 meta={
                     "staggerMode": "parallel-beat",
                     "lines": ["别解释", "别抱怨", "拿结果"],
                     "lineFrames": [372, 390, 408],
                 }),  # 排比短句 ≤ 8 字等拍快叠豁免 + 单向 mid→bottom + 末句 1.20s ≥ 1.20s
        ShotItem("S07", 444, 516, "split_contrast", role="body", bg_tone="dark"),
        ShotItem("S08", 516, 660, "annotated_draft", role="body", bg_tone="dark",
                 cues=[
                     CueSpec(516, "highlight", zone="top"),
                     CueSpec(534, "note_snap", zone="bottom"),
                     CueSpec(588, "final_stamp", zone="global", global_scope=True),
                 ],
                 meta={"actionNote": {"badge": "行动便签", "lines": ["每周复盘一次，砍掉无效动作"]}}),  # top→bottom→global 放行 + 1拍弹出 + 净停留 4.07s
        ShotItem("S09", 660, 1200, "inverted_flash", role="impact", bg_tone="crimson", macro_shift=True,
                 cues=[CueSpec(732 + k * 72, "step", layer_order=float(k + 1)) for k in range(7)],
                 meta={"lines": s09_lines, "lineFrames": s09_line_frames}),  # layerOrder 单调递增 + 字数加权 3 句出字
        ShotItem("S10", 1200, 1920, "geo_metaphor", role="freeze", bg_tone="dark"),  # 跨 10 小节高能段，role=freeze 自动豁免死屏警告
    ]
    res_good = audit_manifest(bmap, good_shots, tol=2, max_macro_gap=45.0)
    check("合规清单全通过（含单向视线动线、多句加权/排比出字、行动便签与 freeze 豁免）",
          len(res_good["errors"]) == 0 and len(res_good["warnings"]) == 0
          and res_good["stats"]["freezeExemptSpans"] == 1
          and res_good["stats"]["actionNoteHits"] == 1 and res_good["stats"]["checkedActionNotes"] == 1
          and res_good["stats"]["gazeFlowHits"] == 3 and res_good["stats"]["checkedGazeShots"] == 3
          and res_good["stats"]["staggerHits"] == 2 and res_good["stats"]["checkedStaggerShots"] == 2,
          f"errors={len(res_good['errors'])}, warnings={len(res_good['warnings'])}, "
          f"notes={res_good['stats']['actionNoteHits']}/{res_good['stats']['checkedActionNotes']}, "
          f"gaze={res_good['stats']['gazeFlowHits']}/{res_good['stats']['checkedGazeShots']}, "
          f"stagger={res_good['stats']['staggerHits']}/{res_good['stats']['checkedStaggerShots']}, "
          f"freezeExempt={res_good['stats']['freezeExemptSpans']}")

    # 4. 故意埋入 9 类既有缺陷
    bad_shots = [
        ShotItem("B01", 0, 125, "card_a", role="body", bg_tone="dark",
                 cues=[CueSpec(60, "note_snap")],
                 meta={"actionNote": {"lines": ["只做一件事"]}}),                                 # 便签出场过晚 (+60f > 20f)
        ShotItem("B02", 125, 180, "card_b", role="body", bg_tone="dark",
                 meta={"actionNote": {"lines": ["把最重要的事拆成今晚可做的第一步"]}}),             # 切镜脱拍 + 便签停留不足 (1.70s < 3.80s)
        ShotItem("B03", 180, 270, "card_b", role="body", bg_tone="dark", cues=[CueSpec(190, "reveal")]),  # 相邻重复 + cue脱拍
        ShotItem("B04", 270, 318, "card_c", role="chapter", bg_tone="dark"),                          # Beat 3 chapter 未落首拍
        ShotItem("B05", 318, 354, "card_d", role="body", bg_tone="dark"),                             # 弱拍 1 (B Beat 2: 300+18=318)
        ShotItem("B06", 354, 390, "card_e", role="body", bg_tone="dark"),                             # 弱拍 2 (B Beat 4: 300+54=354) → 连续2镜弱拍红线报错！
        ShotItem("B07", 390, 408, "combo_card", role="combo", bg_tone="dark", combo_group="g1"),      # comboGroup 弱拍不报连续弱拍
        ShotItem("B08", 408, 444, "combo_card", role="combo", bg_tone="dark", combo_group="g1"),      # 同 comboGroup 不报相邻重复
        ShotItem("B09", 444, 1920, "card_f", role="body", bg_tone="dark"),                            # 漏掉 change 660 + 高能死屏 + >45s 无宏观反差
    ]
    res_bad = audit_manifest(bmap, bad_shots, tol=2, max_macro_gap=45.0)
    err_rules = [e["rule"] for e in res_bad["errors"]]
    warn_rules = [w["rule"] for w in res_bad["warnings"]]
    check("抓出切镜脱拍", "切镜脱拍" in err_rules, f"rules={err_rules}")
    check("抓出镜内动效脱拍", "镜内动效脱拍" in err_rules, f"rules={err_rules}")
    check("抓出 chapter/impact 未落首拍", "重要镜头未落首拍" in err_rules, f"rules={err_rules}")
    check("抓出非 comboGroup 连续 ≥ 2 镜弱拍红线报错",
          sum(1 for e in res_bad["errors"] if e["rule"] == "连续弱拍漂移") == 1,
          f"连续弱拍红线数={sum(1 for e in res_bad['errors'] if e['rule'] == '连续弱拍漂移')}")
    check("抓出漏掉能量突变点", "漏掉能量突变点" in err_rules, f"rules={err_rules}")
    check("抓出相邻构图重复且放行 comboGroup",
          sum(1 for e in res_bad["errors"] if e["rule"] == "相邻构图重复") == 1,
          f"相邻重复数={sum(1 for e in res_bad['errors'] if e['rule'] == '相邻构图重复')}")
    check("抓出 >45s 宏观反差缺失", "宏观反差缺失" in err_rules, f"rules={err_rules}")
    check("抓出行动便签出场过晚（> 1 拍）", "行动便签出场过晚" in err_rules, f"rules={err_rules}")
    check("抓出行动便签动态净停留不足", "行动便签停留不足" in err_rules, f"rules={err_rules}")
    check("抓出高能段死屏警告（非 freeze 仍报）", "高能段死屏风险" in warn_rules, f"warnings={warn_rules}")

    # 4b. 专项测试：单向视线动线回溯（zone & layerOrder）+ 同屏多句分步出字 4 类违规
    flow_stagger_bad = [
        ShotItem("G01", 0, 180, "lay_a", role="body", bg_tone="dark",
                 cues=[CueSpec(30, "note_snap", zone="bottom"), CueSpec(60, "circle", zone="top")]),  # zone 回溯 bottom→top
        ShotItem("G02", 180, 300, "lay_b", role="impact", bg_tone="light", macro_shift=True,
                 cues=[CueSpec(180, "impact", layer_order=2), CueSpec(210, "underline", layer_order=1)]),  # layerOrder 回溯 2→1
        ShotItem("G03", 300, 444, "lay_c", role="body", bg_tone="dark",
                 meta={"lines": ["第一句没有任何分步出场帧", "第二句在第零帧一起亮出"]}),  # 多句同屏齐出
        ShotItem("G04", 444, 588, "lay_d", role="body", bg_tone="dark",
                 meta={"lines": ["前一句正常展示", "最后一句六字结论"], "lineFrames": [444, 570]}),  # 末句仅 0.60s < 1.70s
        ShotItem("G05", 588, 732, "lay_e", role="body", bg_tone="dark",
                 cues=[CueSpec(660, "impact")],
                 meta={"lines": ["如果你把所有逃避的借口全部堵死", "行动变快", "结果说话"],
                       "lineFrames": [588, 624, 660]}),  # 15字 vs 4字却硬均分 36f/36f
        ShotItem("G06", 732, 1920, "lay_f", role="body", bg_tone="light", macro_shift=True,
                 meta={"staggerMode": "parallel-beat",
                       "lines": ["这句远远超过八个字不能豁免等拍", "短句二", "短句三"],
                       "lineFrames": [732, 750, 768]}),  # parallel-beat 超 8 字
    ]
    res_fs = audit_manifest(bmap, flow_stagger_bad, tol=2, max_macro_gap=45.0)
    fs_rules = [e["rule"] for e in res_fs["errors"]]
    check("抓出同镜 cue 视线动线回溯（zone 与 layerOrder）",
          sum(1 for r in fs_rules if r == "视线动线回溯") == 2,
          f"视线回溯拦截数={sum(1 for r in fs_rules if r == '视线动线回溯')}，rules={fs_rules}")
    check("抓出多句同屏齐出（第 0 帧全亮）", "多句同屏齐出" in fs_rules, f"rules={fs_rules}")
    check("抓出多句末句停留不足（T_last）", "末句停留不足" in fs_rules, f"rules={fs_rules}")
    check("抓出多句出字未按字数加权（硬均分/倒挂）", "多句出字未按字数加权" in fs_rules, f"rules={fs_rules}")
    check("抓出排比等拍豁免超字数（> 8 字）", "排比等拍豁免超字数" in fs_rules, f"rules={fs_rules}")

    # 5. TS 导出与 timeline_manifest.json 往返验证
    with tempfile.TemporaryDirectory() as d:
        ts_path = os.path.join(d, "beatTimeline.ts")
        emit_ts_beat_timeline(bmap, ts_path)
        with open(ts_path, "r", encoding="utf-8") as fh:
            txt = fh.read()
        check("导出 beatTimeline.ts（含加权出字 helper）",
              "BAR_FRAMES" in txt and "snapUpToBeat" in txt and "computeWeightedLineFrames" in txt,
              "包含 BAR_FRAMES、snapUpToBeat 与 computeWeightedLineFrames")

        mf_path = os.path.join(d, "timeline_manifest.json")
        mf_data = {
            "fps": 30,
            "totalFrames": 1920,
            "tracks": [
                {"id": "A", "trackIndex": 0, "from": 0, "trimBefore": 0, "durationInFrames": 315},
                {"id": "B", "trackIndex": 1, "from": 300, "trimBefore": 0, "durationInFrames": 1620},
            ],
            "shots": [
                {
                    "id": s.id,
                    "startFrame": s.start_frame,
                    "endFrame": s.end_frame,
                    "layout": s.layout,
                    "role": s.role,
                    "bgTone": s.bg_tone,
                    "macroShift": s.macro_shift,
                    "cues": [
                        {
                            "frame": c.frame,
                            "kind": c.kind,
                            **({"zone": c.zone} if c.zone is not None else {}),
                            **({"layerOrder": c.layer_order} if c.layer_order is not None else {}),
                            **({"scope": "global"} if c.global_scope else {}),
                        }
                        for c in s.cues
                    ],
                    **({"actionNote": s.meta["actionNote"]} if "actionNote" in s.meta else {}),
                    **({"lines": s.meta["lines"]} if "lines" in s.meta else {}),
                    **({"lineFrames": s.meta["lineFrames"]} if "lineFrames" in s.meta else {}),
                    **({"staggerMode": s.meta["staggerMode"]} if "staggerMode" in s.meta else {}),
                }
                for s in good_shots
            ],
        }
        with open(mf_path, "w", encoding="utf-8") as fh:
            json.dump(mf_data, fh, ensure_ascii=False, indent=2)
        ld_shots, ld_tracks, _ = load_manifest(mf_path)
        res_mf = audit_manifest(build_beat_map(probe, ld_tracks, 30), ld_shots, tol=2, max_macro_gap=45.0)
        check("Manifest-First JSON 解析与复检（含 role、actionNote、zone/layerOrder 与 stagger）",
              len(ld_shots) == len(good_shots) and ld_shots[-1].role == "freeze"
              and res_mf["stats"]["actionNoteHits"] == 1
              and res_mf["stats"]["gazeFlowHits"] == 3
              and res_mf["stats"]["staggerHits"] == 2
              and len(res_mf["errors"]) == 0 and len(res_mf["warnings"]) == 0,
              f"shots={len(ld_shots)}, lastRole={ld_shots[-1].role}, "
              f"notes={res_mf['stats']['actionNoteHits']}/{res_mf['stats']['checkedActionNotes']}, "
              f"gaze={res_mf['stats']['gazeFlowHits']}/{res_mf['stats']['checkedGazeShots']}, "
              f"stagger={res_mf['stats']['staggerHits']}/{res_mf['stats']['checkedStaggerShots']}, "
              f"errors={len(res_mf['errors'])}, warnings={len(res_mf['warnings'])}")

        # 6. v2.3 creativeOverride 白名单豁免与绝对底线专项自检
        # 6a. 未标注 creativeOverride 的视线回溯 / 重 Drop 切浅纸 / 多句齐出 -> 必须全部报错
        unapproved_shots = [
            ShotItem("V01", 0, 180, "annotated_draft", role="chapter", bg_tone="dark",
                     cues=[CueSpec(30, "line_2", zone="bottom"), CueSpec(60, "reverse_slash", zone="top")]),
            ShotItem("V02", 180, 300, "void_spotlight", role="impact", bg_tone="paper", macro_shift=True,
                     cues=[CueSpec(180, "impact")]),  # 重 Drop (+5.5 LU @ 180) 切入浅纸/低密度屏且无 anti-drop
            ShotItem("V03", 300, 660, "fullbleed_giant", role="body", bg_tone="dark",
                     cues=[CueSpec(372, "step"), CueSpec(444, "step"), CueSpec(516, "step"), CueSpec(588, "step")],
                     meta={"lines": ["先做完", "再变好"]}),  # 多句齐出且无 poster-sync
            ShotItem("V04", 660, 1920, "geo_metaphor", role="freeze", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(660, "impact")]),
        ]
        res_unapp = audit_manifest(bmap, unapproved_shots, tol=2, max_macro_gap=45.0)
        unapp_rules = [e["rule"] for e in res_unapp["errors"]]
        check("v2.3 未标注 creativeOverride 拦截视线回溯 / 重 Drop 切浅纸 / 多句齐出",
              "视线动线回溯" in unapp_rules and "重Drop切浅纸" in unapp_rules and "多句同屏齐出" in unapp_rules,
              f"rules={unapp_rules}")

        # 6b. 正确标注 creativeOverride（含 reason，经 JSON 往返解析）-> 放行并输出 [INFO · 已批准创意]
        ov_mf_path = os.path.join(d, "override_manifest.json")
        ov_mf_data = {
            "fps": 30,
            "totalFrames": 1920,
            "tracks": [
                {"id": "A", "trackIndex": 0, "from": 0, "trimBefore": 0, "durationInFrames": 315},
                {"id": "B", "trackIndex": 1, "from": 300, "trimBefore": 0, "durationInFrames": 1620},
            ],
            "shots": [
                {
                    "id": "V01",
                    "startFrame": 0,
                    "endFrame": 180,
                    "layout": "annotated_draft",
                    "role": "chapter",
                    "bgTone": "dark",
                    "macroShift": False,
                    "cues": [
                        {"frame": 30, "kind": "line_2", "zone": "bottom"},
                        {
                            "frame": 60,
                            "kind": "reverse_slash",
                            "zone": "top",
                            "creativeOverride": {
                                "type": "reverse-strike",
                                "reason": "阶段 2 导演已拍板：下半屏出真相后粗红叉斜劈上半屏旧观念",
                            },
                        },
                    ],
                },
                {
                    "id": "V02",
                    "startFrame": 180,
                    "endFrame": 300,
                    "layout": "void_spotlight",
                    "role": "impact",
                    "bgTone": "paper",
                    "macroShift": True,
                    "creativeOverride": {
                        "type": "anti-drop",
                        "reason": "阶段 2 导演已拍板：风暴眼极简留白反差爆点",
                    },
                    "cues": [
                        {"frame": 180, "kind": "impact"},
                        {"frame": 240, "kind": "step"},
                    ],
                },
                {
                    "id": "V03",
                    "startFrame": 300,
                    "endFrame": 660,
                    "layout": "fullbleed_giant",
                    "role": "body",
                    "bgTone": "dark",
                    "macroShift": False,
                    "creativeOverride": [
                        {"type": "poster-sync", "reason": "阶段 2 导演已拍板：6字极短强对比海报齐出"},
                        {"type": "custom-motion", "reason": "阶段 2 导演已拍板：纸缝裁切叠加红杠错位"},
                    ],
                    "cues": [
                        {"frame": 372, "kind": "step"},
                        {"frame": 444, "kind": "step"},
                        {"frame": 516, "kind": "step"},
                        {"frame": 588, "kind": "step"},
                    ],
                    "lines": ["先做完", "再变好"],
                },
                {
                    "id": "V04",
                    "startFrame": 660,
                    "endFrame": 1920,
                    "layout": "geo_metaphor",
                    "role": "freeze",
                    "bgTone": "crimson",
                    "macroShift": True,
                    "creativeOverride": {
                        "type": "custom-visual",
                        "reason": "阶段 2 导演已拍板：大留白高对比终极定格",
                    },
                    "cues": [{"frame": 660, "kind": "impact"}],
                },
            ],
        }
        with open(ov_mf_path, "w", encoding="utf-8") as fh:
            json.dump(ov_mf_data, fh, ensure_ascii=False, indent=2)
        ov_shots, ov_tracks, ov_meta = load_manifest(ov_mf_path)
        ov_bmap = build_beat_map(probe, ov_tracks, 30)
        res_ov = audit_manifest(ov_bmap, ov_shots, tol=2, max_macro_gap=45.0)
        ov_report = render_report(ov_mf_path, ov_bmap, res_ov, ov_meta, tol=2, max_macro_gap=45.0)
        ov_types = {ci["type"] for ci in res_ov["creativeInfos"]}
        check("v2.3 正确标注 creativeOverride（含 reason）全部放行并回显 [INFO · 已批准创意]",
              len(res_ov["errors"]) == 0 and len(res_ov["warnings"]) == 0
              and "[INFO · 已批准创意]" in ov_report
              and ov_types == VALID_CREATIVE_OVERRIDES,
              f"errors={len(res_ov['errors'])}, warnings={len(res_ov['warnings'])}, "
              f"creativeInfos={len(res_ov['creativeInfos'])}, types={sorted(ov_types)}")
        for ci in res_ov["creativeInfos"]:
            print(f"    {ci['tag']} {ci['shot']}@{ci['frame']} [{ci['type']}] {ci['effect']}（{ci['reason']}）")

        # 6b-extra. 简写字符串形式（无 reason）兼容解析且发出补填 reason 提示警告
        shorthand_ovs = parse_creative_overrides("anti-drop", "测试简写")
        shorthand_shots = [
            ShotItem("SH01", 0, 180, "annotated_draft", role="chapter", bg_tone="dark", cues=[CueSpec(60, "step")]),
            ShotItem("SH02", 180, 300, "void_spotlight", role="impact", bg_tone="paper", macro_shift=True,
                     creative_overrides=shorthand_ovs, cues=[CueSpec(180, "impact"), CueSpec(240, "step")]),
            ShotItem("SH03", 300, 660, "fullbleed_giant", role="body", bg_tone="dark",
                     cues=[CueSpec(372, "step"), CueSpec(444, "step"), CueSpec(516, "step"), CueSpec(588, "step")]),
            ShotItem("SH04", 660, 1920, "geo_metaphor", role="freeze", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(660, "impact")]),
        ]
        res_sh = audit_manifest(bmap, shorthand_shots, tol=2, max_macro_gap=45.0)
        sh_warn_rules = [w["rule"] for w in res_sh["warnings"]]
        check("v2.3 兼容简写字符串枚举并提示补填 reason",
              len(res_sh["errors"]) == 0 and "创意豁免缺少拍板说明" in sh_warn_rules,
              f"errors={len(res_sh['errors'])}, warnings={sh_warn_rules}")

        # 6c. 试图用 creativeOverride 绕过便签 T_note、末句 T_last 生理底线与切镜脱拍 -> 依然必须报错
        bypass_floor_shots = [
            ShotItem("X01", 0, 90, "annotated_draft", role="chapter", bg_tone="dark",
                     cues=[CueSpec(15, "note_snap")],
                     creative_overrides=[
                         CreativeOverrideSpec("custom-visual", "试图绕过便签停留"),
                         CreativeOverrideSpec("poster-sync", "试图绕过便签停留"),
                     ],
                     meta={"actionNote": {"lines": ["把最重要的事拆成今晚可做的第一步"]}}),  # 16字需 3.80s，实际 2.37s
            ShotItem("X02", 90, 150, "fullbleed_giant", role="body", bg_tone="dark",
                     creative_overrides=[CreativeOverrideSpec("poster-sync", "试图绕过末句停留")],
                     meta={"lines": ["先干", "最后一句九个字的结论"]}),  # 末句9字需 2.30s，实际 2.00s
            ShotItem("X03", 155, 300, "dualtone_split", role="body", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(180, "impact")],
                     creative_overrides=[CreativeOverrideSpec("custom-motion", "试图绕过切镜脱拍")]),  # 155 脱拍 +5f
            ShotItem("X04", 300, 1920, "geo_metaphor", role="freeze", bg_tone="dark",
                     cues=[CueSpec(660, "impact")]),
        ]
        res_bf = audit_manifest(bmap, bypass_floor_shots, tol=2, max_macro_gap=45.0)
        bf_rules = [e["rule"] for e in res_bf["errors"]]
        check("v2.3 试图用 creativeOverride 绕过 T_note / T_last 生理底线与脱拍 -> 依然强拦",
              "行动便签停留不足" in bf_rules and "末句停留不足" in bf_rules and "切镜脱拍" in bf_rules,
              f"rules={bf_rules}")

        # 7. Batch-1 专项回归：结构完整性、changes 覆盖与 baseTone、macro 组合 cue、2 句/语速、便签闭环锚点、60fps、rhythm=null、残留 override Warning
        # 7a. 结构完整性（重叠、断档、cue 越界、totalFrames 不一致、未登记 prototypes）
        struct_bad = [
            ShotItem("ST01", 0, 120, "lay_a", role="chapter", bg_tone="dark", cues=[CueSpec(150, "step")]),  # cue 越界
            ShotItem("ST02", 105, 180, "lay_b", role="body", bg_tone="dark"),                               # 重叠
            ShotItem("ST03", 240, 300, "typo_lay", role="body", bg_tone="crimson", macro_shift=True),       # 断档 + 未登记原型
        ]
        res_st = audit_manifest(bmap, struct_bad, tol=2, max_macro_gap=45.0,
                                meta={"totalFrames": 360, "prototypes": ["lay_a", "lay_b"]})
        st_rules = [e["rule"] for e in res_st["errors"]]
        check("Manifest 结构完整性（越界/重叠/断档/总帧数/未登记原型）",
              all(r in st_rules for r in ("cue 帧号越界", "镜头时间轴重叠", "镜头时间轴断档", "总帧数不一致", "未登记构图原型")),
              f"rules={st_rules}")

        # 7b. changes 轻 cue 不算覆盖 + 镜内 bg_invert+impact 免误杀 + 报表总览/明细在重Drop切浅纸时一致
        drop_cases = [
            ShotItem("D01", 0, 240, "lay_a", role="chapter", bg_tone="paper",
                     cues=[CueSpec(180, "underline")]),  # 轻 cue underline 不可覆盖 change@180
            ShotItem("D02", 240, 1920, "lay_b", role="freeze", bg_tone="paper",
                     cues=[CueSpec(660, "bg_invert+impact")]),  # 镜内 bg_invert+impact 覆盖 change@660 且不误报重Drop切浅纸
        ]
        res_dc = audit_manifest(bmap, drop_cases, tol=2, max_macro_gap=45.0)
        dc_rules = [e["rule"] for e in res_dc["errors"]]
        check("changes 轻 cue 不可覆盖 & 镜内 bg_invert+impact 免误杀重Drop切浅纸",
              "漏掉能量突变点" in dc_rules
              and sum(1 for e in res_dc["errors"] if e["rule"] == "重Drop切浅纸") == 1
              and [r["rowOk"] for r in res_dc["changes"]] == [False, True],
              f"rules={dc_rules}, rowOk={[r['rowOk'] for r in res_dc['changes']]}")

        # 验证已覆盖但重Drop切浅纸时，明细表与总览表同步标报错
        drop_tbl_shots = [
            ShotItem("DT01", 0, 180, "lay_a", role="chapter", bg_tone="dark"),
            ShotItem("DT02", 180, 660, "lay_b", role="impact", bg_tone="paper", macro_shift=True,
                     cues=[CueSpec(300, "step"), CueSpec(444, "step"), CueSpec(588, "step")]),  # 切镜覆盖 180 但切入 paper
            ShotItem("DT03", 660, 1920, "lay_c", role="freeze", bg_tone="crimson", macro_shift=True),
        ]
        res_dt = audit_manifest(bmap, drop_tbl_shots, tol=2, max_macro_gap=45.0)
        dt_rep = render_report("dt.json", bmap, res_dt, {}, tol=2, max_macro_gap=45.0)
        check("重Drop切浅纸时总览表与逐点明细表判定一致",
              "报错（重Drop）" in dt_rep and "| 能量突变点 `changes[]` 覆盖 | 2/2 | 不通过 |" in dt_rep,
              "总览表标不通过，明细表同步标 报错（重Drop）")

        # 7e. 60 fps 按秒换算阈值校验（note_settle_frames=8, maxBarWait=72）
        bmap60 = build_beat_map(probe, [
            TrackPlacement("A", 0, 0, 0, 630),
            TrackPlacement("B", 1, 600, 0, 3240),
        ], fps=60)
        up60, kind60 = suggest_upward_beat(310, bmap60["bars"], bmap60["strongBeats"], bmap60["beats"], fps=60)
        shots60 = [
            ShotItem("F01", 0, 360, "lay_a", role="chapter", bg_tone="dark",
                     cues=[CueSpec(30, "note_snap")],
                     meta={"actionNote": {"lines": ["六字行动便签"]}}),
            ShotItem("F02", 360, 1320, "lay_b", role="impact", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(360, "impact"), CueSpec(600, "step"), CueSpec(888, "step"), CueSpec(1176, "step")]),
            ShotItem("F03", 1320, 3840, "lay_c", role="freeze", bg_tone="dark", macro_shift=True),
        ]
        res60 = audit_manifest(bmap60, shots60, tol=2, max_macro_gap=45.0)
        check("60 fps 动态换算（settle=8f，maxBarWait=72f）",
              up60 == 360 and kind60 == "小节首拍" and res60["stats"]["noteSettleFrames"] == 8 and len(res60["errors"]) == 0,
              f"up60={up60}({kind60}), settle={res60['stats']['noteSettleFrames']}f, errors={len(res60['errors'])}")

        dark_base_shots = [
            ShotItem("DK01", 0, 180, "lay_a", role="chapter", bg_tone="obsidian",
                     cues=[CueSpec(60, "bg_invert+impact")]),  # 首镜内组合 cue 记为 macro_frame=60
            ShotItem("DK02", 180, 660, "lay_b", role="impact", bg_tone="white", macro_shift=True,
                     cues=[CueSpec(180, "impact"), CueSpec(300, "step"), CueSpec(444, "step"), CueSpec(588, "step")]),  # dark 基调闪白放行！
            ShotItem("DK03", 660, 1920, "lay_c", role="freeze", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(660, "impact")]),
        ]
        res_dk = audit_manifest(bmap, dark_base_shots, tol=2, max_macro_gap=45.0, meta={"baseTone": "dark"})
        check("baseTone='dark' 暗底闪白正向高反差放行 + 首镜内 bg_invert+impact 宏观反差生效",
              len(res_dk["errors"]) == 0 and res_dk["stats"]["macroShiftCount"] >= 3,
              f"errors={res_dk['errors']}, macroShiftCount={res_dk['stats']['macroShiftCount']}")

        # 7c. 综合阅读速率超限、双句首句过短、便签从主句/上方闭环锚点起算、poster-sync 拒倒序、残留 override Warning
        rate_note_shots = [
            ShotItem("RN01", 0, 60, "lay_a", role="chapter", bg_tone="dark",
                     meta={"lines": ["这是一段在两秒钟之内塞进了二十个字的超速文案"]}),  # 21字/2s = 10.5 > 5.5
            ShotItem("RN02", 60, 180, "lay_b", role="body", bg_tone="dark",
                     cues=[CueSpec(75, "line_2")],
                     meta={"lines": ["这是一句非常长足足有十八个字的第一句", "四字尾句"],
                           "lineFrames": [60, 75]}),  # 双句首句 18字只给 0.5s
            ShotItem("RN03", 180, 372, "lay_c", role="impact", bg_tone="crimson", macro_shift=True,
                     cues=[
                         CueSpec(180, "impact", zone="top"),
                         CueSpec(210, "highlight", zone="top"),
                         CueSpec(225, "note_snap", zone="bottom"),
                     ],
                     meta={"actionNote": {"lines": ["把最重要的事拆成今晚第一步"]}}),  # 锚点=210 → +15f 合法！
            ShotItem("RN04", 372, 660, "lay_d", role="body", bg_tone="dark",
                     creative_overrides=[
                         CreativeOverrideSpec("poster-sync", "阶段2批准：故意测试倒序拦截"),
                         CreativeOverrideSpec("anti-drop", "改稿残留：此镜无 Drop"),
                     ],
                     cues=[CueSpec(444, "step"), CueSpec(516, "step"), CueSpec(588, "step")],
                     meta={"lines": ["先做", "再改"], "lineFrames": [400, 372]}),  # 倒序必拦 + anti-drop 残留 Warning
            ShotItem("RN05", 660, 1920, "lay_e", role="freeze", bg_tone="crimson", macro_shift=True,
                     cues=[CueSpec(660, "impact")]),
        ]
        res_rn = audit_manifest(bmap, rate_note_shots, tol=2, max_macro_gap=45.0)
        rn_err_rules = [e["rule"] for e in res_rn["errors"]]
        rn_warn_rules = [w["rule"] for w in res_rn["warnings"]]
        check("综合阅读速率 + 双句首句停留 + 便签闭环锚点 + poster-sync 拒倒序 + 残留 override 警告",
              "综合阅读速率超限" in rn_err_rules
              and "双句首句停留过短" in rn_err_rules
              and "行动便签出场过晚" not in rn_err_rules
              and "多句出场帧倒序" in rn_err_rules
              and "未生效的创意豁免" in rn_warn_rules,
              f"errors={rn_err_rules}, warnings={rn_warn_rules}")

        # 7d. 紧镜头下 compute_weighted_line_frames 不返回倒序；rhythm=null 兼容
        tight_frames = compute_weighted_line_frames(100, 130, ["很长的第一句", "第二句", "很长的第三句结论"], 30, bmap["beats"])
        check("紧镜头 compute_weighted_line_frames 单调不倒序",
              len(tight_frames) == 3 and tight_frames[0] <= tight_frames[1] <= tight_frames[2] < 130,
              f"tight_frames={tight_frames}")

        no_rhythm_probe = {
            "tracks": [{
                "file": "ambient.mp3", "duration": 20.0, "rhythm": None,
                "changes": [{"t": 6.0, "snap": 6.0, "delta": 4.0, "snap_kind": "未吸附"}],
                "breaths": [], "energy": [],
            }]
        }
        nr_bmap = build_beat_map(no_rhythm_probe, [TrackPlacement("A", 0, 0, 0, 600)], 30)
        nr_shots = [
            ShotItem("NR01", 0, 180, "lay_a", role="chapter", bg_tone="paper"),
            ShotItem("NR02", 180, 600, "lay_b", role="impact", bg_tone="crimson", macro_shift=True),
        ]
        res_nr = audit_manifest(nr_bmap, nr_shots, tol=2, max_macro_gap=45.0)
        nr_rep = render_report("nr.json", nr_bmap, res_nr, {}, tol=2, max_macro_gap=45.0)
        check("无稳定鼓点曲目（rhythm=null）优雅跳过拍点约束",
              len(res_nr["errors"]) == 0 and "不适用（BGM 无稳定节拍）" in nr_rep,
              f"errors={len(res_nr['errors'])}, warnings={[w['rule'] for w in res_nr['warnings']]}")

    passed = sum(results)
    print(f"\n{passed}/{len(results)} 项通过")
    return 0 if passed == len(results) else 1


# ----------------------------------------------------------------------------
# CLI 入口
# ----------------------------------------------------------------------------

def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="合成时间轴拍点映射导出与节拍/能量/构图质检门禁")
    ap.add_argument("--probe", help="阶段 1 生成的 bgm_probe.json 路径")
    ap.add_argument("--manifest", help="timeline_manifest.json 或兼容的 timeline.ts 路径")
    ap.add_argument("--track", action="append", default=[],
                    help="音轨放置参数，如 A:from=0,trim=2,dur=3414（可重复；不传则优先读 manifest 内置音轨参数）")
    ap.add_argument("--fps", type=int, default=30, help="合成帧率（默认 30）")
    ap.add_argument("--tol", type=int, default=BEAT_TOL_FRAMES,
                    help=f"切镜与 cue 的最大允许拍点偏差（帧，默认 {BEAT_TOL_FRAMES}）")
    ap.add_argument("--max-macro-gap", type=float, default=MAX_MACRO_GAP_SEC,
                    help=f"允许无宏观视觉反差的最长连续秒数（默认 {MAX_MACRO_GAP_SEC:g}）")
    ap.add_argument("--min-layouts", type=int, default=MIN_LAYOUTS_LONG,
                    help=f"长片（≥{LONG_FILM_SEC:g}s）要求的最少构图原型种类（默认 {MIN_LAYOUTS_LONG}）")
    ap.add_argument("--note-settle-frames", type=int, default=None,
                    help=f"行动便签弹出入场完成扣除帧数（默认按 {NOTE_SETTLE_SEC}s×fps 自动换算，30fps 下为 4 帧）")
    ap.add_argument("--emit-beat-map", help="导出合成时间轴绝对帧表 JSON（如 beat_map.json）")
    ap.add_argument("--emit-ts", help="导出合成时间轴绝对帧表 TS（如 beatTimeline.ts）")
    ap.add_argument("--out", help="把 Markdown 质检报告另存到文件")
    ap.add_argument("--strict", action="store_true", help="有警告也返回退出码 1")
    ap.add_argument("--selftest", action="store_true", help="运行合成信号自检")
    args = ap.parse_args(argv)

    try:
        if args.selftest:
            return selftest()
        if not args.probe:
            ap.error("需要 --probe <bgm_probe.json>")
        if not os.path.isfile(args.probe):
            raise BeatCheckError(f"找不到探针文件：{args.probe}")
        with open(args.probe, "r", encoding="utf-8-sig") as fh:
            probe = json.load(fh)

        shots: list[ShotItem] = []
        manifest_tracks: list[TrackPlacement] = []
        meta: dict = {}
        if args.manifest:
            shots, manifest_tracks, meta = load_manifest(args.manifest)

        cli_tracks = [parse_track_arg(s, i) for i, s in enumerate(args.track)]
        tracks_cfg = cli_tracks or manifest_tracks
        fps = int(meta.get("fps", args.fps)) if args.fps == 30 and "fps" in meta else args.fps

        beat_map = build_beat_map(probe, tracks_cfg, fps)

        if args.emit_beat_map:
            os.makedirs(os.path.dirname(os.path.abspath(args.emit_beat_map)), exist_ok=True)
            with open(args.emit_beat_map, "w", encoding="utf-8") as fh:
                json.dump(beat_map, fh, ensure_ascii=False, indent=2)
            print(f"已导出合成时间轴拍点表：{args.emit_beat_map}（{len(beat_map['bars'])} 小节 / {len(beat_map['beats'])} 拍 / {len(beat_map['changes'])} 能量突变）")

        if args.emit_ts:
            emit_ts_beat_timeline(beat_map, args.emit_ts)
            print(f"已导出 TS 拍点表：{args.emit_ts}")

        if not args.manifest:
            if not (args.emit_beat_map or args.emit_ts):
                ap.error("请提供 --manifest 进行质检，或提供 --emit-beat-map / --emit-ts 导出拍点表")
            return 0

        res = audit_manifest(
            beat_map, shots, args.tol, args.max_macro_gap, args.min_layouts, args.note_settle_frames, meta=meta
        )
        report = render_report(args.manifest, beat_map, res, meta, args.tol, args.max_macro_gap)
        print(report)
        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(report)
        if res["errors"] or (args.strict and res["warnings"]):
            return 1
        return 0
    except BeatCheckError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
