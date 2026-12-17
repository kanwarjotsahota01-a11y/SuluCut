"""The speech-to-text models, each downloaded once, and which spoken languages each of them hears.

English comes first and by itself, the first time it is needed (about 480 MB). The others are only downloaded when
they are needed: from Settings -> Speech models, when adding a video in that language, or when a video is on Auto
and turns out to be in it. Four models cover every language here: English, Arabic, one for 24 more European languages
(EUROPE) and one for Punjabi, Hindi, Urdu and many others (WORLD). Languages that share a model share its download. A
fifth, tiny one (DETECT) only tells which language is being spoken.

Only languages whose captions can be drawn are listed: written in Latin letters, or spelled out in them by roman.py.

A model is unpacked next to where it will live and moved into place only when it is whole, so a download that was
cut off can never leave half a model behind. When a model's fingerprint (SHA-256) is known, the downloaded file is
checked against it before anything is unpacked. (python -m studio.fetch_model [language] gets one ahead of time.)"""
import hashlib
import shutil
import ssl
import sys
import tarfile
import threading
import time
import urllib.request

from . import config, safe

_SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"

# language -> (name shown on the pages, the model's folder name, where it is downloaded from, size in MB, credit,
#              the archive's SHA-256 fingerprint, or "" when it is not checked)
# The folder name must also be the one folder inside the downloaded .tar.bz2.
MODELS = {
    "en": ("English", config.ASR_MODEL_NAME, _SHERPA + config.ASR_MODEL_NAME + ".tar.bz2", 480,
           "Parakeet TDT 0.6b v2 by NVIDIA (CC-BY-4.0)", ""),
    "ar": ("Arabic", config.ASR_MODEL_AR, config.ASR_MODEL_AR_URL, 107,
           "FastConformer Arabic by NVIDIA (CC-BY-4.0)", config.ASR_MODEL_AR_SHA256),
}
DEFAULT = "en"
AUTO = "auto"                # not a language: "find out which one it is"
DETECT = "detect"            # not a language either: the small model that finds out

EUROPE = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
WORLD = "sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-int8-2025-11-12"
_DETECT_NAME = "sherpa-onnx-whisper-tiny"

