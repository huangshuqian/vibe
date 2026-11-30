#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""静止画面检测：找出预览或成片里“画面完全不动”超过上限的片段。

用法：
  python check_freeze.py 预览.mp4 [--manifest src/compositions/<slug>/timeline_manifest.json]
                         [--limit 1.5] [--hook 15 --hook-limit 1.0]
                         [--allow 31.2-33.6 --allow 58-60.4] [--allow-limit 2.5] [--noise=-55dB] [--fps 30]
  python check_freeze.py --selftest

规则（对应 SKILL.md 红线 1；默认值见下方“门禁阈值”常量，文档侧见 references/thresholds.md）：
- 全片任何画面完全静止不超过 --limit 秒（默认 FREEZE_LIMIT_SEC）。
- 开头 --hook 秒（默认 HOOK_WINDOW_SEC）内不超过 --hook-limit 秒（默认 HOOK_FREEZE_LIMIT_SEC）。
- 用 --allow（秒区间，如 31.2-33.6）或 --manifest 自动导入的 role="freeze" 区间，静止上限放宽到 --allow-limit 秒（默认 FREEZE_ALLOW_LIMIT_SEC）。
- 若 --manifest 含持续 ≥ FREEZE_LIMIT_SEC 的 role="freeze" 镜头但视频实际检出 0 段静止，自动给出防“动态纸纹/微泵致盲假通过”警告。

原理：ffmpeg 的 freezedetect 滤镜把每一帧和“静止开始时的参考帧”比较，差异低于 --noise 就算没动，
所以缓慢的推拉镜头会在累计出可见变化后被判为“在动”。

阈值实测（540×960、H.264 CRF 16～23）：
- -55dB（默认）：3 秒推 1% 的极慢推镜判为在动；编码噪声不会把一段静止切碎。
- -60dB：编码噪声偶尔会把一段 2 秒的静止切成两段 1 秒，漏报超限（脚本会合并相邻片段兜底）。
- -50dB 及更宽：3 秒推 1% 的慢推开始被误判为静止。
叠加了动态纸纹（Boiling Texture）或持续相机微泵（AudioReactiveCamera）时，画面可能永远不会被判为静止：
建议阶段 3 低清抽检时通过 --props='{"freezeCheckMode":true}' 临时关闭动态噪点与微泵（正式成片渲染默认 false 严禁开启）。

依赖：ffmpeg / ffprobe（PATH 里，或用环境变量 FFMPEG / FFPROBE 指定），Python 3.8+。
退出码：0 全部通过，1 有超限片段，2 参数或运行错误。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")

# ── 门禁阈值（唯一数值来源；references/thresholds.md 登记，check_thresholds.py 校验一致）──
FREEZE_LIMIT_SEC = 1.5           # 全片任意画面完全静止上限（秒；--limit 默认值）
HOOK_WINDOW_SEC = 15.0           # 钩子区长度（秒；--hook 默认值）
HOOK_FREEZE_LIMIT_SEC = 1.0      # 钩子区静止上限（秒；--hook-limit 默认值）
FREEZE_ALLOW_LIMIT_SEC = 2.5     # role="freeze" / --allow 区间放宽后的静止上限（秒；--allow-limit 默认值）
FREEZE_NOISE = "-55dB"           # freezedetect 判定“没动”的差异门限（--noise 默认值）


def fail(msg: str) -> int:
    print(f"错误：{msg}", file=sys.stderr)
    return 2


