"""Is there a newer SuluCut? Compares the version running here with the latest on GitHub, once a minute.

The version here is the git commit this folder was on when SuluCut started (read straight from .git, no git
program needed). Each minute, in the background, SuluCut asks GitHub which commit the project is on now: one small
request to the same address `git` itself uses, which has no hourly allowance to run out of. Only when that commit
changes does it ask GitHub's API what was added, to show the list. Nothing about this computer or its users is
sent. The owner sees a notice in the dashboard within a minute or two, with no restart.

    SULUCUT_UPDATE_REPO     where to look (default: the GitHub repository this folder was cloned from)
    SULUCUT_UPDATE_BRANCH   which branch (default: main)
    SULUCUT_UPDATE_CHECK=0  never look

The owner can also update from the dashboard (**Update now**). **Update automatically** is on unless switched off.
Updating is `git pull`, then the requirements if they changed, then SuluCut starts itself again. A copy installed from
the .exe or the ZIP has no git: it downloads GitHub's ZIP of the newest commit and swaps the files in instead (never
your videos, clips, keys or settings). Videos being made are
no reason to wait: they carry on after the restart. A live recording is: the owner can wait for it, or update now (the
recording pauses for a moment, then carries on). An automatic update waits until nothing at all is running. If the new
version can't start, the old one is put back."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

from . import config, windows_update

REPO = (config.env("SULUCUT_UPDATE_REPO") or config.REPO).strip().strip("/")
BRANCH = (config.env("SULUCUT_UPDATE_BRANCH") or "main").strip()
ON = config.env("SULUCUT_UPDATE_CHECK", "1") != "0" and bool(re.fullmatch(r"[\w.\-]+/[\w.\-]+", REPO))
EVERY = 60
NOT_THE_APP = ("website/", "docs/", ".github/", "vercel.json", "README.md", "AGENTS.md", "DEPLOY.md", "GAMING.md")
UA = {"User-Agent": "SuluCut-update-check"}
_state = {"checked": 0.0, "result": None, "seen": "", "notes": None}
_lock = threading.Lock()
_started = False


BUILD_FILE = "sulucut-build.json"


def current() -> str:
    """The commit this folder is on now: from .git, or for the .exe and the ZIP from sulucut-build.json. "" if unknown."""
    if (config.ROOT / ".git").exists():
        return _from_git()
    c = str(config.build_info(config.ROOT).get("commit") or "")
    return c if re.fullmatch(r"[0-9a-f]{40}", c) else ""


def _no_git() -> bool:
    """Installed from the .exe or the ZIP: updated by downloading the new files from GitHub, no git needed."""
    return not (config.ROOT / ".git").exists() and bool(current())


def _from_git() -> str:
    g = config.ROOT / ".git"
    try:
        if g.is_file():                      # a worktree or submodule: .git points somewhere else
            g = (config.ROOT / g.read_text(encoding="utf-8").split(":", 1)[1].strip()).resolve()
        head = (g / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head if re.fullmatch(r"[0-9a-f]{40}", head) else ""
        ref = head.split(":", 1)[1].strip()
        places = [g]
        if (g / "commondir").is_file():      # a worktree keeps its branches in the main repository's folder
            places.append((g / (g / "commondir").read_text(encoding="utf-8").strip()).resolve())
        for d in places:
            f = d / ref
            if f.is_file():
                return f.read_text(encoding="utf-8").strip()
            packed = d / "packed-refs"
            if packed.is_file():
                for line in packed.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if len(parts) == 2 and parts[1] == ref:
                        return parts[0]
    except (OSError, IndexError):
        pass
    return ""


RUNNING = current()       # the code in memory: what SuluCut is actually running until it is restarted


def newest() -> str:
    """The commit the project is on right now, from the address git itself asks. "" if it cannot be told."""
    r = httpx.get(f"https://github.com/{REPO}.git/info/refs", params={"service": "git-upload-pack"}, headers=UA, timeout=15)
    if r.status_code != 200:
        return ""                            # a private repository, or GitHub is having a moment
    m = re.search(rb"([0-9a-f]{40}) refs/heads/" + re.escape(BRANCH).encode() + rb"[\x00\n]", r.content)
    return m.group(1).decode() if m else ""


def _what_changed(here: str):
    """(how many commits newer, their first lines, newest first), or None if GitHub's API will not say right now."""
    r = httpx.get(f"https://api.github.com/repos/{REPO}/compare/{here}...{BRANCH}", timeout=20,
                  headers={"Accept": "application/vnd.github+json", **UA})
    if r.status_code != 200:
        return None
    d = r.json()
    files = [str(f.get("filename") or "") for f in d.get("files") or []]
    if files and len(files) < 300 and all(f.startswith(NOT_THE_APP) for f in files):
        return 0, []                         # only the website or the guides changed: nothing to update here
    notes = []
    for c in reversed(d.get("commits") or []):
        msg = str((c.get("commit") or {}).get("message") or "").strip().splitlines()
        notes.append({"sha": str(c.get("sha") or "")[:7], "title": (msg[0] if msg else "")[:140],
                      "date": str(((c.get("commit") or {}).get("committer") or {}).get("date") or "")[:10]})
    return int(d.get("ahead_by") or 0), notes[:20]


