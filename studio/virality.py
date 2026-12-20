"""The Virality Potential score: one number from 0 to 100 for a clip, and the parts it is made of, each one measured
from the clip itself (its words, their timing, its sound), so anyone can see why a clip scored what it did.

It is an estimate of how well a clip is built for short-form video, not a prediction of views: no score can promise
how a post will do. The AI's own judgement of the moment (its 0-100 score) is one of the parts when there is one.

Every part is worked out here, with no AI call, so it costs nothing and gives the same answer every time.
"""
import json
import math
import re
from pathlib import Path

# how much each part counts (they add up to 1)
WEIGHTS = {"hook": 0.16, "clarity": 0.10, "entertainment": 0.16, "dialogue": 0.10, "energy": 0.12, "visual": 0.06,
           "context": 0.12, "pacing": 0.08, "standalone": 0.10}
LABELS = {"hook": "Hook strength", "clarity": "Topic clarity", "entertainment": "Entertainment value",
          "dialogue": "Dialogue relevance", "energy": "Audio energy", "visual": "Visual interest",
          "context": "Context completeness", "pacing": "Pacing", "standalone": "Standalone comprehension"}
NOTE = "An estimate of how well the clip is built for short-form video, not a promise of views."

_HOOK_WORDS = {"wait", "what", "how", "why", "never", "secret", "insane", "crazy", "craziest", "best", "worst", "nobody",
               "everyone", "watch", "look", "stop", "imagine", "biggest", "first", "last", "only", "truth", "actually",
               "mistake", "won", "lost", "clutch", "ace", "omg", "bro", "yo", "listen"}
_FUN_WORDS = {"haha", "hahaha", "lol", "lmao", "omg", "bro", "dude", "insane", "crazy", "no", "yes", "let's", "lets", "go",
              "what", "wow", "oh", "clutch", "ace", "gg", "wtf", "bruh", "yoo", "yo", "dead", "funny", "hilarious"}
_FILLER = {"um", "uh", "erm", "hmm", "like", "basically", "literally", "so", "yeah", "okay", "ok", "right", "mean"}
_DANGLING = {"and", "but", "so", "because", "which", "that", "it", "he", "she", "they", "them", "this", "those", "these",
             "also", "then", "or"}
_STOP = {"the", "a", "an", "is", "are", "was", "were", "to", "of", "and", "in", "on", "it", "i", "you", "that", "this",
         "for", "with", "my", "me", "we", "be", "so", "at", "do", "just", "have", "not", "but", "he", "she", "they"}


def _w(word) -> str:
    return re.sub(r"[^\w']", "", str(word.get("w", "")).lower())


def _clamp(v) -> int:
    return int(max(0, min(100, round(v))))


def save_loudness(job_dir: Path, start: float, db) -> None:
    """Keep the video's loudness, one number per second (from `start` seconds), for scoring its clips later."""
    try:
        (Path(job_dir) / "loudness.json").write_text(json.dumps({"from": round(float(start), 2),
                                                                 "db": [round(float(x), 1) for x in db]}), encoding="utf-8")
    except (OSError, TypeError, ValueError):
        pass