def video_duration(path: str) -> float:
    p = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=duration:format=duration", "-of", "json", path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip())
    data = json.loads(p.stdout.decode("utf-8", "replace") or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise RuntimeError(f"{path} 里没有视频流")
    d = streams[0].get("duration") or (data.get("format") or {}).get("duration")
    return float(d or 0.0)


def detect(path: str, noise: str, min_d: float) -> list:
    cmd = [FFMPEG, "-hide_banner", "-nostats", "-i", path, "-map", "0:v:0",
           "-vf", f"freezedetect=n={noise}:d={min_d}", "-an", "-f", "null", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        tail = p.stderr.decode("utf-8", "replace").strip().splitlines()[-5:]
        raise RuntimeError("ffmpeg 运行失败：\n" + "\n".join(tail))
    text = p.stderr.decode("utf-8", "replace")
    events, cur = [], None
    for m in re.finditer(r"lavfi\.freezedetect\.freeze_(start|duration|end):\s*([0-9.]+)", text):
        key, val = m.group(1), float(m.group(2))
        if key == "start":
            if cur is not None:
                events.append(cur)
            cur = {"start": val, "end": None}
        elif key == "end" and cur is not None:
            cur["end"] = val
            events.append(cur)
            cur = None
    if cur is not None:
        events.append(cur)  # 静止一直持续到片尾，ffmpeg 不会输出 freeze_end
    return events


def merge(events: list, duration: float, gap: float) -> list:
    """把首尾相接的静止片段合并：编码噪声会让一段连续静止被切成几段。"""
    out = []
    for ev in events:
        start = ev["start"]
        end = ev["end"] if ev["end"] is not None else duration
        if out and start - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def parse_range(s: str) -> tuple:
    m = re.fullmatch(r"\s*([0-9.]+)\s*-\s*([0-9.]+)\s*", s)
    if not m or float(m.group(2)) <= float(m.group(1)):
        raise argparse.ArgumentTypeError(f"区间格式应为 开始-结束（秒），例如 31.2-33.6，收到：{s}")
    return float(m.group(1)), float(m.group(2))


def load_manifest_freezes(path: str, fps_override: int | None = None) -> tuple[int, list[dict]]:
    """从 timeline_manifest.json 读取所有 role='freeze' 镜头，换算成秒区间。"""
    if not os.path.isfile(path):
        raise RuntimeError(f"找不到分镜清单：{path}")
    with open(path, "r", encoding="utf-8-sig") as fh:
        try:
            data = json.load(fh)
        except ValueError as e:
            raise RuntimeError(f"解析分镜清单失败（{path}）：{e}") from e
    fps = int(fps_override or data.get("fps") or 30)
    out = []
    for s in data.get("shots") or []:
        if not isinstance(s, dict):
            continue
        if str(s.get("role") or "").strip().lower() != "freeze":
            continue
        sf = int(s.get("startFrame", s.get("from", 0)))
        ef = int(s.get("endFrame", s.get("to", sf)))
        if ef <= sf:
            continue
        # 若 freeze 镜内存在最后一次 cue（例如终极印章落印），定格段也至少有尾段或整镜
        cue_frames = [
            int(c["frame"]) for c in (s.get("cues") or [])
            if isinstance(c, dict) and "frame" in c and sf <= int(c["frame"]) < ef
        ]
        last_cue = max(cue_frames) if cue_frames else sf
        out.append({
            "id": str(s.get("id") or "freeze"),
            "start": sf / fps,
            "end": ef / fps,
            "duration": (ef - sf) / fps,
            "tail_freeze_duration": (ef - last_cue) / fps,
        })
    return fps, out


def check_blind_warning(manifest_freezes: list[dict], rows: list) -> str | None:
    """当 manifest 含持续 >= FREEZE_LIMIT_SEC 的 role='freeze' 镜头但视频实际检出 0 段静止时，输出防盲测警告。"""
    if rows or not manifest_freezes:
        return None
    long_freezes = [f for f in manifest_freezes if f["duration"] >= FREEZE_LIMIT_SEC]
    if not long_freezes:
        return None
    desc = "、".join(f"{f['id']}（{f['start']:.2f}–{f['end']:.2f} s，{f['duration']:.2f} s）" for f in long_freezes)
    return (
        f"⚠ 警告（防假通过）：分镜清单中存在持续 ≥ {FREEZE_LIMIT_SEC} s 的 role=\"freeze\" 定格镜头（{desc}），"
        "但视频实际检出 0 段静止区间！画面可能开启了动态纸纹（Boiling Texture）或持续相机微泵（AudioReactiveCamera）"
        "导致 freezedetect 失效。\n"
        "  建议：阶段 3 低清抽检时，在 Remotion 预览渲染中通过 --props='{\"freezeCheckMode\":true}' "
        "临时关闭动态噪点与持续微泵后再跑本脚本（注意：正式成片渲染默认 false，严禁开启）。"
    )


def evaluate(video: str, limit: float, hook: float, hook_limit: float, allow: list, allow_limit: float,
             noise: str, fps: int) -> tuple:
    """返回（时长，最短检测时长，[(开始, 结束, 时长, 区域, 上限, 是否通过)]）。"""
    duration = video_duration(video)
    min_d = max(0.1, min(limit, hook_limit) - 0.05)
    rows = []
    for start, end in merge(detect(video, noise, min_d), duration, 2.5 / fps):
        dur = end - start
        allowed = next(((a0, a1) for a0, a1 in allow if start >= a0 - 0.2 and end <= a1 + 0.2), None)
        if allowed:
            lim, zone = allow_limit, "爆点定格"
        elif start < hook:
            lim, zone = hook_limit, "钩子区"
        else:
            lim, zone = limit, "正文"
        rows.append((start, end, dur, zone, lim, dur <= lim + 1.0 / fps))
    return duration, min_d, rows


def selftest() -> int:
    """合成一段 20 秒的测试视频，在已知位置冻结画面，并验算 --manifest 自动导入与防动态噪点盲测警告。"""
    fps = 30
    # (首帧, 末帧) → 冻结时段；钩子区设为前 6 秒
    freezes = [(60, 98), (240, 299), (360, 425), (480, 515), (555, 599)]
    expect = [("钩子区", False), ("正文", False), ("爆点定格", True), ("正文", True), ("正文", True)]
    chain, last = [], "0:v"
    for k, (a, b) in enumerate(freezes):
        chain.append(f"[{last}]split=2[s{k}][r{k}];[s{k}][r{k}]freezeframes=first={a}:last={b}:replace={a}[v{k}]")
        last = f"v{k}"
    results = []

    def check(name, ok, detail):
        results.append(ok)
        print(f"{'✓' if ok else '✗'} {name}：{detail}")

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "freeze.mkv")
        base = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                "-i", f"testsrc2=size=270x480:rate={fps}:duration=20", "-filter_complex", ";".join(chain),
                "-map", f"[{last}]"]
        p = subprocess.run(base + ["-c:v", "libx264", "-pix_fmt", "yuv420p", path], stderr=subprocess.PIPE)
        if p.returncode != 0:  # 没有 libx264 时退回无损的 ffv1
            p = subprocess.run(base + ["-c:v", "ffv1", path], stderr=subprocess.PIPE)
            if p.returncode != 0:
                print("✗ 生成测试视频失败：" + p.stderr.decode("utf-8", "replace").strip()[-300:])
                return 1
        mf_path = os.path.join(d, "timeline_manifest.json")
        with open(mf_path, "w", encoding="utf-8") as fh:
            json.dump({
                "fps": 30,
                "shots": [
                    {"id": "S01", "startFrame": 0, "endFrame": 360, "role": "body"},
                    {"id": "S02", "startFrame": 360, "endFrame": 432, "role": "freeze"},
                    {"id": "S03", "startFrame": 432, "endFrame": 600, "role": "body"},
                ],
            }, fh)
        mf_fps, mf_freezes = load_manifest_freezes(mf_path)
        mf_allow = [(f["start"], f["end"]) for f in mf_freezes]
        _, _, rows = evaluate(path, 1.5, 6.0, 1.0, mf_allow, 2.5, "-55dB", mf_fps)
        got = [(r[3], r[5]) for r in rows]
        for (a, b), r in zip(freezes, rows):
            print(f"  冻结 {a / fps:.2f}–{(b + 1) / fps:.2f} s → 检测 {r[0]:.2f}–{r[1]:.2f} s，{r[3]}，{'通过' if r[5] else '超限'}")
        check("合成冻结 + --manifest 自动导入 role=freeze", got == expect and len(mf_freezes) == 1,
              f"期望 {expect}，实测 {got}")

        # 持续变化的测试视频（0 静止）配合含 >=1.5s freeze 的清单 → 必须触发防盲测警告
        moving = os.path.join(d, "moving.mkv")
        base_mv = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                   "-i", f"testsrc2=size=270x480:rate={fps}:duration=4"]
        pm = subprocess.run(base_mv + ["-c:v", "libx264", "-pix_fmt", "yuv420p", moving], stderr=subprocess.PIPE)
        if pm.returncode != 0:
            pm = subprocess.run(base_mv + ["-c:v", "ffv1", moving], stderr=subprocess.PIPE)
        _, _, rows_mv = evaluate(moving, 1.5, 1.0, 1.0, mf_allow, 2.5, "-55dB", mf_fps)
        warn_msg = check_blind_warning(mf_freezes, rows_mv)
        check("0 检出但清单含 ≥1.5s freeze 时触发防盲测警告",
              len(rows_mv) == 0 and warn_msg is not None and "freezeCheckMode" in warn_msg,
              "已输出 freezeCheckMode 提示警告" if warn_msg else "未触发警告")

    passed = sum(results)
    print(f"\n{passed}/{len(results)} 项通过")
    return 0 if passed == len(results) else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="静止画面检测（freezedetect）")
    ap.add_argument("video", nargs="?", help="预览或成片（建议先用 Remotion --scale=0.5 渲一个低清预览）")
    ap.add_argument("--manifest", help="分镜清单 timeline_manifest.json：自动导入 role=\"freeze\" 区间为允许定格，并在 0 检出时提示防盲测警告")
    ap.add_argument("--limit", type=float, default=FREEZE_LIMIT_SEC, help=f"全片静止上限（秒，默认 {FREEZE_LIMIT_SEC}）")
    ap.add_argument("--hook", type=float, default=HOOK_WINDOW_SEC, help=f"钩子区长度（秒，默认 {HOOK_WINDOW_SEC:g}）")
    ap.add_argument("--hook-limit", type=float, default=HOOK_FREEZE_LIMIT_SEC,
                    help=f"钩子区静止上限（秒，默认 {HOOK_FREEZE_LIMIT_SEC}）")
    ap.add_argument("--allow", type=parse_range, action="append", default=[],
                    help="登记的爆点定格区间，格式为 开始-结束（秒），可重复，例如 --allow 31.2-33.6")
    ap.add_argument("--allow-limit", type=float, default=FREEZE_ALLOW_LIMIT_SEC,
                    help=f"爆点定格的静止上限（秒，默认 {FREEZE_ALLOW_LIMIT_SEC}）")
    ap.add_argument("--noise", default=FREEZE_NOISE,
                    help=f"判定为“没动”的差异阈值（默认 {FREEZE_NOISE}）。负数要写成 --noise=-60dB，否则会被当成参数名")
    ap.add_argument("--fps", type=int, default=None, help="用于换算帧号（默认读取 manifest.fps 或 30）")
    ap.add_argument("--selftest", action="store_true", help="用合成视频验算本脚本")
    args = ap.parse_args(argv)

    for tool in (FFMPEG, FFPROBE):
        if shutil.which(tool) is None and not os.path.isfile(tool):
            return fail(f"找不到 {tool}。请安装 ffmpeg，或用环境变量 FFMPEG / FFPROBE 指定路径。")
    if args.selftest:
        return selftest()
    if not args.video:
        ap.error("需要一个视频文件")
    if not os.path.isfile(args.video):
        return fail(f"找不到文件：{args.video}")

    fps = args.fps or 30
    allow_ranges = list(args.allow)
    manifest_freezes = []
    if args.manifest:
        try:
            fps, manifest_freezes = load_manifest_freezes(args.manifest, args.fps)
        except RuntimeError as e:
            return fail(str(e))
        for mf in manifest_freezes:
            allow_ranges.append((mf["start"], mf["end"]))

    try:
        duration, min_d, rows = evaluate(args.video, args.limit, args.hook, args.hook_limit, allow_ranges,
                                         args.allow_limit, args.noise, fps)
    except RuntimeError as e:
        return fail(str(e))

    for a0, a1 in allow_ranges:
        if a0 < args.hook:
            print(f"提醒：定格区间 {a0:.2f}–{a1:.2f} s 在前 {args.hook:g} 秒的钩子区里。"
                  "钩子区尽量不要完全定格，用慢推代替。")
    bad = sum(1 for r in rows if not r[5])

    print(f"# 静止画面检测：{os.path.basename(args.video)}")
    print()
    mf_note = f" ｜ manifest 定格 {len(manifest_freezes)} 处" if args.manifest else ""
    print(f"时长 {duration:.2f} s ｜ 上限：正文 {args.limit:g} s、钩子区（前 {args.hook:g} s）{args.hook_limit:g} s、"
          f"爆点定格 {args.allow_limit:g} s ｜ 阈值 {args.noise}{mf_note}")
    print()
    blind_warn = check_blind_warning(manifest_freezes, rows)
    if not rows:
        print(f"没有发现超过 {min_d:.2f} s 的静止片段。")
        if blind_warn:
            print()
            print(blind_warn)
        return 0
    print("| 时间段 | 帧 | 时长 | 区域 | 上限 | 判定 |")
    print("|---|---|---|---|---|---|")
    for start, end, dur, zone, limit, ok in rows:
        print(f"| {start:.2f}–{end:.2f} s | {round(start * fps)}–{round(end * fps)} | {dur:.2f} s | "
              f"{zone} | {limit:g} s | {'通过' if ok else '超限'} |")
    print()
    if bad:
        print(f"{bad} 段超限：给这些画面加微动（慢推、漂移、局部元素动画），或者把确实要定格的爆点用 --allow 登记。")
        return 1
    print("全部在上限以内。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
