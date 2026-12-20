"""Benchmark: how long SuluCut takes on this machine, and how much memory it uses, with 1, 2, 4 and 6 clips at once.

    SULUCUT_MODELS=<folder with the speech model> python tools/benchmark.py [--clip-seconds 30] [--out benchmark.json]

It makes its own test video (ffmpeg's built-in voice over a moving picture), so nothing is downloaded or uploaded:
  1. speech to text on the whole video (the English model)
  2. N clips drawn at the same time in a Pro caption style (N = 1, 2, 4, 6), timed together
  3. one export of each kind

Use the numbers to set SULUCUT_RENDER_PIECES / worker limits on your server: if N clips at once take more than N
times as long as one, the machine is full and more at once only queues. Results depend on the machine: run it on
the server itself.
"""
import json
import os
import resource
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("SULUCUT_DATA", tempfile.mkdtemp(prefix="pc-bench-"))
os.environ.update(DATABASE_URL="", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="", SULUCUT_FETCH_MODEL="0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import export, fetch_model, jobs, media, render, templates, transcribe  # noqa: E402

SECS = int(sys.argv[sys.argv.index("--clip-seconds") + 1]) if "--clip-seconds" in sys.argv else 30
OUT = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else None
LINE = ("This is a benchmark of the SuluCut clip engine. The streamer just pulled off an incredible clutch, and the "
        "whole chat went wild. Let me show you exactly how it happened, step by step. ")


def peak_mb() -> float:
    kids = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    me = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(max(kids, me) / 1024, 1)        # Linux reports kilobytes


def main():
    if not fetch_model.ready("en"):
        print("The English speech model isn't here: python -m studio.fetch_model")
        return 1
    root = Path(tempfile.mkdtemp(prefix="pc-bench-job-"))
    (root / "clips").mkdir()
    wav, src = root / "voice.wav", root / "source.mp4"
    text = LINE * max(1, SECS // 9)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"flite=text='{text}':voice=slt", "-ar", "48000", str(wav)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30", "-i", str(wav), "-map", "0:v",
                    "-map", "1:a", "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)], check=True)
    info = media.probe(src)
    dur = info["duration"]
    res = {"machine": {"cpus": os.cpu_count(), "python": sys.version.split()[0]}, "video_seconds": round(dur, 1)}

    t = time.time()
    a = root / "a.wav"
    media.extract_audio(src, a)
    audio = media.load_audio(a)
    words = transcribe.transcribe(audio)
    res["transcribe"] = {"seconds": round(time.time() - t, 2), "x_realtime": round(dur / max(0.01, time.time() - t), 1), "words": len(words)}
    print("speech to text:", res["transcribe"])
    (root / "words.json").write_text(json.dumps(words), encoding="utf-8")
    render.install_fonts()
    jobs.save = lambda j: None
    tpl = templates.get("p-viral-hype")
    res["render"] = {}
    for n in (1, 2, 4, 6):
        job = {"id": f"b{n}", "dir": str(root), "creator": None, "duration": dur, "status": "done", "title": "bench", "uploader": "",
               "source_path": str(src), "source": {"type": "upload", "path": str(src)}, "width": info["width"], "height": info["height"],
               "options": {}, "clips": []}
        jobs._jobs[job["id"]] = job
        clips = [{"id": f"b{n}c{i}", "start": 0.0, "end": round(min(dur, SECS), 2), "score": 70, "hook": "Benchmark", "title": "Benchmark",
                  "description": "", "hashtags": [], "highlight_words": [], "style": "bounce", "layout": "blur", "captions": True,
                  "status": "queued", "version": 0, "template": tpl["id"], "look": templates.clean_look(tpl["look"])} for i in range(n)]
        job["clips"] = clips
        t = time.time()
        th = [threading.Thread(target=jobs.render_one, args=(job, c, words)) for c in clips]
        [x.start() for x in th]
        [x.join() for x in th]
        took = time.time() - t
        ok = sum(c["status"] == "done" for c in clips)
        res["render"][n] = {"clips_done": ok, "seconds": round(took, 1), "seconds_per_clip": round(took / n, 1), "peak_memory_mb": peak_mb()}
        print(f"{n} at once:", res["render"][n])
    one = root / "clips" / clips[0]["file"]
    res["export"] = {}
    for o in ({"format": "mp4-h264", "height": 1080}, {"format": "mp4-h265", "height": 1080}, {"format": "webm", "height": 720}):
        o = export.clean(o)
        t = time.time()
        got = export.run(one, root / "clips" / export.name_for("x", o), o)
        res["export"][f"{o['format']} {o['height']}p"] = {"seconds": round(time.time() - t, 1), "mb": round(got["bytes"] / 1e6, 2)}
        print("export", o["format"], res["export"][f"{o['format']} {o['height']}p"])
    if OUT:
        OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print("saved", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
