"""Auto full screen: each shot of a clip gets the layout that fills the screen (studio/smart.py). Checked on made-up
shots, then drawn for real with ffmpeg: every frame kept, so the sound stays in step, and no black left."""
import os, subprocess, sys, tempfile
from pathlib import Path
TMP = Path(tempfile.mkdtemp(prefix="pc-smart-"))
os.environ.update(SULUCUT_DATA=str(TMP), DATABASE_URL="")
sys.path.insert(0, ".")
import numpy as np   # noqa: E402
from studio import render, smart, split, templates   # noqa: E402
fails = []


def check(n, ok, got=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


SW, SH = 1920, 1080


def lit(*boxes):
    g = np.zeros((270, 480), bool)
    for x, y, w, h in boxes:
        g[int(y * 270):int((y + h) * 270), int(x * 480):int((x + w) * 480)] = True
    return g


def near(a, b, d=0.02):
    return all(abs(x - y) <= d for x, y in zip(a, b))


# ---- the pictures in a frame
check("one picture filling the frame is the whole frame", smart.panels(lit((0, 0, 1, 1))) == [(0.0, 0.0, 1.0, 1.0)])
two = smart.panels(lit((0.03, 0.2, 0.54, 0.62), (0.69, 0, 0.31, 1)))
check("a camera beside a phone video on black: two pictures", len(two) == 2 and any(near(b, (0.69, 0, 0.31, 1)) for b in two) and any(near(b, (0.03, 0.2, 0.54, 0.62)) for b in two), two)
check("black bars left and right: only the picture", near(smart.panels(lit((0.35, 0, 0.3, 1)))[0], (0.35, 0, 0.3, 1)))
check("black bars above and below: only the picture", near(smart.panels(lit((0, 0.12, 1, 0.76)))[0], (0, 0.12, 1, 0.76)))
check("a thin sliver at the edge is not a picture", len(smart.panels(lit((0.03, 0.05, 0.75, 0.9), (0.95, 0, 0.05, 1)))) == 1)
check("a black screen is left whole", smart.panels(lit()) == [(0.0, 0.0, 1.0, 1.0)])


# ---- the layout for a shot
def rect(x, y, w, h):
    return (x * SW, y * SH, w * SW, h * SH)


def ok_box(b):
    return b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["w"] <= SW and b["y"] + b["h"] <= SH and not any(v % 2 for v in b.values())


cam, phone = rect(0.03, 0.2, 0.54, 0.62), rect(0.69, 0, 0.31, 1)
face = (0.30 * SW, 0.45 * SH, 0.11 * SW, 0.28 * SH)
got = smart.choose([cam, phone], [face], SW, SH)
check("camera and reaction video: the video on top, the face below", got["mode"] == "stack" and got["boxes"][0]["x"] >= 0.68 * SW and got["boxes"][1]["x"] < 0.1 * SW, got)
check("...the face is inside its part", got["boxes"][1]["x"] < face[0] - face[2] / 2 and got["boxes"][1]["x"] + got["boxes"][1]["w"] > face[0] + face[2] / 2)
got = smart.choose([phone, cam], [face, (0.8 * SW, 0.3 * SH, 0.08 * SW, 0.2 * SH)], SW, SH)
check("...also when somebody in the phone video has a face", got["boxes"][1]["x"] < 0.1 * SW, got)
whole = rect(0, 0, 1, 1)
small = (0.7 * SW, 0.4 * SH, 0.09 * SW, 0.2 * SH)
got = smart.choose([whole], [small], SW, SH)
check("one person: they fill the screen", got["mode"] == "full" and abs(got["boxes"][0]["w"] / got["boxes"][0]["h"] - 9 / 16) < 0.01
      and got["boxes"][0]["x"] < small[0] < got["boxes"][0]["x"] + got["boxes"][0]["w"], got)
big = (0.6 * SW, 0.5 * SH, 0.26 * SW, 0.6 * SH)
got = smart.choose([whole], [big], SW, SH)
check("a face already close up is not blown up to the ears", got["mode"] == "fit" and big[2] / got["boxes"][0]["w"] < 0.56, got)
got = smart.choose([whole], [(0.25 * SW, 0.4 * SH, 0.1 * SW, 0.22 * SH), (0.75 * SW, 0.4 * SH, 0.1 * SW, 0.22 * SH)], SW, SH)
check("two people apart: split screen, the left one on top", got["mode"] == "split" and got["boxes"][0]["x"] < got["boxes"][1]["x"], got)
got = smart.choose([whole], [(0.5 * SW, 0.4 * SH, 0.14 * SW, 0.3 * SH), (0.6 * SW, 0.6 * SH, 0.08 * SW, 0.16 * SH)], SW, SH)
check("someone small behind the person talking is no second person", got["mode"] != "split", got)
corner = rect(0.75, 0.7, 0.24, 0.28)
infacecam = (0.87 * SW, 0.82 * SH, 0.06 * SW, 0.14 * SH)
got = smart.choose([whole], [infacecam], SW, SH, cam=corner)
check("a game with the streamer's camera in a corner: the game on top, the camera below",
      got["mode"] == "stack" and got["boxes"][1]["x"] >= 0.74 * SW and got["boxes"][0]["x"] + got["boxes"][0]["w"] <= 0.76 * SW, got)
got = smart.choose([whole], [], SW, SH, cam=corner)
check("a game with nobody seen: the whole picture", got["mode"] == "fit" and got["boxes"][0]["w"] == SW, got)
check("every part is inside the frame, in even pixels", all(ok_box(b) for r, f, c in (
    ([cam, phone], [face], None), ([whole], [small], None), ([whole], [big], None), ([whole], [infacecam], corner), ([whole], [(2, 2, 400, 500)], None),
    ([rect(0.35, 0, 0.3, 1)], [(0.5 * SW, 300, 200, 260)], None)) for b in smart.choose(r, f, SW, SH, c)["boxes"]))

# ---- a whole clip, drawn for real: 2 s of two pictures on black, 2 s of one picture, then letterboxed
src = TMP / "v.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1280x720:r=30:d=2", "-f", "lavfi", "-i", "testsrc2=s=600x380:r=30:d=2",
                "-f", "lavfi", "-i", "smptebars=s=400x720:r=30:d=2", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=30:d=2",
                "-f", "lavfi", "-i", "color=black:s=1280x720:r=30:d=2", "-f", "lavfi", "-i", "testsrc2=s=1280x400:r=30:d=2",
                "-f", "lavfi", "-i", "sine=f=300:d=6", "-filter_complex",
                "[0][1]overlay=30:170[a];[a][2]overlay=880:0[b];[4][5]overlay=0:160[c];[b][3][c]concat=n=3:v=1[v]",
                "-map", "[v]", "-map", "6:a", "-pix_fmt", "yuv420p", str(src)], check=True)
