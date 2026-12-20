"""All settings come from environment variables (or a .env file next to the project), so the same code runs
on a laptop and on a server. Nothing here is specific to one machine."""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()
env = os.environ.get
# Running on Railway (railway.com): its port, its link and its volume are used, and it is private (see railway.json)
RAILWAY = bool(env("RAILWAY_ENVIRONMENT") or env("RAILWAY_PROJECT_ID"))
# Running on Render (render.com): the same, with Render's port and link
RENDER = env("RENDER", "").lower() == "true"
CLOUD = RAILWAY or RENDER


_kept: dict = {}


def _keep(key, make, seconds=60):
    """Settings read from files (keys, the Google client) are looked at once a minute, not on every request."""
    import time
    got = _kept.get(key)
    if not got or time.time() - got[0] > seconds:
        got = _kept[key] = (time.time(), make())
    return got[1]


def _secret(var: str, file_var: str, pattern: str = r"\S{16,}") -> str:
    """A secret given directly (VAR) or as a path to a file holding it (VAR_FILE)."""
    return _keep(("secret", var, file_var), lambda: _read_secret(var, file_var, pattern))


def _read_secret(var: str, file_var: str, pattern: str) -> str:
    if env(var):
        return env(var).strip()
    path = env(file_var)
    if path and Path(path).exists():
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
        m = re.search(pattern, text)
        return m.group(0) if m else text.strip().strip('"')
    return ""


# ---------------------------------------------------------------- where things live
# Everything SuluCut keeps is in one folder. Which one: SULUCUT_DATA in .env if it is set; otherwise the folder the
# owner chose in Settings, Storage (kept in storage.json); otherwise "data" inside SuluCut's own folder.
STORAGE_FILE = Path(env("SULUCUT_STORAGE_FILE") or ROOT / "storage.json")


def _move_folder(old: Path, new: Path) -> bool:
    """Move everything from the old folder into the new one. Done at start, before anything is open. True when
    nothing is left behind; anything that could not be moved stays where it was and is tried again next start."""
    import shutil
    if not old.is_dir() or old.resolve() == new.resolve():
        return True
    items = list(old.iterdir())
    if items:
        print(f"\n  Moving SuluCut's folder to {new} ({len(items)} things). This is done once and can take a while...", flush=True)
    done = True
    for item in items:
        target = new / item.name
        try:
            if target.exists() and item.is_dir():
                for sub in item.iterdir():           # the folder is already there (made empty, or half moved): fill it
                    if not (target / sub.name).exists():
                        shutil.move(str(sub), str(target / sub.name))
                if not any(item.iterdir()):
                    item.rmdir()
                else:
                    done = False
            elif not target.exists():
                shutil.move(str(item), str(target))
            else:
                done = False
        except OSError as e:
            print(f"  Could not move {item.name}: {e}", flush=True)
            done = False
    if done:
        try:
            old.rmdir()
        except OSError:
            pass
        print("  Moved.\n", flush=True)
    return done


