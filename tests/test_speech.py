"""Speech models for other spoken languages (Arabic first, then the many that share a model): downloading one only when asked, removing it, choosing
the language for a video or a creator, Arabic words, and the second machine never using the wrong language's model.
Runs against the code directly, with its own empty data folder; nothing is downloaded."""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-speech-")
os.environ.pop("SULUCUT_MODELS", None)          # models are made and removed: only ever inside this test's folder
os.environ.update(DATABASE_URL="", SULUCUT_ACCOUNTS="0", SULUCUT_FETCH_MODEL="0", SULUCUT_AI_KEY="", SULUCUT_AI_KEY_FILE="",
                  SULUCUT_PUBLIC_URL="http://127.0.0.1:8765")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient  # noqa: E402

from studio import brain, config, creators, db, fetch_model, jobs, live, server, transcribe  # noqa: E402

db.init()
fails = []
BASE = "http://127.0.0.1:8765"
ORIGIN = {"Origin": BASE}
c = TestClient(server.app, base_url=BASE, follow_redirects=False)


def check(name, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {ascii(got)}"))
    ok or fails.append(name)


def transcribe_ok(k):
    from studio import roman
    return roman.drawable(roman.to_roman(fetch_model.NATIVE[k])) and all(a in transcribe.ALPHABETS for a in fetch_model.alphabets(k))


assert str(config.MODELS_DIR).startswith(os.environ["SULUCUT_DATA"]), "the test must only touch its own folder"
downloads = []


def archive(name):
    """A tiny stand-in for the real archive: the right folder name, the four files."""
    src = Path(tempfile.mkdtemp(prefix="pc-tar-")) / name
    src.mkdir()
    for n in ("tokens.txt", "encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx",
              *(("model.int8.onnx",) if name == fetch_model.WORLD else ())):
        (src / n).write_bytes(b"model")
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:bz2") as t:
        t.add(src, arcname=name)
    return out.getvalue()


_made = {name: archive(name) for name in {m[1] for m in fetch_model.MODELS.values()}}
ARCHIVES = {k: _made[m[1]] for k, m in fetch_model.MODELS.items()}
tampered = set()      # languages whose download is swapped for a different file


class Answer(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}


def fake_open(url, timeout=None, context=None):
    downloads.append(url)
    lang = next(k for k, m in fetch_model.MODELS.items() if m[2] == url)
    return Answer(ARCHIVES[lang] + (b"changed" if lang in tampered else b""))


# ---- the list of models, and where Arabic comes from
check("every language people asked for is known", [k for k in ("en", "ar", "pa", "hi", "ur", "es", "fr", "ta", "bn", "tr") if not fetch_model.known(k)], [])
check("...and every one has a name, its own name, and an alphabet the captions can show",
      [k for k in fetch_model.MODELS if k != "en" and (not fetch_model.NATIVE.get(k) or not transcribe_ok(k))], [])
check("Arabic is downloaded from its own address, not English's", fetch_model.MODELS["ar"][2] != fetch_model.MODELS["en"][2], True)
check("Arabic's address names one fixed version of the file, not the latest",
      fetch_model.MODELS["ar"][2], lambda u: "/resolve/main/" not in u and re.search(r"/resolve/[0-9a-f]{40}/", u))
check("Arabic's fingerprint is known, so the download is checked", fetch_model.MODELS["ar"][5], lambda h: re.fullmatch(r"[0-9a-f]{64}", h))
mirror = subprocess.run([sys.executable, "-c", "from studio import fetch_model as f; print(f.MODELS['ar'][2]); print(f.MODELS['ar'][5])"],
                        env={**os.environ, "SULUCUT_ASR_MODEL_AR_URL": "https://mirror.example/ar.tar.bz2"},
                        capture_output=True, text=True).stdout.split()
check("a mirror set with SULUCUT_ASR_MODEL_AR_URL is used, and still checked against the same fingerprint",
      mirror, ["https://mirror.example/ar.tar.bz2", fetch_model.MODELS["ar"][5]])
real_ar = fetch_model.MODELS["ar"]
# From here on the stand-in archive is "the real file": its fingerprint is the one expected.
fetch_model.MODELS["ar"] = real_ar[:5] + (hashlib.sha256(ARCHIVES["ar"]).hexdigest(),)
fetch_model.urllib.request.urlopen = fake_open
check("each language has its own folder", fetch_model.folder("ar") != fetch_model.folder("en"), True)
check("nothing is here to begin with", (fetch_model.status("en"), fetch_model.status("ar")), ("missing", "missing"))

# ---- Arabic is never downloaded unless someone asks
try:
    fetch_model.ensure("ar", start=False)
    said = ""
except RuntimeError as e:
    said = str(e)
check("a video needing Arabic says what to do instead of downloading", ("Speech models" in said, downloads), (True, []))
try:
    transcribe._new("ar")
    said = ""
except RuntimeError as e:
    said = str(e)
check("...and so does loading the model for transcribing", ("Speech models" in said, downloads), (True, []))

# ---- the routes: list, download, remove
r = c.get("/api/speech").json()["models"]
check("the page lists each model once, with its size", [(m["lang"], m["state"], m["size_mb"] > 0) for m in r],
      [("en", "missing", True), ("ar", "missing", True), ("pa", "missing", True), ("es", "missing", True)])
check("...and every language it hears", (r[2]["langs"][:3], len(r[2]["langs"]) + len(r[3]["langs"]) + 2), (["Punjabi", "Hindi", "Urdu"], len(fetch_model.MODELS)))
check("an unknown language is refused", c.post("/api/speech/xx", headers=ORIGIN).status_code, 400)
check("another website cannot start a download", c.post("/api/speech/ar", headers={"Origin": "https://evil.example"}).status_code, 403)
check("...and nothing was downloaded", downloads, [])
tampered.add("ar")         # the file at the address was changed: it must not be unpacked
try:
    fetch_model.ensure("ar")
    said = ""
except RuntimeError as e:
    said = str(e)
check("a downloaded file with the wrong fingerprint is refused, in plain words",
      ("not the one it expects" in said and "Nothing was unpacked" in said, fetch_model.ready("ar")), (True, False))
check("...it says which fingerprint it got and which it expected", fetch_model.MODELS["ar"][5] in said and "SHA-256" in said, True)
check("...the reason is shown on the Speech models page", "not the expected one" in fetch_model.state["ar"]["error"], True)
check("...and nothing is left behind", sorted(p.name for p in config.MODELS_DIR.iterdir()) if config.MODELS_DIR.exists() else [], [])
tampered.clear()
downloads.clear()
check("the owner can start the Arabic download", c.post("/api/speech/ar", headers=ORIGIN).status_code, 200)
for _ in range(100):
    if fetch_model.status("ar") == "ready":
        break
    time.sleep(0.05)
check("Arabic arrives whole, in its own folder", (fetch_model.ready("ar"), sorted(p.name for p in fetch_model.folder("ar").iterdir())),
      (True, ["decoder.int8.onnx", "encoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"]))
check("English was not touched", fetch_model.ready("en"), False)
check("nothing is left over from the download", sorted(p.name for p in config.MODELS_DIR.iterdir()), [fetch_model.MODELS["ar"][1]])
check("the status tells every page Arabic is ready", c.get("/api/status").json()["speech"]["ar"]["state"], "ready")
check("asking again downloads nothing more", (c.post("/api/speech/ar", headers=ORIGIN).status_code, len(downloads)), (200, 1))
check("English can't be removed", c.delete("/api/speech/en", headers=ORIGIN).status_code, 400)

transcribe._pool("ar").made += 1                  # pretend a video is transcribing in Arabic right now
check("a model in use is not removed", (c.delete("/api/speech/ar", headers=ORIGIN).status_code, fetch_model.ready("ar")), (409, True))
transcribe._pool("ar").made -= 1
check("Arabic can be removed when nothing uses it", (c.delete("/api/speech/ar", headers=ORIGIN).status_code, fetch_model.folder("ar").exists()), (200, False))

# ---- choosing the language
check("a video can be marked as Arabic", jobs.clean_options({"lang": "ar"}), {"lang": "ar"})
check("an unknown language becomes Auto", jobs.clean_options({"lang": "xx"}), {"lang": "auto"})
check("Auto can be picked", jobs.clean_options({"lang": "auto"}), {"lang": "auto"})
check("videos are on Auto unless chosen", jobs.DEFAULTS["lang"], "auto")
check("a creator can speak Arabic", creators._clean({"lang": "ar"}), {"lang": "ar"})
check("...but not a made-up language", creators._clean({"lang": "<b>"}), {"lang": "auto"})
check("a streamer saved before Auto existed is put on Auto, once", [creators._fix(dict(creators.DEFAULTS, **x))["lang"] for x in
      ({"lang": "en"}, {"lang": "ar"}, {"lang": "en", "lang_v": 1})], ["auto", "ar", "en"])
r = c.post("/api/creators", json={"name": "Arabic speaker"}, headers=ORIGIN)
cid = r.json()["id"]
c.put(f"/api/creators/{cid}", json={"lang": "ar"}, headers=ORIGIN)
from studio import auth, ctx  # noqa: E402
with ctx.as_user(auth.local_user().id):
    cr = creators.get(cid)
    check("the creator's language is kept", cr.get("lang"), "ar")
    try:
        live.start_session(cr, "https://www.twitch.tv/someone")
        said = ""
    except ValueError as e:
        said = str(e)
    check("recording an Arabic creator without the model says what to do", "Speech models" in said, True)

# ---- Arabic words
tokens = ["▁ال", "ك", "ت", "ا", "بُ", "▁جـ", "ميل", "،", "▁ok"]
words = transcribe._words(tokens, [0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 1.0], 0, 32000)
check("Arabic pieces join into words, vowel marks and the stretching line removed, punctuation kept",
      [w["w"] for w in words], ["الكتاب", "جميل،", "ok"])
check("live word matching works in Arabic letters", (live._plain("الكتابُ"), live._plain("Clip-That!")), ("الكتاب", "clipthat"))

from studio import roman  # noqa: E402
check("Arabic without the AI is spelled in Roman letters the caption font can draw, hamza and commas too",
      roman.to_roman("قابلت نوران أنا، إن شاء الله؟"), lambda t: not roman.OTHER_SCRIPT.search(t) and "," in t and "?" in t)

# ---- languages that share a model: one download for all of them
downloads.clear()
check("the owner can add Punjabi", c.post("/api/speech/pa", headers=ORIGIN).status_code, 200)
for _ in range(100):
    if fetch_model.status("pa") == "ready":
        break
    time.sleep(0.05)
check("...and Hindi, Urdu and Tamil came with it, Spanish did not", [fetch_model.ready(k) for k in ("pa", "hi", "ur", "ta", "es")], [True, True, True, True, False])
c.post("/api/speech/hi", headers=ORIGIN)
check("asking for Hindi then downloads nothing more", len(downloads), 1)
check("they share the loaded copy too", transcribe._pool("pa") is transcribe._pool("ur"), True)

# ---- a connection that drops: carried on from where it stopped
whole, asked = b"0123456789" * 300000, []


class Cut(io.BytesIO):
    def __init__(self, at, stop):
        super().__init__(whole[at:stop])
        self.status, self.headers = (206 if at else 200), {"Content-Length": str(len(whole) - at)}


def shaky(url, timeout=None, context=None):
    at = int(url.get_header("Range")[6:-1]) if not isinstance(url, str) else 0
    asked.append(at)
    return Cut(at, at + 1200000)


fetch_model.urllib.request.urlopen, nap = shaky, fetch_model.time.sleep
fetch_model.time.sleep = lambda s: None
out = Path(os.environ["SULUCUT_DATA"]) / "cut.bin"
sha = fetch_model._save("es", out)
check("a download that keeps dropping is finished, piece by piece", (out.read_bytes() == whole, sha == hashlib.sha256(whole).hexdigest(), asked), (True, True, [0, 1200000, 2400000]))
fetch_model.time.sleep = nap
fetch_model.urllib.request.urlopen = fake_open

# ---- held to the alphabet of the language chosen
np = transcribe.np
w = transcribe._World.__new__(transcribe._World)
w.letters, w.sets = ["<s>", "<pad>", "</s>", "<unk>", " ", "भ", "ا", "ई", "ਕ", "ੀ", "7"], {}
y = np.full((7, 11), -9.0)
for i, (k, v) in enumerate([(5, 5), (6, 5), (0, 5), (4, 5), (8, 5), (9, 5), (10, 5)]):
    y[i, k] = v
y[1, 7] = 4                                            # an Urdu letter just ahead of the Hindi one at that moment
check("left free, two alphabets end up in one word", "".join(w.read(y)[0][:2]), "भا")
check("Hindi stays in Hindi letters, and no letter is lost", "".join(w.read(y, "hi")[0][:2]), "भई")
check("...each at its own moment", w.read(y, "hi")[1][:2], [0.0, 0.02])
check("numbers and spaces are kept", [x in w.read(y, "pa")[0] for x in (" ", "7", "ਕ")], [True, True, True])

# ---- Auto: which language it is
V = transcribe.vote
check("most of what was heard wins", V(["en", "es", "es", "es"]), "es")
check("Hindi, Urdu and Punjabi are one family when counting", V(["hi", "ur", "hi", "en", "en"]), "hi")
check("no agreement, or nobody talking: no answer", (V(["en", "es", "fr", "de"]), V(["", ""]), V([])), ("", "", ""))
check("without the small model a video is English, as always", transcribe.find_language(np.zeros(16000 * 5, dtype="int16")), "en")
with ctx.as_user(auth.local_user().id):
    j = jobs.create({"type": "file", "path": "x.mp4", "name": "x"}, {}, enqueue=False)
check("a new video is on Auto", j["options"]["lang"], "auto")
check("...what was found is used for its clips", (jobs._speech(j), jobs._speech(dict(j, lang_found="hi"))), ("en", "hi"))

# ---- a live recording on Auto finds it out on the way
sess = live.Session.__new__(live.Session)
sess.job, sess.ear, sess.ears = {"lang": "en", "lang_auto": True}, [], []
keep = (transcribe._window_lang, transcribe.sure_of, fetch_model.ready, fetch_model.start)
here, began = {"detect", "en"}, []
transcribe._window_lang, transcribe.sure_of = (lambda seg: "hi"), (lambda a, lang: "pa" if lang == "hi" else lang)
fetch_model.ready, fetch_model.start = (lambda k="en": k in here), began.append
quiet = np.zeros(16000 * 10, dtype="int16")
sess._which_language(quiet)
check("nothing is decided on ten seconds", (sess.job["lang"], sess.ears), ("en", []))
sess._which_language(quiet)
check("Hindi heard, its model not here yet: it is fetched, English meanwhile", (sess.job["lang"], began), ("en", ["hi"]))
here.add("hi")
for _ in range(12):
    sess._which_language(quiet)
check("the model is here: the right language from then on, and settled", sess.job, {"lang": "pa"})
transcribe._window_lang, transcribe.sure_of, fetch_model.ready, fetch_model.start = keep
check("\"clip that\" said in Hindi or Punjabi letters still counts", [live._bones(live._said(x)) for x in ("क्लिप", "दैट", "ਕਲਿਪ")], [live._bones(x) for x in ("clip", "that", "clip")])

# ---- Punjabi in Roman letters, like Hindi
check("Punjabi is spelled the way people type it", roman.to_roman("ਸਤ ਸ੍ਰੀ ਅਕਾਲ ਦੋਸਤੋ, ਅੱਜ ਅਸੀਂ ਗੇਮ ਖੇਡਣ ਵਾਲੇ ਹਾਂ"), "sat sri akal dosto, ajj asi gem khedan vale haan")
check("a vowel sign left over without its letter is never drawn", roman.to_roman("एकसपेकटेीशन ाहै"), lambda t_: roman.drawable(t_) and not roman.needs_roman(t_))
check("its captions stay Punjabi instead of turning into English", brain.needs_translation("pa"), False)

# ---- the AI is told about English words in Arabic letters, only when the transcript is in Arabic letters
arabic = "[1] " + "مرحبا بكم في الحلقة الجديدة سبسكرايب " * 3
check("an Arabic transcript gets the note", brain.ARABIC_NOTE in brain._rules(15, 60, arabic), True)
check("an English one does not", brain.ARABIC_NOTE in brain._rules(15, 60, "[1] hello and welcome back " * 5), False)

# ---- the second machine: never the wrong language's model
class Reply:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.body


import httpx  # noqa: E402
real_post = httpx.post
piece = [transcribe.np.zeros(16000, dtype="float32")]
old = {"pieces": [{"tokens": ["▁hi"], "timestamps": [0.0]}]}
httpx.post = lambda *a, **k: Reply(200, old)               # an older machine: answers in English, says no language
try:
    transcribe._decode_remote(piece, "ar")
    got = "used"
except transcribe.RemoteLacks:
    got = "refused"
check("an older machine's English answer is not used for Arabic", got, "refused")
check("...but still used for English", transcribe._decode_remote(piece, "en"), [(["▁hi"], [0.0])])
httpx.post = lambda *a, **k: Reply(409, {})
try:
    transcribe._decode_remote(piece, "ar")
    got = "used"
except transcribe.RemoteLacks:
    got = "refused"
check("a machine without the Arabic model says so", got, "refused")
httpx.post = lambda *a, **k: Reply(200, dict(old, lang="ar"))
check("a machine with the Arabic model is used", transcribe._decode_remote(piece, "ar"), [(["▁hi"], [0.0])])
httpx.post = real_post

print("ALL PASSED" if not fails else f"{len(fails)} failed")
shutil.rmtree(os.environ["SULUCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
