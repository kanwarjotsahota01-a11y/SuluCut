"""Where SuluCut keeps everything: one folder, which the owner can see, open and move.

Everything SuluCut makes or downloads lives in one folder: the videos, the clips, the recordings, the list of
creators, the database and the speech model. By default that is the "data" folder inside SuluCut's own folder.
It can be moved (to a bigger drive, for instance) from Settings, Storage: the choice is written to storage.json,
and the next time SuluCut starts it moves what is there and carries on from the new place (see config.py; nothing
is moved while SuluCut is running, when files are open)."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import config, load

_used = {"at": 0.0, "bytes": 0}


def _size(folder: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def used_bytes() -> int:
    """How much SuluCut's folder holds. Added up at most once a minute."""
    if time.time() - _used["at"] > 60:
        _used.update(at=time.time(), bytes=_size(config.DATA_DIR))
    return _used["bytes"]


def drive_of(path: Path) -> str:
    p = Path(path).resolve()
    return p.drive or p.anchor or str(p)


def full_message() -> str:
    """What to tell someone when there is no room for a new video: which drive, how much is left, what to do."""
    try:
        free = shutil_free(config.DATA_DIR)
    except OSError:
        free = 0.0
    return (f"The drive SuluCut saves to ({drive_of(config.DATA_DIR)}) is almost full: {free:.1f} GB free, and SuluCut needs "
            f"at least {load.MIN_FREE_DISK_GB:g} GB to make clips safely. Free up some space on that drive, or move "
            f"SuluCut's folder to a bigger drive in Settings, Storage.")


def shutil_free(path: Path) -> float:
    import shutil
    return shutil.disk_usage(path).free / 1e9


