/* SuluCut online: open a video, find the moments, edit, export. Everything happens on this device. */
import { Input, BlobSource, ALL_FORMATS, AudioBufferSink, CanvasSink, Output, Mp4OutputFormat, BufferTarget, CanvasSource, AudioBufferSource, canEncodeVideo, canEncodeAudio } from "/app/lib/mediabunny.js";
import { loudness, pieces, find } from "/app/find.js";
import { LOOKS, SHAPES, draw, linesOf } from "/app/draw.js";

const $ = s => document.querySelector(s), clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const time = t => { t = Math.max(0, Math.round(t)); const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = String(t % 60).padStart(2, "0"); return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`; };
const load = (k, d) => { try { return JSON.parse(localStorage.getItem("sulucut:" + k)) ?? d; } catch { return d; } }, save = (k, v) => { try { localStorage.setItem("sulucut:" + k, JSON.stringify(v)); } catch {} };
const S = { job: null, clips: [], words: [] }, player = $("#player");
const show = id => { for (const s of ["start", "setup", "work", "clips", "edit"]) $("#" + s).hidden = s !== id; $("#fresh").hidden = id === "start"; if (id !== "edit") { player.pause(); S.cur = null; } scrollTo(0, 0); };
let tt; const toast = t => { const e = $("#toast"); e.textContent = t; e.classList.add("on"); clearTimeout(tt); tt = setTimeout(() => e.classList.remove("on"), 3200); };
const say = m => Object.assign(new Error(m), { say: m });
const fonts = Promise.all(["SC Archivo", "SC Anton", "SC Poppins", "SC Poppins Black", "SC Bangers"].map(f => document.fonts.load(`40px "${f}"`))).catch(() => {});

/* ---------- opening a video */
const pick = f => f && open(f).catch(e => { console.error(e); $("#oops").textContent = e.say || "This file can't be opened here. Try an MP4, MOV, WebM or MKV video."; $("#oops").hidden = false; show("start"); });
$("#file").onchange = e => { pick(e.target.files[0]); e.target.value = ""; };
for (const n of ["dragover", "dragleave", "drop"]) addEventListener(n, e => { e.preventDefault(); $("#drop").classList.toggle("over", n === "dragover"); if (n === "drop" && !$("#start").hidden) pick(e.dataTransfer.files[0]); });
$("#fresh").onclick = () => { if (S.job && !confirm("Stop and choose another video?")) return; stop(); show("start"); };
const stop = () => { if (S.job) { S.job.stop = true; S.job.worker?.terminate(); S.job = null; } };

async function open(file) {
  $("#oops").hidden = true;
  const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS }), v = await input.getPrimaryVideoTrack(), a = await input.getPrimaryAudioTrack();
  if (!v) throw say("There is no picture in this file. Choose a video.");
  if (!a) throw say("This video has no sound. SuluCut finds clips by listening, so it needs sound.");
  if (!window.VideoDecoder || !window.VideoEncoder) throw say("This browser can't make videos. Use a new Chrome or Edge on a computer.");
  if (!await v.canDecode() || !await a.canDecode()) throw say("This browser can't read this kind of video. Save it as a normal MP4 (H.264 with AAC sound) and try again.");
  Object.assign(S, { file, v, a, dur: await input.computeDuration(), w: v.displayWidth ?? await v.getDisplayWidth(), h: v.displayHeight ?? await v.getDisplayHeight(), key: `clips:${file.name}:${file.size}`, words: [], clips: [] });
  if (S.url) URL.revokeObjectURL(S.url); S.url = URL.createObjectURL(file); player.src = S.url; setup();
}

const LANGS = [["english", "English"], ["", "Find out by itself"], ["spanish", "Spanish"], ["french", "French"], ["german", "German"], ["italian", "Italian"], ["portuguese", "Portuguese"], ["hindi", "Hindi"], ["urdu", "Urdu"], ["punjabi", "Punjabi (often wrong)"], ["arabic", "Arabic"]];
function setup() {
  const o = { count: 5, min: 12, max: 35, lang: "english", model: "quick", want: "", ...load("options", {}) }, old = load(S.key, null), long = S.dur > 600; show("setup");
  const opt = (l, v) => l.map(([k, t]) => `<option value="${k}"${k === v ? " selected" : ""}>${t}</option>`).join("");
  $("#setup").innerHTML = `<h1>Ready when you are</h1><div class="two"><div class="card"><video src="${S.url}" controls playsinline preload="metadata"></video><p><b>${esc(S.file.name)}</b></p><p class="meta">${time(S.dur)} long, ${S.w} × ${S.h}</p></div>
  <form class="card"><label class="f">Clips, at most<input type="number" name="count" min="1" max="20" value="${o.count}"></label><label class="f">Spoken language<select name="lang">${opt(LANGS, o.lang)}</select></label>
  <label class="f">Shortest, in seconds<input type="number" name="min" min="4" max="120" value="${o.min}"></label><label class="f">Longest, in seconds<input type="number" name="max" min="8" max="180" value="${o.max}"></label>
  <label class="f full">Listening<select name="model">${opt([["quick", "Quick"], ["careful", "Careful: slower, with fewer mistakes"]], o.model)}</select><small>Choose Careful for Hindi, Urdu, Punjabi and mixed speech. Each one loads its speech model once.</small></label>
  <label class="f full">Words to look for<input type="text" name="want" maxlength="120" value="${esc(o.want)}" placeholder="For example: boss, jump, secret"></label>
  ${long ? `<label class="f">From minute<input type="number" name="from" min="0" max="${Math.floor(S.dur / 60)}" value="0"></label><label class="f">To minute<input type="number" name="to" min="1" max="${Math.ceil(S.dur / 60)}" value="${Math.min(60, Math.ceil(S.dur / 60))}"><small>Up to 90 minutes at a time.</small></label>` : ""}
  <div class="row full"><button class="btn primary">Make clips</button>${old?.clips?.length ? `<button type="button" class="btn" id="again">Open your ${old.clips.length} earlier ${old.clips.length === 1 ? "clip" : "clips"}</button>` : ""}</div></form></div>`;
  const form = $("#setup form"); form.lang.onchange = () => { if (["", "hindi", "urdu", "punjabi", "arabic"].includes(form.lang.value)) form.model.value = "careful"; };
  form.onsubmit = e => {
    e.preventDefault(); const n = (k, d) => { const x = parseFloat(form[k]?.value); return Number.isFinite(x) ? x : d; }, q = { count: clamp(n("count", 5), 1, 20), min: clamp(n("min", 12), 4, 120), max: clamp(n("max", 35), 8, 180), lang: form.lang.value, model: form.model.value, want: form.want.value };
    if (q.max < q.min + 3) q.max = q.min + 3; save("options", q); q.from = clamp(n("from", 0) * 60, 0, S.dur); q.to = form.to ? clamp(n("to", 60) * 60, 0, S.dur) : S.dur;
    if (q.to - q.from < 3) return toast("Choose a longer part of the video."); if (q.to - q.from > 5460) return toast("Choose 90 minutes or less at a time."); make(q);
  };
  if ($("#again")) $("#again").onclick = () => { S.words = old.words; S.clips = old.clips; list(); };
}

/* ---------- finding the moments */
async function sound(from, to, on, job) {            // the chosen part as 16 kHz mono, piece by piece
  const out = new Float32Array(Math.ceil((to - from) * 16000));
  for await (const { buffer: b, timestamp } of new AudioBufferSink(S.a).buffers(from, to)) {
    if (job.stop) return null; const ch = Array.from({ length: Math.min(2, b.numberOfChannels) }, (_, i) => b.getChannelData(i)), step = b.sampleRate / 16000, at = Math.round((timestamp - from) * 16000), n = Math.floor(b.length / step);
    for (let i = Math.max(0, -at); i < n && at + i < out.length; i++) { const a = Math.floor(i * step), z = Math.max(a + 1, Math.floor((i + 1) * step)); let s = 0; for (let k = a; k < z && k < b.length; k++) for (const c of ch) s += c[k]; out[at + i] = s / ((z - a) * ch.length); }
    on(clamp((timestamp - from) / (to - from), 0, 1));
  } return out;
}
async function make(q) {
  stop(); const job = S.job = { stop: false }, names = ["Reading the sound", "Getting the speech model", "Writing down the speech", "Finding the best moments"]; show("work"); let lock = null; try { lock = await navigator.wakeLock?.request("screen"); } catch {}
  $("#work").innerHTML = `<h1>Making your clips</h1><div class="bar"><i></i></div><ol class="stages">${names.map(n => `<li>${n}</li>`).join("")}</ol><p class="said"></p><button class="btn">Stop</button>`;
  $("#work .btn").onclick = () => { stop(); setup(); };
  const li = [...document.querySelectorAll("#work li")], step = (i, f, t) => { if (job.stop) return; li.forEach((x, k) => x.className = k < i ? "ok" : k === i ? "now" : ""); $("#work .bar i").style.width = Math.round(clamp(f, 0, 1) * 100) + "%"; if (t !== undefined) $("#work .said").textContent = t; };
  try {
    step(0, 0); const pcm = await sound(q.from, q.to, f => step(0, f), job); if (job.stop) return;
    const z = loudness(pcm), parts = pieces(z, pcm.length / 16000);
    const words = await new Promise((ok, no) => {
      const w = job.worker = new Worker("/app/speech.js", { type: "module" }); step(1, 0, "Loaded once, then kept in this browser."); w.onerror = e => no(new Error("The speech model couldn't start. " + (e.message || "")));
      w.onmessage = ({ data: d }) => { if (d.type === "load") step(1, d.done / d.all, `Loaded once, then kept in this browser. ${Math.round(d.done / 1e6)} of ${Math.round(d.all / 1e6)} MB`); else if (d.type === "ready") step(2, 0, ""); else if (d.type === "heard") step(2, d.done, d.text); else if (d.type === "done") { w.terminate(); ok(d.words); } else if (d.type === "error") { w.terminate(); no(new Error(d.message)); } };
      w.postMessage({ audio: pcm, parts, lang: q.lang, model: q.model }, [pcm.buffer]);
    });
    if (job.stop) return; step(3, 1, ""); S.words = words.map(x => ({ w: x.w, s: +(x.s + q.from).toFixed(2), e: +(x.e + q.from).toFixed(2) }));
    const lead = new Float32Array(Math.round(q.from * 4)).fill(-3), all = new Float32Array(lead.length + z.length); all.set(lead); all.set(z, lead.length);
    S.clips = find(S.words, all, { ...q, to: q.to }).map(clipOf); keep(); S.job = null; list();
  } catch (e) { if (job.stop) return; console.error(e); S.job = null; $("#work").innerHTML = `<h1>That didn't work</h1><p class="bad">${esc(e.say || e.message || "Something went wrong.")}</p><p class="note">Check your internet connection, or try a shorter part of the video.</p><p style="margin-top:20px"><button class="btn primary">Try again</button></p>`; $("#work .btn").onclick = setup; }
  finally { lock?.release?.().catch(() => {}); }
}
const clipOf = c => ({ id: Math.random().toString(36).slice(2, 9), look: "bounce", caps: true, y: 72, head: true, layout: "blur", x: 50, shape: "9:16", ...load("style", {}), score: 0, ...c, words: S.words.filter(w => (w.s + w.e) / 2 > c.start && (w.s + w.e) / 2 < c.end).map(w => ({ ...w })) });
const keep = () => save(S.key, { words: S.words, clips: S.clips });

