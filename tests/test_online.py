"""ONLINE-SULUCUT.bat (studio/online.py): a link to this computer while the window is open. Sign-in comes on, only the
owner and the friends they added get in, nobody can sign up, and SuluCut is private again once the window closes.
A real SuluCut is started; the tunnel itself is a stand-in (the link is only written to the file, as the window does)."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
DATA = Path(tempfile.mkdtemp(prefix="pc-online-"))
os.environ.update(SULUCUT_DATA=str(DATA), DATABASE_URL="", SULUCUT_ACCOUNTS="0", SULUCUT_ONLINE="", SULUCUT_PUBLIC_URL="",
                  SULUCUT_FETCH_MODEL="0", SULUCUT_UPDATE_CHECK="0")
sys.path.insert(0, ".")
import httpx   # noqa: E402
from studio import auth, db, online   # noqa: E402
fails = []


def check(n, ok, got=""):
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


L = "https://quiet-river-lamp-stone.trycloudflare.com"
# ---- when to switch, judged from the file
w = online.Watch("")
check("a file left behind by an old window opens nothing", [w.want((L, 7)) for _ in range(5)] == [""] * 5)
check("a window that is beating opens the link", w.want((L, 8)) == L)
w = online.Watch(L)
w.want((L, 1))
check("open: stays open while it beats", all(w.want((L, n)) == L for n in range(2, 40)))
check("...stays open when the file can't be read for a moment", w.want("?") == L)
check("...closes once the beating has stopped for a minute", [w.want((L, 39)) for _ in range(31)][-1] == "")
check("...or the file is gone", online.Watch(L).want(None) == "")
check("only Cloudflare's own links are believed", not online.LINK.fullmatch("https://evil.example.com") and online.LINK.fullmatch(L))

# ---- who may come in
db.init()
online.set_owner("Jia@Example.com", "a-long-password")
me = online.owner()
check("the owner gets an email and password, everything they have stays theirs", me.email == "jia@example.com" and me.is_admin and me.password_hash)
pw = online.add_friend("friend@example.com", "Friend")
check("a friend gets a strong password to send them", len(pw) == 19 and auth.login("friend@example.com", pw).email == "friend@example.com")
try:
    online.set_owner("jia@example.com", "short")
    short = False
except auth.AuthError:
    short = True
check("a short owner password is refused", short)

# ---- a real SuluCut, opened and closed
PORT = "8877"
B = f"http://127.0.0.1:{PORT}"
env = {**os.environ, "SULUCUT_PORT": PORT}
srv = subprocess.Popen([sys.executable, "-m", "studio.server"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def state(want, secs=40):
    end = time.time() + secs
    while time.time() < end:
        try:
            if httpx.get(B + "/api/public", timeout=3).json().get("online", "") == want:
                return True
        except Exception:  # noqa: BLE001 - restarting
            pass
        time.sleep(0.5)
    return False


try:
    check("SuluCut starts private, with no sign-in", state("") and httpx.get(B + "/api/auth/me").status_code == 200)
    stop, n = [False], [0]

    def beat():
        while not stop[0]:
            n[0] += 1
            online._beat(L, n[0])
            time.sleep(1)
    import threading
    threading.Thread(target=beat, daemon=True).start()
    check("the window's link: SuluCut starts again, online", state(L))
    c = httpx.Client(base_url=B, headers={"Origin": B})
    check("now everyone has to sign in", c.get("/api/jobs").status_code == 401 and c.get("/app", follow_redirects=False).headers.get("location") == "/login")
    check("nobody can sign up", c.post("/api/auth/signup", json={"email": "new@example.com", "password": "something-long"}).status_code == 400
          and httpx.get(B + "/api/public").json()["signup"] is False)
    check("a wrong password gets nowhere", c.post("/api/auth/login", json={"email": "jia@example.com", "password": "nope-nope-nope"}).status_code == 400)
    r = c.post("/api/auth/login", json={"email": "jia@example.com", "password": "a-long-password"})
    check("the owner signs in, as the admin", r.status_code == 200 and r.json()["user"]["is_admin"], r.text[:200])
    check("...the sign-in only travels over the secure link", "secure" in r.headers.get("set-cookie", "").lower())
    owner_c = {"Cookie": r.headers["set-cookie"].split(";")[0], "Origin": B}
    check("...and opens the owner's settings", httpx.get(B + "/api/ai", headers=owner_c).status_code == 200)
    r = httpx.post(B + "/api/auth/login", json={"email": "friend@example.com", "password": pw}, headers={"Origin": B})
    friend_c = {"Cookie": r.headers["set-cookie"].split(";")[0], "Origin": B}
    check("the friend signs in, not as an admin", r.json()["user"]["is_admin"] is False)
    check("...and can't reach the owner's settings", httpx.get(B + "/api/ai", headers=friend_c).status_code == 404)
    check("...but can use the app", httpx.get(B + "/api/jobs", headers=friend_c).status_code == 200)
    stop[0] = True
    check("the window closes: private again within about a minute, no sign-in", state("", 90) and httpx.get(B + "/api/auth/me").status_code == 200)
finally:
    srv.terminate()
    srv.wait(10)

print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
