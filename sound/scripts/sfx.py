#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-source free SFX toolkit (zero API keys required, pure Python stdlib + ffmpeg).

License policy: CC0 only. PDM (Public Domain Mark) results are labelled "PDM" and must be verified
by a human on the source page before use (prep_sfx.py rejects PDM rows unless pdm_verified=true).
CC-BY, BY-NC, Sampling+ and every other license are never searched or offered.

Sources (all free, zero API keys):
  kit:<name>   Offline curated CC0 core kit bundled in assets/cc0-kit/ (6 clips)
  bb:<slug>    Barty-Bart curated CC0 motion-graphics library (103 clips, GitHub raw)
  wz:<id>      wyzowl/sfx-kit studio CC0 1.0 cinema WAV library (320 clips, GitHub raw)
  fs:<id>      Freesound search & HQ preview download (CC0 filter only)
  ov:<id>      Openverse CC multi-source audio search (CC0 + PDM; PDM needs human verification)
  ia:<id>      Internet Archive CC0 / PDM audio (uploader-declared license; always verify by hand)

Commands:
  sfx.py kit [query] [-n N]                                List/search bundled CC0 kit + Barty-Bart catalog
  sfx.py wyzowl "<query>" [--category CAT] [-n N]          Search 320 studio CC0 1.0 cinema WAVs (with sync point)
  sfx.py freesound "<query>" [--sort relevance|downloads|rating|short] [-n N] [--urls]
  sfx.py openverse "<query>" [-n N] [--urls]
  sfx.py archive "<query>" [-n N] [--urls]
  sfx.py search "<query>" [-n N] [--offline] [--urls]
  (--license cc0 is still accepted for old commands; it is the only value)
  sfx.py get <out_dir> <key>... [--credits <csv>]          Parallel copy/download any key prefix
  sfx.py inspect <file>...                                 FFmpeg acoustic audit (dur, onset, tail, LUFS, true peak)
  sfx.py --selftest                                        Run offline deterministic self-test
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_DIR / "assets"
KIT_DIR = ASSETS_DIR / "cc0-kit"
BARTY_MANIFEST = ASSETS_DIR / "barty-manifest.json"
WYZOWL_MANIFEST = ASSETS_DIR / "wyzowl-sounds.json"

BARTY_RAW_BASE = "https://raw.githubusercontent.com/Barty-Bart/motion-graphics/main/skills/sound-effects/sfx/"
WYZOWL_RAW_BASE = "https://raw.githubusercontent.com/wyzowl/sfx-kit/main/"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) sound-skill/2.0"}
CACHE = Path.home() / ".cache" / "sfx-sources"
INDEX = CACHE / "index.json"

# 授权口径：仅 CC0（Openverse / Internet Archive 另含需人工核实的 PDM）。不提供 BY / any 检索。
FS_LICENSE = {"cc0": '"Creative Commons 0"'}
FS_LIC_SHORT = {
    "Creative Commons 0": "CC0",
    "Attribution": "BY",
    "Attribution NonCommercial": "BY-NC",
    "Sampling+": "Sampling+",
}
FS_SORT = {
    "downloads": "Downloads (most first)",
    "rating": "Rating (highest first)",
    "relevance": "Automatic by relevance",
    "short": "Duration (shortest first)",
}
OV_LICENSE = {"cc0": "cc0,pdm"}
PDM_NOTE = "PDM：须人工打开来源页核实公共领域状态"


def openverse_license(raw: str) -> str:
    """Openverse 的 license 字段如实映射：cc0 → CC0，pdm → PDM（不再把 PDM 标成 CC0）。"""
    lic = (raw or "?").strip().upper()
    return {"CC0": "CC0", "PDM": "PDM"}.get(lic, lic)


def archive_license(license_url) -> str:
    """Internet Archive 按 licenseurl 映射：publicdomain/zero → CC0；其余公共领域链接 → PDM（需人工核实）。"""
    if isinstance(license_url, list):
        license_url = " ".join(str(x) for x in license_url)
    url = str(license_url or "").lower()
    if "publicdomain/zero" in url:
        return "CC0"
    return "PDM"


def fetch(url: str, timeout: int = 45, tries: int = 3) -> bytes:
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            if n == tries - 1:
                raise e if isinstance(e, OSError) else OSError(repr(e))
            time.sleep(0.8 + n)
    raise OSError("fetch exhausted")


