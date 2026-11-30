#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线字形扫描：文案里的每个字是否都在字体文件里，以及假粗体、远程字体、中文断行问题。

用法：
  python check_glyphs.py --font public/<合成名>/fonts/标题.ttf --font @fontsource/noto-serif-sc/700.css src/compositions/<slug> [更多文件或目录] [--max-line 16] [--extra "0123456789%"] [--strict]
  python check_glyphs.py --font-dir public/<合成名>/fonts src/compositions/<slug>
  python check_glyphs.py --selftest

支持以下字体输入形式（可混用）：
- 单个字体文件：.ttf / .otf / .ttc / .otc / .woff / .woff2
- @fontsource 字重 CSS 文件（推荐，如 node_modules/@fontsource/noto-serif-sc/700.css）：自动解析其中的本地 woff2 分片并按 (字族, 字重, 样式) 合并 cmap，同时精准保留实际导入的字重集合
- glob 通配符（如 node_modules/@fontsource/noto-serif-sc/files/*-700-*.woff2）或目录（--font / --font-dir）
- @fontsource 包/CSS 简写（如 @fontsource/noto-serif-sc/700.css，自动回退到 node_modules/ 下查找）

检查内容：
1. 缺字：所有逻辑字面都没有的字（一定会回退成系统字体）记为错误；只有部分逻辑字面没有的字记为警告。
   同一 (字族, 字重, 样式) 的多个 Unicode-range 分片会自动合并，不再逐片误报。
2. 字重：代码里用到的 fontWeight / font-weight / <b> / <strong> 有没有对应的字体文件。
3. 加载方式：有没有显式加载（loadFont / @font-face / FontFace / useLocalFonts / document.fonts.load / @fontsource/*），有没有远程字体。
4. 断行：手动换行（\\n）后的行首标点、行尾开括号、单字成行；超过 --max-line 个全角字符没有手动断行的行。

过滤与元数据规则：
- 扫描目录时默认跳过 glyphs.ts 与 beatTimeline.ts（自动生成的字表/拍点元数据，非屏幕文案）。
- 解析 timeline_manifest.json 时仅提取实际渲染文案字段（lines、actionNote/takeawayCard、stamp、seal、watermark、stackItems 等），跳过 $schema_note、creativeOverride.reason、note 等内部元数据，并剔除【】类高亮标记符。

依赖：Python 3.8+，fontTools（python -m pip install fonttools；.woff2 还需要 brotli）。
退出码：0 通过；1 有缺字（--strict 时任何警告也算）；2 参数或运行错误。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import tempfile
import unicodedata
from bisect import bisect_right

try:
    from fontTools.ttLib import TTCollection, TTFont
except ImportError:
    TTFont = None

CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
DEFAULT_EXT = CODE_EXT | {".json", ".css"}
FONT_EXT = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "out", ".next", ".remotion", "__pycache__"}
SKIP_AUTO_FILES = {"glyphs.ts", "beattimeline.ts"}
NO_LINE_START = set("，。、；：？！）】》」』〉…—·％%‰℃”’,.;:?!)]}")
NO_LINE_END = set("（【《「『〈“‘([{")
WEIGHT_NAMES = {"normal": 400, "bold": 700, "bolder": 700, "lighter": 300}
MARKUP_STRIP_RE = re.compile(r"[【】]")
# ── 门禁阈值（唯一数值来源；references/thresholds.md 登记，check_thresholds.py 校验一致）──
MAX_LINE_CHARS = 16  # 单行最多全角字符数（超出且未手动断行时警告；--max-line 默认值）

# timeline_manifest.json 中会上屏渲染的字段（跳过 $schema_note、reason、note、tracks、cues 等内部元数据）
MANIFEST_SHOT_TEXT_KEYS = (
    "lines",
    "actionNote",
    "takeawayCard",
    "takeaway",
    "dryGoodsCard",
    "summaryCard",
    "chapterTitle",
    "chapterSubtitle",
    "signalTitle",
    "stamp",
    "seal",
    "watermark",
    "stackItems",
    "splitTopTag",
    "splitBottomTag",
    "headerLabel",
    "subtitle",
    "caption",
)
MANIFEST_NOTE_SUBKEYS = ("badge", "lines", "text", "content", "body", "title", "formula", "items", "hint")
_JSX_BLOCK_CLOSERS = {
    "div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol",
    "section", "article", "header", "footer", "main", "blockquote", "pre",
    "tr", "td", "th", "br", "hr",
}

# 允许正则字面量出现在其后的标点或关键字（注意不含 '<'，避免把 </div> 当成正则）
_REGEX_PREV_CHARS = set("([{:;,=!&|?+-*%^~")
_REGEX_PREV_WORDS = {"return", "case", "throw", "typeof", "in", "of", "new", "void", "delete", "yield", "await"}


def is_wide(ch: str) -> bool:
    return unicodedata.east_asian_width(ch) in ("W", "F")


def is_han(ch: str) -> bool:
    o = ord(ch)
    return 0x3400 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0x20000 <= o <= 0x3134F


def strip_markup(s: str) -> str:
    return MARKUP_STRIP_RE.sub("", s)


# ----------------------------------------------------------------------------
# JS/TS 扫描：区分代码、字符串、模板字面量、正则和注释
# ----------------------------------------------------------------------------

class JsScanner:
    def __init__(self, text: str):
        self.t = text
        self.n = len(text)
        self.items = []          # (位置, 'str', 内容)
        self.code = []           # (位置, 代码片段)
        self.clean = list(text)  # 注释替换成空格后的文本，用来找 fontWeight 等
        self.code_mask = list(text)  # 注释与字符串/正则内容替换成空格，用于 JSX 标签回溯
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, pos: int) -> int:
        return bisect_right(self.line_starts, pos)

    def _blank(self, a: int, b: int, mask_only: bool = False) -> None:
        for k in range(a, min(b, self.n)):
            if self.code_mask[k] != "\n":
                self.code_mask[k] = " "
            if not mask_only and self.clean[k] != "\n":
                self.clean[k] = " "

    def _can_start_regex(self, i: int) -> bool:
        """粗略判断位置 i 的 '/' 是否更可能是正则字面量起点（而非除法或 JSX 闭合标签）。"""
        j = i - 1
        while j >= 0 and self.code_mask[j] in " \t\r\n":
            j -= 1
        if j < 0:
            return True
        ch = self.code_mask[j]
        if ch == "<":
            return False  # JSX 闭合标签 </Tag>
        if ch in _REGEX_PREV_CHARS:
            return True
        if ch.isalnum() or ch in ("_", "$"):
            k = j
            while k > 0 and (self.code_mask[k - 1].isalnum() or self.code_mask[k - 1] in ("_", "$")):
                k -= 1
            word = "".join(self.code_mask[k:j + 1])
            return word in _REGEX_PREV_WORDS
        return False

    def _scan_regex(self, i: int) -> int | None:
        """尝试扫描正则字面量 /.../flags，不合法（遇到换行）时返回 None 回退为普通 '/'。"""
        t, n = self.t, self.n
        j = i + 1
        in_class = False
        while j < n:
            c = t[j]
            if c == "\n":
                return None
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                k = j + 1
                while k < n and t[k].isalpha():
                    k += 1
                return k
            j += 1
        return None

    def _escape(self, j: int):
        """解码 j 处（反斜杠）开始的转义，返回（字符，下一个位置）。"""
        t = self.t
        if j + 1 >= self.n:
            return "", j + 1
        c = t[j + 1]
        simple = {"n": "\n", "t": "\t", "r": "", "b": "", "f": "", "v": "", "0": ""}
        if c in simple:
            return simple[c], j + 2
        if c == "\n":
            return "", j + 2
        if c == "u":
            if j + 2 < self.n and t[j + 2] == "{":
                end = t.find("}", j + 3)
                if end > 0:
                    try:
                        return chr(int(t[j + 3:end], 16)), end + 1
                    except ValueError:
                        pass
            try:
                return chr(int(t[j + 2:j + 6], 16)), j + 6
            except ValueError:
                return "u", j + 2
        if c == "x":
            try:
                return chr(int(t[j + 2:j + 4], 16)), j + 4
            except ValueError:
                return "x", j + 2
        return c, j + 2

    def scan(self):
        self.scan_code(0, False)
        return self

    def scan_code(self, i: int, stop_brace: bool) -> int:
        t, n = self.t, self.n
        depth = 0
        start = i
        while i < n:
            c = t[i]
            nxt = t[i + 1] if i + 1 < n else ""
            if c == "/" and nxt == "/":
                self.code.append((start, t[start:i]))
                j = t.find("\n", i)
                j = n if j < 0 else j
                self._blank(i, j)
                i = start = j
                continue
            if c == "/" and nxt == "*":
                self.code.append((start, t[start:i]))
                j = t.find("*/", i + 2)
                j = n if j < 0 else j + 2
                self._blank(i, j)
                i = start = j
                continue
            if c == "/" and nxt not in ("/", "*") and self._can_start_regex(i):
                end_re = self._scan_regex(i)
                if end_re is not None:
                    self.code.append((start, t[start:i]))
                    self._blank(i, end_re, mask_only=True)
                    i = start = end_re
                    continue
            if c in "'\"":
                self.code.append((start, t[start:i]))
                end_s = self.scan_string(i, c)
                self._blank(i + 1, max(i + 1, end_s - 1), mask_only=True)
                i = start = end_s
                continue
            if c == "`":
                self.code.append((start, t[start:i]))
                i = start = self.scan_template(i)
                continue
            if stop_brace:
                if c == "{":
                    depth += 1
                elif c == "}":
                    if depth == 0:
                        self.code.append((start, t[start:i]))
                        return i + 1
                    depth -= 1
            i += 1
        self.code.append((start, t[start:i]))
        return i

    def scan_string(self, i: int, q: str) -> int:
        t, n = self.t, self.n
        j = i + 1
        buf = []
        while j < n and t[j] != q:
            if t[j] == "\\":
                ch, j = self._escape(j)
                buf.append(ch)
            elif t[j] == "\n":
                break  # 没闭合的字符串（多半是 JSX 文本里的撇号），到行尾为止
            else:
                buf.append(t[j])
                j += 1
        self.items.append((i, "str", "".join(buf)))
        return j + 1

    def scan_template(self, i: int) -> int:
        t, n = self.t, self.n
        j = i + 1
        seg_pos = j
        buf = []
        while j < n:
            c = t[j]
            if c == "\\":
                ch, j = self._escape(j)
                buf.append(ch)
                continue
            if c == "`":
                self.items.append((seg_pos, "str", "".join(buf)))
                self._blank(seg_pos, j, mask_only=True)
                return j + 1
            if c == "$" and j + 1 < n and t[j + 1] == "{":
                self.items.append((seg_pos, "str", "".join(buf)))
                self._blank(seg_pos, j, mask_only=True)
                buf = []
                j = self.scan_code(j + 2, True)
                seg_pos = j
                continue
            buf.append(c)
            j += 1
        self.items.append((seg_pos, "str", "".join(buf)))
        self._blank(seg_pos, j, mask_only=True)
        return j