# code -> (English name, its own name)
_EUROPE = {
    "es": ("Spanish", "Español"), "fr": ("French", "Français"), "de": ("German", "Deutsch"), "it": ("Italian", "Italiano"),
    "pt": ("Portuguese", "Português"), "ru": ("Russian", "Русский"), "uk": ("Ukrainian", "Українська"),
    "pl": ("Polish", "Polski"), "nl": ("Dutch", "Nederlands"), "ro": ("Romanian", "Română"), "el": ("Greek", "Ελληνικά"),
    "cs": ("Czech", "Čeština"), "hu": ("Hungarian", "Magyar"), "sv": ("Swedish", "Svenska"), "da": ("Danish", "Dansk"),
    "fi": ("Finnish", "Suomi"), "sk": ("Slovak", "Slovenčina"), "bg": ("Bulgarian", "Български"), "hr": ("Croatian", "Hrvatski"),
    "sl": ("Slovenian", "Slovenščina"), "lt": ("Lithuanian", "Lietuvių"), "lv": ("Latvian", "Latviešu"),
    "et": ("Estonian", "Eesti"), "mt": ("Maltese", "Malti"),
}
# code -> (English name, its own name, the alphabets it is written in, the usual one first: the WORLD model hears
# over a thousand languages and, left to itself, changes alphabet in the middle of a sentence)
_WORLD = {
    "pa": ("Punjabi", "ਪੰਜਾਬੀ", ("Guru", "Arab", "Deva")), "hi": ("Hindi", "हिन्दी", ("Deva", "Arab")),
    "ur": ("Urdu", "اردو", ("Arab", "Deva")), "bn": ("Bengali", "বাংলা", ("Beng",)), "gu": ("Gujarati", "ગુજરાતી", ("Gujr",)),
    "mr": ("Marathi", "मराठी", ("Deva",)), "ta": ("Tamil", "தமிழ்", ("Taml",)), "te": ("Telugu", "తెలుగు", ("Telu",)),
    "kn": ("Kannada", "ಕನ್ನಡ", ("Knda",)), "ml": ("Malayalam", "മലയാളം", ("Mlym",)), "ne": ("Nepali", "नेपाली", ("Deva",)),
    "fa": ("Persian", "فارسی", ("Arab",)), "ps": ("Pashto", "پښتو", ("Arab",)), "sd": ("Sindhi", "سنڌي", ("Arab", "Deva")),
    "tr": ("Turkish", "Türkçe", ("Latn",)), "id": ("Indonesian", "Bahasa Indonesia", ("Latn",)), "ms": ("Malay", "Bahasa Melayu", ("Latn",)),
    "tl": ("Filipino", "Tagalog", ("Latn",)), "vi": ("Vietnamese", "Tiếng Việt", ("Latn",)), "ko": ("Korean", "한국어", ("Hang",)),
    "sw": ("Swahili", "Kiswahili", ("Latn",)), "so": ("Somali", "Soomaali", ("Latn",)), "ha": ("Hausa", "Hausa", ("Latn",)),
    "yo": ("Yoruba", "Yorùbá", ("Latn",)), "af": ("Afrikaans", "Afrikaans", ("Latn",)), "no": ("Norwegian", "Norsk", ("Latn",)),
    "is": ("Icelandic", "Íslenska", ("Latn",)), "ca": ("Catalan", "Català", ("Latn",)), "gl": ("Galician", "Galego", ("Latn",)),
    "cy": ("Welsh", "Cymraeg", ("Latn",)), "sq": ("Albanian", "Shqip", ("Latn",)), "bs": ("Bosnian", "Bosanski", ("Latn",)),
    "sr": ("Serbian", "Српски", ("Cyrl", "Latn")), "mk": ("Macedonian", "Македонски", ("Cyrl",)),
    "be": ("Belarusian", "Беларуская", ("Cyrl",)), "kk": ("Kazakh", "Қазақша", ("Cyrl",)),
    "az": ("Azerbaijani", "Azərbaycanca", ("Latn",)), "uz": ("Uzbek", "Oʻzbekcha", ("Latn", "Cyrl")),
}
for _k, _v in _WORLD.items():
    MODELS[_k] = (_v[0], WORLD, _SHERPA + WORLD + ".tar.bz2", 786, "Omnilingual ASR 1B by Meta (Apache 2.0)", "")
for _k, _v in _EUROPE.items():
    MODELS[_k] = (_v[0], EUROPE, _SHERPA + EUROPE + ".tar.bz2", 488, "Parakeet TDT 0.6b v3 by NVIDIA (CC-BY-4.0)", "")
NATIVE = {"ar": "العربية", **{k: v[1] for k, v in {**_WORLD, **_EUROPE}.items()}}
_HELPER = ("language detector", _DETECT_NAME, _SHERPA + _DETECT_NAME + ".tar.bz2", 116, "Whisper tiny by OpenAI (MIT)", "")
WAIT = 60   # seconds of silence from the connection before giving up, so a stalled download cannot hang everything

# languages that share a model share its lock and its progress: they are one and the same download
_by_folder = {m[1]: (threading.Lock(), {"doing": False, "percent": 0, "error": ""}) for m in (*MODELS.values(), _HELPER)}
_locks = {lang: _by_folder[m[1]][0] for lang, m in {**MODELS, DETECT: _HELPER}.items()}
state = {lang: _by_folder[m[1]][1] for lang, m in {**MODELS, DETECT: _HELPER}.items()}


class WrongFile(Exception):
    """The downloaded file is not the one expected: its fingerprint does not match."""


def known(lang) -> bool:
    return lang in MODELS


def choice(lang, other: str = AUTO) -> str:
    """What someone may pick for a video or a streamer: a language with a model, or Auto."""
    return lang if lang == AUTO or known(lang) else other


