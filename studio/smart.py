"""Auto full screen: the whole 9:16 screen is used, whatever the video looks like, shot by shot.

A stream or an edited video changes all the time: a camera next to a reaction video on black, then only the face, then
a meme. One fixed layout leaves half the screen black in some of them. So the clip's own frames are read once, and
each shot gets the layout that suits it:

- two pictures side by side (or one above the other) on black: each gets its own part of the screen, the face below;
- one person: they fill the screen;
- two people: split screen, one above the other;
- a game with the streamer's camera in it (its place is known): the game on top, the camera below;
- anything else: the whole picture over a blurred copy of itself, black edges cut off, as "Full + blur" does.

It uses the face finder and the shot finder of the podcast split (studio/split.py), on this computer, with no AI. The
plan has the same shape as a podcast split's, and split.graph draws it."""
from . import config, split
from .split import AW, EVERY, H, W, _even

BLACK = 20            # a pixel darker than this (0-255) in every frame of a shot is empty
GAP = 0.02            # an empty strip at least this share of the frame wide separates two pictures
LOW = (560, 860)      # how tall the lower part may be when two pictures share the screen
FACE = 0.48           # how much of the screen's width one face may take
LOSE = 0.30           # how much of a wide picture's width may be cut off so it stands taller


def _runs(lit, gap) -> list:
    """Stretches of True, where a hole shorter than `gap` doesn't count: [(from, to), ...]."""
    out = []
    for i, v in enumerate(lit):
        if not v:
            continue
        if out and i - out[-1][1] <= gap:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [tuple(r) for r in out]


def panels(lit) -> list:
    """The pictures in a shot, as shares of the frame (x, y, w, h), biggest first. lit: a 2-D array, True where any
    frame of the shot has something. One picture filling the frame gives the whole frame."""
    h, w = lit.shape

    def trim(x0, x1, y0, y1):
        part = lit[y0:y1, x0:x1]
        # an edge row or column counts when a fair part of it is lit: a stray bright dot is not a picture
        rows = _runs(part.mean(axis=1) > 0.06, h)
        cols = _runs(part.mean(axis=0) > 0.06, w)
        if not rows or not cols:
            return None
        return x0 + cols[0][0], x0 + cols[-1][1], y0 + rows[0][0], y0 + rows[-1][1]
    cols = _runs(lit.mean(axis=0) > 0.03, int(w * GAP))
    rows = _runs(lit.mean(axis=1) > 0.03, int(h * GAP * 1.8))
    if len(cols) >= 2:
        boxes = [trim(a, b, 0, h) for a, b in cols]
    elif len(rows) >= 2:
        boxes = [trim(0, w, a, b) for a, b in rows]
    else:
        boxes = [trim(0, w, 0, h)]
    got = [(x0 / w, y0 / h, (x1 - x0) / w, (y1 - y0) / h) for b in boxes if b for x0, x1, y0, y1 in [b]]
    got = [b for b in got if b[2] >= 0.12 and b[3] >= 0.25 or b[2] >= 0.4 and b[3] >= 0.15]
    got.sort(key=lambda b: -b[2] * b[3])
    if not got:
        return [(0.0, 0.0, 1.0, 1.0)]
    x, y, pw, ph = got[0]
    if len(got) == 1 and pw > 0.97 and ph > 0.97:
        return [(0.0, 0.0, 1.0, 1.0)]
    inner = 0.005                              # a hair inside their edges, so no black line shows along them
    return [(x + inner, y + inner, w_ - 2 * inner, h_ - 2 * inner) for x, y, w_, h_ in got[:2]]