def load_index() -> dict:
    try:
        return json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_index(rows: list[dict]) -> None:
    if not rows:
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    idx = load_index()
    idx.update({r["key"]: r for r in rows})
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


def _tokenize(query: str) -> list[str]:
    return [t for t in re.split(r"[\s,/_-]+", (query or "").lower().strip()) if t]


def _score_text(tokens: list[str], weighted_fields: list[tuple[str, int]]) -> int:
    if not tokens:
        return 1
    score = 0
    for tok in tokens:
        best = 0
        for text, weight in weighted_fields:
            low = text.lower()
            if tok == low:
                best = max(best, weight * 3)
            elif re.search(rf"\b{re.escape(tok)}\b", low):
                best = max(best, weight * 2)
            elif tok in low:
                best = max(best, weight)
        if best == 0:
            return 0  # require all tokens to match somewhere for precision
        score += best
    return score


def show(rows: list[dict], show_urls: bool = False, show_lic: bool = True, hint: str = "") -> None:
    save_index(rows)
    for r in rows:
        cols = [r["key"], r["title"], r.get("dur", "?")]
        if r.get("stats"):
            cols.append(r["stats"])
        if show_lic:
            cols.append(r.get("license", "?"))
        if r.get("desc"):
            cols.append(r["desc"])
        if show_urls and r.get("preview"):
            cols.append(r["preview"])
        print("\t".join(cols))
    if not rows:
        print("(none)" + hint)


# ---------------------------------------------------------------------------
# 1. Offline Curated CC0 Kit + Barty-Bart Catalog (kit: / bb:)
# ---------------------------------------------------------------------------

def _load_barty_rows() -> list[dict]:
    rows: list[dict] = []
    if not BARTY_MANIFEST.is_file():
        return rows
    data = json.loads(BARTY_MANIFEST.read_text(encoding="utf-8"))

    for item in data.get("default_kit", []):
        if not item.get("bundled") or not item.get("file"):
            continue
        fname = Path(item["file"]).name
        local_path = KIT_DIR / fname
        if not local_path.is_file():
            continue
        stem = local_path.stem
        rows.append({
            "key": f"kit:{stem}",
            "title": f"[{item.get('category', stem)}] {item.get('title', stem)}",
            "dur": "core",
            "stats": "★CORE-OFFLINE",
            "license": "CC0",
            "author": item.get("creator", "Barty-Bart CC0"),
            "source_url": item.get("source_url", "https://github.com/Barty-Bart/motion-graphics"),
            "local_path": str(local_path),
            "url": BARTY_RAW_BASE + item["file"],
            "preview": item.get("source_url", ""),
            "category": item.get("category", stem),
            "desc": f"Human-picked default {item.get('category', stem)} (offline CC0)",
            "_search": [(stem, 6), (item.get("category", ""), 5), (item.get("title", ""), 4), ("core default", 1)],
        })

    for idx_i, item in enumerate(data.get("bundled", [])):
        rel = item.get("file", "")
        if not rel:
            continue
        cat = item.get("category", "misc")
        stem = Path(rel).stem
        slug = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")[:32] or f"clip-{idx_i}"
        dur = item.get("duration_s")
        rows.append({
            "key": f"bb:{cat}-{slug}",
            "title": f"[{cat}] {stem}",
            "dur": f"{float(dur):.2f}s" if dur is not None else "?",
            "stats": "CC0-curated",
            "license": "CC0",
            "author": item.get("attribution", "Freesound/Kenney CC0"),
            "source_url": item.get("source_url", BARTY_RAW_BASE + rel),
            "url": BARTY_RAW_BASE + rel,
            "preview": item.get("source_url", BARTY_RAW_BASE + rel),
            "category": cat,
            "desc": f"{item.get('length', '')} {cat} ({item.get('note', 'CC0')})".strip()[:88],
            "_search": [(cat, 5), (stem, 4), (item.get("length", ""), 2), (item.get("note", ""), 1)],
        })
    return rows