def check(force: bool = False):
    """Look once. Returns what the dashboard should say, or None when this copy is up to date (or it cannot be told)."""
    if not ON:
        return None
    with _lock:
        now = time.time()
        if not force and now - _state["checked"] < EVERY:
            return _state["result"]
        _state["checked"] = now
        if windows_update.enabled():
            try:
                found=windows_update.latest()
                _state.update(result=found, check_error="")
                return found
            except Exception as e:
                _state.update(result=None, check_error="Unable to verify a signed Windows release: "+type(e).__name__)
                return None
        here, on_disk = RUNNING, current()
        try:
            top = newest() if here else ""
        except Exception:  # noqa: BLE001 - offline: what was known stays, and it is asked again in a minute
            return _state["result"]
        if not top or top == here:
            _state.update(result=None, seen=top)
            return None
        if top != _state["seen"] or _state["notes"] is None:      # a commit not seen before: ask what it brought, once
            _state["seen"] = top
            try:
                _state["notes"] = _what_changed(here)
            except Exception:  # noqa: BLE001
                _state["notes"] = None
        got = _state["notes"]
        if got and got[0] == 0:
            _state["result"] = None          # this copy has its own newer commits: nothing to fetch
            return None
        _state["result"] = {"current": here[:7], "latest": top[:7], "behind": got[0] if got else None,
                            "notes": got[1] if got else [], "url": f"https://github.com/{REPO}/commits/{BRANCH}",
                            # the new files are already in the folder (git pull was run): only a restart is left
                            "restart": on_disk == top}
        return _state["result"]


def latest():
    """For the pages: what the last look found. Never waits on GitHub."""
    return _state["result"] if ON else None


# ---------------------------------------------------------------- updating from the dashboard
_inst = {"doing": "", "error": "", "failed": ""}    # what the update is doing now, why the last one failed, and which one
_idle = lambda: True                                 # noqa: E731 - set by the server: is nothing recording or being made?
_busy = lambda: {"live": 0, "videos": 0, "uploads": 0}   # noqa: E731 - set by the server: what is running right now
_pause = lambda: None                                # noqa: E731 - set by the server: get live recordings ready for a restart
_go = threading.Event()                              # "Update now" was pressed while a recording is running
_off = threading.Event()                             # "Not now" was pressed
_inst_lock = threading.Lock()


def _settings_file():
    return config.DATA_DIR / "update.json"


def auto_on() -> bool:
    """Update automatically: on unless the owner switched it off. It only installs while nothing is recording or being
    made, and puts the old version back if the new one doesn't start."""
    if windows_update.enabled():
        return False  # Windows never installs without an explicit user action.
    try:
        return bool(json.loads(_settings_file().read_text(encoding="utf-8")).get("auto", True))
    except (OSError, ValueError, AttributeError):
        return True


def set_auto(on: bool):
    if windows_update.enabled():
        return
    _settings_file().write_text(json.dumps({"auto": bool(on)}), encoding="utf-8")
    if on:
        threading.Thread(target=_act_now, daemon=True).start()      # an update already waiting is installed now


def _act_now():
    try:
        found = check(force=True)
        if found and not _inst["doing"] and can_install()[0]:
            install(gentle=True)
    except Exception:  # noqa: BLE001 - the once-a-minute check tries again
        pass


