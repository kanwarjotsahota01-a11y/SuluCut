"""Auto clip on a live stream: no clip for as long as "a clip at least every" says and the AI rates nothing, so the
Clip button is pressed for the streamer, on the liveliest stretch, as long as their clips. Never twice for one wait,
never a moment that is already a clip, never when nobody talks. Nothing goes on the internet."""
import os, sys, tempfile, threading, time
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-auto-"); os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
from studio import brain, live, jobs   # noqa: E402
fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)


def session():
    s = live.Session.__new__(live.Session)
    s.lock, s.manual, s.job = threading.RLock(), [], {"clips": [], "creator": "c", "title": "Lets Talk", "uploader": "jia",
                                                      "ai": {}, "options": {}}
    s.settings = {"min_len": 25, "max_len": 35, "must_clip_min": 3, "min_score": 80, "live_per_hour": 6, "ai_every_min": 1,
                  "decide_mode": "either", "min_gap_min": 2, "live_review": False}
    s.db = [-30.0] * 600
    for t in range(400, 440):
        s.db[t] = -10.0                         # she gets loud here
    # talking all the way, a sentence every 4 seconds, more words where it gets loud
    s.words = []
    for t in range(0, 598, 4):
        n = 6 if 400 <= t < 440 else 3
        s.words += [{"w": "word", "s": t + i * 0.5, "e": t + i * 0.5 + 0.4} for i in range(n - 1)] + \
                   [{"w": "end.", "s": t + (n - 1) * 0.5, "e": t + (n - 1) * 0.5 + 0.4}]
    s.t_done, s.started_at, s.verdicts = 598.0, time.time() - 600, []
    s.skipped = s.rejected = s.checks = s.tokens = 0
    s._verdict = lambda v, r: s.verdicts.append(r)
    s._game = lambda: None
    return s


brain.judge_transcript = lambda *a, **k: ([], 10)           # the AI rates nothing on this chatting stream
s = session()
s._ai_check()
check("no clip for a while and the AI finds nothing: a clip is made anyway", len(s.manual) == 1 and "liveliest" in s.verdicts[-1])
req = s.manual[0] if s.manual else {"start": 0, "end": 0}
check("…of the liveliest stretch (where she got loud and talked most)", 380 <= req["start"] <= 420)
check("…about as long as her clips (25-35 s)", 25 <= req["end"] - req["start"] <= 35)
check("…and it says why", "Auto clip" in req.get("why", ""))
s._ai_check()
check("the next check while it is still being made: not a second one", len(s.manual) == 1)

s = session()
s.job["clips"] = [{"start": 590.0, "end": 597.0, "made_at": time.time() - 30, "status": "done", "score": 0}]
s._ai_check()
check("a clip a moment ago (by hand too): nothing is forced", not s.manual)

s = session()
s.settings["must_clip_min"] = 0
s._ai_check()
check("the setting off: no auto clip", not s.manual)

s = session()
s.words = [w for w in s.words if w["s"] < 100]             # quiet for the last minutes
s._ai_check()
check("nobody talking: no auto clip", not s.manual)
print(f"\n{len(fails)} FAILED" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
