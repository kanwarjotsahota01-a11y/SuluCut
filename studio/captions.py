"""Captions a person corrects by hand, and caption files to download (SRT, WebVTT and JSON).

A clip remembers the words its captions were drawn with (`drawn_words`, seconds of the whole video). Someone can
correct those word by word (spelling, a misheard word, a word's timing, splitting one word into two or joining two)
and the clip is made again with exactly what they typed (`cap_words`). Nothing is guessed or added: a word only
appears if it was heard or typed.

Text typed here is untrusted: it is cleaned of anything the caption renderer would read as a command.
"""
import json
import re

MAX_WORDS = 1200            # a 3-minute clip of very fast talk is well under this
MAX_WORD_LEN = 40
_SCRIPTS = {"pa": re.compile(r"[\u0A00-\u0A7F]"), "hi": re.compile(r"[\u0900-\u097F]"),
            "ur": re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")}


class BadWords(ValueError):
    """The words sent can't be used, and why (in plain words)."""


def _word(text) -> str:
    # no caption commands ({ } \), no control characters, no line breaks: one word is one word
    t = re.sub(r"[\x00-\x1f\x7f{}\\]+", "", str(text or ""))
    return re.sub(r"\s+", " ", t).strip()[:MAX_WORD_LEN]


def script_of(words) -> str:
    """The script the words are written in, when it is one the captions draw in its own letters ("pa", "hi", "ur"),
    else "" (Latin letters)."""
    letters = [c for w in words for c in str(w.get("w", "")) if c.isalpha()]
    if not letters:
        return ""
    for code, rx in _SCRIPTS.items():
        if sum(1 for c in letters if rx.match(c)) >= len(letters) / 2:
            return code
    return ""


def clean_words(raw, start: float, end: float) -> list:
    """Words sent from the caption editor, checked: each has text and a time inside the clip, times run forwards
    and never overlap. Raises BadWords saying what is wrong."""
    if not isinstance(raw, list):
        raise BadWords("The captions should be a list of words.")
    if len(raw) > MAX_WORDS:
        raise BadWords(f"That's more than {MAX_WORDS} words for one clip.")
    out = []
    for i, w in enumerate(raw):
        if not isinstance(w, dict):
            raise BadWords(f"Word {i + 1} isn't readable.")
        text = _word(w.get("w"))
        if not text:
            continue                                     # an emptied word is a deleted word
        try:
            s, e = round(float(w.get("s")), 2), round(float(w.get("e")), 2)
        except (TypeError, ValueError):
            raise BadWords(f"“{text}” has no valid time.")
        if not (s == s and e == e) or e <= s:            # NaN, or ends before it starts
            raise BadWords(f"“{text}” must end after it starts.")
        if s < start - 0.5 or e > end + 0.5:
            raise BadWords(f"“{text}” is outside the clip ({start:.1f}s to {end:.1f}s).")
        out.append({"w": text, "s": max(s, round(start - 0.3, 2)), "e": e})
    out.sort(key=lambda w: w["s"])
    for a, b in zip(out, out[1:]):                       # a word ends before the next one starts
        if a["e"] > b["s"]:
            a["e"] = max(round(a["s"] + 0.01, 2), b["s"])
    return out


def split_word(words: list, i: int) -> list:
    """One word with a space in it becomes two, sharing its time by length."""
    w = words[i]
    parts = w["w"].split()
    if len(parts) < 2:
        return words
    span, total, at, new = w["e"] - w["s"], sum(len(p) for p in parts), w["s"], []
    for p in parts:
        d = span * len(p) / total
        new.append({"w": p, "s": round(at, 2), "e": round(at + d, 2)})
        at += d
    new[-1]["e"] = w["e"]
    return words[:i] + new + words[i + 1:]


def merge_words(words: list, i: int) -> list:
    """Word i and the next become one, from the first's start to the second's end."""
    if not 0 <= i < len(words) - 1:
        return words
    a, b = words[i], words[i + 1]
    return words[:i] + [{"w": f"{a['w']} {b['w']}", "s": a["s"], "e": b["e"]}] + words[i + 2:]


# ------------------------------------------------------------------ caption files
def lines(words: list, per: int = 6, gap: float = 0.7, max_len: int = 42) -> list:
    """Words grouped into subtitle lines: a new line after a sentence ends, a pause, or when it gets long."""
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= per or w["s"] - cur[-1]["e"] > gap or cur[-1]["w"][-1:] in ".?!"
                    or len(" ".join(x["w"] for x in cur)) + len(w["w"]) + 1 > max_len):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [{"s": g[0]["s"], "e": g[-1]["e"], "text": " ".join(x["w"] for x in g), "words": g} for g in out]


def _clock(t: float, sep: str) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def relative(words: list, start: float) -> list:
    """Words timed from the clip's own start (what a caption file next to the clip needs)."""
    return [{"w": w["w"], "s": round(max(0.0, w["s"] - start), 3), "e": round(max(0.0, w["e"] - start), 3)} for w in words]


def to_srt(words: list) -> str:
    return "\n".join(f"{i}\n{_clock(l['s'], ',')} --> {_clock(l['e'], ',')}\n{l['text']}\n"
                     for i, l in enumerate(lines(words), 1))


def to_vtt(words: list, karaoke: bool = True) -> str:
    """WebVTT. With karaoke, each word carries its own time (<00:00:01.200>), so players can light words as said."""
    out = ["WEBVTT", ""]
    for l in lines(words):
        if karaoke:
            text = " ".join((f"<{_clock(w['s'], '.')}>" if j else "") + w["w"] for j, w in enumerate(l["words"]))
        else:
            text = l["text"]
        out += [f"{_clock(l['s'], '.')} --> {_clock(l['e'], '.')}", text, ""]
    return "\n".join(out)


def to_json(words: list, **about) -> str:
    return json.dumps({**about, "words": words, "lines": [{k: l[k] for k in ("s", "e", "text")} for l in lines(words)]},
                      ensure_ascii=False, indent=1)
