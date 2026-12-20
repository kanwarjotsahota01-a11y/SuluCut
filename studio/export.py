"""Exports: a finished clip saved again in the format, size and frame rate someone picks, as a real video file.

    MP4 (H.264)  - plays everywhere
    MP4 (H.265)  - smaller files, newer phones and computers
    WebM (VP9)   - for the web

Each export runs ffmpeg in the background, reports how far it has got (from ffmpeg's own progress), can be stopped,
and is checked with ffprobe when it finishes (it opens, has picture and sound, the right size, length and frame
rate). A failed or stopped export never touches the clip itself. There is no watermark.

A clip is drawn at 1080x1920. Bigger exports (1440p, 4K) are scaled up from that and say so: they are not sharper.
"""
import json
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import config

FORMATS = {"mp4-h264": ("H.264 MP4", "mp4"), "mp4-h265": ("H.265 MP4", "mp4"), "webm": ("WebM (VP9)", "webm")}
HEIGHTS = {720: (720, 1280), 1080: (1080, 1920), 1440: (1440, 2560), 2160: (2160, 3840)}    # 9:16 width x height
FPS = ("source", 24, 30, 60)
DRAWN_HEIGHT = 1920                    # the height a clip is drawn at (render.py: 1080x1920)
SLOTS = threading.Semaphore(max(1, int(config.env("SULUCUT_EXPORT_SLOTS", "1"))))   # exports at once
TIMEOUT = 1800
_running: dict = {}                    # export id -> {"proc", "stop": Event}
_lock = threading.Lock()


class BadExport(ValueError):
    pass


def clean(body: dict) -> dict:
    """The choices for an export, checked. Raises BadExport saying what is wrong."""
    body = body if isinstance(body, dict) else {}
    fmt = body.get("format") or "mp4-h264"
    if fmt not in FORMATS:
        raise BadExport("Pick MP4 (H.264), MP4 (H.265) or WebM.")
    try:
        h = int(body.get("height") or 1080)
    except (TypeError, ValueError):
        raise BadExport("Pick 720p, 1080p, 1440p or 4K.")
    if h not in HEIGHTS:
        raise BadExport("Pick 720p, 1080p, 1440p or 4K.")
    fps = body.get("fps") or "source"
    fps = fps if fps == "source" else int(fps) if str(fps).isdigit() else None
    if fps not in FPS:
        raise BadExport("Pick 24, 30 or 60 frames a second, or the same as the video.")
    rate = body.get("bitrate")
    if rate in (None, "", 0, "auto"):
        rate = None
    else:
        try:
            rate = int(rate)
        except (TypeError, ValueError):
            raise BadExport("The bitrate is a number of kilobits a second.")
        if not 500 <= rate <= 80000:
            raise BadExport("The bitrate must be between 500 and 80000 kbps.")
    return {"format": fmt, "height": h, "fps": fps, "bitrate": rate}