def load_loudness(job_dir: Path):
    try:
        d = json.loads((Path(job_dir) / "loudness.json").read_text(encoding="utf-8"))
        return float(d["from"]), [float(x) for x in d["db"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def parts(start: float, end: float, words: list, loud=None, ai_score=None, cuts=None) -> dict:
    """Each part of the score, 0-100. words: [{w, s, e}] in seconds of the video (those inside the clip are used).
    loud: (from, [dB per second]) for the whole video. cuts: scene changes inside the clip (seconds), when known."""
    dur = max(0.1, end - start)
    inside = [w for w in words if start - 0.05 <= w.get("s", -1) < end and _w(w)]
    texts = [_w(w) for w in inside]
    out = {}

    # Hook: something worth staying for in the first three seconds, and talking straight away
    first = [w for w in inside if w["s"] < start + 3.0]
    ft = [_w(w) for w in first]
    hook = 25 + min(30, 10 * sum(t in _HOOK_WORDS for t in ft))
    hook += 15 if any(str(w.get("w", "")).rstrip().endswith(("?", "!")) for w in first) else 0
    hook += 10 if any(t.isdigit() for t in ft) else 0
    hook += 15 if first and first[0]["s"] - start < 0.8 else (0 if first else -20)
    hook += 5 if any(t in ("you", "your") for t in ft) else 0
    out["hook"] = _clamp(hook)

    # Topic clarity: the same subject comes back, and little of it is filler
    content = [t for t in texts if t not in _STOP and t not in _FILLER and len(t) > 2]
    filler = sum(t in _FILLER for t in texts) / max(1, len(texts))
    counts = {}
    for t in content:
        counts[t] = counts.get(t, 0) + 1
    repeat = max(counts.values(), default=0)
    out["clarity"] = _clamp(40 + min(35, repeat * 9) + min(25, len(content) / max(1, len(texts)) * 40) - filler * 120)

    # Entertainment: the AI's judgement of the moment when there is one; otherwise reactions and exclamations
    fun = sum(t in _FUN_WORDS for t in texts) + sum(str(w.get("w", "")).endswith("!") for w in inside) * 2
    own = 35 + min(55, fun * 100 / max(8, len(texts)) * 2)
    out["entertainment"] = _clamp(0.7 * float(ai_score) + 0.3 * own) if ai_score is not None else _clamp(own)

    # Dialogue relevance: how much of the clip has someone talking
    talk = sum(max(0.0, min(w["e"], end) - max(w["s"], start)) for w in inside)
    out["dialogue"] = _clamp(min(1.0, talk / dur / 0.75) * 100) if inside else 10

    # Audio energy: louder and livelier than the video around it
    if loud:
        at, db = loud
        a, b = max(0, int(start - at)), max(0, int(math.ceil(end - at)))
        here = db[a:b]
        if here and db:
            mean = sum(db) / len(db)
            sd = math.sqrt(sum((x - mean) ** 2 for x in db) / len(db)) or 1.0
            lift = (sum(here) / len(here) - mean) / sd                       # how much louder than usual
            jump = max((here[i + 1] - here[i] for i in range(len(here) - 1)), default=0.0)   # a sudden burst
            out["energy"] = _clamp(55 + lift * 18 + min(20, max(0.0, jump) * 2))
    out.setdefault("energy", 50)

    # Visual interest: scene changes, when they were measured (else left neutral and said so)
    if cuts is not None:
        per10 = len(cuts) / dur * 10
        out["visual"] = _clamp(35 + min(55, per10 * 18) - max(0, per10 - 6) * 10)
    else:
        out["visual"] = 50

    # Context completeness: starts at the start of a thought and ends at the end of one
    before = [w for w in words if w.get("s", -1) < start - 0.05]
    clean_start = not before or str(before[-1].get("w", "")).rstrip().endswith((".", "?", "!")) or \
        (inside and inside[0]["s"] - before[-1].get("e", 0) > 0.6)
    clean_end = bool(inside) and str(inside[-1].get("w", "")).rstrip().endswith((".", "?", "!", "…"))
    out["context"] = _clamp(30 + (35 if clean_start else 0) + (35 if clean_end else 0))

    # Pacing: comfortable talking speed (2 to 3.6 words a second), no long silences
    wps = len(inside) / dur
    gaps = [b["s"] - a["e"] for a, b in zip(inside, inside[1:])]
    long_gaps = sum(g for g in gaps if g > 1.2)
    pace = 100 - abs(wps - 2.8) * 28 if inside else 20
    out["pacing"] = _clamp(pace - long_gaps / dur * 120)

    # Standalone: understood without the video around it (doesn't open on "and", "he", "that"...)
    opener = texts[0] if texts else ""
    stand = 80 - (30 if opener in _DANGLING else 0) - (15 if dur < 8 else 0) + (10 if clean_end else 0)
    out["standalone"] = _clamp(stand)
    return out


def score(start: float, end: float, words: list, loud=None, ai_score=None, cuts=None) -> dict:
    """{"score": 0-100, "parts": {part: 0-100}, "labels": ..., "note": ...}"""
    p = parts(start, end, words, loud, ai_score, cuts)
    total = sum(p[k] * w for k, w in WEIGHTS.items())
    return {"score": _clamp(total), "parts": p, "measured_visual": cuts is not None, "note": NOTE}


def scene_cuts(src, a: float, b: float, limit: float = 60.0):
    """Where the picture changes shot inside a stretch of a file (seconds from `a`), looked at small and 4 times a
    second so it stays quick. None when it can't be measured (no ffmpeg, an audio-only file, it took too long)."""
    import subprocess
    try:
        if b - a <= 0 or b - a > 300:
            return None
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{max(0.0, a):.2f}", "-t", f"{b - a:.2f}", "-i", str(src),
                            "-an", "-vf", "fps=4,scale=160:-2,select='gt(scene,0.32)',showinfo", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=limit)
        if "Stream #" not in r.stderr or "Video:" not in r.stderr:
            return None
        return [round(float(m), 2) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]
    except Exception:  # noqa: BLE001 - visual interest is then left neutral
        return None