# ---- "SuluCut was updated": the version that last ran is remembered, so a new one is noticed however it got here
_updated = {}


def note_version(used_before: bool):
    """Called once at start. `used_before`: this copy already has someone's work, so no record means it was updated
    from a version that kept none."""
    if not RUNNING:
        return
    f = config.DATA_DIR / "version.json"
    try:
        had = json.loads(f.read_text(encoding="utf-8"))
        had = had if isinstance(had, dict) else {}
    except (OSError, ValueError):
        had = {}
    if had.get("version") != RUNNING:
        # (the version that ran before is kept too, so "See what's new" can list what came in between)
        had = {"version": RUNNING, "updated": time.time() if had.get("version") or used_before else 0,
               "from": str(had.get("version") or "")}
        try:
            f.write_text(json.dumps(had), encoding="utf-8")
        except OSError:
            pass
    _updated.clear()
    if had.get("updated") and time.time() - had["updated"] < 7 * 86400:
        _updated.update(version=RUNNING[:7], at=had["updated"], since=str(had.get("from") or ""))


def updated():
    """The version this copy was updated to in the last week, and when ("since": the one before, for the page)."""
    if not _updated:
        return None
    return {k: (v[:7] if k == "since" else v) for k, v in _updated.items()}


def _git(*args, timeout=300) -> str:
    r = subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or "git failed")
    return r.stdout.strip()


def can_install():
    """(can this copy update itself, and if not, why in plain words)."""
    if not ON:
        return False, "Update checks are switched off on this copy."
    if config.CLOUD:
        where = "Railway" if config.RAILWAY else "Render"
        return False, f"{where} updates this SuluCut by itself each time there is a new version on GitHub."
    if Path("/.dockerenv").exists():
        if config.env("SULUCUT_SELF_UPDATING") == "1":       # your Google Cloud server (deploy/google-cloud.sh)
            return False, "This server updates itself from GitHub every 30 minutes. To update right away, paste the Google Cloud line again and choose 2."
        return False, "This copy runs in Docker. Update it with: git pull && docker compose up -d --build"
    if windows_update.enabled():
        if (config.ROOT/".git").exists():
            return False, "This is a Windows source checkout. Review and update it manually with git; signed installer updates are for installed copies."
        key=windows_update.key_path()
        if not key or not key.is_file():
            return False, "Signed Windows updates need a trusted release public key. Unsigned installers and branch ZIPs are never run."
        return True, "Windows updates are checked automatically and installed only after you approve."
    if _no_git():
        if not os.access(config.ROOT, os.W_OK):
            return False, "SuluCut can't write to its own folder, so it can't update itself. Install it in a folder like C:\\SuluCut."
        return True, ""
    if not current() or not shutil.which("git"):
        return False, "This copy wasn't installed with git, so it can't update itself. Download the new version from GitHub."
    try:
        if _git("rev-parse", "--abbrev-ref", "HEAD", timeout=30) != BRANCH:
            return False, f"This folder is on another branch than {BRANCH}, so it is left alone."
        if _git("status", "--porcelain", "--untracked-files=no", timeout=60):
            return False, "Files in the SuluCut folder were changed by hand, so updating by itself could lose them."
    except (RuntimeError, OSError, subprocess.SubprocessError):
        return False, "git didn't answer in the SuluCut folder."
    return True, ""


STEPS = (("Getting ready", 8), ("Waiting", 12), ("Downloading", 30), ("Installing", 55), ("Checking", 75), ("Restarting", 90))


def state() -> dict:
    ok, why = can_install()
    return {"can": ok, "why": why, "auto": auto_on(), "doing": _inst["doing"], "error": _inst["error"],
            "percent": _inst.get("actual_percent", next((n for start, n in STEPS if _inst["doing"].startswith(start)), 0)),
            "waiting": _busy() if _inst["doing"].startswith("Waiting") else None,
            "version": windows_update.current_version() if windows_update.enabled() else (RUNNING or "")[:7],
            "windows_signed": windows_update.enabled(), "check_error": _state.get("check_error","")}


