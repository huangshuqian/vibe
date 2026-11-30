#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阈值单一数据源校验：references/thresholds.md ↔ scripts/ 各脚本的“门禁阈值”常量块。

用法：
  python check_thresholds.py             # 校验并打印对照结果
  python check_thresholds.py --selftest  # 解析器自检 + 对本 skill 做一次完整校验（供“全部 --selftest”统一调用）

检查三件事：
  1. thresholds.md 里每一行 `脚本.常量` 都存在，且表中数值与脚本常量完全一致；
  2. 每个脚本“门禁阈值”常量块里的常量都已登记到 thresholds.md（新增阈值不会漏登记）；
  3. 其他文档（本 skill 的 SKILL.md / references / assets，以及同级 sound、remotion-motion-aesthetics skill）
     没有残留写死的门禁数值（如“≤ 5.5 字/秒”“max(1.2, …)”“-1.0 dBTP”），数值只在 thresholds.md 出现；
     remotion-motion-aesthetics 的视觉下限（最小字号、对比度、入场演出窗）只允许出现在它自己的 SKILL.md。

只用 Python 标准库，用 ast 读取常量（不 import 脚本，不需要 numpy / ffmpeg）。
按脚本自身位置（Path(__file__).resolve()）定位文件，与安装路径、当前工作目录无关，Windows PowerShell 可直接运行。
退出码：0 通过；1 有不一致；2 文件缺失。
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
THRESHOLDS_MD = SKILL_DIR / "references" / "thresholds.md"
GATE_SCRIPTS = ("check_beats", "check_freeze", "audio_probe", "check_glyphs", "prep_sfx")
SIBLING_SKILLS = ("sound", "remotion-motion-aesthetics")
BLOCK_MARKER = "门禁阈值"

_ROW_RE = re.compile(r"\|\s*`(\w+)\.([A-Z][A-Z0-9_]*)`\s*\|\s*`([^`]*)`\s*\|")
_ASSIGN_RE = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=")

# 其他文档里不应再出现的“写死门禁数值”（数值只在 thresholds.md 出现）
DUPLICATE_PATTERNS = [
    (re.compile(r"5\.5\s*字\s*/\s*秒"), "阅读速率上限 READ_RATE_MAX"),
    (re.compile(r"max\(\s*1\.2\s*,"), "T_last / T_note 公式"),
    (re.compile(r"max\(\s*0\.5\s*,"), "双句首句前置间隔公式"),
    (re.compile(r"-1\.0\s*dBTP"), "True Peak 上限 TP_CEILING_DBTP"),
    (re.compile(r"0\.133\s*s"), "便签 settle NOTE_SETTLE_SEC"),
    (re.compile(r"±\s*2\s*帧"), "拍点容差 BEAT_TOL_FRAMES"),
    (re.compile(r"≥\s*\+?\s*3\.0\s*LU"), "重 Drop 阈值 HEAVY_DROP_LU"),
    (re.compile(r"≥\s*150\s*s"), "长片判定 LONG_FILM_SEC"),
    (re.compile(r"≤\s*1\.5\s*s"), "静止上限 FREEZE_LIMIT_SEC"),
    (re.compile(r"-55\s*dB"), "静止判定门限 FREEZE_NOISE"),
    (re.compile(r"-6(?:\.0)?\s*dBFS"), "音效峰值归一化 SFX_PEAK_DBFS"),
]
# remotion-motion-aesthetics 的视觉下限只在它自己的 SKILL.md（Floor）定义，其他文档引用 Floor 编号
AESTHETICS_OWNER = Path("remotion-motion-aesthetics") / "SKILL.md"
AESTHETICS_DUPLICATE_PATTERNS = [
    (re.compile(r"≥\s*(?:48|44|40)\s*px"), "最小字号（aesthetics Floor #2）"),
    (re.compile(r"4\.5\s*:\s*1"), "正文对比度（aesthetics Floor #4）"),
    (re.compile(r"6\s*[–-]\s*12\s*帧"), "入场演出窗（aesthetics Floor #3）"),
]


def read_block_constants(path: Path) -> tuple[dict, list[str]]:
    """返回 (模块级字面量常量 {名: 值}, “门禁阈值”常量块里的常量名列表)。"""
    src = path.read_text(encoding="utf-8")
    values: dict = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    block: list[str] = []
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith("#") and BLOCK_MARKER in line:
            for nxt in lines[i + 1:]:
                s = nxt.strip()
                if not s:
                    break
                if s.startswith("#"):
                    continue
                m = _ASSIGN_RE.match(s)
                if not m:
                    break
                block.append(m.group(1))
            break
    return values, block


def parse_doc_rows(text: str) -> list[tuple[str, str, str, int]]:
    rows = []
    for no, line in enumerate(text.splitlines(), 1):
        for m in _ROW_RE.finditer(line):
            rows.append((m.group(1), m.group(2), m.group(3).strip(), no))
    return rows


def values_equal(script_val, doc_val: str) -> bool:
    if isinstance(script_val, str):
        return script_val == doc_val
    if isinstance(script_val, bool):
        return str(script_val) == doc_val
    try:
        return abs(float(script_val) - float(doc_val)) < 1e-9
    except (TypeError, ValueError):
        return False