def _args(o: dict, src_fps: float) -> list:
    w, h = HEIGHTS[o["height"]]
    vf = [f"scale={w}:{h}:flags=lanczos"]
    if o["fps"] != "source":
        vf.append(f"fps={o['fps']}")
    out = ["-vf", ",".join(vf)]
    fps = o["fps"] if o["fps"] != "source" else max(1.0, src_fps or 30)
    rate = o["bitrate"]
    if o["format"] == "mp4-h264":
        out += ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p"]
        out += ["-b:v", f"{rate}k", "-maxrate", f"{int(rate * 1.5)}k", "-bufsize", f"{rate * 2}k"] if rate else ["-crf", "19"]
        out += ["-g", str(int(round(fps * 2))), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    elif o["format"] == "mp4-h265":
        out += ["-c:v", "libx265", "-preset", "medium", "-pix_fmt", "yuv420p", "-tag:v", "hvc1", "-x265-params", "log-level=error"]
        out += ["-b:v", f"{rate}k"] if rate else ["-crf", "23"]
        out += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    else:
        out += ["-c:v", "libvpx-vp9", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", "-pix_fmt", "yuv420p"]
        out += ["-b:v", f"{rate}k"] if rate else ["-crf", "32", "-b:v", "0"]
        out += ["-c:a", "libopus", "-b:a", "160k"]
    return out


def probe(f: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError("The file doesn't open as a video.")
    return json.loads(r.stdout or "{}")


def _rate(v) -> float:
    try:
        a, b = str(v).split("/")
        return float(a) / float(b) if float(b) else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def verify(f: Path, want: dict, length: float) -> dict:
    """Checks a finished export with ffprobe. Returns what it found; raises RuntimeError if something is wrong."""
    info = probe(f)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        raise RuntimeError("The export has no picture.")
    if not a:
        raise RuntimeError("The export has no sound.")
    w, h = HEIGHTS[want["height"]]
    if (v.get("width"), v.get("height")) != (w, h):
        raise RuntimeError(f"The export came out {v.get('width')}x{v.get('height')}, not {w}x{h}.")
    dur = float((info.get("format") or {}).get("duration") or 0)
    if abs(dur - length) > max(0.4, length * 0.02):
        raise RuntimeError(f"The export is {dur:.1f} s long, not {length:.1f} s.")
    fps = _rate(v.get("avg_frame_rate")) or _rate(v.get("r_frame_rate"))
    if want["fps"] != "source" and abs(fps - want["fps"]) > 0.6:
        raise RuntimeError(f"The export runs at {fps:.1f} frames a second, not {want['fps']}.")
    return {"width": w, "height": h, "duration": round(dur, 2), "fps": round(fps, 2), "video": v.get("codec_name"),
            "audio": a.get("codec_name"), "bytes": f.stat().st_size}


def run(src: Path, out: Path, o: dict, on_progress=None, stop: threading.Event = None, eid: str = "") -> dict:
    """Make one export (blocking). on_progress(0..1). Raises RuntimeError on failure, InterruptedError when stopped."""
    info = probe(src)
    length = float((info.get("format") or {}).get("duration") or 0)
    sv = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    part = out.with_name(out.stem + ".part" + out.suffix)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostats", "-loglevel", "error", "-progress", "pipe:1", "-i", str(src),
           *_args(o, _rate(sv.get("avg_frame_rate"))), str(part)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    with _lock:
        _running[eid] = {"proc": proc}
    began, err = time.time(), []
    threading.Thread(target=lambda: err.extend(proc.stderr.read().splitlines()[-5:]), daemon=True).start()
    try:
        for line in proc.stdout:
            if stop is not None and stop.is_set():
                proc.kill()
                break
            m = re.match(r"out_time_(?:us|ms)=(\d+)", line.strip())
            if m and length and on_progress:
                on_progress(min(0.99, int(m.group(1)) / 1e6 / length))
            if time.time() - began > TIMEOUT:
                proc.kill()
                raise RuntimeError("The export took too long and was stopped.")
        proc.wait(timeout=60)
        if stop is not None and stop.is_set():
            raise InterruptedError("Export stopped.")
        if proc.returncode:
            raise RuntimeError("ffmpeg couldn't make the export: " + " ".join(err)[-300:])
        found = verify(part, o, length)
        part.replace(out)
        if on_progress:
            on_progress(1.0)
        return found
    finally:
        with _lock:
            _running.pop(eid, None)
        if proc.poll() is None:
            proc.kill()
        part.unlink(missing_ok=True)


# ------------------------------------------------------------------ exports kept on a clip
def name_for(clip_id: str, o: dict) -> str:
    fps = "src" if o["fps"] == "source" else f"{o['fps']}"
    br = f"-{o['bitrate']}k" if o["bitrate"] else ""
    return f"{clip_id}-x{o['height']}p{fps}{o['format'].replace('mp4-', '')}{br}.{FORMATS[o['format']][1]}"


def start(job: dict, clip: dict, o: dict, save) -> dict:
    """Starts an export of a finished clip in the background. Returns its record (kept in clip["exports"])."""
    if clip.get("status") != "done" or not clip.get("file"):
        raise BadExport("The clip must be finished before it can be exported.")
    exports = clip.setdefault("exports", [])
    if any(e["status"] in ("queued", "running") for e in exports):
        raise BadExport("An export of this clip is already being made. Wait for it, or stop it.")
    clips = Path(job["dir"]) / "clips"
    rec = {"id": uuid.uuid4().hex[:10], "status": "queued", "progress": 0.0, "at": time.time(), **o,
           "file": name_for(clip["id"], o), "label": FORMATS[o["format"]][0], "version": clip.get("version"),
           "upscaled": HEIGHTS[o["height"]][1] > DRAWN_HEIGHT, "error": None}
    exports[:] = [e for e in exports if e["file"] != rec["file"]][-9:] + [rec]
    stop = threading.Event()
    rec_stop[rec["id"]] = stop
    save(job)

    def work():
        last = [0.0]

        def prog(x):
            rec["progress"] = round(x, 3)
            if x - last[0] >= 0.1:
                last[0] = x
                save(job)
        with SLOTS:
            if stop.is_set():
                rec.update(status="stopped")
                save(job)
                return
            rec["status"] = "running"
            save(job)
            try:
                rec["probe"] = run(clips / clip["file"], clips / rec["file"], o, prog, stop, rec["id"])
                rec.update(status="done", progress=1.0, done_at=time.time())
            except InterruptedError:
                rec.update(status="stopped", progress=0.0)
            except Exception as e:  # noqa: BLE001 - shown on the page; the clip itself is untouched
                rec.update(status="error", error=str(e)[:300])
            finally:
                rec_stop.pop(rec["id"], None)
                save(job)
    threading.Thread(target=work, daemon=True, name="export-" + rec["id"]).start()
    return rec


rec_stop: dict = {}


def stop(rec_id: str) -> bool:
    ev = rec_stop.get(rec_id)
    if not ev:
        return False
    ev.set()
    with _lock:
        r = _running.get(rec_id)
    if r and r["proc"].poll() is None:
        r["proc"].kill()
    return True