/* ---------- the clips */
async function list() {
  show("clips"); const n = S.clips.length;
  $("#clips").innerHTML = `<div class="head"><h1>${n ? (n === 1 ? "Your clip" : `Your ${n} clips`) : "No clips found"}</h1><div class="row"><button class="btn" id="own">Make one yourself</button><button class="btn" id="redo">Search again</button></div></div>${n ? "" : `<p class="lede" style="margin-left:0">${S.words.length ? "Nothing stood out. Allow shorter clips, add words to look for, or make one yourself." : "No speech was heard. Check the spoken language, or make a clip yourself."}</p>`}
  <div class="grid">${S.clips.map(c => `<article class="card clip"><button class="pic" data-e="${c.id}" aria-label="Edit: ${esc(c.hook)}"><canvas data-c="${c.id}"></canvas>${c.score ? `<span class="score">Score ${c.score}</span>` : ""}</button><div class="in"><h3>${esc(c.hook || "Clip")}</h3><p class="meta">${time(c.end - c.start)} long</p><div class="row"><button class="btn sm primary" data-e="${c.id}">Edit</button><button class="btn sm" data-x="${c.id}">Export</button></div></div></article>`).join("")}</div>`;
  $("#redo").onclick = setup; $("#own").onclick = () => { const c = clipOf({ start: 0, end: Math.min(20, S.dur), hook: "My clip" }); S.clips.push(c); keep(); edit(c); };
  $("#clips .grid").onclick = e => { const b = e.target.closest("[data-e],[data-x]"); if (!b) return; const c = S.clips.find(c => c.id === (b.dataset.e || b.dataset.x)); edit(c); if (b.dataset.x) exporter(c); };
  await fonts; const sink = new CanvasSink(S.v, { width: Math.min(640, S.w), fit: "contain" });
  for (const c of S.clips) { const cv = $(`canvas[data-c="${c.id}"]`); if (!cv) return; const t = c.start + Math.min(2, (c.end - c.start) / 3), f = await sink.getCanvas(t).catch(() => null); const [w, h] = SHAPES[c.shape]; cv.width = w / 3; cv.height = h / 3; draw(cv.getContext("2d"), cv.width, cv.height, f?.canvas, c, t); }
}