JSX_TEXT_RE = re.compile(r">([^<>{}]*[A-Za-z0-9\u0080-\uffff][^<>{}]*)(?=<(?:/|[A-Za-z_>]))")
_CODE_LIKE_ASCII_RE = re.compile(
    r"(?:&&|\|\||===|!==|=>|;\s*(?:\n|$)|\b(?:return|const|let|var|import|export|function|interface|type|if|else|for|while|switch|case)\b)"
)


def _is_jsx_tag_close(masked: str, gt_pos: int) -> bool:
    """判断 masked[gt_pos] == '>' 是否闭合了一个 JSX 开始/结束/自闭合标签或片段，排除比较运算符、箭头函数与 TS 泛型。"""
    if gt_pos <= 0 or masked[gt_pos] != ">":
        return False
    if masked[gt_pos - 1] in ("=", "-"):
        return False  # =>、>=、->
    brace = 0
    paren = 0
    bracket = 0
    i = gt_pos - 1
    while i >= 0:
        ch = masked[i]
        if ch == "}":
            brace += 1
        elif ch == "{":
            if brace == 0:
                return False  # 跨出了表达式容器 { p > 0 && (
            brace -= 1
        elif ch == ")":
            paren += 1
        elif ch == "(":
            if paren == 0:
                return False  # 跨出了 if (a > 0)
            paren -= 1
        elif ch == "]":
            bracket += 1
        elif ch == "[":
            if bracket == 0:
                return False
            bracket -= 1
        elif brace == 0 and paren == 0 and bracket == 0:
            if ch in (";", ">"):
                return False  # 跨过语句或另一个 '>' 仍未找到 '<'
            if ch == "<":
                nxt = masked[i + 1] if i + 1 < len(masked) else ""
                # 闭合标签 </Tag> 绝不可能是 TS 泛型；仅对紧贴 ASCII JS 标识符后的 <T> 排除泛型（避免把中文后的 <span>/</span> 误判为泛型）
                if nxt != "/" and i > 0 and masked[i - 1].isascii() and (masked[i - 1].isalnum() or masked[i - 1] in ("_", "$")):
                    return False
                return nxt in (">", "/") or nxt.isalpha() or nxt == "_"
        i -= 1
    return False