def pending() -> str:
    """A new folder that was chosen and takes effect at the next start, or ""."""
    try:
        d = json.loads(config.STORAGE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    p = str(d.get("path") or "")
    return p if p and Path(p).resolve() != config.DATA_DIR.resolve() else ""


def info(local: bool) -> dict:
    import shutil
    try:
        u = shutil.disk_usage(config.DATA_DIR)
        free, total = u.free / 1e9, u.total / 1e9
    except OSError:
        free, total = 0.0, 0.0
    return {"path": str(config.DATA_DIR.resolve()), "drive": drive_of(config.DATA_DIR), "free_gb": round(free, 1),
            "total_gb": round(total, 1), "used_gb": round(used_bytes() / 1e9, 2), "min_free_gb": load.MIN_FREE_DISK_GB,
            "full": free < load.MIN_FREE_DISK_GB, "fixed": config.DATA_FROM == "env", "pending": pending(),
            # opening a folder or showing a "choose folder" window only makes sense on the computer SuluCut runs on
            "local": bool(local)}


def open_folder():
    """Show SuluCut's folder in the computer's file manager."""
    p = str(config.DATA_DIR.resolve())
    if sys.platform == "win32":
        os.startfile(p)                                   # noqa: S606 - the owner's own folder, on their own computer
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


_PICK = ("import tkinter as tk\nfrom tkinter import filedialog\nr = tk.Tk()\nr.withdraw()\nr.attributes('-topmost', True)\n"
         "print(filedialog.askdirectory(title='Choose where SuluCut keeps its videos and clips') or '')\n")


def pick_folder() -> str:
    """The computer's own "choose a folder" window. Returns the folder, or "" if it was closed or cannot be shown."""
    try:
        r = subprocess.run([sys.executable, "-c", _PICK], capture_output=True, text=True, timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    out = (r.stdout or "").strip().splitlines()
    return str(Path(out[-1])) if r.returncode == 0 and out and out[-1].strip() else ""


def change(path: str, move: bool = True) -> dict:
    """Choose a new folder. It is checked now (it can be made, written to, and has room) and used from the next
    start; with `move`, what is in the current folder is moved there then."""
    if config.DATA_FROM == "env":
        raise ValueError("The folder is set with SULUCUT_DATA in the .env file. Change it there, or remove that line to choose it here.")
    raw = str(path or "").strip().strip('"')
    if not raw:
        raise ValueError("Choose a folder.")
    new = Path(os.path.expanduser(raw))
    if not new.is_absolute():
        raise ValueError("Give the whole path of the folder, for example D:\\SuluCut.")
    new, old = new.resolve(), config.DATA_DIR.resolve()
    if new == old:
        raise ValueError("That is the folder SuluCut already uses.")
    if old in new.parents or new in old.parents:
        raise ValueError("Choose a folder that is not inside SuluCut's current folder (or the other way round).")
    try:
        new.mkdir(parents=True, exist_ok=True)
        probe = new / ".sulucut-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        raise ValueError("SuluCut can't write to that folder. Choose another one, or check the drive is connected.")
    need = used_bytes() / 1e9 if move and drive_of(new) != drive_of(old) else 0.0
    if shutil_free(new) < need + load.MIN_FREE_DISK_GB:
        raise ValueError(f"There isn't enough room there: {shutil_free(new):.1f} GB free, and SuluCut needs about "
                         f"{need + load.MIN_FREE_DISK_GB:.1f} GB.")
    data = {"path": str(new)}
    if move:
        data["move_from"] = str(old)
    tmp = config.STORAGE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(config.STORAGE_FILE)
    return {"path": str(new), "move": bool(move)}


def cancel_change():
    """Forget a chosen folder that has not taken effect yet."""
    if pending():
        if config.DATA_FROM == "chosen":
            config.STORAGE_FILE.write_text(json.dumps({"path": str(config.DATA_DIR.resolve())}, indent=1), encoding="utf-8")
        else:
            config.STORAGE_FILE.unlink(missing_ok=True)



# ---------------------------------------------------------------- Clean up (Settings, Storage)
# What takes the room, and one button to free what isn't needed. Clips are never deleted here: a full video only goes
# once its clips are made (each clip keeps its own stretch of the video, so it can still be re-trimmed), a recording's
# stream pieces only once it has ended (its clips have their own footage), and temporary files only when nothing uses them.
CLEAN = ("temp", "recordings", "videos")
_clean = {"doing": "", "freed": 0, "done": 0.0, "error": ""}
_clean_lock = threading.Lock()


def _bytes(paths) -> int:
    n = 0
    for p in paths:
        try:
            n += p.stat().st_size
        except OSError:
            pass
    return n


def _busy(job) -> bool:
    from . import live
    return (job.get("status") in ("queued", "running", "live") or job["id"] in live.SESSIONS or bool(job.get("recover"))
            or bool(job.get("resume")) or bool(job.get("remake"))
            or any(c.get("status") in ("queued", "rendering") for c in job.get("clips") or []))


def _idle() -> bool:
    """Is nothing being made or recorded right now, by anyone?"""
    from . import jobs, live
    return not live.active() and not any(j.get("status") in ("queued", "running", "live") for j in jobs.all_jobs())


def _files(folder: Path) -> list:
    return [p for p in folder.rglob("*") if p.is_file()] if folder.is_dir() else []


def _temp(idle: bool) -> list:
    """Leftovers: the temporary folder, and half-finished downloads of videos nothing is working on. While something
    is being made, only temporary files older than six hours count (the newer ones may be in use)."""
    from . import jobs
    before = time.time() - (0 if idle else 6 * 3600)
    out = []
    for p in _files(config.TMP_DIR):
        try:
            if p.stat().st_mtime < before:
                out.append(p)
        except OSError:
            pass
    for job in jobs.all_jobs():
        d = Path(job.get("dir") or "")
        if job.get("dir") and d.is_dir() and not _busy(job):
            out += [p for pat in ("*.part", "*.ytdl", "*.slim.wav", "slim.wav") for p in d.glob(pat) if p.is_file()]
            out += [p for pat in ("*.part", "*.slim.wav") for p in (d / "clips").glob(pat) if p.is_file()]
    return out


def _old_recordings() -> list:
    """Live recordings that have ended: their stream pieces (each clip already has its own footage)."""
    from . import jobs
    return [j for j in jobs.all_jobs() if j.get("kind") == "live" and not _busy(j) and _files(Path(j["dir"]) / "buffer")]


def _sources(job) -> list:
    """A video's full file(s), without half-finished downloads (those count as temporary files)."""
    from . import jobs
    return [f for f in jobs._source_files(job) if f.suffix.lower() not in (".part", ".ytdl")]


def _full_videos() -> list:
    """Finished videos with clips, whose full video is still here."""
    from . import jobs
    return [j for j in jobs.all_jobs() if j.get("kind") != "live" and j.get("status") == "done" and j.get("clips")
            and not _busy(j) and _sources(j)]


def breakdown() -> dict:
    """What takes the room in SuluCut's folder, in bytes, and how much Clean up would free."""
    from . import jobs
    videos = clips = recordings = leftovers = 0
    for j in jobs.all_jobs():
        d = Path(j.get("dir") or "")
        if not j.get("dir") or not d.is_dir():
            continue
        leftovers += _bytes([p for pat in ("*.part", "*.ytdl") for p in d.glob(pat) if p.is_file()])
        if j.get("kind") == "live":
            recordings += _bytes(_files(d / "buffer"))
        else:
            videos += _bytes(_sources(j))
        clips += _bytes(_files(d / "clips"))
    temp_all = _bytes(_files(config.TMP_DIR)) + leftovers
    inside = config.DATA_DIR.resolve() in config.MODELS_DIR.resolve().parents
    models = _bytes(_files(config.MODELS_DIR))
    total = _size(config.DATA_DIR)
    _used.update(at=time.time(), bytes=total)
    other = max(0, total - videos - clips - recordings - temp_all - (models if inside else 0))
    idle = _idle()
    can = {"temp": _bytes(_temp(idle)),
           "recordings": sum(_bytes(_files(Path(j["dir"]) / "buffer")) for j in _old_recordings()),
           "videos": sum(_bytes(_sources(j)) for j in _full_videos())}
    return {"parts": {"videos": videos, "clips": clips, "recordings": recordings, "models": models, "temp": temp_all, "other": other},
            "can": can, "counts": {"videos": len(_full_videos()), "recordings": len(_old_recordings())},
            "total": total, "state": dict(_clean)}


def clean_state() -> dict:
    return dict(_clean)


def _do_clean(what: list):
    from . import ctx, jobs
    freed = 0
    try:
        if "temp" in what:
            _clean["doing"] = "Deleting temporary files"
            for p in _temp(_idle()):
                try:
                    n = p.stat().st_size
                    p.unlink()
                    freed += n
                except OSError:
                    pass
            for d in sorted((p for p in config.TMP_DIR.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)) if config.TMP_DIR.is_dir() else []:
                try:
                    d.rmdir()                    # only empty ones
                except OSError:
                    pass
        if "recordings" in what:
            _clean["doing"] = "Deleting the pieces of ended live recordings"
            for j in _old_recordings():
                for p in _files(Path(j["dir"]) / "buffer"):
                    try:
                        n = p.stat().st_size
                        p.unlink()
                        freed += n
                    except OSError:
                        pass
        missed = 0
        if "videos" in what:
            todo = _full_videos()
            for i, j in enumerate(todo, 1):
                _clean["doing"] = f"Deleting full videos, keeping their clips ({i} of {len(todo)})"
                token = ctx._uid.set(j["user"])
                try:
                    got = jobs.slim(j, force=True)
                    freed += got
                    missed += not got
                except Exception:  # noqa: BLE001 - that video is left as it is
                    missed += 1
                finally:
                    ctx._uid.reset(token)
                ctx.bump(j["user"])            # their timeline shows the full video is gone
        _clean.update(doing="", freed=freed, done=time.time(),
                      error=f"{missed} full video{'s' if missed != 1 else ''} couldn't be made smaller, so "
                            f"{'they were' if missed != 1 else 'it was'} left as {'they are' if missed != 1 else 'it is'}." if missed else "")
    except Exception as e:  # noqa: BLE001
        _clean.update(doing="", freed=freed, done=time.time(), error="Cleaning stopped: " + str(e)[:200])
    finally:
        _used["at"] = 0.0
        _clean_lock.release()


def clean(what) -> dict:
    """Start cleaning in the background. `what`: any of CLEAN."""
    what = [w for w in (what or []) if w in CLEAN]
    if not what:
        raise ValueError("Choose what to clean.")
    if not _clean_lock.acquire(blocking=False):
        return dict(_clean)
    _clean.update(doing="Getting ready", freed=0, error="")
    threading.Thread(target=_do_clean, args=(what,), daemon=True).start()
    return dict(_clean)
