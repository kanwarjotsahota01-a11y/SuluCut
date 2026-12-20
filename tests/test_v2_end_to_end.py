"""SuluCut V2, end to end on real media (Workflows B and D of the V2 brief):

  spoken video -> real speech-to-text -> a clip in a Pro caption look -> a real MP4 checked with ffprobe
  -> one word corrected by hand -> made again -> the new MP4 shows the correction -> SRT / VTT / JSON captions
  -> the Virality Potential score and its nine parts.

The speech is made on this machine by ffmpeg's built-in voice (flite), so no recording or download is needed. The
English speech model must be on this machine (python -m studio.fetch_model); without it the test says so and stops.
No AI service is called: the clip is made with the words as heard.

    SULUCUT_MODELS=<folder with the speech model> python tests/test_v2_end_to_end.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-v2e2e-")
os.environ.update(DATABASE_URL="", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="", SULUCUT_FETCH_MODEL="0")
sys.path.insert(0, ".")
import numpy as np  # noqa: E402
from PIL import Image, ImageChops, ImageStat  # noqa: E402

from studio import captions, fetch_model, jobs, media, render, templates, transcribe, virality  # noqa: E402

fails = []


def check(n, ok, x=""):
    print(("PASS " if ok else "FAIL ") + n + (f"   got {x!r}" if not ok else "")); ok or fails.append(n)


if not fetch_model.ready("en"):
    print("SKIP: the English speech model isn't on this machine (python -m studio.fetch_model).")
    sys.exit(0)

root = Path(tempfile.mkdtemp(prefix="pc-v2-job-"))
(root / "clips").mkdir()
SAY = ("Welcome back to the channel. Today we are testing the brand new caption engine. "
       "This clutch play was absolutely insane. Let me show you how it works.")
wav = root / "voice.wav"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"flite=text='{SAY}':voice=slt", "-ar", "48000", str(wav)], check=True)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
                           capture_output=True, text=True, check=True).stdout)
src = root / "source.mp4"
# a 16:9 video in three shots (so there are scene changes to find), with the voice as its sound
third = dur / 3
subprocess.run(["ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:d={third:.2f}",
                "-f", "lavfi", "-i", f"mandelbrot=size=1280x720:rate=30,trim=duration={third:.2f}",
                "-f", "lavfi", "-i", f"smptebars=size=1280x720:rate=30:d={dur - 2 * third + 0.5:.2f}",
                "-i", str(wav), "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]", "-map", "3:a",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)], check=True)
info = media.probe(src)

# 1. real speech to text
t0 = time.time()
x = root / "a.wav"
media.extract_audio(src, x)
audio = media.load_audio(x)
words = transcribe.transcribe(audio)
said = " ".join(w["w"] for w in words)
check("speech to text hears what was said, word for word", said.lower().replace(".", "") == SAY.lower().replace(".", ""), said)
check("word times run forwards (monotonic) and inside the audio",
      all(a["s"] <= b["s"] for a, b in zip(words, words[1:])) and words[-1]["e"] <= dur + 0.5)
check("no word is repeated by mistake", all(not (a["w"] == b["w"] and a["s"] == b["s"]) for a, b in zip(words, words[1:])))
print(f"     transcribed {dur:.1f}s of speech in {time.time() - t0:.1f}s")
(root / "words.json").write_text(json.dumps(words), encoding="utf-8")
virality.save_loudness(root, 0.0, media.loudness_per_second(audio))

job = {"id": "v2", "user": "local", "dir": str(root), "creator": None, "duration": dur, "status": "done", "title": "Caption test",
       "uploader": "test", "source_path": str(src), "source": {"type": "upload", "path": str(src)}, "width": info["width"],
       "height": info["height"], "options": {}, "clips": []}
jobs._jobs["v2"] = job
render.install_fonts()          # as the server does when it starts: the caption fonts next to the data
jobs.save = lambda j: None
tpl = templates.get("p-karaoke-glow")
clip = {"id": "clip01", "start": 0.0, "end": round(dur, 2), "score": 70, "category": "gaming", "hook": "Caption engine test",
        "title": "Caption engine test", "description": "", "hashtags": [], "highlight_words": [], "reason": "", "style": "bounce",
        "layout": "blur", "captions": True, "status": "queued", "version": 0, "template": tpl["id"], "look": templates.clean_look(tpl["look"])}
job["clips"].append(clip)


def probe(f: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def still(f: Path, t: float) -> Image.Image:
    out = f.with_suffix(f".{t:.2f}.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(f), "-frames:v", "1", str(out)], check=True)
    return Image.open(out).convert("RGB")


def diff(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


# 2. the clip, in a Pro look, as a real MP4
t0 = time.time()
jobs.render_one(job, clip, words)
check("the clip is made", clip["status"] == "done", clip.get("error"))
mp4 = root / "clips" / clip["file"]
p = probe(mp4)
kinds = {s["codec_type"]: s for s in p["streams"]}
check("the MP4 opens, with a video and a sound stream", set(kinds) >= {"video", "audio"}, kinds.keys())
check("H.264 video, AAC sound", (kinds["video"]["codec_name"], kinds["audio"]["codec_name"]) == ("h264", "aac"))
check("9:16 at 1080x1920", (kinds["video"]["width"], kinds["video"]["height"]) == (1080, 1920))
check("its length is the clip's", abs(float(p["format"]["duration"]) - (clip["end"] - clip["start"])) < 0.35, p["format"]["duration"])
num, den = map(int, kinds["video"]["r_frame_rate"].split("/"))
check("a valid frame rate", 23 <= num / den <= 61, kinds["video"]["r_frame_rate"])
head = mp4.read_bytes()[:200000]
check("fast start: the index comes before the video data", 0 <= head.find(b"moov") < max(head.find(b"mdat"), 1) or head.find(b"mdat") < 0)
print(f"     rendered in {time.time() - t0:.1f}s")
check("the clip remembers the words its captions were drawn with", [w["w"] for w in clip["drawn_words"]] == [w["w"] for w in words])

# captions are really on the video: the same frame without captions looks different where they sit
w_clutch = next(w for w in words if w["w"].lower().startswith("clutch"))
t_clutch = (w_clutch["s"] + w_clutch["e"]) / 2
with_caps = still(mp4, t_clutch)
plain = dict(clip, id="clip02", captions=False, status="queued", version=0, virality=None)
job["clips"].append(plain)
jobs.render_one(job, plain, words)
no_caps = still(root / "clips" / plain["file"], t_clutch)
band = (0, 1150, 1080, 1750)
check("the captions are drawn on the exported video", diff(with_caps.crop(band), no_caps.crop(band)) > 2.0,
      diff(with_caps.crop(band), no_caps.crop(band)))

# 3. one word corrected by hand: the clip is made again with it
fixed = [dict(w) for w in clip["drawn_words"]]
i = next(k for k, w in enumerate(fixed) if w["w"].lower().startswith("clutch"))
fixed[i]["w"] = "CLUTCH!!"
fixed[i]["e"] = round(fixed[i]["e"] + 0.05, 2)
jobs.request_render("v2", "clip01", {"cap_words": fixed})
check("the corrected words are kept on the clip", clip["cap_words"][i]["w"] == "CLUTCH!!")
try:
    jobs.request_render("v2", "clip01", {"cap_words": [{"w": "late", "s": dur + 30, "e": dur + 31}]})
    check("a word outside the clip is refused", False)
except ValueError as e:
    check("a word outside the clip is refused, saying why", "outside the clip" in str(e), str(e))
try:
    jobs.request_render("v2", "clip01", {"cap_words": [{"w": "{\\pos(0,0)}x", "s": 1, "e": 1.2}]})
    check("caption commands typed into a word are stripped", clip["cap_words"][0]["w"] == "pos(0,0)x", clip["cap_words"][0])
finally:
    jobs.request_render("v2", "clip01", {"cap_words": fixed})
jobs.render_one(job, clip, words)
check("made again with the correction", clip["status"] == "done" and clip["version"] == 2, (clip["status"], clip.get("error")))
check("...exactly the words typed", [w["w"] for w in clip["drawn_words"]] == [w["w"] for w in fixed])
after = still(root / "clips" / clip["file"], t_clutch)
check("...and the new video looks different where the corrected word is", diff(after.crop(band), with_caps.crop(band)) > 0.5)

# 4. caption files, timed from the clip's start
rel = captions.relative(clip["cap_words"], clip["start"])
srt, vtt = captions.to_srt(rel), captions.to_vtt(rel)
check("SRT has numbered lines with times and the corrected word", srt.startswith("1\n00:00:00,") and "CLUTCH!!" in srt, srt[:120])
check("WebVTT starts as WebVTT and times each word", vtt.startswith("WEBVTT") and "<00:00:0" in vtt)
js = json.loads(captions.to_json(rel))
check("JSON has every word and the lines", len(js["words"]) == len(fixed) and js["lines"])
srt_times = [l.split(" --> ")[0] for l in srt.splitlines() if " --> " in l]
check("caption lines are in order", srt_times == sorted(srt_times))

# 5. the virality score
v = clip["virality"]
check("a Virality Potential score from 0 to 100", 0 <= v["score"] <= 100, v)
check("...with its nine parts", set(v["parts"]) == set(virality.WEIGHTS), v["parts"].keys())
check("...visual interest measured from the shots", v["measured_visual"] is True)
check("...and a plain note that it is not a promise of views", "not a promise" in v["note"])
print("     virality:", v["score"], v["parts"])

if "--keep" in sys.argv:
    out = Path(sys.argv[sys.argv.index("--keep") + 1])
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(root / "clips" / clip["file"], out / "v2-captions-corrected.mp4")
    after.crop((0, 900, 1080, 1800)).resize((540, 450)).save(out / "v2-corrected-frame.png")
    with_caps.crop((0, 900, 1080, 1800)).resize((540, 450)).save(out / "v2-original-frame.png")
    print("kept in", out)
shutil.rmtree(root, ignore_errors=True)
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