def _is_inline_jsx_continuation(masked: str, gt_pos: int) -> bool:
    """判断 gt_pos 处的 '>' 是否是一个行内闭合标签（如 </span>、</EditorialMask>），其后的标点/文本属于同行接续而非新行行首。"""
    lt_pos = masked.rfind("<", 0, gt_pos)
    if lt_pos < 0 or lt_pos + 1 >= gt_pos:
        return False
    inner = masked[lt_pos + 1:gt_pos].strip()
    if not inner.startswith("/"):
        return False
    tag = inner[1:].strip().split()[0] if inner[1:].strip() else ""
    if not tag:
        return False
    return tag.lower() not in _JSX_BLOCK_CLOSERS


def _looks_like_code_snippet(seg: str) -> bool:
    """对纯 ASCII 片段做兜底代码过滤，防止极端 TS 表达式误报为 JSX 文本。"""
    if any(ord(c) > 127 for c in seg):
        return False
    st = seg.strip()
    if not st:
        return True
    if _CODE_LIKE_ASCII_RE.search(st):
        return True
    if st.endswith(("(", "=", "?", ":", "&&", "||", ";")):
        return True
    if st.count("(") != st.count(")"):
        return True
    return False


def _extract_manifest_json_texts(data: dict) -> list[tuple[str, str]]:
    """仅从 timeline_manifest.json 提取会上屏渲染的文案，跳过 $schema_note / reason / note 等内部元数据。"""
    out: list[tuple[str, str]] = []

    def _collect_val(v: object, kind: str = "json") -> None:
        if isinstance(v, str):
            cleaned = strip_markup(v)
            if cleaned.strip():
                out.append((kind, cleaned))
        elif isinstance(v, list):
            for x in v:
                _collect_val(x, kind)
        elif isinstance(v, dict):
            for sub in MANIFEST_NOTE_SUBKEYS:
                if sub in v:
                    _collect_val(v[sub], kind)

    for shot in data.get("shots", []):
        if not isinstance(shot, dict):
            continue
        for key in MANIFEST_SHOT_TEXT_KEYS:
            if key in shot:
                _collect_val(shot[key], "json_card" if key == "summaryCard" else "json")
    return out


def _is_timeline_manifest(path: str, data: object) -> bool:
    if not isinstance(data, dict):
        return False
    shots = data.get("shots")
    if isinstance(shots, list) and (not shots or isinstance(shots[0], dict)):
        if os.path.basename(path).lower() == "timeline_manifest.json" or "tracks" in data or "prototypes" in data:
            return True
    return False