def query_kit(query: str = "", limit: int = 12) -> list[dict]:
    tokens = _tokenize(query)
    scored = []
    for r in _load_barty_rows():
        sc = _score_text(tokens, r["_search"])
        if sc > 0:
            bonus = 100 if r["key"].startswith("kit:") else 0
            scored.append((-(sc + bonus), r))
    scored.sort(key=lambda x: x[0])
    out = []
    for _, r in scored[:limit]:
        clean = {k: v for k, v in r.items() if not k.startswith("_")}
        out.append(clean)
    return out


# ---------------------------------------------------------------------------
# 2. wyzowl/sfx-kit Studio CC0 1.0 Cinema WAV Catalog (wz:)
# ---------------------------------------------------------------------------

def _load_wyzowl_rows() -> list[dict]:
    if not WYZOWL_MANIFEST.is_file():
        return []
    data = json.loads(WYZOWL_MANIFEST.read_text(encoding="utf-8"))
    rows = []
    for s in data.get("sounds", []):
        sid = s.get("id", "")
        rel = s.get("file", "")
        if not sid or not rel:
            continue
        dur = s.get("duration")
        sync_at = (s.get("sync") or {}).get("at")
        lufs = (s.get("level") or {}).get("lufs")
        tags = " ".join(s.get("tags") or [])
        use_for = "; ".join((s.get("use_for") or [])[:3])
        stats_parts = []
        if sync_at is not None:
            stats_parts.append(f"sync@{float(sync_at):.2f}s")
        if lufs is not None:
            stats_parts.append(f"{lufs}LUFS")
        rows.append({
            "key": f"wz:{sid}",
            "title": f"[{s.get('category', 'sfx')}] {s.get('name', sid)}",
            "dur": f"{float(dur):.2f}s" if dur is not None else "?",
            "stats": " ".join(stats_parts) or "WAV-CC0",
            "license": "CC0",
            "author": "wyzowl/sfx-kit (CC0 1.0)",
            "source_url": f"https://github.com/wyzowl/sfx-kit/blob/main/{rel}",
            "url": WYZOWL_RAW_BASE + rel,
            "preview": WYZOWL_RAW_BASE + rel,
            "category": s.get("category", ""),
            "desc": f"{s.get('description', '')} | {use_for}".strip(" |")[:95],
            "_search": [
                (sid, 6),
                (s.get("name", ""), 5),
                (s.get("category", ""), 5),
                (tags, 4),
                (s.get("character", ""), 3),
                (use_for, 3),
                (s.get("description", ""), 2),
            ],
        })
    return rows


def query_wyzowl(query: str, category: str = "", limit: int = 10) -> list[dict]:
    tokens = _tokenize(query)
    cat_low = category.lower().strip()
    scored = []
    for r in _load_wyzowl_rows():
        if cat_low and cat_low not in r["category"].lower():
            continue
        sc = _score_text(tokens, r["_search"])
        if sc > 0:
            scored.append((-sc, r))
    scored.sort(key=lambda x: x[0])
    return [{k: v for k, v in r.items() if not k.startswith("_")} for _, r in scored[:limit]]


# ---------------------------------------------------------------------------
# 3. Freesound Live Scraper (fs:, zero API key)
# ---------------------------------------------------------------------------

def query_freesound(query: str, license_mode: str = "cc0", sort: str = "relevance",
                    limit: int = 8, page: int = 1, pages: int = 2) -> list[dict]:
    q = {"q": query, "s": FS_SORT[sort]}
    if FS_LICENSE[license_mode]:
        q["f"] = "license:" + FS_LICENSE[license_mode]
    page_range = range(page, page + max(1, pages))
    with ThreadPoolExecutor(len(page_range)) as ex:
        htmls = list(ex.map(
            lambda n: fetch("https://freesound.org/search/?" + urllib.parse.urlencode({**q, "page": n})).decode("utf-8", "replace"),
            page_range,
        ))
    rows = []
    seen = set()
    for blk in (b for h in htmls for b in h.split('class="bw-search__result"')[1:]):
        g = lambda k: (re.search(rf'data-{k}="([^"]*)"', blk) or [None, ""])[1]
        sid = g("sound-id")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        lic = re.search(r'title="License: ([^"]+)"', blk)
        rt = re.search(r'aria-label="Average rating of ([\d.]+)"', blk)
        rn = re.search(r'bw-rating__count[^>]*>\((\d+)\)', blk)
        desc = re.search(r'<div class="max-h-60px[^"]*"\s*>\s*(.*?)\s*</div>', blk, re.S)
        user, dl = g("username"), int(g("num-downloads") or 0)
        mp3 = g("mp3").replace("-lq.mp3", "-hq.mp3")
        rows.append({
            "key": f"fs:{sid}",
            "title": html.unescape(g("title")),
            "dur": f"{float(g('duration') or 0):.1f}s",
            "author": user,
            "license": FS_LIC_SHORT.get(lic.group(1), lic.group(1)) if lic else "?",
            "source_url": f"https://freesound.org/people/{user}/sounds/{sid}/",
            "preview": mp3,
            "url": mp3,
            "downloads": dl,
            "stats": f"↓{dl} ★{rt[1]}({rn[1]})" if rt and rn else f"↓{dl} ★-",
            "desc": html.unescape(re.sub(r"<[^>]+>|\s+", " ", desc[1])).strip()[:90] if desc else "",
        })
    if sort == "relevance":
        rows.sort(key=lambda r: -r["downloads"])
    return rows[:limit]


