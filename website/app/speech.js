/* Writes down the speech, on this device. The model is fetched once and kept by the browser. */
import { pipeline, env } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2/dist/transformers.min.js";
env.allowLocalModels = false;
const cores = navigator.hardwareConcurrency || 4;
if (self.crossOriginIsolated) env.backends.onnx.wasm.numThreads = Math.max(1, Math.min(8, Math.floor(cores / 2) || 1));
const MODEL = { quick: "onnx-community/whisper-base_timestamped", careful: "onnx-community/whisper-small_timestamped" };

onmessage = async ({ data: { audio, parts, lang, model } }) => {
  try {
    const files = {};
    const hear = await pipeline("automatic-speech-recognition", MODEL[model] || MODEL.quick, { device: "wasm", dtype: "q8", progress_callback: p => {
      if (p.status === "progress" && p.total) { files[p.file] = [p.loaded, p.total]; const v = Object.values(files); postMessage({ type: "load", done: v.reduce((a, x) => a + x[0], 0), all: v.reduce((a, x) => a + x[1], 0) }); } } });
    postMessage({ type: "ready" });
    const words = []; let last = 0;
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i]; let text = "";
      if (!p.quiet) {
        const r = await hear(audio.subarray(Math.floor(p.a * 16000), Math.ceil(p.b * 16000)), { return_timestamps: "word", ...(lang ? { language: lang, task: "transcribe" } : { task: "transcribe" }) });
        const got = []; for (const c of r.chunks || []) { const w = c.text.trim(); if (!w || /^[\[(♪]/.test(w)) continue; const s = p.a + (c.timestamp[0] ?? 0); got.push({ w, s, e: Math.max(s + .05, p.a + Math.min(c.timestamp[1] ?? c.timestamp[0] + .4, p.b - p.a)) }); }
        // the same few words over and over is the model talking to itself over music or noise, not speech
        const u = new Set(got.map(x => x.w.toLowerCase())); if (!(got.length > 12 && u.size / got.length < .2)) for (const x of got) { x.s = Math.max(x.s, last); x.e = Math.max(x.e, x.s + .05); last = x.s; words.push({ w: x.w, s: +x.s.toFixed(2), e: +x.e.toFixed(2) }); }
        text = got.slice(-9).map(x => x.w).join(" ");
      }
      postMessage({ type: "heard", done: p.b / parts[parts.length - 1].b, text });
    }
    postMessage({ type: "done", words });
  } catch (e) { postMessage({ type: "error", message: String(e?.message || e) }); }
};