def _box(x, y, w, h, src_w, src_h) -> dict:
    """A part of the source in whole, even pixels, inside the frame."""
    w, h = min(_even(w), _even(src_w)), min(_even(h), _even(src_h))
    x, y = max(0, min(src_w - w, x)), max(0, min(src_h - h, y))
    return {"x": int(x) // 2 * 2, "y": int(y) // 2 * 2, "w": w, "h": h}


def _crop(rect, aspect, cx=None, cy=None):
    """The biggest part of rect (x, y, w, h) with this shape, around (cx, cy)."""
    x, y, w, h = rect
    cw, ch = (h * aspect, h) if w / h > aspect else (w, w / aspect)
    cx, cy = x + w / 2 if cx is None else cx, y + h / 2 if cy is None else cy
    return max(x, min(x + w - cw, cx - cw / 2)), max(y, min(y + h - ch, cy - ch / 2)), cw, ch


def _close(r, f, src_w, src_h) -> dict:
    """One person: the screen is theirs. A face that is already close up isn't blown up to the ears: more of the
    picture is shown then, over a blurred copy of itself."""
    asp = min(r[2] / r[3], max(W / H, f[2] / FACE / r[3]))
    if asp < W / H * 1.12:
        return {"mode": "full", "boxes": [_box(*_crop(r, W / H, f[0], f[1]), src_w, src_h)]}
    return {"mode": "fit", "boxes": [_box(*_crop(r, min(asp, 0.86), f[0], f[1]), src_w, src_h)]}


def _share(top, low, face, src_w, src_h) -> dict:
    """Two pictures share the screen: `low` (the face, usually) fills the lower part, `top` the rest."""
    lh = _even(max(LOW[0], min(LOW[1], W * low[3] / low[2])))
    part = _crop(low, W / lh, *(face[:2] if face else (None, None)))
    th = H - lh
    asp = top[2] / top[3]
    if asp > W / th:                          # wider than its place: some of its sides may go, so it isn't tiny
        top = _crop(top, max(W / th, asp * (1 - LOSE)))
    return {"mode": "stack", "boxes": [_box(*top, src_w, src_h), _box(*part, src_w, src_h)], "low": lh}


def choose(rects, people, src_w, src_h, cam=None) -> dict:
    """The layout of one shot. rects: its pictures, people: the faces (centre x, centre y, width, height), cam: where
    the streamer's camera sits in the frame. All in source pixels."""
    def inside(f, r):
        return r[0] <= f[0] <= r[0] + r[2] and r[1] <= f[1] <= r[1] + r[3]
    if len(rects) == 2:
        best = [max((f for f in people if inside(f, r)), key=lambda f: f[2], default=None) for r in rects]
        size = [(f[2] / r[2] if f else 0) for f, r in zip(best, rects)]
        wide = [r[2] / r[3] for r in rects]
        # below goes the camera: the picture with a face that fills more of it, and that is not a tall phone video
        score = [s * (1.0 if a >= 0.9 else 0.35) for s, a in zip(size, wide)]
        low = 0 if score[0] > score[1] else 1 if score[1] > score[0] else (0 if wide[0] >= wide[1] else 1)
        return _share(rects[1 - low], rects[low], best[low], src_w, src_h)
    r = rects[0]
    here = [f for f in people if inside(f, r)]
    if cam and cam[2] * cam[3] < 0.35 * src_w * src_h and here and all(inside(f, cam) for f in here) and len(here) == 1:
        x0, x1 = r[0], r[0] + r[2]            # the game, without the camera's side when that leaves enough of it
        if cam[0] + cam[2] / 2 < src_w / 2 and x1 - (cam[0] + cam[2]) > r[2] * (1 - LOSE):
            x0 = cam[0] + cam[2]
        elif cam[0] + cam[2] / 2 >= src_w / 2 and cam[0] - x0 > r[2] * (1 - LOSE):
            x1 = cam[0]
        return _share((x0, r[1], x1 - x0, r[3]), cam, here[0], src_w, src_h)
    big = [f for f in here if f[2] >= r[2] * split.SPEAKER]
    if big and r[2] / r[3] > W / H:
        if len(big) == 2 and r[2] / r[3] >= split.MIN_ASPECT:
            a, b = sorted((f[0] - r[0], f[1] - r[1], f[2], f[3]) for f in big)
            x, y = split.half_box(a, b, int(r[2]), int(r[3])), split.half_box(b, a, int(r[2]), int(r[3]))
            # really two people side by side: about as big as each other, and each half shows its own one
            if min(a[2], b[2]) > max(a[2], b[2]) * 0.6 and x["x"] + x["w"] - y["x"] < min(x["w"], y["w"]) * 0.3:
                return {"mode": "split", "boxes": [_box(q["x"] + r[0], q["y"] + r[1], q["w"], q["h"], src_w, src_h) for q in (x, y)]}
        if len(big) <= 2:
            return _close(r, max(big, key=lambda f: f[2]), src_w, src_h)
    return {"mode": "fit", "boxes": [_box(*r, src_w, src_h)]}


def _alike(a, b, src_w, src_h) -> bool:
    return a["mode"] == b["mode"] and a.get("low") == b.get("low") and len(a["boxes"]) == len(b["boxes"]) and all(
        abs(p["x"] - q["x"]) < src_w * 0.05 and abs(p["y"] - q["y"]) < src_h * 0.07 and abs(p["w"] - q["w"]) < src_w * 0.06
        and abs(p["h"] - q["h"]) < src_h * 0.08 for p, q in zip(a["boxes"], b["boxes"]))


def build(diffs, looks, greys, src_w, src_h, aw, fps, cam=None) -> dict:
    """The plan. diffs: how much each frame differs from the one before, looks: [(frame, faces, patches)], greys:
    [(frame, small grey picture)]."""
    import numpy as np
    total, k = len(diffs), src_w / aw
    edges = [0, *split.cuts(diffs), total]
    segs = []
    for a, b in zip(edges, edges[1:]):
        seen = [g for n, g in greys if a <= n < b]
        # lit: in a good part of the shot. Not "in any frame": a zoom or a fade at its start holds the shot before it
        lit = (np.stack(seen) > BLACK).mean(axis=0) >= 0.34 if seen else np.ones((10, 10), bool)
        rects = [(x * src_w, y * src_h, w * src_w, h * src_h) for x, y, w, h in panels(lit)]
        for first, end, people in split._shot([x for x in looks if a <= x[0] < b], a, b, fps, aw):
            seg = {"a": first, "b": end, **choose(rects, [tuple(v * k for v in f) for f in people], src_w, src_h, cam)}
            last = segs[-1] if segs else None
            if last and (_alike(last, seg, src_w, src_h) or end - first < fps * 0.2):
                last["b"] = end
            elif last and last["b"] - last["a"] < fps * 0.2:      # a flash at the start of something: part of it
                seg["a"] = last["a"]
                segs[-1] = seg
            else:
                segs.append(seg)
    while len(segs) > split.MAX_SEGMENTS:
        i = min(range(len(segs)), key=lambda n: segs[n]["b"] - segs[n]["a"])
        if i:
            segs[i - 1]["b"] = segs[i]["b"]
        else:
            segs[1]["a"] = segs[0]["a"]
        del segs[i]
    return {"fps": fps, "frames": total, "w": src_w, "h": src_h, "segments": segs}


def plan(src, start, end, src_w, src_h, prefilter="", nice=(), cam=None):
    """Look at the clip start..end of `src` and plan its shots. cam: where the streamer's camera is (shares of the
    frame). None when there is nothing to gain (a vertical video, no face finder, every shot is one whole picture):
    the clip is then drawn as "Full + blur", which is the same picture and quicker."""
    import cv2
    if src_w / max(1, src_h) < split.MIN_ASPECT or not split.YUNET.is_file() or not hasattr(cv2, "FaceDetectorYN"):
        return None
    fps, aw = config.OUT_FPS, min(AW, _even(src_w))
    ah = _even(round(aw * src_h / src_w))
    faces = split._finder(aw, ah)
    diffs, looks, greys, prev = [], [], [], None
    for n, img in enumerate(split._read(src, start, end - start, prefilter, aw, ah, fps, list(nice))):
        grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(grey, (64, 36), interpolation=cv2.INTER_AREA)
        diffs.append(0.0 if prev is None else float(cv2.absdiff(small, prev).mean()))
        prev = small
        if n % EVERY == 0 or diffs[-1] > 14:
            found, patches = faces(img), []
            for cx, cy, w, h in found:
                x0, y0 = int(max(0, cx - w / 2)), int(max(0, cy - h / 2))
                patches.append(cv2.resize(grey[y0:int(cy + h / 2) + 1, x0:int(cx + w / 2) + 1], (24, 24)))
            looks.append((n, found, patches))
            greys.append((n, grey))
    if not diffs:
        return None
    box = (cam["x"] * src_w, cam["y"] * src_h, cam["w"] * src_w, cam["h"] * src_h) if cam else None
    p = build(diffs, looks, greys, src_w, src_h, aw, fps, box)
    whole = all(s["mode"] == "fit" and s["boxes"][0]["w"] > src_w * 0.97 and s["boxes"][0]["h"] > src_h * 0.97 for s in p["segments"])
    return None if whole else p