/* ---------- the editor */
function edit(c) {
  show("edit"); S.cur = c; const chip = (g, k, t) => `<button type="button" class="chip" data-g="${g}" data-k="${k}" aria-pressed="${c[g] === k}">${t}</button>`;
  $("#edit").innerHTML = `<div class="head"><h1>Edit clip</h1><div class="row"><button class="btn" id="back">All clips</button><button class="btn primary" id="out">Export</button></div></div><div class="ed"><div class="stage"><canvas id="cv" aria-label="Preview. Press to play or pause."></canvas><div class="row"><button class="btn sm" id="play">Play</button><span class="meta" id="clock"></span></div></div><div class="panel">
  <div class="card"><h2>Heading</h2><input type="text" id="hook" maxlength="90" value="${esc(c.hook)}" aria-label="Heading"><label class="ck"><input type="checkbox" id="head"${c.head ? " checked" : ""}>Show the heading</label></div>
  <div class="card"><h2>Start and end</h2><div class="trim"><div><button class="btn" data-t="start,-0.5" aria-label="Start half a second earlier">−</button><b id="t0"></b><button class="btn" data-t="start,0.5" aria-label="Start half a second later">+</button></div><div><button class="btn" data-t="end,-0.5" aria-label="End half a second earlier">−</button><b id="t1"></b><button class="btn" data-t="end,0.5" aria-label="End half a second later">+</button></div></div><div class="row"><button class="btn sm" data-here="start">Start here</button><button class="btn sm" data-here="end">End here</button><button class="btn sm" id="find">Go to a time</button></div></div>
  <div class="card"><h2>Captions</h2><label class="ck"><input type="checkbox" id="caps"${c.caps ? " checked" : ""}>Show the captions</label><div class="chips">${Object.entries(LOOKS).map(([k, l]) => chip("look", k, l.name)).join("")}</div><label class="f">Height on the screen<input type="range" id="y" min="12" max="90" value="${c.y}"></label><p class="meta">Fix any word below. Empty a box to remove the word.</p><div class="words" id="words"></div></div>
  <div class="card"><h2>Picture</h2><div class="chips">${Object.keys(SHAPES).map(k => chip("shape", k, k)).join("")}</div><div class="chips">${chip("layout", "blur", "Whole picture, blurred edges")}${chip("layout", "fill", "Fill the screen")}</div><label class="f" id="xs">Left or right<input type="range" id="x" min="0" max="100" value="${c.x}"></label></div>
  <div class="row"><button class="btn sm" id="del">Delete this clip</button></div></div></div>`;
  const cv = $("#cv"), ctx = cv.getContext("2d"), style = () => save("style", { look: c.look, caps: c.caps, y: c.y, head: c.head, layout: c.layout, shape: c.shape });
  const size = () => { const [w, h] = SHAPES[c.shape]; cv.width = w / 2; cv.height = h / 2; $("#xs").hidden = c.layout !== "fill"; $("#t0").textContent = stamp(c.start); $("#t1").textContent = stamp(c.end); };
  const stamp = t => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;
  const words = () => { $("#words").innerHTML = c.words.map((w, i) => `<input type="text" data-i="${i}" value="${esc(w.w)}" style="width:${Math.max(3, w.w.length + 2)}ch" aria-label="Word ${i + 1}">`).join("") || `<span class="meta">No words in this part.</span>`; };
  const again = () => { const old = new Map(c.words.map(w => [w.s, w])); c.words = S.words.filter(w => (w.s + w.e) / 2 > c.start && (w.s + w.e) / 2 < c.end).map(w => old.get(w.s) || { ...w }); words(); size(); keep(); };
  size(); words(); player.currentTime = c.start;
  const loop = () => { if (S.cur !== c) return; const t = player.currentTime; if (!player.paused && (t >= c.end || t < c.start - .4)) player.currentTime = c.start; draw(ctx, cv.width, cv.height, player, c, t); $("#play").textContent = player.paused ? "Play" : "Pause"; $("#clock").textContent = `${time(clamp(t - c.start, 0, 1e5))} of ${time(c.end - c.start)}`; document.querySelectorAll("#words input").forEach((e, i) => e.classList.toggle("on", !!c.words[i] && t >= c.words[i].s && t < c.words[i].e)); requestAnimationFrame(loop); }; loop();
  $("#play").onclick = cv.onclick = () => { if (player.paused) { if (player.currentTime >= c.end - .05 || player.currentTime < c.start) player.currentTime = c.start; player.play().catch(() => {}); } else player.pause(); };
  $("#hook").oninput = e => { c.hook = e.target.value; keep(); }; $("#head").onchange = e => { c.head = e.target.checked; keep(); style(); }; $("#caps").onchange = e => { c.caps = e.target.checked; keep(); style(); };
  $("#y").oninput = e => { c.y = +e.target.value; keep(); style(); }; $("#x").oninput = e => { c.x = +e.target.value; keep(); };
  $("#words").oninput = e => { const w = c.words[e.target.dataset.i]; if (w) { w.w = e.target.value; e.target.style.width = Math.max(3, w.w.length + 2) + "ch"; keep(); } };
  const move = (k, t) => { if (k === "start") c.start = clamp(t, 0, c.end - 2); else c.end = clamp(t, c.start + 2, Math.min(S.dur, c.start + 180)); if (k === "start" && c.end - c.start > 180) c.end = c.start + 180; again(); };
  $("#edit .panel").onclick = e => {
    const g = e.target.closest("[data-g]"), t = e.target.closest("[data-t]"), h = e.target.closest("[data-here]");
    if (g) { c[g.dataset.g] = g.dataset.k; document.querySelectorAll(`[data-g="${g.dataset.g}"]`).forEach(b => b.setAttribute("aria-pressed", b === g)); size(); keep(); style(); }
    if (t) { const [k, d] = t.dataset.t.split(","); move(k, c[k] + +d); player.currentTime = k === "start" ? c.start : Math.max(c.start, c.end - 1.5); } if (h) move(h.dataset.here, player.currentTime);
  };
  $("#find").onclick = () => { const a = prompt(`Go to which time? For example 1:30. The video is ${time(S.dur)} long.`, time(c.start)); if (!a) return; const s = a.split(":").reduce((x, y) => x * 60 + (parseFloat(y) || 0), 0), len = c.end - c.start; c.start = clamp(s, 0, Math.max(0, S.dur - 2)); c.end = Math.min(S.dur, c.start + len); again(); player.currentTime = c.start; };
  $("#del").onclick = () => { if (confirm("Delete this clip?")) { S.clips = S.clips.filter(x => x !== c); keep(); list(); } }; $("#back").onclick = list; $("#out").onclick = () => exporter(c);
}