p = smart.plan(src, 0, 6, 1280, 720)
modes = [(s["mode"], round(s["a"] / p["fps"], 1), round(s["b"] / p["fps"], 1)) for s in p["segments"]]
check("the clip is planned shot by shot", [m[0] for m in modes] == ["stack", "fit", "fit"] and modes[1][1] == 2.0 and modes[2][1] == 4.0, modes)
check("the last shot is shown without its black bars", p["segments"][2]["boxes"][0]["h"] < 420, p["segments"][2])
words = [{"w": w, "s": 0.3 + i * 0.5, "e": 0.7 + i * 0.5} for i, w in enumerate("here are some words for the captions of it".split())]
look = templates.clean_look(templates.BUILTIN[0]["look"])
check("the ready-made Bounce style uses it, and so do new clips", look["layout"] == "smart" and templates.clean_look({"layout": "smart"})["layout"] == "smart")
render.install_fonts()
got = render.render_clip(src, TMP / "out", "c", {"start": 0.0, "end": 6.0, "hook": "", "look": look}, words, 1280, 720)
out = TMP / "out" / "c.mp4"
probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_read_frames", "-of", "csv=p=0", str(out)],
                       capture_output=True, text=True).stdout.strip()
check("the clip is full size, with every frame", probe == f"1080,1920,{6 * p['fps']}", probe)
dark = []
for t in (1.0, 3.0, 5.0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1", "-vf", "scale=108:192", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    dark.append(round(float((np.frombuffer(raw, np.uint8).reshape(192, 108).max(axis=1) < 30).mean()), 2))
check("no empty black bands across the screen in any shot", max(dark) < 0.03, dark)
places = split.cap_places(p)
check("captions sit above the line between the two pictures, then low", places[0][2] < 1920 - p["segments"][0]["low"] and places[1][2] == split.CAP_Y["fit"], places)
plain = TMP / "p.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=30:d=2", "-pix_fmt", "yuv420p", str(plain)], check=True)
check("one whole picture all along: drawn the quick way, as before", smart.plan(plain, 0, 2, 1280, 720) is None)
check("a vertical video is left as it is", smart.plan(plain, 0, 2, 720, 1280) is None)
check("a style of your own keeps the layout it has", templates.clean_look({"layout": "blur"})["layout"] == "blur" and templates.legacy()["layout"] == "blur")

print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
