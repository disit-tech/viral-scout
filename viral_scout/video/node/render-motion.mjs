// Renders animated cards (a filled motion-card.html + one timing plan per card) to 1080×1920 30 fps H.264 clips.
// Usage: node render-motion.mjs <motion-card.html> <motion.json> [subframes=4]
//   motion.json: [{ "id": "v01", "T": 3.2, "out": "work/motion/v01-ab12.mp4", "plan": {...} }, ...]  (viral_scout/video/motion.py)
// Motion blur: `subframes` screenshots per output frame across a 180° shutter, averaged by ffmpeg (tmix). The encode
// matches media.VCODEC, so the clips concatenate with the still and B-roll clips without re-encoding.
// Playwright is loaded from VIRAL_SCOUT_VIDEO_NODE_MODULES if set, else from ./node_modules (npm install here).
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import { join, resolve } from "node:path";

const FPS = 30, W = 1080, H = 1920;
const [template, specFile, subArg] = process.argv.slice(2);
if (!template || !specFile) {
  console.error("Usage: node render-motion.mjs <motion-card.html> <motion.json> [subframes]");
  process.exit(1);
}
const K = Math.max(1, parseInt(subArg || "4", 10));
const base = process.env.VIRAL_SCOUT_VIDEO_NODE_MODULES
  ? join(process.env.VIRAL_SCOUT_VIDEO_NODE_MODULES, "..", "index.js")
  : import.meta.url;
const { chromium } = createRequire(base)("playwright");
const clips = JSON.parse(readFileSync(specFile, "utf8"));
const url = pathToFileURL(resolve(template)).href + "?render";

async function renderClip(browser, c) {
  const page = await browser.newPage({ viewport: { width: W, height: H } });
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message));
  await page.addInitScript((p) => (window.CLIP = p), c.plan);
  await page.goto(url, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  if (errs.length) throw new Error(`${c.id}: page error: ${errs.join("; ")}`);
  // Chrome's own capture with optimizeForSpeed: lossless PNG, ~3× faster than page.screenshot
  const cdp = await page.context().newCDPSession(page);
  const N = Math.max(1, Math.round(c.T * FPS));
  const vf = K > 1
    ? `tmix=frames=${K}:weights='${Array(K).fill(1).join(" ")}',select='eq(mod(n\\,${K})\\,${K - 1})',setpts=N/(${FPS}*TB),format=yuv420p`
    : "format=yuv420p";
  const ff = spawn("ffmpeg", ["-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", String(FPS * K), "-c:v", "png", "-i", "-",
    "-vf", vf, "-r", String(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-frames:v", String(N), c.out]);
  let stderr = "", code = null;
  ff.stderr.on("data", (d) => (stderr += d));
  const closed = new Promise((r) => ff.on("close", (x) => { code = x; r(); }));
  ff.stdin.on("error", () => {});
  const sub = 1 / (FPS * 2 * K);           // sub-frames spread over half a frame (180° shutter)
  for (let f = 0; f < N && code === null; f++) {
    for (let k = 0; k < K && code === null; k++) {
      const t = Math.min(c.T, Math.max(0, f / FPS + (k - (K - 1) / 2) * sub));
      await page.evaluate((x) => window.seek(x), t);
      const shot = await cdp.send("Page.captureScreenshot", { format: "png", optimizeForSpeed: true });
      const buf = Buffer.from(shot.data, "base64");
      if (!ff.stdin.write(buf)) await Promise.race([new Promise((r) => ff.stdin.once("drain", r)), closed]);
    }
  }
  ff.stdin.end();
  await closed;
  await page.close();
  if (code !== 0) throw new Error(`${c.id}: ffmpeg failed (exit ${code}): ${stderr.slice(-800)}`);
  if (errs.length) throw new Error(`${c.id}: page error while rendering: ${errs.join("; ")}`);
  console.log("motion", c.out, N, "frames");
}

const browser = await chromium.launch();
try {
  const queue = [...clips];
  const worker = async () => { while (queue.length) await renderClip(browser, queue.shift()); };
  await Promise.all([worker(), worker()]);   // two pages at a time
} catch (e) {
  console.error(String(e.stack || e));
  process.exitCode = 1;
} finally {
  await browser.close();
}