def _data_folder():
    if RAILWAY and env("RAILWAY_VOLUME_MOUNT_PATH"):      # the volume added to SuluCut on Railway: kept across updates
        return Path(env("RAILWAY_VOLUME_MOUNT_PATH")), "env"
    if env("SULUCUT_DATA"):
        return Path(env("SULUCUT_DATA")), "env"
    try:
        chosen = json.loads(STORAGE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        chosen = {}
    if not chosen.get("path"):
        return ROOT / "data", "default"
    new = Path(chosen["path"])
    try:
        new.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise SystemExit(f"\n  SuluCut's folder is set to {new}, and that can't be reached right now.\n"
                         f"  Connect that drive and start SuluCut again, or delete {STORAGE_FILE} to go back to the\n"
                         f"  folder inside SuluCut (your videos and clips stay where they are).\n")
    if chosen.get("move_from"):
        if _move_folder(Path(chosen["move_from"]), new):
            STORAGE_FILE.write_text(json.dumps({"path": str(new)}, indent=1), encoding="utf-8")
    return new, "chosen"


DATA_DIR, DATA_FROM = _data_folder()
USERS_DIR = DATA_DIR / "users"          # users/<user id>/{creators,jobs,accounts}
MODELS_DIR = Path(env("SULUCUT_MODELS") or DATA_DIR / "models")
TMP_DIR = DATA_DIR / "tmp"
FONTS_DIR = DATA_DIR / "fonts"          # caption fonts, copied from studio/fonts so every server renders the same
# YouTube already has a word-by-word transcript of most videos. With this on, that is what the AI reads to find the
# clips (seconds instead of transcribing hours), and our own model is run only on the clips themselves.
YT_TRANSCRIPT = env("SULUCUT_YT_TRANSCRIPT", "1") != "0"
# YouTube often refuses servers in data centres ("sign in to confirm you're not a bot"). Cookies from a signed-in
# Optional: other addresses YouTube can be reached through when it refuses this machine (proxies you run yourself,
# comma separated, like http://10.0.0.4:8888). Tried in order after this machine's own ways. Empty: none.
YT_PROXIES = [p.strip() for p in env("SULUCUT_YT_PROXIES", "").split(",") if p.strip()]
# Optional, the last way when YouTube refuses everything else: a cookies.txt export of a signed-in youtube.com, added in
# Settings, Updates (or put here by hand). Use a spare YouTube account: it is the account YouTube sees downloading.
YT_COOKIES = Path(env("SULUCUT_YT_COOKIES") or DATA_DIR / "youtube-cookies.txt")
# the compact model for processors; a machine with a graphics card sets SULUCUT_ASR_MODEL to the full-precision one
ASR_MODEL_NAME = env("SULUCUT_ASR_MODEL", "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8")
ASR_MODEL_DIR = MODELS_DIR / ASR_MODEL_NAME
# Arabic: NVIDIA's FastConformer, converted for SuluCut with tools/export_arabic_model.py. Downloaded only when asked for.
ASR_MODEL_AR = env("SULUCUT_ASR_MODEL_AR", "sherpa-onnx-nemo-fastconformer-ar-int8")
# The address names one fixed version of the file (a commit), not "the latest", and the file's fingerprint (SHA-256)
# is checked before it is unpacked, so what is downloaded can't change unless this code changes. A mirror set with
# SULUCUT_ASR_MODEL_AR_URL must hold the very same file; a different model needs its own SULUCUT_ASR_MODEL_AR_SHA256.
ASR_MODEL_AR_URL = env("SULUCUT_ASR_MODEL_AR_URL") or (
    "https://huggingface.co/madwezza/peakcut-arabic-speech/resolve/"
    f"3ae1fba562d68ce5299ea32659e5973cf464e034/{ASR_MODEL_AR}.tar.bz2")
ASR_MODEL_AR_SHA256 = (env("SULUCUT_ASR_MODEL_AR_SHA256")
                       or "033ac7d886b3a4f04f66f3b8959456d7f4aa28ad4dae9da96a9cc716448efff9").strip().lower()
DATABASE_URL = env("DATABASE_URL") or f"sqlite:///{(DATA_DIR / 'sulucut.db').as_posix()}"
# Commercials and "be right back" screens are stitched into streams. A clip taken from one is worthless, so those
# seconds can be found and left out. It is off by default: it reads the whole video once, which is not free, and
# a video that is meant to be still must not lose its clips. SULUCUT_SKIP_STATIC=1 turns it on.
# The threshold is the mean luma difference between frames: under it, nothing moved.
SKIP_STATIC = env("SULUCUT_SKIP_STATIC", "0") == "1"
STATIC_THRESHOLD = float(env("SULUCUT_STATIC_THRESHOLD", "0.4"))
STATIC_MIN_SECONDS = float(env("SULUCUT_STATIC_MIN_SECONDS", "6"))
# How long one AI answer may take on a live stream. It is short on purpose: while the AI thinks, the
# recording carries on, so a slow answer costs a check, not the stream.
LIVE_AI_TIMEOUT = float(env("SULUCUT_LIVE_AI_TIMEOUT", "45"))
# Ollama answers only as many questions at once as it has slots (OLLAMA_NUM_PARALLEL, 4 unless it was set otherwise).
# On a live stream SuluCut waits for one of those slots itself, and only while enough time would still be left for
# the answer (an answer from a model on this machine takes 20 to 35 seconds). Ordinary videos never wait for a slot.
LOCAL_AI_SLOTS = max(1, int(env("SULUCUT_LOCAL_AI_SLOTS") or env("OLLAMA_NUM_PARALLEL") or "4"))
LOCAL_AI_ANSWER_SECS = float(env("SULUCUT_LOCAL_AI_ANSWER_SECS", "35"))

for d in (USERS_DIR, MODELS_DIR, TMP_DIR, FONTS_DIR):
    d.mkdir(parents=True, exist_ok=True)


def user_dir(uid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_]{6,40}", uid or ""):
        raise ValueError("bad user id")
    return USERS_DIR / uid


# ---------------------------------------------------------------- the site
HOST = env("SULUCUT_HOST", "127.0.0.1")
PORT = int((env("PORT") if CLOUD else "") or env("SULUCUT_PORT") or "8765")
# The link this computer is open on right now, while ONLINE-SULUCUT.bat runs (studio/online.py sets it, never by hand).
# It switches sign-in on, and closes sign-up: only the owner and the people they added get in.
ONLINE = env("SULUCUT_ONLINE", "").rstrip("/")
_RAILWAY_URL = (f"https://{env('RAILWAY_PUBLIC_DOMAIN')}" if RAILWAY and env("RAILWAY_PUBLIC_DOMAIN")
                else (env("RENDER_EXTERNAL_URL") or "") if RENDER else "")
PUBLIC_URL = (ONLINE or env("SULUCUT_PUBLIC_URL") or _RAILWAY_URL or f"http://127.0.0.1:{PORT}").rstrip("/")   # e.g. https://sulucut.com
HTTPS = PUBLIC_URL.startswith("https://")
SESSION_DAYS = int(env("SULUCUT_SESSION_DAYS", "30"))
# Accounts are off by default: SuluCut opens straight into the dashboard, with no sign-in, which is what you want
# on your own computer. On a server that other people can reach, set SULUCUT_ACCOUNTS=1: everyone then signs up
# and signs in, and each person only sees their own videos.
ACCOUNTS = env("SULUCUT_ACCOUNTS", "1" if CLOUD else "0") == "1" or bool(ONLINE)
# A private SuluCut (SULUCUT_PRIVATE=1, as on your own Google Cloud server): sign-up is closed, so only the owner and
# the people they add (python -m studio.online) get in. ONLINE-SULUCUT.bat is always private.
PRIVATE = env("SULUCUT_PRIVATE", "1" if CLOUD else "0") == "1" or bool(ONLINE)
# How many people besides the owner may have an account (0: no limit). SULUCUT_MAX_MEMBERS=1 makes SuluCut a
# two-person studio: the owner and one invited member. Sign-ups, invitations and re-enabling all respect it.
MAX_MEMBERS = max(0, int(env("SULUCUT_MAX_MEMBERS", "0") or 0))


def github_repo(root: Path = ROOT) -> str:
    """Which GitHub repository this folder belongs to, as "owner/name", read from .git/config (its "origin"). Nothing
    to set by hand: a fork or a copy pushed to your own account points at itself. "" when it isn't on GitHub."""
    try:
        text = (root / ".git" / "config").read_text(encoding="utf-8")
    except OSError:
        return ""
    part = re.search(r'\[remote "origin"\]([^\[]*)', text)
    m = part and re.search(r"^\s*url\s*=\s*(?:https://(?:[^@/\s]+@)?|ssh://git@|git@)github\.com[:/]([\w.\-]+/[\w.\-]+?)(?:\.git)?/?\s*$",
                           part.group(1), re.M)
    return m.group(1) if m else ""


# The links along the top of the dashboard: the project's code, and a support page if you have one. Feedback opens an
# issue on your repository. They are worked out from where this copy was cloned; set any to your own page in .env.
def build_info(root: Path = ROOT) -> dict:
    """What the downloads (the .exe and the ZIP) write into sulucut-build.json: which repository and commit they were
    made from, so a copy installed without git can still tell its version and update itself. {} for a git copy."""
    try:
        d = json.loads((root / "sulucut-build.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _built_repo() -> str:
    r = str(build_info().get("repo") or "")
    return r if re.fullmatch(r"[\w.\-]+/[\w.\-]+", r) else ""


# "you/SuluCut", read from where this folder was cloned, or (for the .exe and the ZIP) from sulucut-build.json
REPO = github_repo() or _built_repo()
REPO_URL = env("SULUCUT_REPO_URL", f"https://github.com/{REPO}" if REPO else "").strip()
SUPPORT_URL = env("SULUCUT_SUPPORT_URL", "").strip()
FOLLOW_URL = env("SULUCUT_FOLLOW_URL", f"https://github.com/{REPO}/issues/new" if REPO else "").strip()

# ---------------------------------------------------------------- limits (per user, and for the whole server)
# Your own SuluCut has no limits unless you set them: 0 (the default) means "none" for every limit below. The
# machine still protects itself: new work waits while the processor, memory or disk are nearly full (load.py).
_NONE = 10 ** 7                      # what "no limit" becomes: far beyond anything real, and still a plain number


def _limit(name: str, default: str = "0"):
    v = float(env(name) or default)
    return _NONE if v <= 0 else v


MAX_UPLOAD_MB = int(_limit("SULUCUT_MAX_UPLOAD_MB"))              # the largest video file someone may upload
# A big file is sent in pieces of this size and joined here, because web servers and CDNs in front of the app
# refuse very large single requests (Cloudflare stops at 100 MB).
UPLOAD_PART_MB = max(5, int(env("SULUCUT_UPLOAD_PART_MB", "40")))
# The most videos that may ever run at once. How many actually run is decided by how busy the machine is (load.py).
JOB_WORKERS = int(env("SULUCUT_JOB_WORKERS") or max(2, os.cpu_count() or 4))
MAX_ACTIVE_JOBS_PER_USER = int(_limit("SULUCUT_MAX_JOBS_PER_USER", "5"))    # videos sent and worked on at once
MAX_LIVE_TOTAL = int(env("SULUCUT_MAX_LIVE") or max(4, 2 * (os.cpu_count() or 4)))   # ceiling; real load decides below it
MAX_LIVE_PER_USER = int(_limit("SULUCUT_MAX_LIVE_PER_USER"))     # streams one person records at once
# live clips are made by this many workers at once (one for everybody let clips wait past the buffer)
LIVE_RENDER_WORKERS = int(env("SULUCUT_LIVE_RENDER_WORKERS") or max(2, min(4, (os.cpu_count() or 4) // 4)))
MAX_VIDEO_HOURS = _limit("SULUCUT_MAX_VIDEO_HOURS")              # longest video (or chosen part of one) that is processed
MAX_LIVE_HOURS = _limit("SULUCUT_MAX_LIVE_HOURS")                # a recording stops by itself after this long
MAX_USER_GB = _limit("SULUCUT_MAX_USER_GB")                      # disk space one account may fill
MAX_CREATORS = int(_limit("SULUCUT_MAX_CREATORS"))               # creators one account may add
# 1 on a server with the recorder service (docker-compose.yml): live recordings run there and survive app updates
RECORDER = env("SULUCUT_RECORDER", "0") == "1"
# Whole videos and stream recordings are kept after their clips are made (as before). On a server short of disk,
# SULUCUT_KEEP_SOURCE=0 deletes each whole video once its clips are made: only the clips stay (each with a few
# seconds either side, so it can still be re-trimmed).
KEEP_SOURCE = env("SULUCUT_KEEP_SOURCE", "1") != "0"
# Tidying, for a server short on disk. Off by default: nothing of yours is deleted or re-encoded without asking.
# SULUCUT_TIDY=1: whole videos are deleted once their clips are made, and kept stretches above 1080p are made smaller.
TIDY = env("SULUCUT_TIDY", "0") == "1"
ALLOWED_SITES = tuple(s.strip().lower() for s in env(
    "SULUCUT_ALLOWED_SITES", "youtube.com,youtu.be,twitch.tv,kick.com,tiktok.com").split(",") if s.strip())

# ---------------------------------------------------------------- AI (bring your own key: see studio/ai.py)
# These are the starting values. Whatever is saved from the dashboard (the AI page) is used instead.
AI_PROVIDER = env("SULUCUT_AI_PROVIDER", "gemini").strip().lower()            # gemini, openai, xai, groq, openrouter, anthropic, ollama, custom
AI_MODELS = [m.strip() for m in env("SULUCUT_AI_MODELS", "").split(",") if m.strip()]   # tried in this order
AI_BASE_URL = env("SULUCUT_AI_BASE_URL", "").rstrip("/")                      # only for "custom", or to override a provider's address
# Listening: once a clip is decided, the AI hears just that stretch of audio to set the exact cut and write the
# captions. Only with Gemini (the others can't take audio); with any other provider it is skipped. 0 turns it off.
LISTEN = env("SULUCUT_LISTEN", "1") == "1"
# Emoji on clip headings are drawn from this folder of pictures (one PNG per emoji, named by its code points, like
# 1f62d.png): Microsoft's Fluent Emoji 3D (MIT licence, studio/emoji/LICENSE), shipped with the code so every
# machine draws the same ones. An emoji missing from it is drawn from the machine's emoji font.
EMOJI_DIR = env("SULUCUT_EMOJI_DIR", "") or str(ROOT / "studio" / "emoji")


def ai_key() -> str:
    return _secret("SULUCUT_AI_KEY", "SULUCUT_AI_KEY_FILE", r"\S{8,}")


def ai_ready() -> bool:
    from . import ai
    return ai.ready()


# ---------------------------------------------------------------- account emails (see mailer.py)
SMTP_HOST = env("SULUCUT_SMTP_HOST", "")
SMTP_PORT = int(env("SULUCUT_SMTP_PORT", "587"))
SMTP_USER = env("SULUCUT_SMTP_USER", "")
MAIL_FROM = env("SULUCUT_MAIL_FROM", "")
CONTACT_EMAIL = env("SULUCUT_CONTACT_EMAIL", "")
LEGAL_NAME = env("SULUCUT_LEGAL_NAME", "")            # the business that runs SuluCut, for the legal pages
LEGAL_COUNTRY = env("SULUCUT_LEGAL_COUNTRY", "")      # whose law applies, for the terms
# Set to 1 on a public site with email set up: password sign-ups must then confirm their address before clipping.
VERIFY_EMAIL = env("SULUCUT_VERIFY_EMAIL", "0") == "1"


def smtp_password() -> str:
    return _secret("SULUCUT_SMTP_PASSWORD", "SULUCUT_SMTP_PASSWORD_FILE", r"\S{4,}")


# ---------------------------------------------------------------- Google (sign in with Google, and connecting YouTube)
def google_client() -> tuple:
    """(client id, client secret). Either GOOGLE_CLIENT_ID/SECRET, or GOOGLE_CLIENT_FILE = the JSON Google lets you download."""
    return _keep("google", _read_google_client)


def _read_google_client() -> tuple:
    if env("GOOGLE_CLIENT_ID") and env("GOOGLE_CLIENT_SECRET"):
        return env("GOOGLE_CLIENT_ID").strip(), env("GOOGLE_CLIENT_SECRET").strip()
    path = env("GOOGLE_CLIENT_FILE")
    if path and Path(path).exists():
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            web = data.get("web") or data.get("installed") or {}
            return web.get("client_id", ""), web.get("client_secret", "")
        except ValueError:
            pass
    return "", ""


# LinkedIn asks every request which month's version of its API it was written for (YYYYMM). Each version works for at
# least a year; set a newer one here if LinkedIn says this one has ended.
LINKEDIN_VERSION = (env("SULUCUT_LINKEDIN_VERSION") or "202611").strip()


# ---------------------------------------------------------------- video
MAX_SOURCE_HEIGHT = 1080
OUT_W, OUT_H, OUT_FPS = 1080, 1920, 30
# How finely clips are encoded. Lower CLIP_CRF is sharper and bigger (18 looks the same as the source to the eye; 23 is
# ffmpeg's default); a slower CLIP_PRESET packs the same picture into fewer bytes but takes longer. QSV_QUALITY is the
# same for Intel graphics, when the computer has them. Platforms re-encode what is posted, so the cleaner the upload,
# the better the clip still looks after that.
CLIP_CRF = int(env("SULUCUT_CLIP_CRF", "18"))
CLIP_PRESET = (env("SULUCUT_CLIP_PRESET") or "faster").strip()
QSV_QUALITY = int(env("SULUCUT_QSV_QUALITY", "19"))
CLIP_AUDIO = (env("SULUCUT_CLIP_AUDIO") or "192k").strip()
# A video makes as many clips as were asked for (the best moments first, then the best of the rest), as long as
# they fit without repeating a moment. Off (0): "up to" that many, only moments that clearly stand out.
EXACT_CLIPS = env("SULUCUT_EXACT_CLIPS", "1").strip().lower() not in ("0", "false", "no", "off")
# How many pieces of a YouTube video are fetched at once (see YT_PIECES in media.py)
YT_FRAGMENTS = max(1, int(env("SULUCUT_YT_FRAGMENTS", "32")))
# Live streams are recorded at this height at least (or more when the style zooms in), when the stream has it
LIVE_MIN_HEIGHT = int(env("SULUCUT_LIVE_MIN_HEIGHT", "1080"))


# The release people are told about: the What's new pop-up (web/index.html WN_VER is the same string), the bell
# notice every account gets once, and the "new version" note an open page shows when it is older than this.
RELEASE = "2026-12-20"
RELEASE_NOTICE = env("SULUCUT_RELEASE_NOTICE", "1") == "1"

# https served by SuluCut itself, without a web server in front: both files set, and the site answers on https.
# Meta only sends people back to https addresses after they connect Instagram. Leave empty for plain http.
SSL_CERT = env("SULUCUT_SSL_CERT", "")
SSL_KEY = env("SULUCUT_SSL_KEY", "")