# ---------------------------------------------------------------------------
# 4. Openverse Multi-Source CC Audio API (ov:, zero API key)
# ---------------------------------------------------------------------------

def query_openverse(query: str, license_mode: str = "cc0", limit: int = 8) -> list[dict]:
    params: dict[str, str | int] = {"q": query, "page_size": max(limit, 10)}
    if OV_LICENSE[license_mode]:
        params["license"] = OV_LICENSE[license_mode]
    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode(params)
    data = json.loads(fetch(url, timeout=25).decode("utf-8", "replace"))
    rows = []
    for item in data.get("results", []):
        oid = item.get("id", "")
        audio_url = item.get("url") or ""
        if not oid or not audio_url:
            continue
        dur_ms = item.get("duration")
        dur_str = f"{dur_ms / 1000.0:.1f}s" if isinstance(dur_ms, (int, float)) and dur_ms > 0 else "?"
        lic = openverse_license(item.get("license"))
        src = item.get("source") or "openverse"
        tags = ", ".join(t.get("name", "") for t in (item.get("tags") or [])[:5] if isinstance(t, dict))
        rows.append({
            "key": f"ov:{oid[:12]}",
            "title": item.get("title") or oid[:12],
            "dur": dur_str,
            "stats": f"src:{src}",
            "license": lic,
            "author": item.get("creator") or src,
            "source_url": item.get("foreign_landing_url") or audio_url,
            "preview": audio_url,
            "url": audio_url,
            "desc": tags[:90],
        })
    return rows[:limit]


# ---------------------------------------------------------------------------
# 5. Internet Archive Public-Domain / CC0 Audio API (ia:, zero API key)
# ---------------------------------------------------------------------------

def query_archive(query: str, limit: int = 8) -> list[dict]:
    q = (
        f'mediatype:audio AND (title:({query}) OR subject:({query})) '
        f'AND -collection:librivoxaudio '
        f'AND (licenseurl:*zero* OR licenseurl:*publicdomain*)'
    )
    params = [
        ("q", q),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("fl[]", "downloads"),
        ("fl[]", "description"),
        ("fl[]", "licenseurl"),
        ("rows", str(limit)),
        ("output", "json"),
    ]
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
    data = json.loads(fetch(url, timeout=25).decode("utf-8", "replace"))
    rows = []
    for doc in data.get("response", {}).get("docs", []):
        ident = doc.get("identifier", "")
        if not ident:
            continue
        desc_raw = doc.get("description") or ""
        if isinstance(desc_raw, list):
            desc_raw = " ".join(str(x) for x in desc_raw)
        creator = doc.get("creator") or "Internet Archive"
        if isinstance(creator, list):
            creator = ", ".join(str(x) for x in creator)
        dl = int(doc.get("downloads") or 0)
        rows.append({
            "key": f"ia:{ident}",
            "title": str(doc.get("title") or ident)[:64],
            "dur": "meta",
            "stats": f"↓{dl} IA·上传者自填授权，需人工核实",
            "license": archive_license(doc.get("licenseurl")),
            "author": str(creator)[:48],
            "source_url": f"https://archive.org/details/{ident}",
            "preview": f"https://archive.org/details/{ident}",
            "url": f"ia-resolve:{ident}",
            "desc": re.sub(r"<[^>]+>|\s+", " ", str(desc_raw)).strip()[:88],
        })
    return rows[:limit]


