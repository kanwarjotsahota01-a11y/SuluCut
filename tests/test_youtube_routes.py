"""When YouTube refuses this server, links keep working: YouTube is asked as another app, then through our other
addresses. Only when every way is refused is a link turned away, and then only for a few minutes."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-ytroutes-")
os.environ.update(DATABASE_URL="", SULUCUT_ACCOUNTS="0", SULUCUT_PUBLIC_URL="http://127.0.0.1:8765", SULUCUT_AI_KEY="", SULUCUT_AI_KEY_FILE="")
sys.path.insert(0, ".")
from studio import config, media   # noqa: E402
fails = []


def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)


YT = "https://www.youtube.com/watch?v=abc"
BOT = RuntimeError("ERROR: [youtube] abc: Sign in to confirm you're not a bot")


def reset(proxies=()):
    config.YT_PROXIES = list(proxies)
    media._ROUTE_REFUSED.clear()
    media._ROUTE_LAST = ""
    media._yt_refused_until = 0.0


def asker(refuse):
    """A stand-in for YouTube: refuses the ways named in `refuse`, answers the rest. Records what was tried."""
    seen = []

    def work(x):
        name = ("via" if x.get("proxy") else "") + ("apps" if x.get("extractor_args") else "plain")
        seen.append((name, x.get("proxy")))
        if name in refuse:
            raise BOT
        return name
    return work, seen


reset()
work, seen = asker(set())
check("YouTube answering: asked straight away, nothing else", (media._yt(YT, work), seen), ("plain", [("plain", None)]))

reset()
work, seen = asker({"plain"})
check("refused straight: asked again as another YouTube app, which works", media._yt(YT, work), "apps")
work, seen = asker({"plain"})
check("the way that worked is tried first next time (the refused one is skipped for a while)", (media._yt(YT, work), [s[0] for s in seen]), ("apps", ["apps"]))

reset(["http://10.0.0.4:8888"])
work, seen = asker({"plain", "apps"})
check("both refused here: through our other address", (media._yt(YT, work), seen[-1]), ("viaplain", ("viaplain", "http://10.0.0.4:8888")))

reset(["http://10.0.0.4:8888"])


def data_refused(x):     # 21 Nov: the page is handed over, the video itself is refused from this server
    if not x.get("proxy"):
        raise RuntimeError("ERROR: unable to download video data: HTTP Error 403: Forbidden")
    return "via"


check("the video itself refused (403) here: through our other address", media._yt(YT, data_refused), "via")
reset(["http://10.0.0.4:8888"])


def section_refused(x):  # the same refusal when only a stretch is fetched (through ffmpeg)
    if not x.get("proxy"):
        raise RuntimeError("ERROR: ffmpeg exited with code 8")
    return "via"


check("...also when only a stretch of the video is fetched", media._yt(YT, section_refused), "via")
check("...and that counts as YouTube refusing, for the one-click download offer", media.note_refusal(YT, "unable to download video data: HTTP Error 403: Forbidden"))

reset(["http://10.0.0.4:8888"])


def proxy_down(x):
    if x.get("proxy"):
        raise RuntimeError("Unable to connect to proxy")
    raise BOT


try:
    media._yt(YT, proxy_down)
    got = "answered"
except media.YouTubeBlocked as e:
    got = str(e)
check("every way refused (or the other address down): a clear message, not a raw error", got, lambda g: g.startswith(media.YT_BLOCKED))
check("then YouTube links are turned away at once for a few minutes", media.youtube_paused())
work, seen = asker(set())
try:
    media._yt(YT, work)
except media.YouTubeBlocked:
    pass
check("...without asking YouTube again meanwhile", seen, [])

reset()


def broken(x):
    raise RuntimeError("ERROR: [youtube] abc: Video unavailable. This video is private")


try:
    media._yt(YT, broken)
    got = ""
except Exception as e:  # noqa: BLE001
    got = (type(e).__name__, "private" in str(e))
check("a real problem with the video is reported as it is, not retried", got, ("RuntimeError", True))

reset()
check("other sites are asked once, plainly", media._yt("https://kick.com/x", lambda x: x), {})

# the real functions go through the routes too
reset()
calls = []


class FakeYDL:
    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def extract_info(self, url, download=False):
        calls.append(self.opts.get("extractor_args"))
        if not self.opts.get("extractor_args"):
            raise BOT
        return {"title": "T", "uploader": "U", "duration": 61, "is_live": False}


real = media._ydl
media._ydl = lambda opts: FakeYDL(opts)
got = media.info(YT)
media._ydl = real
check("a link's details come through another way when the plain one is refused", (got["title"], got["duration"], len(calls)), ("T", 61.0, 2))

# ---- one refused file is about that video, not about this computer
reset()


def file_refused(x):
    raise RuntimeError("ERROR: unable to download video data: HTTP Error 403: Forbidden")


media.time.sleep, nap = (lambda s: None), media.time.sleep
try:
    media._yt(YT, file_refused)
    got = ""
except media.YouTubeBlocked as e:
    got = str(e)
media.time.sleep = nap
check("one video's file refused every way: said so", got, lambda g: g.startswith(media.YT_BLOCKED) and "403" in g)
work, seen = asker(set())
check("...and the next link is asked for as usual, at once", (media.youtube_paused(), media._yt(YT, work)), (False, "plain"))

# ---- Try again asks afresh
reset()
media._yt_refused_until, media._ROUTE_REFUSED["direct"] = media.time.time() + 600, media.time.time() + 600
media.forgive()
work, seen = asker(set())
check("Try again asks YouTube at once, the usual way first", (media._yt(YT, work), [s[0] for s in seen]), ("plain", ["plain"]))

# ---- the program YouTube's addresses are worked out with comes with SuluCut
media._helper["at"] = 0
check("it is installed with the requirements, and found", media.helper_ready())
media._helper.update(at=media.time.time(), ok=False)
check("missing: the message says so, and what to press", "Fix YouTube" in media.blocked() and media.blocked().startswith("YouTube isn't letting"))
media._helper["at"] = 0

# ---- live streams get the second way too
from studio import live   # noqa: E402
import yt_dlp            # noqa: E402
reset()
asked = []


class LiveYDL(FakeYDL):
    def extract_info(self, url, download=False):
        asked.append(bool(self.opts.get("extractor_args")))
        if not asked[-1]:
            raise BOT
        return {"title": "Live now", "uploader": "U", "id": "x", "is_live": True, "url": "https://example.com/a.m3u8"}


real, yt_dlp.YoutubeDL = yt_dlp.YoutubeDL, LiveYDL
got = live.resolve("https://www.youtube.com/@someone/live")
yt_dlp.YoutubeDL = real
check("a live stream refused the first way is recorded through the second", (got["title"], got["urls"], asked), ("Live now", ["https://example.com/a.m3u8"], [False, True]))

# ---- what YouTube said is kept, in its own words
check("YouTube's own words, short", [media._short(RuntimeError(t_)) for t_ in (
    "ERROR: [youtube] L22ipLhN2bQ: Sign in to confirm you\u2019re not a bot. Use --cookies-from-browser or --cookies for the authentication. See  https://github.com/x",
    "ERROR: unable to download video data: HTTP Error 403: Forbidden")],
    ["Sign in to confirm you\u2019re not a bot", "unable to download video data: HTTP Error 403: Forbidden"])
reset()
try:
    media._yt(YT, asker({"plain", "apps"})[0])
    got = ""
except media.YouTubeBlocked as e:
    got = str(e)
check("...and shown when every way is refused", got.startswith(media.YT_BLOCKED) and "YouTube said: Sign in to confirm" in got)
reset()
check("ways tried: YouTube's choice, other apps, the same over IPv4", [n for n, _ in media._routes()], ["direct", "apps", "ipv4", "ipv4-apps"])

# ---- Try again and Fix YouTube, from the page
os.environ["SULUCUT_AI_KEY"] = "x" * 20
from fastapi.testclient import TestClient   # noqa: E402
from studio import auth, ctx, db, jobs, server, updates   # noqa: E402
db.init()
B = "http://127.0.0.1:8765"
c, H = TestClient(server.app, base_url=B), {"Origin": B}
server._need_ai = lambda: None
jobs.enqueue = lambda job: jobs.save(job)
with ctx.as_user(auth.local_user().id):
    j = jobs.create({"type": "url", "url": YT, "name": YT}, {"max_clips": 4}, enqueue=False)
    j.update(status="error", error=media.YT_BLOCKED)
    jobs.save(j)
    f = jobs.create({"type": "file", "path": "x.mp4", "name": "x"}, {}, enqueue=False)
    f.update(status="error", error="broken")
    jobs.save(f)
media._yt_refused_until = media.time.time() + 600
r = c.post(f"/api/jobs/{j['id']}/again", headers=H)
check("Try again puts the video back in line, settings kept, and forgets the refusal",
      (r.status_code, r.json()["status"], r.json().get("error"), r.json()["options"]["max_clips"], media.youtube_paused()), (200, "queued", None, 4, False))
check("...not for one that is already in line, or an uploaded file", (c.post(f"/api/jobs/{j['id']}/again", headers=H).status_code, c.post(f"/api/jobs/{f['id']}/again", headers=H).status_code), (400, 400))
ran, did = [], []
real_run = updates.subprocess.run
updates.subprocess.run = lambda cmd, **k: (ran.append(cmd) or type("R", (), {"returncode": 0, "stderr": "", "stdout": ""})()) if "pip" in cmd else real_run(cmd, **k)
updates._starts_ok, updates._pause, updates._restart = (lambda: did.append("checked")), (lambda: did.append("pause")), (lambda: did.append("restart"))
check("another website can't press Fix YouTube", c.post("/api/youtube/renew", json={}, headers={"Origin": "https://evil.example"}).status_code, 403)
check("Fix YouTube starts", c.post("/api/youtube/renew", json={}, headers=H).status_code, 200)
end = media.time.time() + 8
while "restart" not in did and media.time.time() < end:
    media.time.sleep(0.05)
updates.subprocess.run = real_run
check("...it gets the newest helper, checks SuluCut still starts, and restarts", (ran[0][-2:], did), (["--upgrade", "yt-dlp[default,deno]"], ["checked", "pause", "restart"]))

# ---- your YouTube sign-in, the last way
cookies = ("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1900000000\tSID\tabc\n"
           "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1900000000\tLOGIN_INFO\txyz\n.example.com\tTRUE\t/\tFALSE\t0\tother\tnope\n")
check("a file that isn't a YouTube sign-in is refused", c.put("/api/youtube/signin", content="hello", headers=H).status_code, 400)
check("another website can't add one", c.put("/api/youtube/signin", content=cookies, headers={"Origin": "https://evil.example"}).status_code, 403)
check("a real one is kept, only its YouTube part", (c.put("/api/youtube/signin", content=cookies, headers=H).status_code, "example.com" in config.YT_COOKIES.read_text()), (200, False))
check("...and tried last, after every other way", media._routes()[-1], ("signed-in", {"cookiefile": str(config.YT_COOKIES)}))
check("...and can be removed", (c.delete("/api/youtube/signin", headers=H).status_code, media.signed_in()), (200, False))

print()
print("ALL PASSED" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
