#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音效预处理：去头尾静音 → 按动作截短 → 5 ms 淡入 + 短淡出 → 峰值归一化 → 48 kHz 立体声 WAV，并记录许可证。

用法：
  批量（推荐）：python prep_sfx.py --manifest sfx.csv --out-dir public/<合成名>/sfx [--peak -6] [--allow-license MIT]
  直通复用池：  python prep_sfx.py --manifest assets/sfx/tactile-sfx-manifest.csv --out-dir public/<合成名>/sfx [--passthrough]
  单个文件：    python prep_sfx.py 原始.wav -o public/<合成名>/sfx/click.wav --max 0.25 --license CC0 --source URL [--credits public/<合成名>/sfx/sfx-credits.csv]
  自检：        python prep_sfx.py --selftest

清单 CSV 的列（第一行是表头）：
  name,src,max_len,fade_out,license,source_url,author,note[,passthrough]
  - name：输出文件名（不带扩展名），例如 stamp_hit
  - src：本地文件路径，或 https:// 远程样本 URL（如 https://remotion.media/page-turn.wav，需先通过许可证校验再下载到临时目录）
  - max_len：截短后的最长秒数，按动作给：点击 0.12～0.20、记号笔/划线 0.25～0.35、便签/翻页 0.30～0.50、印章 0.30～0.45、转场/Boom 0.50～0.85
  - fade_out：淡出秒数，留空时取 max_len 的 25%（不超过 0.12 s）
  - license：只接受 CC0（含 “CC0 1.0”“Creative Commons 0”等写法）；放行 MIT 等需传 --allow-license MIT
  - passthrough（可选）：设为 true/1/yes/copy 时直接拷贝已处理成品（防二次去静音与二次淡出劣化），仍实测时长与峰值并写入 sfx-credits.csv

为什么用峰值归一化：BS.1770 的响度按 400 ms 一块来测，短于 0.4 秒的音效测不出有效的综合响度。
统一到 -6 dBFS 峰值以后，混音电平在 Remotion 里按重冲击（-6~-9 dB）与轻触觉（-14~-18 dB）分层调 volume。

依赖：ffmpeg / ffprobe（PATH 里，或用环境变量 FFMPEG / FFPROBE 指定），Python 3.8+。
退出码：0 全部成功；1 有文件被拒绝或处理失败；2 参数错误。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")
CC0_ALIASES = ("CC0", "CREATIVECOMMONS0", "CCZERO", "PUBLICDOMAINDEDICATION")
CREDITS_COLS = ["name", "file", "duration", "peak_dbfs", "license", "source_url", "author", "src", "note"]
PASSTHROUGH_TRUE = {"1", "true", "yes", "y", "copy", "passthrough"}
HTTP_USER_AGENT = "music-graphic-video-prep-sfx/1.0"


class SfxError(Exception):
    pass


def run(cmd: list) -> str:
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        tail = p.stderr.decode("utf-8", "replace").strip().splitlines()[-4:]
        raise SfxError("ffmpeg 失败：" + " / ".join(tail))
    return p.stderr.decode("utf-8", "replace")


def duration(path: str) -> float:
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise SfxError(f"读不了 {path}：" + p.stderr.decode("utf-8", "replace").strip())
    return float((json.loads(p.stdout or b"{}").get("format") or {}).get("duration") or 0.0)


def peak_db(path: str) -> float:
    log = run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-af", "volumedetect", "-f", "null", "-"])
    m = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", log)
    if not m or m.group(1) == "-inf":
        return float("-inf")
    return float(m.group(1))


def license_ok(lic: str, allowed: list) -> bool:
    norm = re.sub(r"[\s\-_.]", "", (lic or "").upper())
    if any(norm.startswith(a) for a in CC0_ALIASES):
        return True
    return any(norm == re.sub(r"[\s\-_.]", "", a.upper()) for a in allowed)


