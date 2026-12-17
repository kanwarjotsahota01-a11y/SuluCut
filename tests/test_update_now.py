"""Updating is quick: videos being made never hold an update up (they carry on after the restart), a live recording does
until the owner says so, "Not now" ends the wait, and an automatic update still waits for everything. A change to the
website alone is not an update. Nothing is downloaded or restarted here: those two steps are stand-ins."""
import os, subprocess, sys, tempfile, threading, time
from pathlib import Path
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-updnow-")
os.environ.update(SULUCUT_UPDATE_CHECK="1", SULUCUT_UPDATE_REPO="someone/SuluCut", DATABASE_URL="", SULUCUT_ACCOUNTS="0", SULUCUT_PUBLIC_URL="http://127.0.0.1:8765", SULUCUT_AI_KEY="", SULUCUT_AI_MODELS="")
sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from studio import capture, db, jobs, live, server, updates
db.init()
fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


def wait_for(fn, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.02)
    return False


did, now = [], {"live": 0, "videos": 0, "uploads": 0}
updates._busy = lambda: dict(now)
updates._idle = lambda: not any(now.values())
updates._pause = lambda: did.append("pause")
updates._download = lambda: did.append("download") or True
updates._restart = lambda: did.append("restart")
updates._git = lambda *a, **k: did.append("git " + a[0]) or ""
updates.can_install = lambda: (True, "")
ended = lambda: not updates._inst_lock.locked()                          # noqa: E731
c = TestClient(server.app, base_url="http://127.0.0.1:8765")
H = {"Origin": "http://127.0.0.1:8765"}

now.update(videos=3)
t = time.time(); r = c.post("/api/update/install", json={}, headers=H)
check("the button works without saying anything more", r.status_code, 200)
check("three videos being made: the update goes straight ahead", (wait_for(ended), did), (True, ["download", "pause", "restart"]))
check("...within two seconds", time.time() - t < 2)

did.clear(); now.update(live=1)
c.post("/api/update/install", json={}, headers=H)
check("a live recording: it waits, and says for what", wait_for(lambda: (c.get("/api/update").json().get("waiting") or {}).get("live") == 1))
check("...the new version is fetched meanwhile, nothing is restarted", did, ["git fetch"])
c.post("/api/update/install", json={"now": True}, headers=H)
check("Update now: the recording is paused, then it restarts", (wait_for(ended), did[1:]), (True, ["download", "pause", "restart"]))

did.clear()
c.post("/api/update/install", json={}, headers=H)
check("the last Update now is not remembered: it waits again", wait_for(lambda: c.get("/api/update").json()["waiting"]))
c.post("/api/update/not-now", json={}, headers=H)
check("Not now: the wait ends, with no error and nothing changed", (wait_for(ended), c.get("/api/update").json()["doing"], c.get("/api/update").json()["error"], did), (True, "", "", ["git fetch"]))

did.clear(); now.update(live=0, videos=0, uploads=1)
c.post("/api/update/install", json={"now": True}, headers=H); time.sleep(0.8)
check("a file being uploaded is never cut off", did, ["git fetch"])
now.update(uploads=0)
check("...and the update goes on as soon as it is in", (wait_for(ended), did[-1]), (True, "restart"))

did.clear(); now.update(videos=1)
threading.Thread(target=updates.install, kwargs={"gentle": True}, daemon=True).start(); time.sleep(0.8)
check("an automatic update waits for videos too", did, ["git fetch"])
now.update(videos=0); check("...then goes", (wait_for(ended), did[-1]), (True, "restart"))


# ---- what GitHub says changed
class R:
    status_code = 200
    def __init__(self, files): self.files = files
    def json(self): return {"ahead_by": 2, "commits": [{"sha": "a" * 40, "commit": {"message": "x", "committer": {"date": "2026-12-17"}}}], "files": [{"filename": f} for f in self.files]}


updates.httpx.get = lambda *a, **k: R(["website/index.html", "vercel.json", "README.md"])
check("only the website and the guides changed: no update", updates._what_changed("b" * 40), (0, []))
updates.httpx.get = lambda *a, **k: R(["website/index.html", "studio/live.py"])
check("the app changed too: an update", updates._what_changed("b" * 40)[0], 2)

# ---- a recording is ended cleanly before the restart, and is saved so it carries on
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
cap = capture.Local.__new__(capture.Local); cap.proc = proc


class Fake:
    finished = user_stopped = False
    job = {"id": "r1", "status": "live"}
    saved = 0
    def _save_state(self): self.saved += 1


s = Fake(); s.cap = cap; kept = []; jobs.save = lambda j: kept.append(j["status"]); live.SESSIONS["r1"] = s
live.pause_for_restart()
check("the recording is saved as still live, and its ffmpeg is gone", (s.saved, kept, cap.alive()), (1, ["live"], False))

print("ALL PASSED" if not fails else f"{len(fails)} failed")
import shutil; db.engine.dispose(); shutil.rmtree(os.environ["SULUCUT_DATA"], ignore_errors=True)
sys.exit(1 if fails else 0)