def extract(path: str):
    """返回（文字条目列表，去掉注释后的文本，行号函数）。文字条目：(行号, 类型, 内容)。"""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        items = []
        try:
            data = json.loads(text)
        except ValueError:
            return [], text, lambda pos: 1

        if _is_timeline_manifest(path, data):
            for kind, s in _extract_manifest_json_texts(data):
                items.append((0, kind, s))
        else:
            def walk(o):
                if isinstance(o, str):
                    items.append((0, "json", strip_markup(o)))
                elif isinstance(o, dict):
                    for k, v in o.items():
                        if str(k).startswith("$"):
                            continue
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(data)
        located = []
        for _, kind, s in items:
            key = json.dumps(s, ensure_ascii=False)[1:-1][:20]
            pos = text.find(key) if key else -1
            located.append((text.count("\n", 0, pos) + 1 if pos >= 0 else 1, kind, s))
        return located, text, lambda pos: text.count("\n", 0, pos) + 1
    if ext == ".css":
        stripped = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
        return [], stripped, lambda pos: text.count("\n", 0, pos) + 1
    sc = JsScanner(text).scan()
    masked = "".join(sc.code_mask)
    out = [(sc.line(pos), kind, strip_markup(s)) for pos, kind, s in sc.items]
    for pos, chunk in sc.code:
        covered = []
        for m in JSX_TEXT_RE.finditer(chunk):
            gt_abs = pos + m.start()
            if not _is_jsx_tag_close(masked, gt_abs):
                continue
            seg = m.group(1)
            if seg.strip() and not _looks_like_code_snippet(seg):
                covered.append((m.start(1), m.end(1)))
                kind = "jsx_cont" if _is_inline_jsx_continuation(masked, gt_abs) else "jsx"
                out.append((sc.line(pos + m.start(1)), kind, strip_markup(seg).strip()))
        for m in re.finditer(r"[^\x00-\x7f]+", chunk):
            if any(a < m.end() and m.start() < b for a, b in covered):
                continue
            out.append((sc.line(pos + m.start()), "jsx", strip_markup(m.group(0)).strip()))
    return out, "".join(sc.clean), sc.line


def iter_files(paths: list, exts: set):
    for p in paths:
        if os.path.isfile(p):
            yield p
        elif os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for f in sorted(files):
                    if f.lower() in SKIP_AUTO_FILES:
                        continue
                    if os.path.splitext(f)[1].lower() in exts:
                        yield os.path.join(root, f)
        else:
            raise FileNotFoundError(p)


# ----------------------------------------------------------------------------
# 字体加载（支持单文件、目录、glob 与 @fontsource 字重 CSS，自动按逻辑字面合并分片）
# ----------------------------------------------------------------------------

_FONT_FACE_RE = re.compile(r"@font-face\s*\{([^}]*)\}", re.S | re.I)
_CSS_FAMILY_RE = re.compile(r"font-family\s*:\s*(['\"]?)([^;'\"]+)\1", re.I)
_CSS_WEIGHT_RE = re.compile(r"font-weight\s*:\s*(\d{3}|normal|bold|bolder|lighter)\b", re.I)
_CSS_STYLE_RE = re.compile(r"font-style\s*:\s*([A-Za-z-]+)", re.I)
_CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", re.I)


def _font_info(p: str, f, override_family: str | None = None, override_weight: int | None = None,
               override_style: str | None = None, source_label: str | None = None) -> dict:
    name = f["name"]
    family = override_family or name.getDebugName(16) or name.getDebugName(1) or os.path.basename(p)
    style = override_style if override_style is not None else (name.getDebugName(17) or name.getDebugName(2) or "")
    weight = override_weight if override_weight is not None else (f["OS/2"].usWeightClass if "OS/2" in f else 400)
    wght = None
    if "fvar" in f:
        for axis in f["fvar"].axes:
            if axis.axisTag == "wght":
                wght = (axis.minValue, axis.maxValue)
    return {
        "path": p,
        "label": source_label or os.path.basename(p),
        "family": family,
        "style": style,
        "weight": int(weight),
        "wght": wght,
        "cmap": set((f.getBestCmap() or {}).keys()),
        "shards": 1,
    }


def _load_single_font(p: str, override_family: str | None = None, override_weight: int | None = None,
                      override_style: str | None = None, source_label: str | None = None) -> list:
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    out = []
    if p.lower().endswith((".ttc", ".otc")):
        ttc = TTCollection(p, lazy=True)
        try:
            for f in ttc.fonts:
                out.append(_font_info(p, f, override_family, override_weight, override_style, source_label))
        finally:
            ttc.close()
    else:
        with TTFont(p, lazy=True) as f:
            out.append(_font_info(p, f, override_family, override_weight, override_style, source_label))
    return out


