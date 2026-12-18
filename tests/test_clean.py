"""Clean up (Settings, Storage): what takes the room, and freeing what isn't needed. Temporary files, the stream pieces
of live recordings that ended, and full videos whose clips are made (each clip keeps its own stretch). Clips, work in
progress and your settings are never touched. Real ffmpeg on a made-up video; no AI is called."""
import os, subprocess, sys, tempfile, time
from pathlib import Path
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-clean-"); os.environ["DATABASE_URL"] = ""
os.environ.update(SULUCUT_ACCOUNTS="0", SULUCUT_UPDATE_CHECK="0", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="")
os.environ.pop("SULUCUT_TIDY", None)
sys.path.insert(0, ".")
from studio import config, jobs, storage, updates   # noqa: E402
fails = []


def check(n, ok, x=""):
    print(("PASS " if ok else "FAIL ") + n + (f"  {x}" if x and not ok else "")); ok or fails.append(n)


def folder(name):
    d = config.USERS_DIR / "local" / "jobs" / name
    (d / "clips").mkdir(parents=True, exist_ok=True)
    return d


def video(name, clips, status="done"):
    d = folder(name)
    src = d / "source.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30", "-f", "lavfi", "-i",
                    "sine=frequency=440:beep_factor=4", "-t", "40", "-g", "30", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", str(src)], check=True)
    for c in clips:
        if c["status"] == "done":
            (d / "clips" / f"{c['id']}.mp4").write_bytes(b"a finished clip" * 1000)
    job = {"id": name, "user": "local", "dir": str(d), "duration": 40.0, "status": status, "kind": "video",
           "source_path": str(src), "source": {"type": "upload", "path": str(src)}, "created": time.time() - 86400,
           "done_at": time.time() - 3600, "clips": clips, "options": {}}
    jobs._jobs[name] = job
    return job, src


def recording(name, status="done"):
    d = folder(name)
    (d / "buffer").mkdir(exist_ok=True)
    for i in range(3):
        (d / "buffer" / f"p00_{i}.ts").write_bytes(b"x" * 200_000)
    (d / "clips" / "l1.mp4").write_bytes(b"live clip" * 1000)
    job = {"id": name, "user": "local", "dir": str(d), "status": status, "kind": "live", "created": time.time(),
           "clips": [{"id": "l1", "status": "done", "src": str(d / "clips" / "l1.src.ts")}], "options": {}}
    jobs._jobs[name] = job
    return job, d / "buffer"


jobs.save = lambda j: None
done, done_src = video("v1", [{"id": "c1", "status": "done", "start": 10.0, "end": 20.0}])
busy, busy_src = video("v2", [{"id": "c2", "status": "rendering", "start": 5.0, "end": 12.0}])
empty, empty_src = video("v3", [])
ended, ended_buf = recording("r1")
going, going_buf = recording("r2", status="live")
(done_src.parent / "source.mp4.part").write_bytes(b"p" * 50_000)
(config.TMP_DIR / "render-1").mkdir(parents=True, exist_ok=True)
(config.TMP_DIR / "render-1" / "frame.png").write_bytes(b"t" * 30_000)
(config.TMP_DIR / "left.wav").write_bytes(b"w" * 40_000)
(config.DATA_DIR / ".env-like-settings.json").write_text("{}")
(config.MODELS_DIR / "en").mkdir(parents=True, exist_ok=True)
(config.MODELS_DIR / "en" / "model.onnx").write_bytes(b"m" * 100_000)

r = storage.breakdown()
p, can = r["parts"], r["can"]
check("full videos are counted", p["videos"] == sum(f.stat().st_size for f in (done_src, busy_src, empty_src)), p)
check("clips, recordings, speech models and temporary files are counted apart", p["clips"] > 0 and p["recordings"] == 6 * 200_000
      and p["models"] == 100_000 and p["temp"] == 120_000, p)
check("the parts add up to what SuluCut uses", sum(p.values()) == r["total"], (sum(p.values()), r["total"]))
check("only the finished video with clips can be cleaned", can["videos"] == done_src.stat().st_size and r["counts"]["videos"] == 1, can)
check("only the ended recording can be cleaned", can["recordings"] == 3 * 200_000 and r["counts"]["recordings"] == 1, can)
check("temporary files: while something is being made, only old ones count (and leftover downloads)", can["temp"] == 50_000, can)

try:
    storage.clean(["everything"])
    check("cleaning nothing chosen is refused", False)
except ValueError:
    check("cleaning nothing chosen is refused", True)


def wait():
    for _ in range(600):
        if not storage.clean_state()["doing"]:
            return storage.clean_state()
        time.sleep(0.1)
    return storage.clean_state()


storage.clean(["temp", "recordings"])
st = wait()
check("ended recordings' pieces are deleted", not any(ended_buf.glob("*")), list(ended_buf.glob("*")))
check("...but not a recording that is still going", len(list(going_buf.glob("*"))) == 3)
check("...and their clips stay", (ended_buf.parent / "clips" / "l1.mp4").exists())
check("full videos stay unless chosen", done_src.exists())
check("it says how much it freed", st["freed"] >= 600_000 and not st["error"], st)

jobs._jobs["v2"]["clips"][0]["status"] = "done"           # nothing is being made any more
jobs._jobs["r2"]["status"] = "done"
storage.clean(["temp"])
wait()
check("with nothing being made, temporary files go", not any(p.is_file() for p in config.TMP_DIR.rglob("*")))
check("...and half-finished downloads", not (done_src.parent / "source.mp4.part").exists())
check("speech models and settings are never touched", (config.MODELS_DIR / "en" / "model.onnx").exists()
      and (config.DATA_DIR / ".env-like-settings.json").exists())

storage.clean(["videos"])
st = wait()
check("finished videos' full files are deleted", not done_src.exists() and not busy_src.exists(), st)
check("...each clip keeping its own stretch to re-trim", Path(done["clips"][0].get("src") or "/nope").is_file(), done["clips"][0])
check("...and the clips themselves stay", (done_src.parent / "clips" / "c1.mp4").exists())
check("a video with no clips is left for Clip anyway", empty_src.exists())
check("the Storage numbers are fresh afterwards", storage.breakdown()["can"]["videos"] == 0)
check("the recording that has since ended can be cleaned now", storage.breakdown()["counts"]["recordings"] == 1)
storage.clean(["recordings"]); wait()
check("...and once it's clean it isn't counted any more", storage.breakdown()["counts"]["recordings"] == 0)
bad, bad_src = video("v9", [{"id": "c9", "status": "done", "start": 10.0, "end": 20.0}])
bad_src.write_bytes(b"\0" * 100_000)                     # not a real video: it can't be cut
storage.clean(["videos"])
st = wait()
check("a video that can't be made smaller is left as it is, and said so", bad_src.exists() and "couldn't" in st["error"], st)

check("Update automatically is on unless switched off", updates.auto_on() is True)
updates.set_auto(False)
check("...and stays off when switched off", updates.auto_on() is False)

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