def _resolve_archive_audio(ident: str) -> tuple[str, str]:
    meta = json.loads(fetch(f"https://archive.org/metadata/{urllib.parse.quote(ident)}", timeout=30).decode("utf-8", "replace"))
    files = meta.get("files") or []
    exts = (".wav", ".ogg", ".mp3", ".flac")
    best = None
    for ext in exts:
        for f in files:
            name = f.get("name", "")
            if name.lower().endswith(ext) and f.get("source") in ("original", "derivative", None):
                size = int(f.get("size") or 0)
                if 1000 <= size <= 25_000_000:
                    best = name
                    break
        if best:
            break
    if not best:
        raise OSError(f"no suitable audio file (<=25MB) found in archive item {ident}")
    return f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(best)}", Path(best).suffix


# ---------------------------------------------------------------------------
# Download / Copy (`get`) + Automatic Credits CSV
# ---------------------------------------------------------------------------

# sfx-credits.csv 统一列（与 music-graphic-video/scripts/prep_sfx.py 的 CREDITS_COLS 保持一致）。
# sfx.py 写“下载台账”（通常在 downloads/sfx/），prep_sfx.py 写“入库台账”（public/<slug>/sfx/）；
# 两者都按 file 列合并写入，即使指向同一个 CSV 也不会互相丢行丢列。
CREDITS_COLS = ["name", "file", "duration", "peak_dbfs", "license", "source_url", "author", "title", "key", "src", "note"]


def _credit_key(row: dict) -> str:
    return (row.get("file") or "").strip() or (row.get("name") or "").strip()


def merge_credits(csv_path: Path, entries: list[dict]) -> None:
    """按 file 列合并写入：保留已有行与未知列，同一文件只用新条目的非空值覆盖。"""
    if not entries:
        return
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    fields = list(CREDITS_COLS)
    if csv_path.is_file():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for col in reader.fieldnames or []:
                if col and col not in fields:
                    fields.append(col)
            rows = [{k: v for k, v in r.items() if k} for r in reader]
    index = {_credit_key(r): i for i, r in enumerate(rows) if _credit_key(r)}
    for e in entries:
        for col in e:
            if col and col not in fields:
                fields.append(col)
        k = _credit_key(e)
        if k and k in index:
            target = rows[index[k]]
            for col, val in e.items():
                if val not in (None, ""):
                    target[col] = val
        else:
            rows.append(dict(e))
            if k:
                index[k] = len(rows) - 1
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({f: r.get(f) or "" for f in fields})


def cmd_get(a) -> int:
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    idx = load_index()
    # Always preload offline catalogs so `get` works even without prior search
    for r in _load_barty_rows() + _load_wyzowl_rows():
        idx.setdefault(r["key"], {k: v for k, v in r.items() if not k.startswith("_")})

    def one(key: str):
        src, sep, ref = key.partition(":")
        if not sep or src not in ("kit", "bb", "wz", "fs", "ov", "ia"):
            return key, None, "unsupported key prefix (expected kit:/bb:/wz:/fs:/ov:/ia:)", None
        r = idx.get(key)
        if not r:
            return key, None, "unknown key — run search/freesound/openverse/archive first", None

        slug = re.sub(r"[^\w]+", "-", r.get("title", ref)).strip("-")[:38]
        if r.get("local_path") and Path(r["local_path"]).is_file():
            src_file = Path(r["local_path"])
            dst = out / f"{src}_{ref}{src_file.suffix}"
            if not dst.exists():
                shutil.copy2(src_file, dst)
        else:
            dl_url = r["url"]
            ext = Path(urllib.parse.urlparse(dl_url).path).suffix or ".mp3"
            if dl_url.startswith("ia-resolve:"):
                dl_url, ext = _resolve_archive_audio(dl_url.split(":", 1)[1])
            safe_ref = re.sub(r"[^\w-]+", "-", ref)[:32]
            dst = out / f"{src}_{safe_ref}{'_' + slug if slug else ''}{ext}"
            if not dst.exists():
                tmp = dst.with_suffix(dst.suffix + ".part")
                tmp.write_bytes(fetch(dl_url, timeout=180))
                tmp.rename(dst)

        lic = r.get("license", "CC0")
        if lic == "CC0":
            note = "IA 授权为上传者自填，需人工核实" if src == "ia" else None
        elif lic == "PDM":
            note = f"{PDM_NOTE}：{r.get('source_url', '')}"
        else:
            note = f"非 CC0（{lic}），不可入库"
        credit_row = {
            "name": dst.stem,
            "file": dst.name,
            "key": key,
            "title": r.get("title", ""),
            "license": lic,
            "author": r.get("author", ""),
            "source_url": r.get("source_url", r.get("url", "")),
            "src": r.get("url", ""),
            "note": note or "",
        }
        return key, dst, note, credit_row

    def safe(key: str):
        try:
            return one(key)
        except Exception as e:
            return key, None, repr(e), None

    credit_rows = []
    failed = 0
    with ThreadPoolExecutor(6) as ex:
        for key, dst, note, crow in ex.map(safe, a.keys):
            if not dst:
                failed += 1
                print(f"FAIL {key}: {note}")
            else:
                credit_rows.append(crow)
                print(f"{dst.name}  [{note}]" if note else dst.name)

    if a.credits and credit_rows:
        merge_credits(Path(a.credits), credit_rows)
        print(f"Updated credits (merged): {a.credits}")
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# FFmpeg Acoustic Inspector (`inspect`) — so the agent never flies blind
# ---------------------------------------------------------------------------