def _starts_ok():
    """Does the new code at least load? Tried in a separate process with an empty, throwaway data folder."""
    with tempfile.TemporaryDirectory(prefix="pc-update-", ignore_cleanup_errors=True) as d:
        r = subprocess.run([sys.executable, "-c", "import studio.server"], cwd=config.ROOT, capture_output=True, text=True,
                           timeout=180, env={**os.environ, "SULUCUT_DATA": d, "SULUCUT_UPDATE_CHECK": "0", "DATABASE_URL": ""})
    if r.returncode != 0:
        raise RuntimeError("The new version did not start, so the one you had was kept.")


def _download():
    """Fetch the new version and what it needs. Puts the old one back if anything fails. True when something changed."""
    if _no_git():
        return _download_files()
    old = _git("rev-parse", "HEAD", timeout=30)
    _inst["doing"] = "Downloading the new version"
    _git("pull", "--ff-only", "--quiet")
    new = _git("rev-parse", "HEAD", timeout=30)
    if new == old:
        return new != RUNNING                       # already downloaded earlier: only a restart is left
    try:
        if _git("diff", "--name-only", old, new, "--", "requirements.txt", timeout=60):
            _inst["doing"] = "Installing what it needs"
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=config.ROOT,
                               capture_output=True, text=True, timeout=1800)
            if r.returncode != 0:
                raise RuntimeError("Installing the requirements failed: " + (r.stderr or "").strip()[-200:])
        _inst["doing"] = "Checking the new version"
        _starts_ok()
    except Exception:
        _git("reset", "--keep", old)                # back to the version that works; keeps anything changed by hand
        raise
    return True


# ---- updating a copy installed from the .exe or the ZIP (no git): the new files come straight from GitHub
KEEP = ("data/", ".venv/", "venv/", ".git/", ".env", "storage.json", BUILD_FILE)   # never touched: your work and keys


def _yours(rel: str) -> bool:
    return any(rel == k or rel.startswith(k) for k in KEEP) or rel.startswith(".env.") and rel != ".env.example"


def _safe_rel(name: str) -> str:
    """A file's place inside SuluCut's folder, from a name in GitHub's ZIP ("SuluCut-<commit>/studio/x.py"). "" for
    anything that isn't a plain file inside the folder."""
    parts = name.replace("\\", "/").split("/")[1:]
    if not parts or not parts[-1] or any(p in ("", ".", "..") or ":" in p for p in parts):
        return ""
    return "/".join(parts)


def _fix_ends(rel: str, data: bytes) -> bytes:
    """Windows runs .bat files with Windows line endings; Mac and Linux scripts need plain ones."""
    low = rel.lower()
    if low.endswith(".bat"):
        return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if low.endswith((".sh", ".command")):
        return data.replace(b"\r\n", b"\n")
    return data


def _unpack(zpath: Path, into: Path) -> dict:
    """GitHub's ZIP of one commit, unpacked into `into`. {place in SuluCut's folder: unpacked file}."""
    import zipfile
    got = {}
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            rel = _safe_rel(info.filename)
            if not rel or _yours(rel):
                continue
            out = into / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(_fix_ends(rel, z.read(info)))
            got[rel] = out
    return got


def _same(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def _put_in_place(new: dict, backup: Path, commit: str, old_files: list) -> list:
    """Swap the new files in, keeping each replaced one in `backup`. Files the new version no longer has are moved
    out too. Returns what was done, so _put_back can undo it."""
    root, done = config.ROOT, []
    gone = [r for r in old_files if isinstance(r, str) and _safe_rel("x/" + r) == r and not _yours(r) and r not in new]
    for rel in [BUILD_FILE, *sorted(new), *gone]:
        here = root / rel
        if rel in new and _same(here, new[rel]):
            continue
        had = here.is_file()
        if had:
            keep = backup / rel
            keep.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(here, keep)
        done.append((rel, had))
        if rel == BUILD_FILE:
            continue                                # written last, once every file is in place
        if rel in new:
            here.parent.mkdir(parents=True, exist_ok=True)
            tmp = here.with_name(here.name + ".sulucut-new")
            shutil.copyfile(new[rel], tmp)
            if os.name != "nt" and rel.endswith((".sh", ".command")):
                os.chmod(tmp, 0o755)
            os.replace(tmp, here)
        else:
            here.unlink(missing_ok=True)
    info = {**config.build_info(root), "repo": REPO, "commit": commit, "files": sorted(new)}
    (root / BUILD_FILE).write_text(json.dumps(info, indent=1), encoding="utf-8")
    return done


def _put_back(done: list, backup: Path):
    for rel, had in reversed(done):
        here = config.ROOT / rel
        try:
            if had:
                here.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup / rel, here)
            else:
                here.unlink(missing_ok=True)
        except OSError:
            pass


