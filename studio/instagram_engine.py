"""Full-length Instagram captions. Independent of the clip and live engines."""
import difflib
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

FONT_DIR = Path(__file__).with_name("fonts").resolve()
PRESETS = [
    ("Instagram Classic", "pop", "FFFFFF", "FFE44D", 6, 4, 72),
    ("Viral Bold", "impact", "FFFFFF", "FF5068", 9, 2, 100),
    ("Word-by-Word", "pop", "FFFFFF", "FFE44D", 7, 1, 96),
    ("Karaoke Highlight", "karaoke", "FFFFFF", "FFD052", 4, 5, 62),
    ("Dynamic Pop", "pop", "FFFFFF", "8BE7FF", 8, 3, 84),
    ("Smooth Bounce", "bounce", "FFFFFF", "FFCC8C", 5, 3, 76),
    ("Yellow Highlight", "box", "FFFFFF", "FFE23D", 3, 4, 65),
    ("Clean White", "highlight", "FFFFFF", "D7D7D7", 2, 5, 56),
    ("Black and White", "box", "FFFFFF", "FFFFFF", 3, 3, 72),
    ("Cinematic", "fade", "F9E5CB", "FFFFFF", 2, 6, 48),
    ("Luxury", "fade", "FFFFFF", "DFBB78", 2, 3, 64),
    ("Minimal", "highlight", "FFFFFF", "B8B8B8", 1, 6, 45),
    ("Podcast", "karaoke", "FFFFFF", "8BD7FF", 4, 6, 52),
    ("Gaming", "impact", "FFFFFF", "C9A2FF", 9, 2, 92),
    ("Storytelling", "slide", "FFFFFF", "FFB9AD", 3, 5, 61),
    ("Neon", "glow", "FFFFFF", "FF73F4", 7, 3, 76),
    ("Gradient", "gradient", "F6B8EF", "C9D4FF", 3, 4, 68),
    ("Typewriter", "type", "FFFFFF", "B9DBFF", 3, 5, 58),
    ("Smooth Fade", "fade", "FFFFFF", "E1C6FF", 4, 4, 67),
    ("Zoom In", "zoom", "FFFFFF", "FFE7B3", 6, 3, 83),
    ("Slide Up", "slide", "FFFFFF", "B3E5FF", 5, 3, 74),
    ("Glow", "glow", "FFFFFF", "FFD34D", 5, 4, 71),
    ("Outline", "highlight", "FFFFFF", "FFB5B5", 10, 3, 78),
    ("Emoji Captions", "bounce", "FFFFFF", "FFD466", 5, 3, 79),
    ("Motion Text", "slide", "FFFFFF", "D9BAFF", 5, 2, 88),
    ("Big Bold", "impact", "FFFFFF", "FFFFFF", 10, 1, 110),
    ("Dynamic Color", "rainbow", "FFFFFF", "FFD34D", 5, 4, 77),
    ("Modern Creator", "box", "FFFFFF", "C3B6FF", 3, 4, 68),
    ("Professional Subtitle", "highlight", "FFFFFF", "FFE18B", 2, 7, 43),
    ("Custom Style", "pop", "FFFFFF", "FFFFFF", 4, 4, 70),
]
FONTS = ["Poppins ExtraBold", "Poppins Black", "Anton", "Archivo Black", "Bebas Neue",
         "Noto Sans Gurmukhi", "Noto Sans Devanagari", "Noto Sans Arabic"]
MODES = {"fast": ("base", 1), "balanced": ("small", 4), "maximum": ("medium", 5)}
LANGS = ("auto", "pa", "hi", "ur", "en")
ANIMS = {p[1] for p in PRESETS}
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def number(value, low, high, default):
    try:
        x = float(value)
        return max(low, min(high, x)) if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def color(value, default):
    s = str(value or "").lstrip("#")
    return s.upper() if re.fullmatch(r"[0-9a-fA-F]{6}", s) else default