def inspect_file(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(str(path))
    p = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=sample_rate,channels,codec_name",
            "-of", "json", str(path),
        ],
        # ffmpeg/ffprobe 输出 UTF-8；显式指定，避免 Windows 中文系统按 GBK 解码中文路径时报错
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    meta = json.loads(p.stdout)
    dur = float(meta.get("format", {}).get("duration") or 0.0)
    stream = (meta.get("streams") or [{}])[0]

    # Measure integrated loudness, true peak, and silence edges
    af = "silencedetect=noise=-45dB:d=0.04,ebur128=peak=true,volumedetect"
    f = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", af, "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    log = f.stderr or ""
    lead_sil = 0.0
    m_start = re.search(r"silence_start:\s*([\d.]+)\s*\n[^\n]*silence_end:\s*([\d.]+)", log)
    if m_start and float(m_start.group(1)) <= 0.03:
        lead_sil = float(m_start.group(2))
    sil_starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", log)]
    active_end = sil_starts[-1] if sil_starts and sil_starts[-1] > lead_sil + 0.05 else dur
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", log)
    m_i = re.search(r"Integrated loudness:[\s\S]*?I:\s*([-\d.]+)\s*LUFS", log)
    m_tp = re.search(r"True peak:[\s\S]*?Peak:\s*([-\d.]+)\s*dBFS", log)
    return {
        "file": path.name,
        "dur_s": round(dur, 3),
        "lead_sil_s": round(lead_sil, 3),
        "active_end_s": round(active_end, 3),
        "peak_dbfs": float(m_max.group(1)) if m_max else None,
        "lufs": float(m_i.group(1)) if m_i else None,
        "true_peak": float(m_tp.group(1)) if m_tp else None,
        "sr": int(stream.get("sample_rate") or 0),
        "ch": int(stream.get("channels") or 0),
    }


def cmd_inspect(a) -> int:
    print("file\tdur\tlead_sil\tactive_end\tpeak_dBFS\tLUFS\tTP_dBTP\tformat")
    for fp in a.files:
        info = inspect_file(Path(fp))
        pk = f"{info['peak_dbfs']:.1f}" if info["peak_dbfs"] is not None else "-"
        lf = f"{info['lufs']:.1f}" if info["lufs"] is not None else "-"
        tp = f"{info['true_peak']:.1f}" if info["true_peak"] is not None else "-"
        print(f"{info['file']}\t{info['dur_s']:.3f}s\t{info['lead_sil_s']:.3f}s\t{info['active_end_s']:.3f}s\t{pk}\t{lf}\t{tp}\t{info['sr']}Hz/{info['ch']}ch")
    return 0


# ---------------------------------------------------------------------------
# Unified Multi-Source Search (`search`) & Individual Subcommands
# ---------------------------------------------------------------------------

