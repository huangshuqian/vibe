#!/usr/bin/env node
// Contact sheet generator for Remotion visual self-review (v2.3).
// Supports time-based sampling (--every / --times) and exact frame sampling (--frames --fps).
//
// Examples:
//   node .agents/skills/remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/sample.mp4 --every 2.0 --out out/qa/sheets
//   node .agents/skills/remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/sample.mp4 --times 0.8,1.5,14.5,20.8,21.5,34.8,36.2,41.5
//   node .agents/skills/remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/sample.mp4 --frames 161,542,1389,2680,3482,5004,6077,8673 --fps 30 --name gate1_keyshots
//   node .agents/skills/remotion-motion-aesthetics/scripts/contact_sheet.mjs --video out/qa/sample.mp4 --frames 57,61,67,5004,5008,5014 --fps 30 --cols 3 --rows 2 --name motion_check

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const argv = process.argv.slice(2);
const opt = (flag, fallback = null) => {
  const idx = argv.indexOf(`--${flag}`);
  if (idx === -1) return fallback;
  const val = argv[idx + 1];
  argv.splice(idx, 2);
  return val;
};

const video = opt("video");
if (!video || !fs.existsSync(video)) {
  console.error(
    "Usage: node contact_sheet.mjs --video <path.mp4> [--every 2.0 | --times t1,t2,... | --frames f1,f2,... --fps 30] [--from 0 --to N] [--cols 4 --rows 2 --size 540 --out out/qa/sheets --name sheet]",
  );
  process.exit(1);
}

const outRoot = path.resolve(opt("out", "out/qa/sheets"));
const cols = Number(opt("cols", "4"));
const rows = Number(opt("rows", "2"));
const size = Number(opt("size", "540"));
const from = Number(opt("from", "0"));
const toOpt = opt("to", null);
const everyOpt = opt("every", null);
const timesOpt = opt("times", null);
const framesOpt = opt("frames", null);
const fps = Number(opt("fps", "30"));
let name = opt("name", null);

const duration = Number(
  execFileSync("ffprobe", [
    "-v", "error",
    "-show_entries", "format=duration",
    "-of", "csv=p=0",
    video,
  ]).toString().trim(),
);

let items = [];
const eps = 1 / 60;
const clampTime = (t) => Math.min(Math.max(t, 0), Math.max(0, duration - eps));

if (framesOpt) {
  const parsedFrames = framesOpt
    .split(",")
    .map((s) => Number(s.trim()))
    .filter((n) => !Number.isNaN(n) && n >= 0);
  const uniqueFrames = [...new Set(parsedFrames)].sort((a, b) => a - b);
  items = uniqueFrames.map((f) => ({
    t: clampTime(f / fps),
    label: `f${f} (${(f / fps).toFixed(2)}s)`,
  }));
  name ??= "frames";
} else if (timesOpt) {
  const parsed = timesOpt
    .split(",")
    .map((s) => Number(s.trim()))
    .filter((n) => !Number.isNaN(n));
  const unique = [...new Set(parsed.map((t) => clampTime(t).toFixed(2)))]
    .map(Number)
    .sort((a, b) => a - b);
  items = unique.map((t) => ({
    t,
    label: `t=${t.toFixed(2)}s`,
  }));
  name ??= "picked";
} else {
  const step = Number(everyOpt ?? "2.0");
  const end = toOpt === null ? duration : Number(toOpt);
  const raw = [];
  for (let t = from; t <= end + 1e-6; t += step) {
    raw.push(Number(t.toFixed(3)));
  }
  const unique = [...new Set(raw.map((t) => clampTime(t).toFixed(2)))]
    .map(Number)
    .sort((a, b) => a - b);
  items = unique.map((t) => ({
    t,
    label: `t=${t.toFixed(2)}s`,
  }));
  name ??= `every_${step}s`;
}

const tmpDir = path.join(outRoot, `_frames_${name}`);
fs.rmSync(tmpDir, { recursive: true, force: true });
fs.mkdirSync(tmpDir, { recursive: true });

const runFfmpeg = (args) =>
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", ...args], { stdio: "pipe" });

let useLabels = true;
items.forEach((item, i) => {
  const outPng = path.join(tmpDir, `${String(i).padStart(3, "0")}.png`);
  const scale = `scale=${size}:-2`;
  const escaped = item.label.replace(/:/g, "\\:");
  const label = `drawtext=text='${escaped}':x=10:y=10:fontsize=${Math.round(size / 22)}:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=6`;
  if (useLabels) {
    try {
      runFfmpeg(["-ss", String(item.t), "-i", video, "-frames:v", "1", "-vf", `${scale},${label}`, outPng]);
      return;
    } catch {
      useLabels = false;
    }
  }
  runFfmpeg(["-ss", String(item.t), "-i", video, "-frames:v", "1", "-vf", scale, outPng]);
});

const perSheet = cols * rows;
const sheets = [];
for (let s = 0; s * perSheet < items.length; s++) {
  const sheetPath = path.join(outRoot, `${name}_${s + 1}.png`);
  runFfmpeg([
    "-framerate", "1",
    "-start_number", String(s * perSheet),
    "-i", path.join(tmpDir, "%03d.png"),
    "-vf", `tile=${cols}x${rows}:padding=6:color=0x222222`,
    "-frames:v", "1",
    sheetPath,
  ]);
  sheets.push(sheetPath);
}

console.log(`Extracted ${items.length} frames -> ${sheets.length} contact sheet(s):`);
for (const s of sheets) console.log(`  ${s}`);
console.log("[GATE] Contact sheet ready. Pause for human director approval before full render.");