/* ---------- export */
async function exporter(c) {
  if (S.job) return; player.pause(); const job = S.job = { stop: false }; show("work");
  $("#work").innerHTML = `<h1>Making the MP4</h1><div class="bar"><i></i></div><p class="said">0%</p><button class="btn">Stop</button>`; $("#work .btn").onclick = () => { stop(); edit(c); };
  try {
    const blob = await film(c, f => { if (job.stop) return; $("#work .bar i").style.width = f * 100 + "%"; $("#work .said").textContent = Math.floor(f * 100) + "%"; }, job); if (!blob || job.stop) return; S.job = null;
    const url = URL.createObjectURL(blob), name = (c.hook || "clip").replace(/[^\p{L}\p{M}\p{N} _-]/gu, "").trim().slice(0, 60) || "clip"; S.film = blob;
    $("#work").innerHTML = `<h1>Your clip is ready</h1><p class="lede">${Math.max(.1, blob.size / 1e6).toFixed(1)} MB, ${time(c.end - c.start)} long</p><video src="${url}" controls playsinline style="max-height:52vh;max-width:100%;border-radius:16px;background:#000"></video><div class="row" style="justify-content:center;margin-top:20px"><a class="btn primary" download="${esc(name)}.mp4" href="${url}">Download MP4</a><button class="btn" id="be">Back to the clip</button><button class="btn" id="bl">All clips</button></div>${blob.opus ? `<p class="note">This browser can't write AAC sound, so some apps may not play the sound. Export it in Chrome or Edge on Windows or a Mac for the best result.</p>` : ""}`;
    $("#be").onclick = () => { URL.revokeObjectURL(url); edit(c); }; $("#bl").onclick = () => { URL.revokeObjectURL(url); list(); };
  } catch (e) { if (job.stop) return; console.error(e); S.job = null; edit(c); toast("The export didn't work. Close other tabs and try again."); }
}
async function film(c, on, job) {
  await fonts; const [W, H] = SHAPES[c.shape], FPS = 30, N = Math.max(1, Math.round((c.end - c.start) * FPS)), cv = new OffscreenCanvas(W, H), ctx = cv.getContext("2d", { alpha: false });
  if (!await canEncodeVideo("avc", { width: W, height: H, bitrate: 8e6 })) throw say("This browser can't write MP4 videos.");
  const aac = await canEncodeAudio("aac", { numberOfChannels: 2, sampleRate: 48000, bitrate: 160000 }), out = new Output({ format: new Mp4OutputFormat({ fastStart: "in-memory" }), target: new BufferTarget() });
  const vs = new CanvasSource(cv, { codec: "avc", bitrate: 8e6, keyFrameInterval: 2 }), as = new AudioBufferSource({ codec: aac ? "aac" : "opus", bitrate: 160000 }); out.addVideoTrack(vs, { frameRate: FPS }); out.addAudioTrack(as); await out.start();
  const audio = async () => {
    const RATE = 48000, total = Math.round((c.end - c.start) * RATE), mix = new OfflineAudioContext(2, total, RATE);      // trimmed to the frame, and any sample rate becomes 48 kHz
    for await (const { buffer, timestamp } of new AudioBufferSink(S.a).buffers(c.start, c.end)) { if (job.stop) return; const n = mix.createBufferSource(), off = c.start - timestamp; n.buffer = buffer; n.connect(mix.destination); if (off > 0) { if (off < buffer.duration) n.start(0, off); } else n.start(-off); }
    await as.add(await mix.startRendering()); as.close();
  };
  const video = async () => {
    const sink = new CanvasSink(S.v, { poolSize: 3 }); let i = 0, last = null;
    const times = function* () { for (let k = 0; k < N; k++) yield c.start + k / FPS; };
    for await (const f of sink.canvasesAtTimestamps(times())) { if (job.stop) return; if (f) last = f.canvas; draw(ctx, W, H, last, c, c.start + i / FPS); await vs.add(i / FPS, 1 / FPS); i++; if (i % 6 === 0) on(i / N); } vs.close();
  };
  await Promise.all([audio(), video()]); if (job.stop) { await out.cancel().catch(() => {}); return null; }
  await out.finalize(); const b = new Blob([out.target.buffer], { type: "video/mp4" }); b.opus = !aac; return b;
}