def is_url(src: str) -> bool:
    return bool(re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", src.strip()))


def download_remote(url: str, dst_dir: str, timeout: float = 20.0) -> str:
    """下载 https:// 远程音效到临时目录（拒绝非 https 协议）。"""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise SfxError(f"仅支持 https:// 远程音效地址，收到：{url}")
    ext = os.path.splitext(parsed.path)[1].lower()
    if ext not in (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".aif", ".aiff"):
        ext = ".audio"
    dst = os.path.join(dst_dir, "remote_src" + ext)
    req = urllib.request.Request(url.strip(), headers={"User-Agent": HTTP_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SfxError(f"下载失败（{url}）：{e}") from e
    if not data:
        raise SfxError(f"下载内容为空：{url}")
    with open(dst, "wb") as fh:
        fh.write(data)
    return dst


def passthrough_copy(src: str, dst: str) -> dict:
    """直通复用已处理成品音效：不重复裁剪与淡出，仍校验文件有效性并实测时长与峰值。"""
    if not os.path.isfile(src):
        raise SfxError(f"找不到源文件 {src}")
    before = duration(src)
    if before <= 0.005:
        raise SfxError(f"直通源文件无效或过短：{src}")
    pk = peak_db(src)
    if pk == float("-inf"):
        raise SfxError(f"直通源文件为纯静音：{src}")
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)
    warn = f"峰值 {pk:.1f} dBFS 高于 -5.0 dBFS" if pk > -5.0 else ""
    return {"before": before, "after": before, "fade_out": 0.0, "gain": 0.0, "peak": pk,
            "passthrough": True, "warn": warn}


def process(src: str, dst: str, max_len: float, fade_out: float | None, peak: float, threshold: float) -> dict:
    if not os.path.isfile(src):
        raise SfxError(f"找不到源文件 {src}")
    if max_len <= 0:
        raise SfxError("max_len 必须大于 0")
    fo_req = fade_out if fade_out is not None else min(0.12, 0.25 * max_len)
    fo_req = max(0.005, min(fo_req, max_len * 0.9))
    before = duration(src)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        trimmed = os.path.join(d, "trim.wav")
        faded = os.path.join(d, "faded.wav")
        trim_chain = ",".join([
            "aformat=sample_fmts=fltp:channel_layouts=stereo",
            "aresample=48000",
            f"silenceremove=start_periods=1:start_threshold={threshold}dB:start_silence=0.005",
            "areverse",
            f"silenceremove=start_periods=1:start_threshold={threshold}dB:start_silence=0.02",
            "areverse",
            f"atrim=0:{max_len}",
        ])
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-af", trim_chain, "-c:a", "pcm_f32le", trimmed])
        after = duration(trimmed)
        if after <= 0.005:
            raise SfxError(f"整段都低于 {threshold} dB，去静音后什么都不剩，检查文件或调低 --threshold")
        # 淡出时长同时不超过去静音后实际音频时长的 40%
        fo = min(fo_req, after * 0.4)
        fi = min(0.005, after * 0.2)
        fade_chain = ",".join([
            f"afade=t=in:d={fi:.6f}",
            "areverse", f"afade=t=in:d={fo:.6f}", "areverse",
            "volumedetect",
        ])
        log = run([FFMPEG, "-hide_banner", "-nostats", "-y", "-i", trimmed, "-af", fade_chain, "-c:a", "pcm_f32le", faded])
        m = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", log)
        p0 = float("-inf") if (not m or m.group(1) == "-inf") else float(m.group(1))
        if p0 == float("-inf"):
            raise SfxError("处理后是纯静音")
        gain = peak - p0
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", faded, "-af", f"volume={gain:.2f}dB",
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", dst])
    return {"before": before, "after": duration(dst), "fade_out": fo, "gain": gain, "peak": peak_db(dst),
            "passthrough": False, "warn": ""}


def process_or_copy(src: str, dst: str, max_len: float | None, fade_out: float | None,
                    peak: float, threshold: float, passthrough: bool) -> dict:
    if is_url(src):
        with tempfile.TemporaryDirectory() as td:
            local = download_remote(src, td)
            if passthrough:
                return passthrough_copy(local, dst)
            if max_len is None:
                raise SfxError("非直通模式需要 max_len")
            return process(local, dst, max_len, fade_out, peak, threshold)
    if passthrough:
        return passthrough_copy(src, dst)
    if max_len is None:
        raise SfxError("非直通模式需要 max_len")
    return process(src, dst, max_len, fade_out, peak, threshold)


def _rel(path: str, start: str | None = None) -> str:
    try:
        return os.path.relpath(path) if start is None else os.path.relpath(path, start)
    except ValueError:
        return path


def write_credits(path: str, rows: list) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CREDITS_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CREDITS_COLS})


