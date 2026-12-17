"""Speech to text with word timestamps, through sherpa-onnx: Parakeet 0.6b for English, and one model per other
spoken language (see MODELS in fetch_model.py). Each language has its own copies of its model; one that has not
been used for a while is put away to free the memory (English stays).

It runs in one of two places. On this machine's processors (the default), or, when SULUCUT_ASR_URL is set, on a
separate machine with a graphics card (studio/asr_worker.py), which does the same work many times faster. If that
machine cannot be reached, the pieces are done here instead, so transcription never stops because of it."""
import os
import queue
import re
import threading
import time

import numpy as np

from . import fetch_model

_lock = threading.Lock()

# Several copies of the speech model, each on a few cores, instead of one copy on all of them: one copy cannot keep
# a big machine busy, and several videos transcribing at once would queue behind each other inside it. On a small
# machine (under 8 cores) this is still a single copy, as before.
_CPUS = os.cpu_count() or 4
PROVIDER = os.environ.get("SULUCUT_ASR_PROVIDER", "cpu").strip().lower() or "cpu"      # "cuda" on a graphics card
THREADS = int(os.environ.get("SULUCUT_ASR_THREADS") or (4 if _CPUS >= 8 else max(2, _CPUS - 2)))
# With a graphics-card machine (SULUCUT_ASR_URL), this machine's processors only stand in while it is away: one
# copy, so captions here never take more than a few cores from recordings and the website. Without one, every core
# this machine can spare.
COPIES = int(os.environ.get("SULUCUT_ASR_COPIES") or (1 if PROVIDER != "cpu" or os.environ.get("SULUCUT_ASR_URL", "").strip()
                                                      else max(1, _CPUS // THREADS) if _CPUS >= 8 else 1))
IDLE = int(os.environ.get("SULUCUT_ASR_IDLE_MINUTES", "15")) * 60      # a language unused this long is put away


def _copies(lang: str) -> int:
    """How many copies of a model may be loaded. The big one for many languages takes over a
    gigabyte: one copy, with more cores of its own, which videos take turns on."""
    return 1 if fetch_model.group(lang) == fetch_model.WORLD else COPIES


class _Pool:
    """The copies of one language's model: the idle ones wait in `free`; `made` counts all of them."""
    def __init__(self):
        self.free: "queue.LifoQueue" = queue.LifoQueue()
        self.made = 0
        self.used = time.time()


_pools: dict = {}


def _pool(lang: str) -> _Pool:
    """This language's copies, and a chance to put away other languages nobody has used for a while."""
    now, lang = time.time(), fetch_model.group(lang)              # languages that share a model share its copies
    with _lock:
        for other, p in list(_pools.items()):
            if other not in (lang, fetch_model.group(fetch_model.DEFAULT)) and now - p.used > IDLE and p.free.qsize() >= p.made:
                del _pools[other]
        p = _pools.get(lang)
        if p is None:
            p = _pools[lang] = _Pool()
        p.used = now
        return p


def unload(lang: str) -> bool:
    """Forget a language's copies (before its model is deleted). False if one is in use right now."""
    lang = fetch_model.group(lang)
    with _lock:
        p = _pools.get(lang)
        if p is not None:
            if p.free.qsize() < p.made:
                return False
            del _pools[lang]
    return True

# The machine with the graphics card, if there is one.
REMOTE = os.environ.get("SULUCUT_ASR_URL", "").strip().rstrip("/")
REMOTE_TOKEN = os.environ.get("SULUCUT_ASR_TOKEN", "").strip()
REMOTE_BATCH = int(os.environ.get("SULUCUT_ASR_REMOTE_BATCH", "8"))         # pieces sent together: the card does them at once
REMOTE_PARALLEL = int(os.environ.get("SULUCUT_ASR_REMOTE_PARALLEL", "4"))   # pieces of one video worked on at once
# The card has a ceiling: beyond a few requests at once it gets no faster. So only this many are sent to it at a
# time (all videos together), and the rest is done on this machine's own processors at the same moment: both are used.
REMOTE_SLOTS = threading.BoundedSemaphore(max(1, int(os.environ.get("SULUCUT_ASR_REMOTE_INFLIGHT", "6"))))
_remote_down_until = 0.0
_remote_lacks: dict = {}       # language -> until when: the card's machine has no model for it, so it is done here


def model_ready(lang: str = fetch_model.DEFAULT) -> bool:
    return fetch_model.ready(lang)


def _model_files(d) -> dict:
    """The model's three parts. A graphics card wants the full-precision files; processors the compact ones."""
    kinds = ("fp16", "", "int8") if PROVIDER != "cpu" else ("int8", "", "fp16")
    for k in kinds:
        names = {p: d / (f"{p}.{k}.onnx" if k else f"{p}.onnx") for p in ("encoder", "decoder", "joiner")}
        if all(f.is_file() for f in names.values()):
            return {p: str(f) for p, f in names.items()}
    raise FileNotFoundError(f"No speech model files in {d}")


_lib = {"mod": None}
_lib_lock = threading.Lock()


def _sherpa():
    """The speech library, loaded once. Several copies of the model start on parallel threads, so loading is done
    under a lock: two threads loading it at the same moment would trip over each other."""
    with _lib_lock:
        if _lib["mod"] is None:
            _lib["mod"] = _load_sherpa()
        return _lib["mod"]


def _load_sherpa():
    """On Windows a file whose full path is over 260 characters cannot be loaded, which happens when SuluCut sits in a
    deep folder ("DLL load failed ... The filename or extension is too long"). Then the library is loaded through
    the folder's short name (C:\\Users\\...\\SITE-P~1), which points at the same files, or else from a copy of it
    in a short folder (AppData\\Local\\SuluCut\\lib), made once."""
    import sys
    try:
        import sherpa_onnx
        return sherpa_onnx
    except ImportError as e:
        if os.name != "nt" or "too long" not in str(e).lower():
            raise
        first = e
    import ctypes
    import importlib
    import importlib.util
    import shutil
    from pathlib import Path

    def forget():
        for k in [m for m in sys.modules if m == "sherpa_onnx" or m.startswith("sherpa_onnx.")]:
            del sys.modules[k]
        importlib.invalidate_caches()

    def load_from(folder: str):
        forget()
        sys.path.insert(0, folder)          # stays first: later imports inside the library look here too
        try:
            return importlib.import_module("sherpa_onnx")
        except ImportError:
            sys.path.remove(folder)
            forget()
            return None

    forget()
    spec = importlib.util.find_spec("sherpa_onnx")
    pkg = Path(spec.origin).parent if spec and spec.origin else None
    if pkg is None:
        raise first
    buf = ctypes.create_unicode_buffer(1024)
    if ctypes.windll.kernel32.GetShortPathNameW(str(pkg.parent), buf, 1024) and len(buf.value) < len(str(pkg.parent)):
        mod = load_from(buf.value)
        if mod:
            return mod
    # A copy of the library in a short folder. Same version check each start, so an update replaces it.
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "SuluCut" / "lib"
    stamp = base / "sherpa_onnx.from"
    want = f"{pkg}|{(pkg / '__init__.py').stat().st_mtime_ns}"
    try:
        if not (base / "sherpa_onnx").is_dir() or not stamp.is_file() or stamp.read_text(encoding="utf-8") != want:
            shutil.rmtree(base / "sherpa_onnx", ignore_errors=True)
            shutil.copytree(pkg, base / "sherpa_onnx")
            stamp.write_text(want, encoding="utf-8")
        mod = load_from(str(base))
        if mod:
            return mod
    except OSError:
        pass
    raise RuntimeError("SuluCut is in a folder too deep for Windows to load the speech model from. Move the SuluCut "
                       "folder somewhere short, like C:\\sulucut, and start it again.") from first


# ---------------------------------------------------------------- the model for many languages
def _own(a: int, b: int, *more):
    return lambda c: a <= ord(c) <= b or any(x <= ord(c) <= y for x, y in more)


ALPHABETS = {"Guru": _own(0x0A00, 0x0A7F), "Deva": _own(0x0900, 0x097F), "Arab": _own(0x0600, 0x06FF, (0x0750, 0x077F), (0x200C, 0x200D)),
             "Beng": _own(0x0980, 0x09FF), "Gujr": _own(0x0A80, 0x0AFF), "Taml": _own(0x0B80, 0x0BFF), "Telu": _own(0x0C00, 0x0C7F),
             "Knda": _own(0x0C80, 0x0CFF), "Mlym": _own(0x0D00, 0x0D7F), "Hang": _own(0xAC00, 0xD7A3),
             "Cyrl": _own(0x0400, 0x04FF), "Latn": _own(0x0000, 0x024F, (0x02BB, 0x02BC), (0x0300, 0x036F), (0x1E00, 0x1EFF))}


class _World:
    """Meta's Omnilingual model, which writes over a thousand languages letter by letter. It isn't told which language
    it hears, so it changes alphabet mid-sentence (half a Hindi sentence comes out in Urdu letters). Here it is held to
    the alphabet of the language chosen: only letters of that one can be picked, at every moment."""
    STEP = 0.02                     # seconds between two of its answers

    def __init__(self, d):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(2, min(8, _CPUS - 2)) if PROVIDER == "cpu" else 1
        o.enable_cpu_mem_arena = False        # every piece has another length: kept memory would only pile up
        o.enable_mem_pattern = False
        o.log_severity_level = 3
        want = ["CUDAExecutionProvider"] if PROVIDER != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers() else []
        self.net = ort.InferenceSession(str(d / "model.int8.onnx"), o, providers=[*want, "CPUExecutionProvider"])
        self.inp = self.net.get_inputs()[0].name
        self.letters = []
        for line in (d / "tokens.txt").read_text(encoding="utf-8").split("\n"):
            t, _, n = line.rstrip("\r").rpartition(" ")
            if n.isdigit():
                self.letters.append(t or " ")
        self.sets: dict = {}

    def _allowed(self, alphabets: tuple) -> np.ndarray:
        """The places of the letters of these alphabets in the model's answer, with digits, punctuation and the space."""
        if alphabets not in self.sets:
            import unicodedata
            own, mark = [ALPHABETS[a] for a in alphabets], lambda c: unicodedata.category(c)[0] in "LM"      # noqa: E731
            self.sets[alphabets] = np.array([i for i, t in enumerate(self.letters)
                                             if i > 3 and all(any(o(c) for o in own) or not mark(c) for c in t)])
        return self.sets[alphabets]

    LEAD, TAIL, SOFT = 8000, 4800, 800        # samples: silence before and after each piece, and the fade at its ends

    def answer(self, seg: np.ndarray) -> np.ndarray:
        """What it hears, every STEP seconds. A piece that starts in the middle of a word makes it lose its way for
        many seconds (measured: up to 9 letters in 10 missing), so every piece begins and ends in silence. The
        answer starts where the piece does: the silence before it is cut off again."""
        x = np.array(seg, dtype=np.float32)
        n = min(self.SOFT, len(x) // 4)
        if n:
            x[:n] *= np.linspace(0, 1, n, dtype=np.float32)
            x[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
        x = np.concatenate([np.zeros(self.LEAD, np.float32), x, np.zeros(self.TAIL, np.float32)])
        x = (x - x.mean()) / np.sqrt(x.var() + 1e-5)
        y = self.net.run(None, {self.inp: x[None]})[0][0]
        skip = int(self.LEAD / 16000 / self.STEP)
        return y[skip:skip + max(1, int(len(seg) / 16000 / self.STEP) + 1)]

    def read(self, y: np.ndarray, lang: str = "") -> tuple:
        """(letters, their seconds) from the model's answer. Without a language: whatever it thinks best."""
        ways = fetch_model.alphabets(lang) if lang else ()
        if not ways:
            best = y.argmax(axis=1)
        else:
            # Whether something is said at a moment is decided by all the alphabets this language is written in
            # together; which letter it is, by one of them. (Held to one alphabet for both, the moments where it leans
            # to the other alphabet would come out empty, and letters would be missing from half the words.)
            every = self._allowed(ways)
            top = y[:, every].argmax(axis=1)
            free = every[top]
            talk = y[np.arange(len(y)), free] > y[:, 0]
            one = ways[0]
            if len(ways) > 1 and lang != "hi":        # Hindi always in its own; the others as it clearly writes them
                said = "".join(self.letters[i] for i in free[talk])
                n = {a: sum(map(ALPHABETS[a], said)) for a in ways}
                most = max(ways, key=n.get)
                one = most if n[most] > 1.5 * n[ways[0]] else ways[0]
            own = self._allowed((one,))
            best = np.where(talk, own[y[:, own].argmax(axis=1)], 0)
        new = np.flatnonzero((best > 3) & (np.diff(best, prepend=-1) != 0))
        return [self.letters[best[i]] for i in new], [round(float(i) * self.STEP, 2) for i in new]

    def hear(self, seg: np.ndarray, lang: str) -> tuple:
        return self.read(self.answer(seg), lang)


def _new(lang: str = fetch_model.DEFAULT):
    # English is downloaded here, once, if it was never fetched. Other languages are only ever downloaded when
    # someone asks for them; here we only wait for a download already running.
    fetch_model.ensure(lang, start=lang == fetch_model.DEFAULT)
    d = fetch_model.folder(lang)
    if fetch_model.group(lang) == fetch_model.WORLD:
        return _World(d)
    sherpa_onnx = _sherpa()
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **_model_files(d),
        tokens=str(d / "tokens.txt"),
        num_threads=THREADS,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        model_type="nemo_transducer",
        provider=PROVIDER,
    )


def _take(lang: str = fetch_model.DEFAULT, wait: bool = True):
    """A free copy of the language's model: one that is idle, a new one while there is room for more, else wait for
    one (or, with wait=False, None)."""
    p = _pool(lang)
    try:
        return p.free.get_nowait()
    except queue.Empty:
        pass
    with _lock:
        make = p.made < _copies(lang)
        if make:
            p.made += 1
    if make:
        try:
            return _new(lang)
        except Exception:
            with _lock:
                p.made -= 1
            raise
    return p.free.get() if wait else None


def _take_now(lang: str = fetch_model.DEFAULT):
    """A copy of the model if one is free (or can still be made) this instant, else None."""
    return _take(lang, wait=False)


def _give_back(rec, lang: str):
    _pool(lang).free.put(rec)


def _recognizer(lang: str = fetch_model.DEFAULT):
    """Kept for callers that only need the model loaded (warm-up)."""
    rec = _take(lang)
    _give_back(rec, lang)
    return rec


def _chunks(audio: np.ndarray, lo=12.0, hi=24.0):
    """Split at the quietest point between lo and hi seconds so words are not cut in half."""
    sr, hop = 16000, 800  # 50 ms frames
    n = len(audio)
    frames = n // hop
    if frames == 0:
        return
    x = audio[: frames * hop].reshape(frames, hop).astype(np.float32)
    rms = np.sqrt((x ** 2).mean(axis=1))
    pos = 0
    while pos < n:
        if n - pos <= hi * sr:
            yield pos, n
            return
        a, b = (pos + int(lo * sr)) // hop, (pos + int(hi * sr)) // hop
        cut = (a + int(np.argmin(rms[a:b]))) * hop + hop // 2
        yield pos, cut
        pos = cut


BATCH = int(os.environ.get("SULUCUT_ASR_BATCH", "1"))   # pieces decoded together. Measured: no faster on CPU, since
# each piece already uses every core, so one at a time (which also keeps the words exactly as before).


ARABIC_MARKS = re.compile(r"[ً-ْٰـ]")    # vowel marks and the stretching line (tatweel)


def _words(tokens, timestamps, a: int, b: int) -> list:
    out = []
    tokens = [ARABIC_MARKS.sub("", t) for t in tokens]       # Arabic captions read as people type them: no vowel marks
    off, seg_end = a / 16000.0, b / 16000.0
    cur, gap = None, False
    for tok, t in zip(tokens, timestamps):
        new_word = tok.startswith((" ", "▁")) or gap
        piece = tok.replace("▁", " ").strip()
        if not piece:
            gap = True      # a space on its own: whatever comes next starts a new word ("in" "120", not "in120")
            continue
        gap = False
        is_punct = all(not c.isalnum() for c in piece)
        if cur is None or (new_word and not is_punct):
            if cur:
                out.append(cur)
            cur = {"w": piece, "s": round(off + t, 2), "e": round(off + t + 0.12, 2)}
        else:
            cur["w"] += piece
            cur["e"] = round(off + t + 0.12, 2)
    if cur:
        cur["e"] = min(cur["e"], round(seg_end, 2))
        out.append(cur)
    return out


def decode_pieces(pieces: list, rec=None, lang: str = fetch_model.DEFAULT) -> list:
    """[(tokens, timestamps), ...] for float32 pieces of audio, done on this machine with one copy of the model."""
    streams = []
    rec = rec or _take(lang)       # held only for these pieces, so videos transcribing at once take turns fairly
    try:
        if isinstance(rec, _World):
            return [rec.hear(seg, lang) for seg in pieces]
        for seg in pieces:
            st = rec.create_stream()
            st.accept_waveform(16000, seg)
            streams.append(st)
        rec.decode_streams(streams)
    finally:
        _give_back(rec, lang)
    return [(list(st.result.tokens), [float(t) for t in st.result.timestamps]) for st in streams]


class RemoteLacks(Exception):
    """The card's machine has no model for this language (or is an older one that only knows English)."""


def _remote_ok(lang: str = fetch_model.DEFAULT) -> bool:
    return bool(REMOTE) and time.time() >= max(_remote_down_until, _remote_lacks.get(lang, 0.0))


def _decode_remote(pieces: list, lang: str = fetch_model.DEFAULT) -> list:
    """The same, on the machine with the graphics card. Audio goes as 16-bit sound, the answer comes back as text."""
    import httpx
    raw = [np.clip(seg * 32768.0, -32768, 32767).astype("<i2") for seg in pieces]
    r = httpx.post(REMOTE + "/decode", content=b"".join(x.tobytes() for x in raw), timeout=httpx.Timeout(120, connect=4),
                   headers={"Authorization": "Bearer " + REMOTE_TOKEN, "X-Lens": ",".join(str(len(x)) for x in raw),
                            "X-Lang": lang, "Content-Type": "application/octet-stream"})
    if r.status_code == 409:
        raise RemoteLacks(lang)
    r.raise_for_status()
    body = r.json()
    # An older machine ignores the language and would answer in English: only trust an answer that says which
    # language it was made in. (English is safe either way: that is what an older machine has.)
    if body.get("lang", fetch_model.DEFAULT) != lang:
        raise RemoteLacks(lang)
    got = body["pieces"]
    if len(got) != len(pieces):
        raise ValueError("wrong number of pieces came back")
    return [(p["tokens"], p["timestamps"]) for p in got]


# ---------------------------------------------------------------- which language is being spoken
_ear = {"net": None}
_ear_lock = threading.Lock()
WINDOW = 20                          # seconds listened to at a time
_SAME = {"nn": "no", "sa": "hi", "jw": "id", "su": "id", "tg": "fa", "tt": "ru", "ba": "ru", "lb": "de", "oc": "ca", "fo": "no"}
_NOISE = ("la", "haw", "mi", "br", "ln", "sn", "bo", "yi", "cy", "yo", "ht", "tk", "mg")     # what it says of music and noise
_INDIA = ("hi", "ur", "pa", "sd", "ne", "mr", "gu", "sa")                                    # close relatives, often mixed up


def _window_lang(seg: np.ndarray) -> str:
    """The language of up to 20 seconds of sound (two letters), or "" when nobody seems to talk."""
    if len(seg) < 16000 * 2 or float(np.sqrt((seg ** 2).mean())) < 0.004:
        return ""
    with _ear_lock:
        if _ear["net"] is None:
            s, d = _sherpa(), fetch_model.folder(fetch_model.DETECT)
            _ear["net"] = s.SpokenLanguageIdentification(s.SpokenLanguageIdentificationConfig(
                whisper=s.SpokenLanguageIdentificationWhisperConfig(encoder=str(d / "tiny-encoder.int8.onnx"),
                                                                    decoder=str(d / "tiny-decoder.int8.onnx")), num_threads=2))
        st = _ear["net"].create_stream()
        st.accept_waveform(16000, seg)
        got = _ear["net"].compute(st)
    got = _SAME.get(got, got)
    return "" if got in _NOISE else got


def vote(heard: list) -> str:
    """One language out of what was heard in several places. "" when they don't agree on anything."""
    import collections
    heard = [h for h in heard if h]
    if not heard:
        return ""
    of = collections.Counter("india" if h in _INDIA else h for h in heard).most_common(1)[0]
    if of[1] * 2 < len(heard):
        return ""
    return collections.Counter(h for h in heard if h in _INDIA).most_common(1)[0][0] if of[0] == "india" else of[0]


def can_detect() -> bool:
    """The small model that tells languages apart, fetched the first time it is needed."""
    if not fetch_model.ready(fetch_model.DETECT) and os.environ.get("SULUCUT_FETCH_MODEL", "1") != "0":
        try:
            fetch_model.ensure(fetch_model.DETECT)
        except Exception:  # noqa: BLE001 - without it, English as always
            pass
    return fetch_model.ready(fetch_model.DETECT)


def find_language(audio: np.ndarray, places: int = 9) -> str:
    """The language spoken in a video: listened to in several places spread over it, so an English intro, a song or a
    quiet stretch doesn't decide. English when it can't tell, or hears one there is no model for."""
    if not can_detect():
        return fetch_model.DEFAULT
    n, w = len(audio), 16000 * WINDOW
    starts = [0] if n <= w else np.linspace(0, n - w, min(places, max(2, n // w))).astype(int)
    try:
        got = vote([_window_lang(audio[a:a + w].astype(np.float32) / 32768.0) for a in starts])
    except Exception:  # noqa: BLE001
        got = ""
    return got if fetch_model.known(got) else fetch_model.DEFAULT


def sure_of(audio: np.ndarray, lang: str) -> str:
    """Punjabi sounds like Hindi or Urdu to the small model. The big one knows better: left free, it writes Punjabi in
    Punjabi letters, and never Hindi or Urdu in them. Asked only for those languages, once its model is here."""
    if lang not in ("hi", "ur", "sd") or not fetch_model.ready(lang):
        return lang
    n, w, punjabi, all_ = len(audio), 16000 * 15, 0, 0
    rec = _take(lang)
    try:
        for a in ([0] if n <= w else np.linspace(0, n - w, 6).astype(int)):
            seg = audio[a:a + w].astype(np.float32) / 32768.0
            if len(seg) < 16000 or float(np.sqrt((seg ** 2).mean())) < 0.004:
                continue
            said = [c for c in "".join(rec.read(rec.answer(seg))[0]) if any(ALPHABETS[k](c) for k in ("Guru", "Deva", "Arab"))]
            if len(said) > 20:
                all_ += 1
                punjabi += sum(map(ALPHABETS["Guru"], said)) > len(said) * 0.25
    finally:
        _give_back(rec, lang)
    return "pa" if punjabi and punjabi * 3 >= all_ else lang


def transcribe(audio: np.ndarray, on_progress=None, lang: str = fetch_model.DEFAULT) -> list:
    """Returns [{'w': word, 's': start_sec, 'e': end_sec}, ...] for the whole audio, heard as `lang`.
    Speech is cut at quiet moments into 12-24 s pieces; silent pieces are skipped."""
    global _remote_down_until
    lang = lang if fetch_model.known(lang) else fetch_model.DEFAULT
    words = []
    todo = []
    for a, b in _chunks(audio):
        seg = audio[a:b].astype(np.float32) / 32768.0
        if len(seg) < 4800 or float(np.sqrt((seg ** 2).mean())) < 0.003:
            continue  # silence: skip, saves time and avoids made-up words
        todo.append((a, b, seg))
    remote = _remote_ok(lang)
    size = max(1, REMOTE_BATCH if remote else BATCH)
    groups = [todo[i:i + size] for i in range(0, len(todo), size)]
    done = [0]

    def decode(group):
        global _remote_down_until
        segs = [seg for _, _, seg in group]
        got = None
        while got is None:
            # whichever is free first: a place on the card's machine, or a copy of the model on this one
            if remote and _remote_ok(lang) and REMOTE_SLOTS.acquire(blocking=False):
                try:
                    got = _decode_remote(segs, lang)
                except RemoteLacks:   # no model there for this language: done here for a while, English unaffected
                    _remote_lacks[lang] = time.time() + 600
                except Exception:  # noqa: BLE001 - the card's machine is away or busy: these pieces are done here
                    _remote_down_until = time.time() + 60
                finally:
                    REMOTE_SLOTS.release()
                continue
            rec = _take_now(lang)
            if rec is None and not (remote and _remote_ok(lang)):
                rec = _take(lang)                            # nothing else to wait for: wait for a copy here
            if rec is not None:
                got = []
                step = max(1, BATCH)
                try:
                    for i in range(0, len(segs), step):
                        got += decode_pieces(segs[i:i + step], rec, lang)
                        rec = None if i + step >= len(segs) else _take(lang)
                except Exception:
                    got = None
                    raise
                continue
            time.sleep(0.02)
        out = [_words(tok, ts, a, b) for (a, b, _), (tok, ts) in zip(group, got)]
        done[0] += 1
        if on_progress:
            on_progress(done[0] / len(groups))
        return out

    # Pieces are independent, so they go to every copy of the model that is free: a video alone on the server
    # uses all of it, and several videos share it piece by piece. The words come back in order.
    workers = REMOTE_PARALLEL if remote else _copies(lang)
    if workers > 1 and len(groups) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(workers, len(groups)), thread_name_prefix="asr") as ex:
            results = list(ex.map(decode, groups))
    else:
        results = [decode(g) for g in groups]
    for out in results:
        for piece in out:
            for w in piece:
                if words and words[-1]["w"] == w["w"] and words[-1]["s"] == w["s"]:
                    continue  # the model sometimes says the same word twice at the same moment
                words.append(w)
    # A word lasts until the next one starts, capped so pauses stay pauses.
    for i, w in enumerate(words):
        nxt = words[i + 1]["s"] if i + 1 < len(words) else w["e"] + 0.4
        w["e"] = round(max(w["s"] + 0.08, min(nxt, max(w["e"], w["s"] + 0.6))), 2)
    return words