def cmd_search(a) -> int:
    per = max(2, a.n)
    all_rows: list[dict] = []
    all_rows.extend(query_kit(a.query, limit=min(4, per)))
    all_rows.extend(query_wyzowl(a.query, limit=min(6, per)))

    if not a.offline:
        tasks = [
            ("freesound", lambda: query_freesound(a.query, license_mode=a.license, limit=min(5, per), pages=1)),
            ("openverse", lambda: query_openverse(a.query, license_mode=a.license, limit=min(4, per))),
        ]
        with ThreadPoolExecutor(2) as ex:
            futs = [(name, ex.submit(fn)) for name, fn in tasks]
            for name, fut in futs:
                try:
                    all_rows.extend(fut.result(timeout=20))
                except Exception as e:
                    print(f"[warn] {name} skipped: {e}", file=sys.stderr)

    show(all_rows, show_urls=a.urls, show_lic=True)
    return 0


def selftest() -> int:
    checks = []
    kit_rows = query_kit("whoosh", limit=5)
    checks.append(("Offline kit search returns kit:whoosh", any(r["key"] == "kit:whoosh" for r in kit_rows)))

    wz_rows = query_wyzowl("whoosh fast", limit=5)
    checks.append(("Offline wyzowl search returns studio CC0 hits", len(wz_rows) >= 2 and all(r["key"].startswith("wz:") for r in wz_rows)))

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "sfx_out"
        cred_csv = out_dir / "sfx-credits.csv"
        ns = argparse.Namespace(out_dir=str(out_dir), keys=["kit:whoosh", "kit:click"], credits=str(cred_csv))
        rc = cmd_get(ns)
        copied = (out_dir / "kit_whoosh.ogg").is_file() and (out_dir / "kit_click.ogg").is_file()
        checks.append(("kit: local copy + sfx-credits.csv generation", rc == 0 and copied and cred_csv.is_file()))

        info = inspect_file(out_dir / "kit_whoosh.ogg")
        checks.append(("FFmpeg inspect measures duration & peak", info["dur_s"] > 0.05 and info["peak_dbfs"] is not None))

        # 与 prep_sfx.py 共用同一个 sfx-credits.csv 时不丢列：先写一行 prep_sfx 风格记录，再 get 进同一文件
        shared = Path(tmp) / "shared"
        shared.mkdir()
        shared_csv = shared / "sfx-credits.csv"
        shared_csv.write_text(
            "name,file,duration,peak_dbfs,license,source_url,author,src,note\n"
            "sfx_marker,sfx_marker.wav,0.320,-6.0,CC0,https://freesound.org/s/428338/,fs,archived,粗记号笔扫纸\n",
            encoding="utf-8",
        )
        rc2 = cmd_get(argparse.Namespace(out_dir=str(shared), keys=["kit:whoosh"], credits=str(shared_csv)))
        with shared_csv.open("r", encoding="utf-8", newline="") as fh:
            merged = {r["file"]: r for r in csv.DictReader(fh)}
        old = merged.get("sfx_marker.wav", {})
        checks.append(("Shared sfx-credits.csv keeps prep_sfx columns (duration/peak/src/note)",
                       rc2 == 0 and set(merged) == {"sfx_marker.wav", "kit_whoosh.ogg"}
                       and old.get("duration") == "0.320" and old.get("peak_dbfs") == "-6.0"
                       and old.get("note") == "粗记号笔扫纸" and merged["kit_whoosh.ogg"].get("key") == "kit:whoosh"))

    checks.append(("Openverse PDM stays PDM (never relabelled CC0)",
                   openverse_license("pdm") == "PDM" and openverse_license("cc0") == "CC0"
                   and openverse_license("by") == "BY"))
    checks.append(("Internet Archive licenseurl mapping (zero → CC0, mark/other PD → PDM)",
                   archive_license("http://creativecommons.org/publicdomain/zero/1.0/") == "CC0"
                   and archive_license("https://creativecommons.org/publicdomain/mark/1.0/") == "PDM"
                   and archive_license(["http://creativecommons.org/licenses/publicdomain/"]) == "PDM"))
    checks.append(("License search modes locked to CC0 (no BY / any)",
                   set(FS_LICENSE) == {"cc0"} and set(OV_LICENSE) == {"cc0"}
                   and "by" not in OV_LICENSE["cc0"].split(",")))

    passed = sum(1 for _, ok in checks if ok)
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"\n{passed}/{len(checks)} passed")
    return 0 if passed == len(checks) else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true", help="Run offline deterministic self-test")
    sp = ap.add_subparsers(dest="cmd")

    p_kit = sp.add_parser("kit", help="List/search bundled CC0 core kit + Barty-Bart 103 CC0 clips")
    p_kit.add_argument("query", nargs="?", default="")
    p_kit.add_argument("-n", type=int, default=12)
    p_kit.add_argument("--urls", action="store_true")

    p_wz = sp.add_parser("wyzowl", help="Search 320 studio CC0 1.0 WAVs (wyzowl/sfx-kit)")
    p_wz.add_argument("query", nargs="?", default="")
    p_wz.add_argument("--category", default="")
    p_wz.add_argument("-n", type=int, default=10)
    p_wz.add_argument("--urls", action="store_true")

    p_fs = sp.add_parser("freesound", help="Search Freesound (zero API key)")
    p_fs.add_argument("query")
    p_fs.add_argument("--license", choices=FS_LICENSE, default="cc0", help="CC0 only (kept for old commands)")
    p_fs.add_argument("--sort", choices=FS_SORT, default="relevance")
    p_fs.add_argument("-n", type=int, default=8)
    p_fs.add_argument("-p", "--page", type=int, default=1)
    p_fs.add_argument("--pages", type=int, default=2)
    p_fs.add_argument("--urls", action="store_true")

    p_ov = sp.add_parser("openverse", help="Search Openverse audio: CC0 + PDM (PDM needs human verification)")
    p_ov.add_argument("query")
    p_ov.add_argument("--license", choices=OV_LICENSE, default="cc0", help="CC0 + PDM only (kept for old commands)")
    p_ov.add_argument("-n", type=int, default=8)
    p_ov.add_argument("--urls", action="store_true")

    p_ia = sp.add_parser("archive", help="Search Internet Archive CC0/PDM audio (uploader-declared; verify by hand)")
    p_ia.add_argument("query")
    p_ia.add_argument("-n", type=int, default=8)
    p_ia.add_argument("--urls", action="store_true")

    p_s = sp.add_parser("search", help="Unified search across kit + wyzowl + freesound + openverse")
    p_s.add_argument("query")
    p_s.add_argument("--license", choices=FS_LICENSE, default="cc0", help="CC0 only (kept for old commands)")
    p_s.add_argument("-n", type=int, default=8)
    p_s.add_argument("--offline", action="store_true", help="Only search offline kit + wyzowl catalogs")
    p_s.add_argument("--urls", action="store_true")

    p_g = sp.add_parser("get", help="Parallel copy/download any key(s): kit:/bb:/wz:/fs:/ov:/ia:")
    p_g.add_argument("out_dir")
    p_g.add_argument("keys", nargs="+")
    p_g.add_argument("--credits", default="", help="Optional path to write/merge sfx-credits.csv")

    p_i = sp.add_parser("inspect", help="Measure duration, leading silence, tail, peak, and LUFS via ffmpeg")
    p_i.add_argument("files", nargs="+")

    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.cmd:
        ap.print_help()
        return 2

    try:
        if a.cmd == "kit":
            show(query_kit(a.query, limit=a.n), show_urls=a.urls)
            return 0
        if a.cmd == "wyzowl":
            show(query_wyzowl(a.query, category=a.category, limit=a.n), show_urls=a.urls)
            return 0
        if a.cmd == "freesound":
            show(query_freesound(a.query, a.license, a.sort, a.n, a.page, a.pages), show_urls=a.urls)
            return 0
        if a.cmd == "openverse":
            show(query_openverse(a.query, a.license, a.n), show_urls=a.urls)
            return 0
        if a.cmd == "archive":
            show(query_archive(a.query, a.n), show_urls=a.urls)
            return 0
        if a.cmd == "search":
            return cmd_search(a)
        if a.cmd == "get":
            return cmd_get(a)
        if a.cmd == "inspect":
            return cmd_inspect(a)
    except OSError as e:
        hint = (" — try the offline catalogs (search --offline / kit / wyzowl) or openverse;"
                " if you need a proxy, set HTTPS_PROXY before running") if a.cmd in ("freesound", "search", "archive", "openverse", "get") else ""
        sys.exit(f"network error: {getattr(e, 'reason', e)}{hint}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