def _parse_font_css(css_path: str) -> list:
    """解析 @fontsource / 本地 @font-face CSS，提取每个分片文件与声明的字族/字重/样式。"""
    base_dir = os.path.dirname(os.path.abspath(css_path))
    css_label = os.path.basename(css_path)
    parent_name = os.path.basename(base_dir)
    if parent_name and parent_name not in (".", "files"):
        css_label = f"{parent_name}/{css_label}"
    with open(css_path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    entries = []
    seen_files = set()
    for m in _FONT_FACE_RE.finditer(text):
        blk = m.group(1)
        mf = _CSS_FAMILY_RE.search(blk)
        mw = _CSS_WEIGHT_RE.search(blk)
        ms = _CSS_STYLE_RE.search(blk)
        fam = mf.group(2).strip() if mf else None
        w_val = None
        if mw:
            raw_w = mw.group(1).lower()
            w_val = int(raw_w) if raw_w.isdigit() else WEIGHT_NAMES.get(raw_w, 400)
        sty = ms.group(1).strip() if ms else None
        urls = [u.group(2).strip() for u in _CSS_URL_RE.finditer(blk)]
        local_urls = [u for u in urls if not re.match(r"^(?:https?:|data:)", u, re.I)]
        if not local_urls:
            continue
        # 同一 @font-face 同时列 .woff2 和 .woff 时只取最优的一份（优先 woff2）
        local_urls.sort(key=lambda u: (0 if u.lower().endswith(".woff2") else (1 if u.lower().endswith((".ttf", ".otf")) else 2)))
        chosen = None
        for rel_u in local_urls:
            clean_u = rel_u.split("?", 1)[0].split("#", 1)[0]
            cand = os.path.normpath(os.path.join(base_dir, clean_u))
            if os.path.isfile(cand):
                chosen = cand
                break
        if chosen and chosen not in seen_files:
            seen_files.add(chosen)
            entries.append((chosen, fam, w_val, sty, css_label))
    return entries


def _collect_dir_fonts(dir_path: str) -> list:
    """收集目录下所有字体文件；同 stem 同时存在 .woff2 和 .woff 时仅保留 .woff2。"""
    by_stem = {}
    for root, dirs, files in os.walk(dir_path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in FONT_EXT:
                continue
            full = os.path.join(root, fn)
            stem = os.path.join(root, os.path.splitext(fn)[0])
            prio = 0 if ext == ".woff2" else (1 if ext in (".ttf", ".otf", ".ttc", ".otc") else 2)
            prev = by_stem.get(stem)
            if prev is None or prio < prev[0]:
                by_stem[stem] = (prio, full)
    return [v[1] for _, v in sorted(by_stem.items(), key=lambda kv: kv[0])]


def _resolve_font_spec(spec: str) -> str:
    """兼容 @fontsource/<pkg>[/<file>.css] 简写，若当前路径不存在则尝试 node_modules/<spec>。"""
    if os.path.exists(spec) or any(ch in spec for ch in "*?["):
        return spec
    if spec.startswith("@fontsource"):
        cand = os.path.join("node_modules", spec)
        if os.path.exists(cand):
            return cand
        if os.path.isdir(cand):
            return cand
    return spec


def _merge_font_shards(raw_fonts: list) -> list:
    """将同一逻辑字面 (family, weight, style, wght) 的多个 Unicode-range 分片合并为单个逻辑字面。"""
    merged = {}
    order = []
    for f in raw_fonts:
        key = (f["family"].strip().lower(), f["weight"], f["style"].strip().lower(), f["wght"])
        if key not in merged:
            merged[key] = {
                "path": f["path"],
                "label": f["label"],
                "family": f["family"],
                "style": f["style"],
                "weight": f["weight"],
                "wght": f["wght"],
                "cmap": set(f["cmap"]),
                "shards": 1,
            }
            order.append(key)
        else:
            cur = merged[key]
            cur["cmap"].update(f["cmap"])
            cur["shards"] += 1
    out = []
    for key in order:
        cur = merged[key]
        if cur["shards"] > 1:
            base_lbl = cur["label"]
            if not base_lbl.endswith(".css"):
                base_lbl = os.path.basename(os.path.dirname(cur["path"])) or base_lbl
            cur["display"] = f"{base_lbl}（{cur['shards']} 分片）"
        else:
            cur["display"] = cur["label"]
        out.append(cur)
    return out


def load_fonts(specs: list) -> list:
    raw_fonts = []
    for raw_spec in specs:
        spec = _resolve_font_spec(raw_spec)
        if any(ch in spec for ch in "*?["):
            matches = sorted(glob.glob(spec, recursive=True))
            if not matches:
                raise FileNotFoundError(raw_spec)
            for m in matches:
                if os.path.isfile(m) and os.path.splitext(m)[1].lower() in FONT_EXT:
                    raw_fonts.extend(_load_single_font(m))
                elif os.path.isfile(m) and m.lower().endswith(".css"):
                    for fp, fam, wv, sty, lbl in _parse_font_css(m):
                        raw_fonts.extend(_load_single_font(fp, fam, wv, sty, lbl))
            continue
        if os.path.isdir(spec):
            # 若传入 @fontsource 包根目录（含 index.css 与 files/），优先加载 files/ 里的字体
            files_sub = os.path.join(spec, "files")
            scan_dir = files_sub if os.path.isdir(files_sub) else spec
            dir_fonts = _collect_dir_fonts(scan_dir)
            if not dir_fonts:
                raise FileNotFoundError(f"目录里未找到字体文件：{raw_spec}")
            for fp in dir_fonts:
                raw_fonts.extend(_load_single_font(fp))
            continue
        if not os.path.isfile(spec):
            raise FileNotFoundError(raw_spec)
        if spec.lower().endswith(".css"):
            css_entries = _parse_font_css(spec)
            if not css_entries:
                raise ValueError(f"CSS 文件里未解析到本地 @font-face 字体：{raw_spec}")
            for fp, fam, wv, sty, lbl in css_entries:
                raw_fonts.extend(_load_single_font(fp, fam, wv, sty, lbl))
        else:
            raw_fonts.extend(_load_single_font(spec))
    return _merge_font_shards(raw_fonts)


def weight_available(w: int, fonts: list) -> bool:
    for f in fonts:
        if f["wght"] and f["wght"][0] <= w <= f["wght"][1]:
            return True
        if not f["wght"] and f["weight"] == w:
            return True
    return False


# ----------------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------------

WEIGHT_RE = re.compile(r"font(?:Weight|-weight)\s*[:=]\s*\{?\s*['\"]?(\d{3}|bold|bolder|normal|lighter)\b")
BOLD_TAG_RE = re.compile(r"<(b|strong)[\s>]")
LOAD_RE = re.compile(
    r"\bloadFont\s*\(|@font-face|\bFontFace\s*\(|\buseLocalFonts\s*\("
    r"|document\.fonts\.load\s*\(|['\"]@fontsource(?:-[a-z0-9-]+)?/"
)
REMOTE_RE = re.compile(r"@remotion/google-fonts|fonts\.googleapis\.com|fonts\.gstatic\.com|"
                       r"https?://[^\s'\"`)]+\.(?:woff2?|ttf|otf)\b")


def run_check(font_paths: list, src_paths: list, exts: set, extra: str, max_line: int,
              ascii_all: bool, strict: bool, out=print) -> int:
    fonts = load_fonts(font_paths)
    files = list(iter_files(src_paths, exts))
    texts = []        # (文件, 行, 类型, 内容)
    used_weights = {}  # 字重 -> 第一次出现的位置
    loads, remotes = [], []
    for full in files:
        items, clean, line_of = extract(full)
        try:
            rel = os.path.relpath(full)
        except ValueError:
            rel = full
        path = full if rel.startswith("..") else rel
        for ln, kind, s in items:
            texts.append((path, ln, kind, s))
        for m in WEIGHT_RE.finditer(clean):
            v = m.group(1)
            w = int(v) if v.isdigit() else WEIGHT_NAMES[v]
            used_weights.setdefault(w, f"{path}:{line_of(m.start())}")
        for m in BOLD_TAG_RE.finditer(clean):
            used_weights.setdefault(700, f"{path}:{line_of(m.start())}（<{m.group(1)}>）")
        loads += [f"{path}:{line_of(m.start())}" for m in LOAD_RE.finditer(clean)]
        remotes += [f"{path}:{line_of(m.start())}：{m.group(0)}" for m in REMOTE_RE.finditer(clean)]

    chars = {}
    for ch in extra:
        chars.setdefault(ch, "（--extra）")
    rendered = []
    for path, ln, kind, s in texts:
        if kind in ("jsx", "jsx_cont") or ascii_all or any(ord(c) > 127 for c in s):
            rendered.append((path, ln, kind, s))
            for ch in s:
                if not ch.isspace() and unicodedata.category(ch)[0] != "C":
                    chars.setdefault(ch, f"{path}:{ln}")

    errors, warnings = [], []
    out("# 离线字形扫描")
    out("")
    out("| 字体来源 | 字族 | 样式 | 字重 | 字符数 |")
    out("|---|---|---|---|---|")
    for f in fonts:
        w = f"{f['wght'][0]:.0f}–{f['wght'][1]:.0f}（可变）" if f["wght"] else str(f["weight"])
        out(f"| {f['display']} | {f['family']} | {f['style']} | {w} | {len(f['cmap'])} |")
    out("")
    han = sum(1 for c in chars if is_han(c))
    out(f"扫描 {len(files)} 个文件，{len(rendered)} 段文字，{len(chars)} 个不同字符（其中汉字 {han} 个）。")
    out("")
    if han == 0:
        warnings.append("没有扫到任何汉字：扫描路径对吗？文案放在别的目录或数据文件里的话，把它们也加进来。")

    missing_all = [c for c in chars if all(ord(c) not in f["cmap"] for f in fonts)]
    if missing_all:
        by_loc = {}
        for c in missing_all:
            by_loc.setdefault(chars[c], []).append(c)
        groups = [f"{''.join(cs)}（{loc}）" for loc, cs in by_loc.items()]
        listed = "；".join(groups[:20]) + (f"；另有 {len(groups) - 20} 处" if len(groups) > 20 else "")
        errors.append(f"所有字体都缺这 {len(missing_all)} 个字，渲染时一定会回退成系统字体："
                      f"{listed}（括号里是第一次出现的位置）")
    for f in fonts:
        miss = [c for c in chars if ord(c) not in f["cmap"] and c not in missing_all]
        if miss and len(fonts) > 1:
            listed = "".join(miss[:30]) + (f" 等 {len(miss)} 个" if len(miss) > 30 else "")
            warnings.append(f"{f['display']}（{f['family']}）缺：{listed}。"
                            "如果这些字会用这个字体显示，就会回退；确认它们只出现在别的字体负责的文字里。")

    for w, where in sorted(used_weights.items()):
        if not weight_available(w, fonts):
            have = sorted({f["weight"] for f in fonts if not f["wght"]})
            what = "合成假粗体" if w >= 600 and all(h < 600 for h in have) else "用相近字重显示"
            warnings.append(f"代码里用到字重 {w}（{where}），但字体文件里没有这个字重（现有 {have or '可变字体'}）："
                            f"浏览器会{what}。补上对应字重的文件，或者改用已有字重。")

    if not loads:
        warnings.append("没找到显式加载字体的代码（loadFont / @font-face / FontFace / useLocalFonts / @fontsource/*）。"
                        "如果加载写在别的文件，把那个文件也加进扫描路径。")
    for r in remotes:
        warnings.append(f"远程字体（渲染依赖网络，离线或网络慢时会回退）：{r}")

    for path, ln, kind, s in rendered:
        lines = s.split("\n")
        where = f"{path}:{ln}"
        if len(lines) > 1:
            for k, line in enumerate(lines):
                st = line.strip()
                if not st:
                    continue
                if k > 0 and st[0] in NO_LINE_START:
                    warnings.append(f"行首标点「{st[0]}」：{where} 「{st[:12]}」")
                if k < len(lines) - 1 and st[-1] in NO_LINE_END:
                    warnings.append(f"行尾是开括号或引号「{st[-1]}」：{where} 「{st[-12:]}」")
                if sum(1 for c in st if is_han(c)) == 1 and len([c for c in st if not c.isspace()]) <= 2:
                    warnings.append(f"单字成行「{st}」：{where}")
        elif kind != "jsx_cont":
            st = s.strip()
            if st and st[0] in NO_LINE_START and any(is_han(c) for c in st):
                warnings.append(f"文字以标点「{st[0]}」开头（拆分成多行时可能拆错了位置）：{where} 「{st[:12]}」")
        if kind != "json_card":
            for line in lines:
                wide = sum(1 for c in line if is_wide(c))
                if wide > max_line:
                    warnings.append(f"一行 {wide} 个全角字符，超过 {max_line}，会被自动换行，建议手动断行：{where} "
                                    f"「{line.strip()[:16]}…」")

    for title, items in (("错误", errors), ("警告", warnings)):
        if items:
            out(f"## {title}（{len(items)}）")
            out("")
            for it in items:
                out(f"- {it}")
            out("")
    if not errors and not warnings:
        out("全部通过。")
    if errors or (strict and warnings):
        return 1
    return 0


def selftest() -> int:
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    def build(path, family, style, weight, chars):
        names = [".notdef"] + [f"uni{ord(c):04X}" for c in chars]
        fb = FontBuilder(1000, isTTF=True)
        fb.setupGlyphOrder(names)
        fb.setupCharacterMap({ord(c): f"uni{ord(c):04X}" for c in chars})
        glyphs = {}
        for nm in names:
            pen = TTGlyphPen(None)
            pen.moveTo((50, 0))
            pen.lineTo((50, 700))
            pen.lineTo((550, 700))
            pen.closePath()
            glyphs[nm] = pen.glyph()
        fb.setupGlyf(glyphs)
        fb.setupHorizontalMetrics({nm: (600, 50) for nm in names})
        fb.setupHorizontalHeader(ascent=800, descent=-200)
        fb.setupNameTable({"familyName": family, "styleName": style})
        fb.setupOS2(usWeightClass=weight)
        fb.setupPost()
        fb.save(path)

    body_chars = "顺应大脑是一种能力不对抗它而，。0123456789"
    with tempfile.TemporaryDirectory() as d:
        body = os.path.join(d, "Body-Regular.ttf")
        title = os.path.join(d, "Title-Bold.ttf")
        build(body, "TestBody", "Regular", 400, body_chars)
        build(title, "TestTitle", "Bold", 700, "顺应大脑")
        src = os.path.join(d, "src")
        os.makedirs(src)
        with open(os.path.join(src, "Scene.tsx"), "w", encoding="utf-8") as fh:
            fh.write(
                "import {loadFont} from '@remotion/fonts';\n"
                "loadFont({family: 'Body', url: staticFile('fonts/Body-Regular.ttf')});\n"
                "// 注释里的字不应该被检查：龘\n"
                "/* 块注释也一样：靐 */\n"
                "export const Scene: React.FC<{n: number}> = ({n}) => {\n"
                "  const rx = /['\"]/g;\n"
                "  const show = n > 0.3;\n"
                "  return (\n"
                "    <div style={{fontWeight: 700, fontFamily: 'Title'}}>\n"
                "      {n > 0 && (\n"
                "        <span>顺应大脑</span>\n"
                "      )}\n"
                "      <p>这是一句写在标签里的超过十六字超长中文文案不该重复报警</p>\n"
                "    </div>\n"
                "  );\n"
                "};\n"
                "const a = '迷宫破局';\n"
                "const b = `第${n}步`;\n"
                "const c = '顺应大\\n脑';\n"
                "const d = '，而不是对抗它';\n"
                "const e = '这是一句明显超过十六个字的长文案没有手动断行会自动换行';\n"
                "const f = {fontWeight: '500'};\n"
                "const g = 'https://fonts.googleapis.com/css2?family=Noto+Sans+SC';\n"
            )
        with open(os.path.join(src, "copy.json"), "w", encoding="utf-8") as fh:
            json.dump({"lines": ["顺应它", "龘"]}, fh, ensure_ascii=False)
        logs = []
        code = run_check([body, title], [src], DEFAULT_EXT, "0123456789", 16, False, False, out=logs.append)
        text = "\n".join(logs)

        # ── 新增专项自检：@fontsource CSS 分片合并 + useLocalFonts + 跳过自动文件 + manifest 元数据过滤与【】剥离 ──
        fs_dir = os.path.join(d, "noto-serif-sc")
        fs_files = os.path.join(fs_dir, "files")
        os.makedirs(fs_files)
        build(os.path.join(fs_files, "shard-0-700.ttf"), "Noto Serif SC ExtraLight", "Bold", 700, "先做一版垃圾，")
        build(os.path.join(fs_files, "shard-1-700.ttf"), "Noto Serif SC ExtraLight", "Bold", 700, "胜过完美。0123456789")
        css_700 = os.path.join(fs_dir, "700.css")
        with open(css_700, "w", encoding="utf-8") as fh:
            fh.write(
                "@font-face { font-family: 'Noto Serif SC'; font-style: normal; font-weight: 700; "
                "src: url(./files/shard-0-700.ttf) format('truetype'); }\n"
                "@font-face { font-family: 'Noto Serif SC'; font-style: normal; font-weight: 700; "
                "src: url(./files/shard-1-700.ttf) format('truetype'); }\n"
            )
        src2 = os.path.join(d, "src2")
        os.makedirs(src2)
        with open(os.path.join(src2, "fonts.ts"), "w", encoding="utf-8") as fh:
            fh.write(
                "import '@fontsource/noto-serif-sc/700.css';\n"
                "export const useMyFonts = () => useLocalFonts([{family: 'Noto Serif SC', weights: [700], text: '先'}]);\n"
            )
        with open(os.path.join(src2, "glyphs.ts"), "w", encoding="utf-8") as fh:
            fh.write("export const GLYPHS = '。这是一行自动生成的超长字表不应触发标点开头或超长行也不应引入生僻字饕餮';\n")
        with open(os.path.join(src2, "beatTimeline.ts"), "w", encoding="utf-8") as fh:
            fh.write("export const TRACK_MAP = [{file: '感知（Amageddon）.MP3', snapKind: '小节首拍'}];\n")
        with open(os.path.join(src2, "Comp.tsx"), "w", encoding="utf-8") as fh:
            fh.write(
                "export const Comp: React.FC<{p: number}> = ({p}) => {\n"
                "  const ok = p > 0.2;\n"
                "  return (\n"
                "    <div style={{fontWeight: 700}}>\n"
                "      {p > 0 && (\n"
                "        <EditorialMask>\n"
                "          先\n"
                "        </EditorialMask>\n"
                "      )}\n"
                "      <span>做一版垃圾</span>，胜过<span>完美</span>\n"
                "      。\n"
                "    </div>\n"
                "  );\n"
                "};\n"
            )
        with open(os.path.join(src2, "timeline_manifest.json"), "w", encoding="utf-8") as fh:
            json.dump({
                "$schema_note": "这是一段很长的中文内部模式说明并且含生僻字饕餮绝不应被扫入画面文案检查",
                "id": "Demo",
                "tracks": [],
                "shots": [{
                    "id": "S01",
                    "startFrame": 0,
                    "endFrame": 90,
                    "note": "导演备注含生僻字饕餮不应报错",
                    "creativeOverride": {"type": "custom-motion", "reason": "阶段二导演已拍板的超长说明含生僻字饕餮不应报错"},
                    "lines": ["【先做】一版垃圾，", "【胜过】完美。"],
                }],
            }, fh, ensure_ascii=False)
        logs2 = []
        code2 = run_check([css_700], [src2], DEFAULT_EXT, "0123456789", 16, False, True, out=logs2.append)
        text2 = "\n".join(logs2)

    checks = [
        ("缺字检测到 迷宫破局", "迷宫破局（" in text),
        ("模板字面量里的 第、步", "第步（" in text),
        ("JSON 里的字也检查（龘 定位到 copy.json）", "龘（" in text and "copy.json" in text.split("龘（")[1][:120]),
        ("块注释里的 靐 不检查", "靐" not in text),
        ("字重 500 没有对应文件", "字重 500" in text),
        ("字重 700 有对应文件，不报", "字重 700" not in text),
        ("单字成行", "单字成行「脑」" in text),
        ("以标点开头", "文字以标点「，」开头" in text),
        ("超长行", "会被自动换行" in text),
        ("JSX 中文不重复报警", text.count("这是一句写在标签里的超过十六字") == 1),
        ("TSX 比较符 > / return ( 不误判为 JSX 文本", "0 && (" not in text and "return (" not in text),
        ("远程字体", "fonts.googleapis.com" in text),
        ("找到显式加载", "没找到显式加载" not in text),
        ("有缺字时退出码为 1", code == 1),
        ("@fontsource CSS 分片合并 + useLocalFonts + 跳过自动文件/元数据 + 剔除【】全通过",
         code2 == 0 and "2 分片" in text2 and "饕餮" not in text2 and "小节首拍" not in text2 and "【" not in text2),
    ]
    for name, ok in checks:
        print(f"{'✓' if ok else '✗'} {name}")
    passed = sum(ok for _, ok in checks)
    print(f"\n{passed}/{len(checks)} 项通过")
    if passed != len(checks):
        print("\n--- 扫描输出 1 ---\n" + text)
        print("\n--- 扫描输出 2 ---\n" + text2)
    return 0 if passed == len(checks) else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="离线字形扫描（缺字、假粗体、远程字体、中文断行）")
    ap.add_argument("paths", nargs="*", help="要扫描的文件或目录（合成目录、文案数据文件等）")
    ap.add_argument("--font", action="append", default=[],
                    help="字体文件（ttf/otf/ttc/woff/woff2）、@fontsource 字重 CSS、glob 通配符或目录，可重复")
    ap.add_argument("--font-dir", action="append", default=[],
                    help="字体目录（可重复；注意：扫描 @fontsource 时推荐用 --font <pkg>/700.css 避免把未导入字重混入）")
    ap.add_argument("--ext", default=",".join(sorted(DEFAULT_EXT)), help="要扫描的扩展名，逗号分隔")
    ap.add_argument("--extra", default="0123456789", help="额外必须有字形的字符（默认 0-9，计时器和进度数字用）")
    ap.add_argument("--max-line", type=int, default=MAX_LINE_CHARS,
                    help=f"一行最多几个全角字符不手动断行（默认 {MAX_LINE_CHARS}）")
    ap.add_argument("--ascii-all", action="store_true", help="纯 ASCII 字符串也当成画面文字检查")
    ap.add_argument("--strict", action="store_true", help="有任何警告也返回 1")
    ap.add_argument("--selftest", action="store_true", help="用临时生成的字体和代码验算本脚本")
    args = ap.parse_args(argv)
    if TTFont is None:
        print("错误：缺少 fontTools，请先运行：python -m pip install fonttools", file=sys.stderr)
        return 2
    if args.selftest:
        return selftest()
    font_specs = list(args.font) + list(args.font_dir)
    if not font_specs or not args.paths:
        ap.error("需要至少一个 --font / --font-dir 和一个扫描路径")
    exts = {e if e.startswith(".") else "." + e for e in args.ext.split(",") if e}
    try:
        return run_check(font_specs, args.paths, exts, args.extra, args.max_line, args.ascii_all, args.strict)
    except FileNotFoundError as e:
        print(f"错误：找不到 {e}", file=sys.stderr)
        return 2
    except Exception as e:  # 字体文件损坏、woff2 缺 brotli 等
        print(f"错误：{type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
