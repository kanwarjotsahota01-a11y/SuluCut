"""Exports: a finished clip saved again as MP4 (H.264 / H.265) or WebM, at 720p to 4K and 24/30/60 fps, is a real
video file checked with ffprobe (it opens, has picture and sound, the right size, length and frame rate). Progress is
reported, an export can be stopped (no half file is left), a failed one can be retried, and the clip is never touched.
Real ffmpeg on a made-up clip."""
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-export-")
os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
from studio import export  # noqa: E402

fails = []


def check(n, ok, x=""):
    print(("PASS " if ok else "FAIL ") + n + (f"   got {x!r}" if not ok else "")); ok or fails.append(n)


root = Path(tempfile.mkdtemp(prefix="pc-export-job-"))
clips = root / "clips"
clips.mkdir()
src = clips / "clip01.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30", "-f", "lavfi", "-i",
                "sine=frequency=330:sample_rate=48000", "-t", "4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-movflags", "+faststart", str(src)], check=True)
before = src.stat().st_mtime_ns

for bad, why in (({"format": "avi"}, "MP4"), ({"height": 999}, "720p"), ({"fps": 50}, "frames"), ({"bitrate": 10}, "between")):
    try:
        export.clean(bad)
        check(f"refused: {bad}", False)
    except export.BadExport as e:
        check(f"refused, saying why: {bad}", why in str(e), str(e))
check("defaults: H.264 MP4, 1080p, same frame rate", export.clean({}) == {"format": "mp4-h264", "height": 1080, "fps": "source", "bitrate": None})

for o, codec in (({"format": "mp4-h264", "height": 720, "fps": 30}, "h264"), ({"format": "mp4-h265", "height": 1080, "fps": 24}, "hevc"),
                 ({"format": "webm", "height": 720, "fps": 60}, "vp9"), ({"format": "mp4-h264", "height": 1440, "fps": "source", "bitrate": 8000}, "h264")):
    o = export.clean(o)
    seen = []
    t0 = time.time()
    got = export.run(src, clips / export.name_for("clip01", o), o, seen.append)
    w, h = export.HEIGHTS[o["height"]]
    check(f"{o['format']} {o['height']}p {o['fps']}: opens with picture ({codec}) and sound, {w}x{h}, 4 s",
          (got["video"], got["width"], got["height"], abs(got["duration"] - 4) < 0.3, bool(got["audio"])) == (codec, w, h, True, True), got)
    if o["fps"] != "source":
        check(f"...at {o['fps']} frames a second", abs(got["fps"] - o["fps"]) < 0.6, got["fps"])
    check("...progress was reported and ended at 100%", seen and seen[-1] == 1.0, seen[-3:])
    print(f"     {o['format']} {o['height']}p in {time.time() - t0:.1f}s, {got['bytes'] / 1e6:.2f} MB")
check("MP4 exports start fast (index first)", (lambda b: 0 <= b.find(b"moov") < b.find(b"mdat"))((clips / export.name_for("clip01", export.clean({"height": 720, "fps": 30}))).read_bytes()[:400000]))

# stopping: a long 4K export is stopped part way; nothing is left behind
long_src = clips / "clip02.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30", "-f", "lavfi", "-i",
                "sine=frequency=330", "-t", "30", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(long_src)], check=True)
job = {"dir": str(root), "clips": []}
clip = {"id": "clip02", "status": "done", "file": "clip02.mp4", "version": 1}
job["clips"].append(clip)
saves = []
rec = export.start(job, clip, export.clean({"format": "mp4-h265", "height": 2160, "fps": 60}), lambda j: saves.append(1))
check("a 4K export says it is scaled up from the clip", rec["upscaled"] is True)
for _ in range(200):
    if rec["status"] == "running" and rec["progress"] > 0:
        break
    time.sleep(0.1)
check("it runs, and reports how far it has got", rec["status"] == "running", rec)
try:
    export.start(job, clip, export.clean({}), lambda j: None)
    check("a second export of the same clip waits for the first", False)
except export.BadExport:
    check("a second export of the same clip waits for the first", True)
export.stop(rec["id"])
for _ in range(100):
    if rec["status"] == "stopped":
        break
    time.sleep(0.1)
check("stopped part way", rec["status"] == "stopped", rec["status"])
check("...and no half-made file is left", not list(clips.glob("clip02-*")), list(clips.glob("clip02-*")))

# a failed export (the clip's file is broken) says why and can be retried; the clip file is never changed
bad = clips / "clip03.mp4"
bad.write_bytes(b"not a video")
c3 = {"id": "clip03", "status": "done", "file": "clip03.mp4", "version": 1}
job["clips"].append(c3)
r3 = export.start(job, c3, export.clean({}), lambda j: None)
for _ in range(100):
    if r3["status"] in ("error", "done"):
        break
    time.sleep(0.1)
check("a broken clip gives a failed export, saying why", r3["status"] == "error" and r3["error"], r3)
subprocess.run(["cp", str(src), str(bad)], check=True)
r4 = export.start(job, c3, export.clean({"height": 720}), lambda j: None)
for _ in range(300):
    if r4["status"] in ("error", "done"):
        break
    time.sleep(0.1)
check("...and works when tried again", r4["status"] == "done" and r4["probe"]["height"] == 1280, r4)
check("the clip itself was never changed by any export", src.stat().st_mtime_ns == before)
check("no watermark is added (the export filter only scales and sets the frame rate)",
      all("drawtext" not in a and "overlay" not in a for a in export._args(export.clean({"fps": 30}), 30)))

print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