def presets():
    result = []
    for i, (name, anim, ink, hi, outline, per, size) in enumerate(PRESETS):
        result.append(dict(id=i, name=name, anim=anim, color=ink, highlight=hi, outline=outline,
                           per=per, size=size, font=FONTS[1] if i in (1, 13, 25) else FONTS[0],
                           weight=700, background=i in (6, 8, 27, 28), bg_color="101010",
                           shadow=i in (9, 11, 12, 15, 21), x=47, y=70, align="center",
                           speed=1, intensity=1, spacing=0, opacity=100, line_spacing=1))
    return result


def style(raw):
    raw = raw if isinstance(raw, dict) else {}
    base = presets()[int(number(raw.get("id"), 0, 29, 0))]
    for k in ("color", "highlight", "bg_color"):
        base[k] = color(raw.get(k), base[k])
    for k, low, high in (("size", 25, 140), ("outline", 0, 12), ("per", 1, 9),
                         ("x", 0, 100), ("y", 0, 100), ("weight", 400, 900),
                         ("speed", .3, 3), ("intensity", 0, 2), ("spacing", -2, 12),
                         ("opacity", 20, 100), ("line_spacing", .8, 2)):
        base[k] = number(raw.get(k), low, high, base[k])
    for k, valid in (("font", FONTS), ("anim", ANIMS), ("align", ("left", "center", "right"))):
        if raw.get(k) in valid:
            base[k] = raw[k]
    for k in ("background", "shadow"):
        if isinstance(raw.get(k), bool):
            base[k] = raw[k]
    return base


def normalized(text):
    return "".join(ch.casefold() for ch in unicodedata.normalize("NFC", str(text)) if ch.isalnum())


def clean_words(words, duration):
    """Preserve legitimate repeated speech. Drop only identical overlapping detections."""
    if not isinstance(words, list) or len(words) > 30000:
        raise ValueError("Too many caption words.")
    out = []
    for word in words:
        if not isinstance(word, dict):
            raise ValueError("Invalid caption word.")
        text = unicodedata.normalize("NFC", str(word.get("w", ""))).strip()
        if not text:
            continue
        if len(text) > 180 or any(unicodedata.category(c) in ("Cc", "Cs") or c == "\ufffd" for c in text):
            raise ValueError("Please correct damaged or excessively long caption text.")
        s = number(word.get("s"), 0, duration, -1)
        e = number(word.get("e"), 0, duration, -1)
        if s < 0 or e <= s:
            raise ValueError("Caption timing is outside the video or has no duration.")
        probability = number(word.get("p"), 0, 1, 0)
        out.append(dict(w=text, s=round(s, 3), e=round(e, 3), p=round(probability, 3),
                        uncertain=bool(word.get("uncertain", probability < .65))))
    out.sort(key=lambda w: (w["s"], w["e"]))
    unique = []
    for word in out:
        if unique and word["s"] < unique[-1]["e"]:
            old = unique[-1]
            overlap = min(word["e"], old["e"]) - word["s"]
            if normalized(word["w"]) == normalized(old["w"]) and overlap >= .5 * min(word["e"]-word["s"], old["e"]-old["s"]):
                if word["p"] > old["p"]:
                    unique[-1] = word
                continue
            # Resolve overlapping timestamps without discarding different speech.
            cut = round((old["e"] + word["s"]) / 2, 3)
            if old["s"] < cut < word["e"]:
                old["e"], word["s"] = cut, cut
            else:
                word["s"] = old["e"]
                if word["s"] >= word["e"]:
                    old["uncertain"] = True
                    continue
            old["uncertain"] = word["uncertain"] = True
        unique.append(word)
    return unique


