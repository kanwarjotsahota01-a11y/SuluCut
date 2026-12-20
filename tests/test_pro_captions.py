"""SuluCut V2 Pro captions: the 20 Pro looks are each drawn differently in the finished video, their animations really
move, and Punjabi (Gurmukhi), Hindi (Devanagari) and Urdu (right to left) captions are drawn in their own letters.

Every check renders real frames with ffmpeg's caption engine (libass), the same one that draws the clips.

    python tests/test_pro_captions.py              # the checks
    python tests/test_pro_captions.py --sheet out.png   # also saves a picture of all 20 looks side by side
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
data = tempfile.mkdtemp(prefix="pc-procap-")
os.environ.update(SULUCUT_DATA=data, DATABASE_URL="")
from PIL import Image, ImageChops, ImageStat  # noqa: E402

from studio import render, templates  # noqa: E402

FONTS = Path("studio/fonts").resolve()
fails = []


def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}"))
    ok or fails.append(name)


# five words, said one after another (seconds)
WORDS = [{"w": w, "s": 0.2 + i * 0.5, "e": 0.62 + i * 0.5} for i, w in enumerate(["this", "is", "actually", "insane", "bro"])]


def frame(ass_text: str, t: float, name: str) -> Image.Image:
    d = Path(data) / name
    d.mkdir(exist_ok=True)
    (d / "c.ass").write_text(ass_text, encoding="utf-8")
    shutil.copytree(FONTS, d / "f", dirs_exist_ok=True)
    out = d / f"{t:.2f}.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x3A4150:s=1080x1920:r=30:d=3",
                    "-vf", "ass=filename=c.ass:fontsdir=f", "-ss", f"{t:.2f}", "-frames:v", "1", out.name],
                   cwd=d, check=True)
    return Image.open(out).convert("RGB")


def diff(a: Image.Image, b: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


pro = [t for t in templates.BUILTIN if t.get("pro")]
check("there are 20 Pro caption looks", len(pro) == 20, len(pro))
names = [t["name"] for t in pro]
want = ["Viral Hype", "Bold Bounce", "Gaming Pro", "Clean Minimal", "Cinematic White", "Premium Yellow", "Karaoke Glow",
        "Single Word", "Word Pop", "Podcast Pro", "Neon Outline", "Rainbow Highlight", "Creator Classic", "TikTok Bold",
        "Streamer Impact", "Typewriter", "Dynamic Box", "Subtle Fade", "Comic Impact", "Premium Silver"]
check("...with the names asked for", names == want, names)
check("every Pro look survives being tidied (all its settings are known)",
      all(templates.clean_look(t["look"])["cap"]["anim"] == t["look"]["cap"]["anim"] for t in pro))
check("every Pro look has a description for Auto", all(templates.ABOUT.get(t["id"]) for t in pro))

blank = frame(render.build_ass([], 0, 3, "", look_with_plain := templates.clean_look({})["cap"], [], 300, 1400, show_hook=False), 1.0, "blank")
shots = {}
for t in pro:
    look = templates.clean_look(t["look"])
    ass = render.build_ass(WORDS, 0, 3, "", look["cap"], [], 300, 1400, show_hook=False)
    # 0.80 s: "is" has just started; 1.30 s: "actually" is being said
    shots[t["id"]] = (frame(ass, 0.80, t["id"]), frame(ass, 1.30, t["id"]))
    check(f"{t['name']}: captions are drawn", diff(shots[t["id"]][1], blank) > 0.3)

pairs = [(a, b) for i, a in enumerate(shots) for b in list(shots)[i + 1:]]
same = [(a, b) for a, b in pairs if diff(shots[a][1], shots[b][1]) < 0.15 and diff(shots[a][0], shots[b][0]) < 0.15]
check("all 20 Pro looks are visibly different from each other in the rendered frame (190 pairs)", not same, same[:5])


def look_with(anim, **k):
    return templates.clean_look({"cap": {"anim": anim, "per": 3, "size": 130, "outline": 7, **k}})["cap"]


def ass_for(anim, **k):
    return render.build_ass(WORDS, 0, 3, "", look_with(anim, **k), [], 300, 1400, show_hook=False)


# each animation really moves: a moment into a word looks different from the word settled
for anim in ("bounce", "slide", "fade", "type", "impact"):
    a = ass_for(anim)
    early, later = frame(a, 0.74, "m-" + anim), frame(a, 1.0, "m-" + anim)
    check(f"{anim}: the word moves as it comes in (frames differ)", diff(early, later) > 0.05)
# words that only appear when said: before "actually" is said, its place is empty
fill_f = frame(ass_for("fill"), 0.80, "w-fill")
for anim in ("bounce", "fade", "impact"):
    check(f"{anim}: words not yet said are not shown (less text than Fill)",
          diff(frame(ass_for(anim), 0.80, "w-" + anim), blank) < diff(fill_f, blank))
k = ass_for("karaoke")
check("karaoke: the colour sweeps across the word being said", "\\kf" in k and diff(frame(k, 0.84, "k1"), frame(k, 1.0, "k1")) > 0.02)
g = ass_for("glow", hi="39FF88")
check("glow: a blurred halo of the highlight colour is drawn", "\\blur14" in g and diff(frame(g, 1.3, "g1"), frame(ass_for("pop", hi="39FF88"), 1.3, "g2")) > 0.2)
r = ass_for("rainbow")
cols = {line.split("\\c&H")[1][:6] for line in r.splitlines() if "Dialogue: 2" in line}
check("rainbow: each word said takes a different colour", len(cols) >= 4, cols)

# the words' times are kept: every caption line starts no earlier than its word and the lines are in order
starts = [line.split(",")[1] for line in ass_for("bounce").splitlines() if line.startswith("Dialogue: 2")]
check("timestamps of the words being said are in order (monotonic)", starts == sorted(starts) and len(starts) == 5, starts)

# Punjabi (Gurmukhi), Hindi (Devanagari) and Urdu (right to left) in their own letters
SAY = {"pa": ["ਇਹ", "ਤਾਂ", "ਕਮਾਲ", "ਹੋ", "ਗਿਆ"], "hi": ["यह", "तो", "कमाल", "हो", "गया"], "ur": ["یہ", "تو", "کمال", "ہو", "گیا"]}
for lang, ws in SAY.items():
    words = [dict(w, w=x) for w, x in zip(WORDS, ws)]
    a = render.build_ass(words, 0, 3, "", look_with("pop"), [], 300, 1400, show_hook=False, script=lang)
    font = render.SCRIPT_FONTS[lang][0]
    check(f"{lang}: the caption uses its own script's font ({font})", f"Style: Cap,{font}," in a)
    img = frame(a, 1.3, "s-" + lang)
    band = img.crop((0, 1250, 1080, 1550))
    check(f"{lang}: its letters are drawn on the frame", diff(band, blank.crop((0, 1250, 1080, 1550))) > 0.3)
    check(f"{lang}: the caption stays inside the frame's safe area", ImageChops.difference(img.crop((0, 0, 60, 1920)), blank.crop((0, 0, 60, 1920))).getbbox() is None
          and ImageChops.difference(img.crop((1020, 0, 1080, 1920)), blank.crop((1020, 0, 1080, 1920))).getbbox() is None)
    if lang == "ur":
        check("ur: Urdu is laid out right to left (Encoding -1)", a.split("Style: Cap,")[1].split("\n")[0].endswith(",-1"))

if "--sheet" in sys.argv:
    out = Path(sys.argv[sys.argv.index("--sheet") + 1])
    tw, th, cols_n = 360, 170, 4
    sheet = Image.new("RGB", (tw * cols_n, th * 5), (8, 8, 8))
    from PIL import ImageDraw
    for i, t in enumerate(pro):
        im = shots[t["id"]][1].crop((0, 1200, 1080, 1600)).resize((tw - 8, 133))
        x, y = i % cols_n * tw, i // cols_n * th
        sheet.paste(im, (x + 4, y + 30))
        ImageDraw.Draw(sheet).text((x + 10, y + 10), t["name"], fill=(230, 230, 235))
    for lang in SAY:
        Image.open(Path(data) / ("s-" + lang) / "1.30.png").crop((0, 1200, 1080, 1600)).save(out.with_name(f"captions-{lang}.png"))
    sheet.save(out)
    print("saved", out)

shutil.rmtree(data, ignore_errors=True)
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