def _row(lang) -> tuple:
    return _HELPER if lang == DETECT else MODELS[lang]


def label(lang) -> str:
    return _row(lang)[0] if lang in MODELS or lang == DETECT else str(lang)


def alphabets(lang) -> tuple:
    return _WORLD[lang][2] if lang in _WORLD else ()


def group(lang) -> str:
    """The model a language is heard with. Languages of one group are downloaded, loaded and removed together."""
    return _row(lang)[1]


def groups() -> list:
    """One entry per model: the languages it hears, the first one standing for all of them."""
    out: dict = {}
    for lang, m in MODELS.items():
        out.setdefault(m[1], []).append(lang)
    return list(out.values())


def folder(lang: str = DEFAULT):
    return config.MODELS_DIR / group(lang)


def ready(lang: str = DEFAULT) -> bool:
    """Is the whole model there: the word list and all three parts?"""
    d = folder(lang)
    if lang == DETECT:
        return all((d / f"tiny-{part}.int8.onnx").is_file() for part in ("encoder", "decoder"))
    if not (d / "tokens.txt").is_file():
        return False
    if group(lang) == WORLD:                       # this one is a single file
        return (d / "model.int8.onnx").is_file()
    return all(any(d.glob(f"{part}*.onnx")) for part in ("encoder", "decoder", "joiner"))


def status(lang: str) -> str:
    """'ready', 'downloading' or 'missing'."""
    return "ready" if ready(lang) else "downloading" if state[lang]["doing"] else "missing"


def ensure(lang: str = DEFAULT, start: bool = True) -> None:
    """Make sure the model is on this computer, downloading it if it is not. One download per language at a time:
    anything else that needs it meanwhile waits for it here. With start=False nothing new is downloaded: this only
    waits for a download that is already running, and says so if the model is not there."""
    if ready(lang):
        return
    if not start:
        while state[lang]["doing"] and not ready(lang):
            time.sleep(1)
        if ready(lang):
            return
        raise RuntimeError(f"{label(lang)} needs its speech model, which isn't on this computer yet. "
                           "Add it in Settings → Speech models (an admin can do this), then try again.")
    with _locks[lang]:
        if not ready(lang):
            _fetch(lang)