def _download_files():
    """The update for a copy without git: GitHub's ZIP of the newest commit, swapped in file by file. Your videos,
    clips, keys and settings are never touched. If anything fails, the files you had are put back."""
    old = current()
    _inst["doing"] = "Downloading the new version"
    top = newest()
    if not top:
        raise RuntimeError("GitHub didn't answer. Check the internet connection and try again.")
    if top == old:
        return old != RUNNING                       # already in place earlier: only a restart is left
    work = config.DATA_DIR / "update-download"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        zpath = work / "new.zip"
        with httpx.stream("GET", f"https://codeload.github.com/{REPO}/zip/{top}", headers=UA, timeout=120,
                          follow_redirects=True) as r:
            if r.status_code != 200:
                raise RuntimeError(f"GitHub didn't send the new version (it said {r.status_code}). Try again in a minute.")
            with open(zpath, "wb") as f:
                for part in r.iter_bytes(1 << 20):
                    f.write(part)
        try:
            new = _unpack(zpath, work / "new")
        except Exception as e:  # noqa: BLE001 - a broken download
            raise RuntimeError("The download from GitHub was broken. Try again.") from e
        if "studio/server.py" not in new or "requirements.txt" not in new:
            raise RuntimeError("The download from GitHub was incomplete, so nothing was changed. Try again.")
        reqs_changed = not _same(config.ROOT / "requirements.txt", new["requirements.txt"])
        _inst["doing"] = "Installing the new version"
        done = _put_in_place(new, work / "old", top, list(config.build_info(config.ROOT).get("files") or []))
        try:
            if reqs_changed:
                _inst["doing"] = "Installing what it needs"
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
                                   cwd=config.ROOT, capture_output=True, text=True, timeout=1800)
                if r.returncode != 0:
                    raise RuntimeError("Installing the requirements failed: " + (r.stderr or "").strip()[-200:])
            _inst["doing"] = "Checking the new version"
            _starts_ok()
        except Exception:
            _put_back(done, work / "old")           # back to the version that works
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return True


def _restart():
    """Start SuluCut again, with the same Python, and end this one."""
    if config.env("SULUCUT_AUTO_RELOAD") == "1":
        return                                      # it restarts itself when the files change
    args = [sys.executable, "-m", "studio.server"]
    env = {**os.environ, "SULUCUT_RESTARTING": "1"}
    if os.name != "nt":
        os.chdir(config.ROOT)
        os.execve(sys.executable, args, env)
    import ctypes
    seen = bool(ctypes.windll.kernel32.GetConsoleWindow()) and bool(sys.stdout and sys.stdout.isatty())
    subprocess.Popen(args, cwd=config.ROOT, env=env,
                     creationflags=subprocess.CREATE_NEW_CONSOLE if seen else subprocess.CREATE_NO_WINDOW)
    os._exit(0)


class _NotNow(Exception):
    pass


def _clear(gentle: bool) -> bool:
    """May SuluCut restart now? Videos and clips carry on by themselves afterwards, so only a file still being uploaded
    and a live recording are waited for. An automatic update (gentle) waits for everything."""
    if gentle:
        return _idle()
    b = _busy()
    return not b.get("instagram") and not b.get("uploads") and (not b.get("live") or _go.is_set())


def _wait(gentle: bool):
    while not _clear(gentle):
        _inst["doing"] = "Waiting for a live recording or an upload to finish"
        if _off.wait(0.5):
            raise _NotNow