def verify(primary, second, duration):
    """Compare two independent decodes; disagreement stays visible for human review."""
    a, b = clean_words(primary, duration), clean_words(second, duration)
    matcher = difflib.SequenceMatcher(None, [normalized(w["w"]) for w in a],
                                      [normalized(w["w"]) for w in b], autojunk=False)
    result = []
    for tag, i, j, k, l in matcher.get_opcodes():
        left, right = a[i:j], b[k:l]
        if tag == "equal":
            result.extend(dict(w, uncertain=w["p"] < .65 or v["p"] < .65 or abs(w["s"]-v["s"]) > .35)
                          for w, v in zip(left, right))
        elif tag == "replace":
            # A stronger second decode can correct a low-confidence word, but never pretend it is certain.
            if len(left) == len(right) and all(v["p"] > w["p"] + .15 and abs(v["s"]-w["s"]) < .35
                                               for w, v in zip(left, right)):
                left = right
            result.extend(dict(w, uncertain=True) for w in left)
        elif tag == "insert":
            # Missing speech needs manual confirmation, not unapproved hallucinated insertions.
            result.extend(dict(w, uncertain=True) for w in right if w["p"] >= .85)
        else:
            result.extend(dict(w, uncertain=True) for w in left)
    return clean_words(result, duration)


def cancelled(stop):
    if stop():
        raise InterruptedError("Cancelled.")