def _ssl_context() -> ssl.SSLContext:
    """Use the computer's own certificates and certifi's bundle too, so HTTPS works even when the system store is missing roots."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError):
        pass
    return ctx


TRIES = 6       # a dropped connection carries on from where it was, this many times in a row without getting any further


def _save(lang: str, dest) -> str:
    """Save the archive to dest. A connection that drops, or goes quiet for WAIT seconds, is picked up where it
    stopped: these files are big, and starting again from nothing would never finish on a shaky line. Returns the
    file's SHA-256."""
    st, digest, url = state[lang], hashlib.sha256(), _row(lang)[2]
    got = total = failed = 0
    with open(dest, "wb") as f:
        while True:
            before = got
            try:
                ask = urllib.request.Request(url, headers={"Range": f"bytes={got}-"}) if got else url
                with urllib.request.urlopen(ask, timeout=WAIT, context=_ssl_context()) as r:
                    if got and getattr(r, "status", 0) != 206:        # it can't carry on: from the beginning then
                        f.seek(0)
                        f.truncate()
                        got, digest = 0, hashlib.sha256()
                    total = total or int(r.headers.get("Content-Length") or 0)
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        digest.update(chunk)
                        got += len(chunk)
                        if total > 0:
                            st["percent"] = min(99, got * 100 // total)
                if not total or got >= total:
                    return digest.hexdigest()
                raise OSError("the download stopped before the end")
            except Exception:  # noqa: BLE001 - tried again below, then said
                failed = 1 if got > before else failed + 1
                if not got or failed >= TRIES:
                    raise
                time.sleep(min(20, 2 ** failed))


def _fetch(lang: str):
    name, size, want = _row(lang)[1], _row(lang)[3], _row(lang)[5]
    st = state[lang]
    st.update(doing=True, percent=0, error="")
    print(f"\n  Downloading the {label(lang)} speech model (one time, about {size} MB)...\n", flush=True)
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tag = {WORLD: "world", EUROPE: "europe"}.get(name, lang)
    tmp, part = config.MODELS_DIR / f"speech-model-{tag}.tar.bz2", config.MODELS_DIR / f"speech-model-{tag}.unpacking"
    try:
        got_sha = _save(lang, tmp)
        if want and got_sha != want:
            raise WrongFile(f"its fingerprint (SHA-256) is {got_sha}, but SuluCut expects {want}")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir()
        with tarfile.open(tmp, "r:bz2") as t:
            for m in t:  # only plain files and folders that stay inside the unpacking folder
                if "/test_wavs/" in m.name or (lang == DETECT and m.name.endswith(".onnx") and ".int8." not in m.name):
                    continue                           # examples, and the parts this computer doesn't use
                if (m.isfile() or m.isdir()) and not m.name.startswith(("/", "..")) and ".." not in m.name.split("/"):
                    t.extract(m, part)
        got = part / name
        if not got.is_dir():
            raise OSError("the download did not contain the model")
        shutil.rmtree(folder(lang), ignore_errors=True)        # a half-finished one from before
        got.rename(folder(lang))
        st["percent"] = 100
        print(f"  {label(lang)} speech model ready.\n", flush=True)
    except WrongFile as e:
        st["error"] = f"The downloaded file is not the expected one: {e}."
        raise RuntimeError(f"SuluCut downloaded the {label(lang)} speech model, but the file is not the one it expects, "
                           "so it was not used: it may have been changed or damaged on the way. Nothing was unpacked. "
                           "Try again later. If a different download address was set (a mirror), it must hold the very "
                           f"same file. Details: {e}.") from e
    except Exception as e:  # noqa: BLE001
        st["error"] = safe.friendly(e, 200)
        raise RuntimeError(f"SuluCut couldn't download its {label(lang)} speech model (about {size} MB, needed once). "
                           "Check the internet connection and free disk space, then try again, or run "
                           f"python -m studio.fetch_model {lang} to see what goes wrong. What it reported: {st['error']}") from e
    finally:
        st["doing"] = False
        tmp.unlink(missing_ok=True)
        shutil.rmtree(part, ignore_errors=True)


def start(lang: str) -> None:
    """Begin downloading in the background (from the pages); progress is in state[lang]."""
    if ready(lang) or state[lang]["doing"]:
        return
    state[lang].update(doing=True, percent=0, error="")    # shown as downloading straight away

    def run():
        try:
            with _locks[lang]:
                if not ready(lang):
                    _fetch(lang)
        except Exception:  # noqa: BLE001 - the reason is kept in state[lang]["error"]
            pass
        finally:
            state[lang]["doing"] = False
    threading.Thread(target=run, daemon=True, name=f"fetch-{lang}").start()


def remove(lang: str) -> None:
    """Delete a downloaded model to free the space. English stays: it is what SuluCut uses by default."""
    from . import transcribe
    if group(lang) == group(DEFAULT):
        raise ValueError("The English speech model is always kept.")
    with _locks[lang]:
        if state[lang]["doing"]:
            raise RuntimeError(f"The {label(lang)} speech model is still downloading.")
        if not transcribe.unload(lang):
            raise RuntimeError(f"The {label(lang)} speech model is being used right now. Try again when the videos "
                               "in that language are done.")
        try:
            shutil.rmtree(folder(lang))
        except FileNotFoundError:
            pass
        except OSError as e:
            raise RuntimeError(f"Couldn't delete the {label(lang)} speech model: {e}") from e
        state[lang].update(percent=0, error="")


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    if lang not in MODELS and lang != DETECT:
        raise SystemExit(f"Unknown language {lang!r}. Known: {', '.join(MODELS)}")
    if ready(lang):
        print(f"{label(lang)} speech model already present.")
        return
    ensure(lang)


if __name__ == "__main__":
    main()
