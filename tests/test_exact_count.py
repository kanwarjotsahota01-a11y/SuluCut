"""As many clips as were asked for, never the same moment twice: the AI is told which stretches are clips already
and picks others; a clip's fine cut never reaches into another clip. Nothing goes on the internet."""
import os, sys, tempfile
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-exact-"); os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
import numpy as np   # noqa: E402
from studio import brain, config, jobs   # noqa: E402
fails = []


def check(n, ok):
    print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)


check("exact clip count is on by default", config.EXACT_CLIPS is True)
# a 5-minute video: a sentence every 3 seconds
words = []
for i in range(100):
    t = i * 3.0
    words += [{"w": "word", "s": t, "e": t + 1.0}, {"w": "end.", "s": t + 1.2, "e": t + 2.6}]
db = np.zeros(301)
asked = []


def fake_ai(prompt, purpose="", **k):
    asked.append(prompt)
    if "clips already" in prompt:       # the second pass: other moments
        return [{"start": 6, "end": 40, "score": 55}, {"start": 150, "end": 190, "score": 50},
                {"start": 240, "end": 280, "score": 52}], "m", 10
    return [{"start": 0, "end": 30, "score": 80}, {"start": 20, "end": 55, "score": 70},     # these two overlap
            {"start": 100, "end": 140, "score": 85}], "m", 10


brain.ask_ai = fake_ai
first, _ = brain.find_clips(words, db, 300, max_clips=10, min_len=20, max_len=60)
check("two clips that share a stretch: only the better one is kept", len(first) == 2
      and not any(min(a["end"], b["end"]) - max(a["start"], b["start"]) > 0.5 for a in first for b in first if a is not b))
more, _ = brain.find_clips(words, db, 300, max_clips=8, min_len=20, max_len=60, force=True, taken=first)
check("the AI is told which stretches are clips already", "clips already" in asked[-1] and f"{first[1]['start']:.0f}-{first[1]['end']:.0f}" in asked[-1])
check("…and a moment that repeats one of them is left out", all(not (m["start"] < f["end"] - 0.5 and f["start"] < m["end"] - 0.5)
                                                                for m in more for f in first))
check("…the other moments are added", len(more) >= 2)

# The fine cut: never into a neighbour
job = {"clips": [{"id": "clip01", "start": 44.4, "end": 85.5, "status": "done"},
                 {"id": "clip02", "start": 86.8, "end": 127.5, "status": "rendering"},
                 {"id": "clip03", "start": 130.0, "end": 160.0, "status": "queued"}]}
lo, hi = jobs._room(job, job["clips"][1])
check("a finished neighbour before: up to its end", lo == 85.5)
check("a neighbour still being made after: only up to halfway", abs(hi - (127.5 + 130.0) / 2) < 0.01)
lo3, _ = jobs._room(job, job["clips"][2])
check("…and that neighbour stops at the same halfway point: they can't meet", abs(lo3 - hi) < 0.01)
# Live: the Clip button pressed twice on the same moment makes one clip
import threading   # noqa: E402
from studio import live   # noqa: E402
s = live.Session.__new__(live.Session)
s.lock, s.manual, s.samples, s.seg_clock, s.segments = threading.Lock(), [], 24 * 16000, 0.0, []
s.job = {"clips": []}
s.clip_last(30)
try:
    s.clip_last(30)
    twice = False
except ValueError:
    twice = True
check("live: Clip pressed twice on the same moment is one clip", twice and len(s.manual) == 1)
s.job["clips"] = [{"start": 0.0, "end": 24.0, "status": "done"}]
s.manual.clear(); s.samples = 60 * 16000
s.clip_last(30)
check("…a new moment later on is clipped as usual", len(s.manual) == 1)
print(f"\n{len(fails)} FAILED" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
