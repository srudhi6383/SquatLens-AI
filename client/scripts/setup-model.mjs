/**
 * Run from client/ after npm ci (Node 20+).
 * Copies WebAssembly assets from the exact installed MediaPipe package version
 * and retrieves the pinned Lite model only if it is missing.
 */
import { mkdir, cp, access, writeFile, rename, stat, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const client = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const wasmSource = resolve(client, "node_modules/@mediapipe/tasks-vision/wasm");
const wasmDestination = resolve(client, "public/wasm");
const modelDirectory = resolve(client, "public/models");
const model = resolve(modelDirectory, "pose_landmarker_lite.task");
const temp = model + ".download";
const modelUrl = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task";

try {
  await access(wasmSource);
  await mkdir(wasmDestination, { recursive: true });
  await cp(wasmSource, wasmDestination, { recursive: true, force: true });
  await mkdir(modelDirectory, { recursive: true });
  const exists = await stat(model).then(s => s.isFile() && s.size > 0).catch(() => false);
  if (!exists) {
    console.log("Downloading pinned MediaPipe Lite pose model…");
    const response = await fetch(modelUrl);
    if (!response.ok) throw new Error(`Model download returned HTTP ${response.status}`);
    const bytes = new Uint8Array(await response.arrayBuffer());
    if (bytes.length < 100_000) throw new Error("Model download is unexpectedly small.");
    await writeFile(temp, bytes);
    await rename(temp, model);
  }
  console.log("Ready: public/wasm and public/models/pose_landmarker_lite.task");
} catch (error) {
  await rm(temp, { force: true }).catch(() => {});
  console.error("MediaPipe setup failed:", error instanceof Error ? error.message : error);
  console.error("Run npm ci first. If network download fails, save the model from:");
  console.error(modelUrl);
  process.exitCode = 1;
}