def run(cmd, stop=lambda: False, cwd=None, timeout=7200, progress=None, duration=None):
    """Allow cancellation and avoid an unbounded FFmpeg log."""
    with tempfile.TemporaryFile() as log, tempfile.TemporaryDirectory(prefix="sc-ig-progress-") as prodir:
        stats_path=Path(prodir)/"progress.txt"
        stats=stats_path.open("wb")
        last_progress=-1
        if progress and duration:
            cmd=cmd[:1]+["-progress","pipe:1","-nostats"]+cmd[1:]
        p = subprocess.Popen(cmd, cwd=cwd, stdout=stats if progress else log, stderr=log,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        stats.close()
        start = time.monotonic()
        try:
            while p.poll() is None:
                cancelled(stop)
                if time.monotonic() - start > timeout:
                    raise TimeoutError("Processing took too long.")
                if progress and duration:
                    with stats_path.open("rb") as f:
                        f.seek(max(0,stats_path.stat().st_size-4096)); data=f.read()
                    values=re.findall(rb"out_time_us=(\d+)",data)
                    if values:
                        pct=min(99, int(int(values[-1])/1e6/duration*100))
                        if pct>last_progress: progress(pct);last_progress=pct
                time.sleep(.1)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        log.seek(0)
        data = log.read(2_000_000)
        if p.returncode:
            raise RuntimeError("Video processing failed. Check the file and FFmpeg installation. " +
                               data.decode("utf-8", "replace")[-350:])
        return data


def probe(path, stop=lambda: False):
    # No remote inputs or playlist protocols. Uploaded videos are treated as untrusted files.
    data = json.loads(run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS,
                           "-show_streams", "-show_format", "-of", "json", str(path)], stop, timeout=60))
    v = next((s for s in data["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        raise ValueError("Choose a file containing a video track.")
    w, h = int(v["width"]), int(v["height"])
    duration = float(data["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0 or w < 16 or h < 16 or w*h > 4096*2160:
        raise ValueError("Unsupported video length or resolution.")
    if any(abs(int(s.get("rotation", 0))) % 180 == 90 for s in v.get("side_data_list", [])):
        w, h = h, w
    return dict(width=w, height=h, duration=duration, fps=v.get("avg_frame_rate", "0/0"), audio=bool(audio))


def extract_audio(src, dst, stop):
    run(["ffmpeg", "-y", "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS, "-i", str(src),
         "-map", "0:a:0", "-vn", "-af", "aresample=async=1:first_pts=0,highpass=f=70",
         "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)], stop)


def waveform(wav, bins=350):
    import numpy as np
    with wave.open(str(wav), "rb") as f:
        n = max(1, math.ceil(f.getnframes() / bins))
        peaks = []
        while data := f.readframes(n):
            samples = np.frombuffer(data, dtype="<i2").astype(np.float32)
            peaks.append(round(float(np.max(np.abs(samples))) / 32768, 3))
        return peaks


def verified_model(name, cache, offline, stop):
    from faster_whisper.utils import download_model
    from huggingface_hub.errors import LocalEntryNotFoundError
    manifest=json.loads(Path(__file__).with_name("instagram_models.json").read_text(encoding="utf-8"))[name]
    options=dict(cache_dir=str(cache),revision=manifest["revision"],use_auth_token=False)
    try:
        path=Path(download_model(name,local_files_only=True,**options))
    except LocalEntryNotFoundError:
        if offline:
            raise
        path=Path(download_model(name,local_files_only=False,**options))
    # Verify publisher-pinned weights and all text assets, including copies on Windows without cache symlinks.
    for filename, expected in manifest["files"].items():
        cancelled(stop)
        file=path/filename
        size=file.stat().st_size
        if size!=expected["size"]:
            raise ValueError("Downloaded speech model has an incorrect size.")
        digest=hashlib.sha256() if expected["sha256"] else hashlib.sha1()
        if not expected["sha256"]:
            digest.update(f"blob {size}\0".encode())
        with file.open("rb") as source:
            for block in iter(lambda:source.read(1024*1024),b""):
                cancelled(stop)
                digest.update(block)
        if digest.hexdigest()!=(expected["sha256"] or expected["git_sha"]):
            raise ValueError("Downloaded speech model failed its pinned checksum.")
    return path


def transcribe(wav, mode, lang, duration, cache, progress, stop):
    """Download/load only known multilingual Whisper models; run offline once cached."""
    from faster_whisper import WhisperModel
    import ctranslate2
    model_name, beam = MODES[mode]
    cuda = ctranslate2.get_cuda_device_count() > 0
    # Medium uses CPU int8 here to avoid allocating most of a 4 GB laptop GPU.
    devices = ["cuda", "cpu"] if cuda and mode != "maximum" else ["cpu"]
    cache.mkdir(parents=True, exist_ok=True)
    offline = os.environ.get("SULUCUT_INSTAGRAM_OFFLINE", "0") == "1"
    import numpy as np
    with wave.open(str(wav),"rb") as stream:
        samples=np.frombuffer(stream.readframes(stream.getnframes()),dtype="<i2").astype(np.float32)/32768
    progress("Checking the pinned speech model download", None)
    model_path=verified_model(model_name,cache,offline,stop)
    peak=float(np.percentile(np.abs(samples),99.5)) if len(samples) else 0
    if peak<.00003 and (not len(samples) or np.max(np.abs(samples))<.0002):
        return [],lang if lang!="auto" else "und","cpu","silence"
    # A quiet camera recording should not be treated as silence. Apply bounded gain only
    # to the ASR waveform; export audio remains untouched.
    if peak<.12:
        samples=np.clip(samples*min(100,.3/max(peak,.00003)),-1,1)
    last = None
    for device in devices:
        cancelled(stop)
        try:
            progress("Loading " + model_name + " on " + device.upper(), None)
            model = WhisperModel(str(model_path), device=device, compute_type="int8" if device == "cpu" else "int8_float32",
                                 cpu_threads=max(1, min(6, (os.cpu_count() or 2)-1)), num_workers=1,
                                 download_root=str(cache), local_files_only=offline)
            def decode(check=False):
                cancelled(stop)
                segments, info = model.transcribe(samples, language=None if lang == "auto" else lang,
                    task="transcribe", beam_size=max(3, beam+1) if check else beam,
                    temperature=0, word_timestamps=True, vad_filter=True,
                    condition_on_previous_text=False, multilingual=lang=="auto", no_speech_threshold=.6,
                    log_prob_threshold=-1.0, compression_ratio_threshold=2.4, hallucination_silence_threshold=2.0)
                found = []
                for segment in segments:
                    cancelled(stop)
                    for word in segment.words or ():
                        if word.word.strip() and "\ufffd" not in word.word:
                            found.append(dict(w=word.word.strip(), s=word.start, e=word.end, p=word.probability))
                    fraction = min(1, max(0, segment.end/duration))
                    progress("Rechecking speech" if check else "Listening to speech",
                             round((50+43*fraction) if check else ((10+40*fraction) if mode == "maximum" else (10+83*fraction))))
                # Discard zero-length/out-of-file model timings without inventing replacement timings.
                found = [w for w in found if min(duration, w["e"]) > max(0, w["s"])]
                return clean_words(found, duration), info.language
            first, detected = decode()
            if mode == "maximum":
                second, _ = decode(True)
                first = verify(first, second, duration)
            if mode=="maximum" and lang=="auto" and duration>=10:
                # Short VAD-separated passages can use different languages within one video.
                # Do not globally force a speaker's first language across a later passage.
                from faster_whisper.vad import get_speech_timestamps,VadOptions
                ranges=get_speech_timestamps(samples,VadOptions(min_silence_duration_ms=300,speech_pad_ms=150,max_speech_duration_s=15))
                identified=[]
                for span in ranges:
                    cancelled(stop)
                    a,b=span["start"],span["end"]
                    if b-a<16000:
                        continue
                    code,confidence,_=model.detect_language(audio=samples[a:b])
                    identified.append((a,b,code,confidence))
                if len({code for _,_,code,p in identified if code in ("pa","hi","ur","en") and p>=.4})>1:
                    progress("Checking language changes",None)
                    mixed=[]
                    for a,b,code,confidence in identified:
                        cancelled(stop)
                        part,info=model.transcribe(samples[a:b],language=code if confidence>=.4 else None,
                                                   beam_size=5,temperature=0,word_timestamps=True,
                                                   condition_on_previous_text=False,vad_filter=False)
                        heard=[]
                        for seg in part:
                            for w in seg.words or ():
                                if w.word.strip() and w.end>w.start and "\ufffd" not in w.word:
                                    heard.append(dict(w=w.word.strip(),s=a/16000+w.start,e=a/16000+w.end,p=w.probability,uncertain=True))
                        if code=="pa":
                            from .instagram_native import gurmukhi_candidate
                            heard=gurmukhi_candidate(heard)
                        mixed.extend(heard)
                    if mixed:
                        # Never drop short passages that the segmented pass did not cover.
                        mixed.extend(w for w in first if not any(a/16000<=w["s"]<b/16000 for a,b,_,_ in identified))
                        first=clean_words(mixed,duration)
                        detected="mixed"
            del model
            # Native spelling is critical for the four supported languages; never confuse a script switch
            # with a translation. The second independent acoustic model is used only in Maximum Accuracy.
            from . import instagram_native as native
            intended=lang if lang!="auto" else detected
            if intended in native.SCRIPTS:
                mismatch=native.script_fraction(first,intended)<.65
                if mode=="maximum":
                    import gc
                    gc.collect()
                    try:
                        alternate=native.recognize(samples,intended,duration,cache,offline,progress,stop)
                        if mismatch and alternate and native.script_fraction(alternate,intended)>.8:
                            # Prefer native-script candidate, but mark every word for review.
                            first=alternate
                        elif alternate:
                            first=verify(first,alternate,duration)
                        model_name+=" + Omnilingual"
                    except InterruptedError:
                        raise
                    except Exception:
                        model_name+=" (native recheck unavailable)"
                    if intended=="pa" and native.script_fraction(first,"pa")<.65:
                        first=native.gurmukhi_candidate(first)
                if mismatch:
                    first=[dict(w,uncertain=True) for w in first]
            elif lang=="auto" and detected not in ("en","pa","hi","ur"):
                first=[dict(w,uncertain=True) for w in first]
            return first, detected, device, model_name
        except InterruptedError:
            raise
        except Exception as exc:
            last = exc
            if device == "cuda":
                progress("GPU unavailable; retrying on CPU", None)
                continue
            raise RuntimeError("Speech recognition failed. Check model installation, network or available memory. " +
                               type(last).__name__) from last
    raise RuntimeError("Speech model is unavailable.") from last


def groups(words, count):
    group = []
    for w in words:
        if group and (len(group) >= count or w["s"]-group[-1]["e"] > .7 or sum(len(x["w"]) for x in group)+len(w["w"]) > 48):
            yield group
            group = []
        group.append(w)
    if group:
        yield group


def timestamp(t, sep=","):
    ms = max(0, round(t*1000))
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}{sep}{ms%1000:03}"


def transcript(words, fmt, per=5):
    if fmt == "txt":
        return " ".join(w["w"] for w in words) + "\n"
    if fmt not in ("srt", "vtt"):
        raise ValueError("Unknown transcript format.")
    sep = "." if fmt == "vtt" else ","
    lines = ["WEBVTT\n"] if fmt == "vtt" else []
    for i, g in enumerate(groups(words, per), 1):
        text = " ".join(w["w"] for w in g)
        if fmt == "vtt":
            text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        lines.append(f"{i}\n{timestamp(g[0]['s'], sep)} --> {timestamp(g[-1]['e'], sep)}\n{text}\n")
    return "\n".join(lines)


def ass_time(t):
    cs = max(0, round(t*100))
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def ass_color(c):
    return c[4:6] + c[2:4] + c[0:2]


def safe_text(txt):
    # ASS override syntax is never accepted from captions.
    return txt.replace("\\", "＼").replace("{", "｛").replace("}", "｝")


def font_for(text, default):
    # libass uses HarfBuzz for shaping and FriBidi for right-to-left text.
    if re.search("[\u0600-\u06ff\u0750-\u077f]", text):
        return "Noto Sans Arabic"
    if re.search("[\u0a00-\u0a7f]", text):
        return "Noto Sans Gurmukhi"
    if re.search("[\u0900-\u097f]", text):
        return "Noto Sans Devanagari"
    return default


def build_ass(words, raw, width=1080, height=1920, geometry=None):
    st = style(raw)
    scale_factor=min(width,height)/1080
    for key in ("size","outline","spacing"):
        st[key]=round(st[key]*scale_factor,2)
    ink, hi = ass_color(st["color"]), ass_color(st["highlight"])
    alpha = f"{round(255*(1-st['opacity']/100)):02X}"
    align = {"left": 4, "center": 5, "right": 6}[st["align"]]
    # Coordinates are normalized to a 1080-wide design canvas; libass scales to the actual video.
    head = f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
    head += "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
    head += f"Style: Caption,{st['font']},{st['size']},&H{alpha}{ink},&H{alpha}{hi},&H00101010,&H00{ass_color(st['bg_color'])},{-1 if st['weight']>=600 else 0},0,0,0,100,100,{st['spacing']},0,{3 if st['background'] else 1},{st['outline']},{3 if st['shadow'] else 0},{align},70,110,30,1\n"
    head += "\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    dur = round(140 / st["speed"])
    scale = round(100 + 19 * st["intensity"])
    x, y = round(st["x"]*width/100), round(st["y"]*height/100)
    clip=""; rotation=""
    if geometry:
        bw=geometry["w"]*width/100; bh=geometry["h"]*height/100
        clip=f"\\clip({round(x-bw/2)},{round(y-bh/2)},{round(x+bw/2)},{round(y+bh/2)})"
        rotation=f"\\frz{-geometry['rotation']:.2f}"
        x+=round(({"left":-1,"center":0,"right":1}[st["align"]])*bw/2)
    events = []
    for g in groups(words, int(st["per"])*(2 if st["per"]>1 else 1)):
        # Keep the entire line together for script shaping, including RTL.
        for i, w in enumerate(g):
            end = min(g[i+1]["s"], max(w["e"], g[i+1]["s"] if g[i+1]["s"]-w["e"]<.22 else w["e"])) if i+1<len(g) else w["e"]
            if end-w["s"] < .015:
                continue
            anim = st["anim"]
            tags = f"\\pos({x},{y})"
            if anim in ("pop", "bounce", "impact", "zoom"):
                initial = {"pop": 95, "bounce": 70, "impact": 150, "zoom": 55}[anim]
                tags += f"\\fscx{initial}\\fscy{initial}\\t(0,{dur},\\fscx{scale}\\fscy{scale})\\t({dur},{dur*2},\\fscx100\\fscy100)"
            elif anim == "fade":
                tags += f"\\fad({dur},40)"
            elif anim == "slide":
                tags = f"\\move({x},{y+round(40*st['intensity'])},{x},{y},0,{dur})"
            elif anim == "glow":
                tags += f"\\3c&H{hi}&\\blur{2+st['intensity']*2:.1f}"
            elif anim == "gradient":
                tags += f"\\t(0,{dur*2},\\1c&H{hi}&)"
            parts = []
            for j, item in enumerate(g):
                if anim == "type" and j > i:
                    break
                col = (ass_color(("FF789A","FFD060","B4CBFF","E8B6FF")[i%4]) if anim == "rainbow" and j == i
                       else hi if j == i or (anim == "karaoke" and j <= i) else ink)
                text = safe_text(item["w"])
                font = font_for(item["w"], st["font"])
                active = f"\\bord{max(3,st['outline'])}\\3c&H{hi}&" if anim == "box" and j == i else f"\\bord{st['outline']}\\3c&H101010&"
                parts.append("{\\fn"+font+f"\\1c&H{col}&"+active+"}"+text)
            per=int(st["per"])
            lines=[parts[n:n+per] for n in range(0,len(parts),per)]
            for row,line in enumerate(lines):
                offset=round((row-(len(lines)-1)/2)*st["size"]*st["line_spacing"])
                line_pos=tags.replace(f"\\pos({x},{y})",f"\\pos({x},{y+offset})").replace(
                    f"\\move({x},{y+round(40*st['intensity'])},{x},{y},",f"\\move({x},{y+offset+round(40*st['intensity'])},{x},{y+offset},")
                events.append(f"Dialogue: 0,{ass_time(w['s'])},{ass_time(end)},Caption,,0,0,0,,{{{line_pos}{clip}{rotation}}}"+" ".join(line))
    return head+"\n".join(events)+"\n"


def dimensions(meta, ratio, resolution):
    if ratio == "original":
        ar = meta["width"]/meta["height"]
    else:
        ar = {"9:16": 9/16, "4:5": 4/5, "1:1": 1, "16:9": 16/9}[ratio]
    # The resolution is the short edge (720p, 1080p, 1440p, 2160p).
    w, h = (resolution, resolution/ar) if ar <= 1 else (resolution*ar, resolution)
    if max(w, h) > 3840:
        w, h = w*3840/max(w,h), h*3840/max(w,h)
    return max(2, round(w/2)*2), max(2, round(h/2)*2)


def render_video(src, dst, meta, words, look, ratio, resolution, fps, stop):
    w, h = dimensions(meta, ratio, resolution)
    with tempfile.TemporaryDirectory(prefix="sc-ig-") as temp:
        work = Path(temp)
        (work/"caps.ass").write_text(build_ass(words, look, w, h), encoding="utf-8")
        # Relative filter paths avoid Windows drive-colon parsing and ASS path injection.
        import shutil
        shutil.copytree(FONT_DIR, work/"fonts")
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,ass=caps.ass:fontsdir=fonts:shaping=complex"
        if fps != "original":
            vf += f",fps={int(fps)}"
        cmd = ["ffmpeg", "-y", "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS, "-i", str(src.resolve()),
               "-map", "0:v:0", "-map", "0:a:0?", "-filter_threads", "2", "-vf", vf, "-c:v", "libx264", "-threads", "4", "-preset", "fast",
               "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        if fps == "original":
            cmd += ["-fps_mode", "passthrough"]
        run(cmd+[str(dst.resolve())], stop, cwd=work)
    check = probe(dst, stop)
    if abs(check["duration"]-meta["duration"]) > .35 or (check["width"],check["height"]) != (w,h):
        raise RuntimeError("Export did not preserve the video duration or requested size.")
    return check