def upsert_credit(path: str, entry: dict) -> None:
    """在单文件模式下创建或按 name 更新 sfx-credits.csv。"""
    rows = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    replaced = False
    for idx, r in enumerate(rows):
        if (r.get("name") or "").strip() == entry.get("name"):
            rows[idx] = entry
            replaced = True
            break
    if not replaced:
        rows.append(entry)
    write_credits(path, rows)


def _row_passthrough(row: dict, global_passthrough: bool) -> bool:
    if global_passthrough:
        return True
    v = (row.get("passthrough") or row.get("mode") or "").strip().lower()
    return v in PASSTHROUGH_TRUE


def batch(manifest: str, out_dir: str, peak: float, threshold: float, allowed: list,
          credits: str | None, global_passthrough: bool = False) -> int:
    base = os.path.dirname(os.path.abspath(manifest))
    with open(manifest, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    need = {"name", "src", "max_len", "license"}
    if not rows or not need.issubset(rows[0].keys()):
        raise SfxError(f"清单缺少列：{', '.join(sorted(need))}（第一行必须是表头）")
    done, bad = [], 0
    print("| 名称 | 原长 | 处理后 | 淡出 | 增益 | 峰值 | 许可证 | 结果 |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        name = (r.get("name") or "").strip()
        lic = (r.get("license") or "").strip()
        if not name:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", name):
            print(f"| {name} | — | — | — | — | — | {lic} | 拒绝：name 只能用字母、数字、下划线和连字符 |")
            bad += 1
            continue
        if not license_ok(lic, allowed):
            print(f"| {name} | — | — | — | — | — | {lic or '（空）'} | 拒绝：不是 CC0，换素材或用 --allow-license 明确放行 |")
            bad += 1
            continue
        raw_src = r["src"].strip()
        if is_url(raw_src):
            src = raw_src
        elif os.path.isabs(raw_src):
            src = raw_src
        else:
            cand = os.path.join(base, raw_src)
            src = cand if os.path.isfile(cand) else (raw_src if os.path.isfile(raw_src) else cand)
        dst = os.path.join(out_dir, f"{name}.wav")
        pt = _row_passthrough(r, global_passthrough)
        try:
            fo = (r.get("fade_out") or "").strip()
            ml_raw = (r.get("max_len") or "").strip()
            ml = float(ml_raw) if ml_raw else None
            res = process_or_copy(src, dst, ml, float(fo) if fo else None, peak, threshold, pt)
        except (SfxError, ValueError) as e:
            print(f"| {name} | — | — | — | — | — | {lic} | 失败：{e} |")
            bad += 1
            continue
        mode_tag = "直通复制" if res["passthrough"] else "已写入"
        warn_suffix = f"（⚠ {res['warn']}）" if res.get("warn") else ""
        fade_str = "直通" if res["passthrough"] else f"{res['fade_out']:.3f} s"
        gain_str = "0.0 dB" if res["passthrough"] else f"{res['gain']:+.1f} dB"
        print(f"| {name} | {res['before']:.2f} s | {res['after']:.3f} s | {fade_str} | "
              f"{gain_str} | {res['peak']:.1f} dBFS | {lic} | {mode_tag} {_rel(dst)}{warn_suffix} |")
        done.append({"name": name, "file": _rel(dst, out_dir), "duration": f"{res['after']:.3f}",
                     "peak_dbfs": f"{res['peak']:.1f}", "license": lic, "source_url": r.get("source_url", ""),
                     "author": r.get("author", ""), "src": r["src"], "note": r.get("note", "")})
    credits = credits or os.path.join(out_dir, "sfx-credits.csv")
    if done:
        write_credits(credits, done)
        print(f"\n来源与许可证记录：{_rel(credits)}")
    return 1 if bad else 0


def selftest() -> int:
    results = []

    def check(name, ok, detail):
        results.append(ok)
        print(f"{'✓' if ok else '✗'} {name}：{detail}")

    with tempfile.TemporaryDirectory() as d:
        raw = os.path.join(d, "raw.wav")
        # 0.5 s 静音 + 0.3 s 噪声脉冲（指数衰减）+ 1.0 s 静音，峰值约 -12 dBFS
        expr = "if(between(t,0.5,0.8),0.25*(2*random(0)-1)*exp(-12*(t-0.5)),0)"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", f"aevalsrc='{expr}':s=44100:d=1.8", "-c:a", "pcm_s16le", raw])
        out = os.path.join(d, "hit.wav")
        res = process(raw, out, 0.25, None, -6.0, -50.0)
        check("截短", 0.2 <= res["after"] <= 0.26, f"原长 {res['before']:.2f} s，max_len 0.25 → {res['after']:.3f} s")
        check("峰值归一化", abs(res["peak"] + 6.0) <= 0.3, f"目标 -6 dBFS，实测 {res['peak']:.2f}")
        out2 = os.path.join(d, "full.wav")
        res2 = process(raw, out2, 5.0, 0.5, -6.0, -50.0)
        check("去头尾静音", 0.2 <= res2["after"] <= 0.36, f"0.5 s 静音 + 0.3 s 声音 + 1.0 s 静音 → {res2['after']:.3f} s")
        check("淡出上限 40%", res2["fade_out"] <= res2["after"] * 0.4 + 1e-4,
              f"请求 fade_out=0.5 s，实际时长 {res2['after']:.3f} s → 淡出 {res2['fade_out']:.3f} s")

        # 测试直通复制模式：时长与二进制内容保持原样，避免二次裁剪劣化
        pt_out = os.path.join(d, "pt_hit.wav")
        res_pt = passthrough_copy(out, pt_out)
        with open(out, "rb") as f1, open(pt_out, "rb") as f2:
            same_bytes = f1.read() == f2.read()
        check("直通模式无二次劣化", res_pt["passthrough"] and same_bytes and abs(res_pt["after"] - res["after"]) < 1e-6,
              f"二进制一致，时长保持 {res_pt['after']:.3f} s，峰值 {res_pt['peak']:.1f} dBFS")

        # 测试非 https URL 被拒绝
        rejected_http = False
        try:
            download_remote("http://example.invalid/test.wav", d)
        except SfxError:
            rejected_http = True
        check("拒绝非 https URL", rejected_http, "http:// 默认被拦截")

        # 测试离线 mock 验证 https:// 远程样本下载（含 User-Agent）→ 归一化闭环（不依赖外网或本地端口）
        with open(raw, "rb") as fh:
            raw_bytes = fh.read()
        seen_ua = []

        def _fake_urlopen(req, timeout=20.0):  # noqa: ARG001
            seen_ua.append(req.get_header("User-agent"))
            return io.BytesIO(raw_bytes)

        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            url_out = os.path.join(d, "from_url.wav")
            res_u = process_or_copy("https://remotion.media/page-turn.wav", url_out, 0.25, None, -6.0, -50.0, False)
        check("HTTPS 远程样本下载与归一化闭环",
              os.path.isfile(url_out) and abs(res_u["peak"] + 6.0) <= 0.3 and seen_ua == [HTTP_USER_AGENT],
              f"UA={seen_ua[0] if seen_ua else 'none'}，下载后时长 {res_u['after']:.3f} s，峰值 {res_u['peak']:.2f} dBFS")

        # 测试单文件模式追加/更新 sfx-credits.csv
        single_cred = os.path.join(d, "single_credits.csv")
        upsert_credit(single_cred, {"name": "click", "file": "click.wav", "duration": "0.250",
                                    "peak_dbfs": "-6.0", "license": "CC0", "source_url": "https://example.org/c",
                                    "author": "a", "src": raw, "note": "n1"})
        upsert_credit(single_cred, {"name": "click", "file": "click.wav", "duration": "0.240",
                                    "peak_dbfs": "-6.0", "license": "CC0", "source_url": "https://example.org/c",
                                    "author": "a", "src": raw, "note": "n2"})
        with open(single_cred, "r", encoding="utf-8", newline="") as fh:
            cred_rows = list(csv.DictReader(fh))
        check("单文件模式写入/更新 sfx-credits.csv", len(cred_rows) == 1 and cred_rows[0]["note"] == "n2",
              f"行数={len(cred_rows)}，note={cred_rows[0]['note']}")

        manifest_dir = os.path.join(d, "sub")
        os.makedirs(manifest_dir, exist_ok=True)
        manifest = os.path.join(manifest_dir, "sfx.csv")
        with open(manifest, "w", encoding="utf-8", newline="") as fh:
            fh.write("name,src,max_len,fade_out,license,source_url,author,note,passthrough\n")
            fh.write("ok_hit,../raw.wav,0.3,,CC0 1.0,https://example.org/1,someone,,\n")
            fh.write("cwd_hit,raw.wav,0.3,,CC0,https://example.org/3,someone,,\n")
            fh.write("pt_pool,../hit.wav,0.25,,CC0,https://example.org/4,someone,常驻池直通,true\n")
            fh.write("bad_lic,../raw.wav,0.3,,Pixabay Content License,https://example.org/2,someone,,\n")
        out_dir = os.path.join(d, "sfx")
        devnull = open(os.devnull, "w", encoding="utf-8", errors="replace")
        stdout, sys.stdout = sys.stdout, devnull
        old_cwd = os.getcwd()
        try:
            os.chdir(d)
            code = batch(manifest, out_dir, -6.0, -50.0, [], None)
        finally:
            os.chdir(old_cwd)
            sys.stdout = stdout
            devnull.close()
        check("许可证过滤与批量直通", code == 1 and os.path.isfile(os.path.join(out_dir, "ok_hit.wav"))
              and os.path.isfile(os.path.join(out_dir, "cwd_hit.wav"))
              and os.path.isfile(os.path.join(out_dir, "pt_pool.wav"))
              and not os.path.isfile(os.path.join(out_dir, "bad_lic.wav")),
              "清单相对路径、CWD 回退与 passthrough 直通均成功写入，Pixabay 许可证被拒绝")
        check("来源记录", os.path.isfile(os.path.join(out_dir, "sfx-credits.csv")), "生成 sfx-credits.csv")
    passed = sum(results)
    print(f"\n{passed}/{len(results)} 项通过")
    return 0 if passed == len(results) else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="音效预处理：去静音、截短、淡出、峰值归一化（支持直通与 HTTPS 样本），并记录许可证")
    ap.add_argument("src", nargs="?", help="单个文件模式：本地源文件或 https:// URL")
    ap.add_argument("-o", "--output", help="单个文件模式：输出 WAV 路径")
    ap.add_argument("--max", type=float, help="单个文件模式：截短后的最长秒数（--passthrough 时可省略）")
    ap.add_argument("--fade-out", type=float, help="单个文件模式：淡出秒数（默认 max 的 25%%，不超过 0.12 s）")
    ap.add_argument("--license", default="", help="单个文件模式：许可证（只接受 CC0，MIT 等需配 --allow-license）")
    ap.add_argument("--source", default="", help="单个文件模式：来源网址（写进日志与 credits）")
    ap.add_argument("--author", default="", help="单个文件模式：作者信息（写入 --credits 时使用）")
    ap.add_argument("--note", default="", help="单个文件模式：备注（写入 --credits 时使用）")
    ap.add_argument("--manifest", help="批量模式：清单 CSV")
    ap.add_argument("--out-dir", help="批量模式：输出目录，例如 public/<合成名>/sfx")
    ap.add_argument("--credits", help="来源记录 CSV 路径（批量模式默认 <out-dir>/sfx-credits.csv；单文件模式传入时追加/更新）")
    ap.add_argument("--passthrough", action="store_true",
                    help="直通复用已处理成品（防二次去静音/二次淡出劣化，仍校验时长与峰值并写入 credits）")
    ap.add_argument("--peak", type=float, default=-6.0, help="峰值归一化目标（dBFS，默认 -6）")
    ap.add_argument("--threshold", type=float, default=-50.0, help="判定静音的阈值（dB，默认 -50）")
    ap.add_argument("--allow-license", action="append", default=[], help="额外放行的许可证名称（如 MIT，需要用户同意）")
    ap.add_argument("--selftest", action="store_true", help="用合成音效验算本脚本")
    args = ap.parse_args(argv)
    for tool in (FFMPEG, FFPROBE):
        if shutil.which(tool) is None and not os.path.isfile(tool):
            print(f"错误：找不到 {tool}。请安装 ffmpeg，或用环境变量 FFMPEG / FFPROBE 指定路径。", file=sys.stderr)
            return 2
    try:
        if args.selftest:
            return selftest()
        if args.manifest:
            if not args.out_dir:
                ap.error("批量模式需要 --out-dir")
            return batch(args.manifest, args.out_dir, args.peak, args.threshold, args.allow_license,
                         args.credits, args.passthrough)
        if not (args.src and args.output and (args.max or args.passthrough)):
            ap.error("单个文件模式需要：源文件、-o 输出路径、--max 秒数（或 --passthrough）；或者用 --manifest 批量处理")
        if not license_ok(args.license, args.allow_license):
            print(f"拒绝：许可证“{args.license or '（空）'}”不是 CC0。换素材，或者经用户同意后用 --allow-license 放行。",
                  file=sys.stderr)
            return 1
        res = process_or_copy(args.src, args.output, args.max, args.fade_out, args.peak, args.threshold, args.passthrough)
        mode_lbl = "直通复制" if res["passthrough"] else f"{res['before']:.2f} s → {res['after']:.3f} s，淡出 {res['fade_out']:.3f} s，增益 {res['gain']:+.1f} dB"
        warn_lbl = f"（⚠ {res['warn']}）" if res.get("warn") else ""
        print(f"{args.output}：{mode_lbl}，峰值 {res['peak']:.1f} dBFS，许可证 {args.license}"
              + (f"，来源 {args.source}" if args.source else "") + warn_lbl)
        if args.credits:
            name = os.path.splitext(os.path.basename(args.output))[0]
            cred_dir = os.path.dirname(os.path.abspath(args.credits))
            upsert_credit(args.credits, {
                "name": name,
                "file": _rel(args.output, cred_dir),
                "duration": f"{res['after']:.3f}",
                "peak_dbfs": f"{res['peak']:.1f}",
                "license": args.license,
                "source_url": args.source,
                "author": args.author,
                "src": args.src,
                "note": args.note,
            })
            print(f"来源与许可证记录已更新：{_rel(args.credits)}")
        return 0
    except SfxError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