def doc_files() -> list[Path]:
    files = [p for p in SKILL_DIR.rglob("*.md") if p.resolve() != THRESHOLDS_MD.resolve()]
    for name in SIBLING_SKILLS:
        sib = SKILL_DIR.parent / name
        if sib.is_dir():
            files.extend(sib.rglob("*.md"))
    return sorted(set(files))


def find_duplicates(files: list[Path]) -> list[str]:
    hits = []
    for p in files:
        try:
            rel = p.resolve().relative_to(SKILL_DIR.parent.resolve())
        except ValueError:
            rel = p
        is_aesthetics_owner = rel == AESTHETICS_OWNER
        for no, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for pat, label in DUPLICATE_PATTERNS:
                if pat.search(line):
                    hits.append(f"{rel}:{no}：写死了 {label}（改为引用 music-graphic-video/references/thresholds.md）→ {line.strip()[:80]}")
            if is_aesthetics_owner:
                continue
            for pat, label in AESTHETICS_DUPLICATE_PATTERNS:
                if pat.search(line):
                    hits.append(f"{rel}:{no}：写死了 {label}（改为引用 remotion-motion-aesthetics SKILL.md 的 Floor）→ {line.strip()[:80]}")
    return hits


def run_check(verbose: bool = True) -> int:
    if not THRESHOLDS_MD.is_file():
        print(f"错误：找不到 {THRESHOLDS_MD}", file=sys.stderr)
        return 2
    rows = parse_doc_rows(THRESHOLDS_MD.read_text(encoding="utf-8"))
    consts: dict[str, tuple[dict, list[str]]] = {}
    for mod in GATE_SCRIPTS:
        path = SCRIPTS_DIR / f"{mod}.py"
        if not path.is_file():
            print(f"错误：找不到 {path}", file=sys.stderr)
            return 2
        consts[mod] = read_block_constants(path)

    problems: list[str] = []
    registered: set[tuple[str, str]] = set()
    for mod, name, doc_val, no in rows:
        registered.add((mod, name))
        if mod not in consts:
            problems.append(f"thresholds.md:{no}：未知脚本 `{mod}`（应为 {', '.join(GATE_SCRIPTS)} 之一）")
            continue
        values, _ = consts[mod]
        if name not in values:
            problems.append(f"thresholds.md:{no}：{mod}.py 里没有常量 {name}")
        elif not values_equal(values[name], doc_val):
            problems.append(f"thresholds.md:{no}：{mod}.{name} 文档写 `{doc_val}`，脚本是 `{values[name]!r}`")
    for mod, (_, block) in consts.items():
        if not block:
            problems.append(f"{mod}.py：没找到“{BLOCK_MARKER}”常量块")
        for name in block:
            if (mod, name) not in registered:
                problems.append(f"{mod}.py：门禁阈值常量 {name} 没有登记到 thresholds.md")
    problems.extend(find_duplicates(doc_files()))

    if verbose:
        print(f"thresholds.md 登记 {len(rows)} 个脚本常量；扫描门禁常量块：" +
              "、".join(f"{m} {len(b)} 个" for m, (_, b) in consts.items()))
    if problems:
        print("✗ 阈值单一数据源校验未通过：")
        for p in problems:
            print(f"  - {p}")
        return 1
    if verbose:
        print("✓ 文档数值与脚本常量一致，常量全部登记，其他文档没有残留写死的门禁数值")
    return 0


def selftest() -> int:
    results = []

    def check(name, ok, detail):
        results.append(ok)
        print(f"{'✓' if ok else '✗'} {name}：{detail}")

    sample = "| 速率 | `check_beats.READ_RATE_MAX` | `5.5` | [脚本] |\n| 门限 | `check_freeze.FREEZE_NOISE` | `-55dB` | [脚本] |"
    rows = parse_doc_rows(sample)
    check("解析表格行", [(r[0], r[1], r[2]) for r in rows] ==
          [("check_beats", "READ_RATE_MAX", "5.5"), ("check_freeze", "FREEZE_NOISE", "-55dB")], f"rows={rows}")
    check("数值比较", values_equal(5.5, "5.5") and values_equal(2, "2") and values_equal(150.0, "150.0")
          and values_equal("-55dB", "-55dB") and not values_equal(5.5, "5.0"), "float / int / str 比较正确")
    dup = [label for pat, label in DUPLICATE_PATTERNS if pat.search("正文守住 ≤ 5.5 字/秒，T_last ≥ max(1.2, 0.5 + n/5)")]
    check("重复数值探测", "阅读速率上限 READ_RATE_MAX" in dup and "T_last / T_note 公式" in dup, f"命中={dup}")
    print("— 对本 skill 实际校验 —")
    code = run_check(verbose=True)
    check("thresholds.md ↔ 脚本常量 ↔ 其他文档", code == 0, "见上方输出")
    passed = sum(results)
    print(f"\n{passed}/{len(results)} 项通过")
    return 0 if passed == len(results) else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="校验 references/thresholds.md 与脚本门禁常量一致，并检查文档里的重复数值")
    ap.add_argument("--selftest", action="store_true", help="解析器自检 + 对本 skill 做一次完整校验")
    args = ap.parse_args(argv)
    return selftest() if args.selftest else run_check()


if __name__ == "__main__":
    sys.exit(main())