def install(gentle: bool = False):
    """Update now, one at a time. The new version is fetched first, so nothing is left to download after a wait."""
    if not _inst_lock.acquire(blocking=False):
        return
    target = (_state["result"] or {}).get("latest", "")
    try:
        _inst.update(error="", doing="Getting ready")
        ok, why = can_install()
        if not ok:
            raise RuntimeError(why)
        if not _clear(gentle) and not _no_git():
            try:
                _git("fetch", "--quiet")
            except (RuntimeError, OSError, subprocess.SubprocessError):
                pass                                # the real download below says what is wrong
        _wait(gentle)
        if windows_update.enabled():
            if gentle:
                raise RuntimeError("Approve a Windows update before installing it.")
            found=check(force=True)
            if not found:
                raise RuntimeError("No verified signed update is available.")
            _inst["doing"]="Downloading the signed installer"
            def progress(n,total):
                _inst["actual_percent"]=round(10+70*n/found["manifest"]["size"])
            setup=windows_update.fetch_installer(found,progress)
            _inst["doing"]="Checking the signed installer"
            _wait(True)  # no work may be interrupted by the full installer
            windows_update.verify_installer(setup,found["manifest"])
            _inst["doing"]="Restarting SuluCut"
            _pause()
            subprocess.Popen([str(setup),"/D="+str(config.ROOT)],cwd=config.ROOT)
            os._exit(0)  # the approved interactive wizard now owns the upgrade
        if _download():
            _wait(gentle)
            _inst["doing"] = "Restarting SuluCut"
            time.sleep(0.5)                         # the page sees it once, then waits for the new version
            _pause()
            _restart()
        _inst["doing"] = ""
    except _NotNow:
        _inst["doing"] = ""
    except Exception as e:  # noqa: BLE001
        _inst.update(doing="", error=str(e)[:300], failed=target)
    finally:
        _inst.pop("actual_percent",None)
        _go.clear()
        _off.clear()
        _inst_lock.release()


# ---------------------------------------------------------------- YouTube's helper
YOUTUBE = "yt-dlp[default,deno]"


def can_renew() -> bool:
    """SuluCut's own Python folder can be changed from here (not inside Docker, where it is part of the image)."""
    return not Path("/.dockerenv").exists()


def _renew():
    """The newest YouTube downloader and its helper program, then SuluCut starts again with them. YouTube changes often,
    and then an older one is refused until it is renewed."""
    if not _inst_lock.acquire(blocking=False):
        return
    try:
        _inst.update(error="", doing="Installing the newest YouTube helper")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade", YOUTUBE], cwd=config.ROOT,
                           capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            raise RuntimeError("The YouTube helper couldn't be installed. Check the internet connection and try again. " + (r.stderr or "").strip()[-160:])
        _inst["doing"] = "Checking that SuluCut still starts"
        _starts_ok()
        _wait(False)
        _inst["doing"] = "Restarting SuluCut"
        time.sleep(0.5)
        _pause()
        _restart()
        _inst["doing"] = ""
    except _NotNow:
        _inst["doing"] = ""
    except Exception as e:  # noqa: BLE001
        _inst.update(doing="", error=str(e)[:300])
    finally:
        _go.clear()
        _off.clear()
        _inst_lock.release()


def renew_soon():
    if _inst_lock.locked():
        return
    _off.clear()
    _inst.update(error="", doing="Installing the newest YouTube helper")
    threading.Thread(target=_renew, daemon=True).start()


def install_soon(now: bool = False):
    """Start updating. `now`: don't wait for a live recording either (also while an update is already waiting)."""
    if now:
        _go.set()
    if _inst_lock.locked():
        return
    _off.clear()
    _inst.update(error="", doing="Getting ready")
    threading.Thread(target=install, daemon=True).start()


def not_now():
    """Stop waiting. An update that is already being put in place is finished."""
    if _inst["doing"].startswith("Waiting"):
        _off.set()


def start(idle=None, busy=None, pause=None):
    """Look every minute, in the background, for as long as SuluCut runs; update by itself if the owner asked for that."""
    global _started, _idle, _busy, _pause
    _idle, _busy, _pause = idle or _idle, busy or _busy, pause or _pause
    if not ON or _started:
        return
    _started = True

    def loop():
        while True:
            try:
                found = check()
                if found and auto_on() and found["latest"] != _inst["failed"] and not _inst["doing"] and _idle() and can_install()[0]:
                    install(gentle=True)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(EVERY)
    threading.Thread(target=loop, daemon=True).start()
