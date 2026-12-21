"""Private, full-length caption projects. The existing SuluCut session gate protects these routes."""
import concurrent.futures
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from fastapi import Body, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from . import config, ctx, instagram_engine as engine, instagram_scene as scene, jobs, load, roman

# A single worker limits concurrent Whisper models and FFmpeg processes on a 4 GB GPU.
_pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="instagram")
_lock = threading.RLock()
_active = {}
MAX_MB = min(config.MAX_UPLOAD_MB, int(config.env("SULUCUT_INSTAGRAM_MAX_MB", "2048")))
MAX_SECONDS = min(config.MAX_VIDEO_HOURS*3600, int(config.env("SULUCUT_INSTAGRAM_MAX_SECONDS", "1800")))
MAX_WALLPAPER_MB = scene.MAX_WALLPAPER_MB
MAX_QUEUE = max(1, int(config.env("SULUCUT_INSTAGRAM_QUEUE", "8")))
BUSY = {"queued", "processing", "exporting", "uploading"}


def count():
    with _lock:
        return len(_active)


def root():
    return config.user_dir(ctx.uid()) / "instagram"


def folder(pid):
    if not re.fullmatch(r"[a-f0-9]{32}", pid):
        raise HTTPException(404, "Project not found.")
    d = root()/pid
    if not (d/"project.json").is_file():
        raise HTTPException(404, "Project not found.")
    return d


def save(d, p):
    with _lock:
        f = d/"project.tmp"
        f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        os.replace(f, d/"project.json")
    ctx.bump()


def read(d):
    with _lock:
        p = json.loads((d/"project.json").read_text(encoding="utf-8"))
        if p["status"] in BUSY and (ctx.uid(), p["id"]) not in _active:
            p.update(status="interrupted", stage="Processing was interrupted. Retry to continue.", percent=None)
            save(d, p)
        return p


def project_list():
    result = []
    for f in sorted(root().glob("*/project.json")):
        try:
            p = read(f.parent)
            result.append({k:p.get(k) for k in ("id","name","status","created","stage")})
        except (OSError, ValueError, KeyError):
            continue
    return sorted(result, key=lambda p:p["created"], reverse=True)


def check_space(extra=0):
    if load.disk_full() or shutil.disk_usage(config.DATA_DIR).free < extra:
        raise HTTPException(507, "Not enough free disk space for this video.")
    used=0
    for file in config.user_dir(ctx.uid()).rglob("*"):
        try:
            if file.is_file():
                used+=file.stat().st_size
        except FileNotFoundError:
            pass
    if used + extra > config.MAX_USER_GB*1e9:
        raise HTTPException(507, "Your storage quota is full.")


def slots():
    own = sum(1 for uid,_ in _active if uid == ctx.uid())
    if len(_active) >= MAX_QUEUE or own + jobs.busy_count() >= config.MAX_ACTIVE_JOBS_PER_USER:
        raise HTTPException(429, "The processing queue is full. Try again after a project finishes.")


def preflight(size):
    with _lock:
        slots()
        check_space(max(0,size-8192))


def start(d, p, operation):
    key = (ctx.uid(), p["id"])
    with _lock:
        if key in _active:
            raise HTTPException(409, "This project is already processing.")
        slots()
        check_space()
        event = threading.Event()
        _active[key] = event
        p.update(status="queued", stage="Waiting in queue", percent=None, error="")
        save(d, p)

    def worker():
        try:
            def stop():
                if event.is_set():
                    return True
                if load.disk_full():
                    raise HTTPException(507,"Disk space ran low during processing.")
                return False
            def progress(stage, percent):
                p.update(stage=stage, percent=percent)
                save(d, p)
            engine.cancelled(stop)
            p["status"] = "processing" if operation in ("listen","prepare") else "exporting"
            src = d / ("source" + p["extension"])
            if operation in ("listen","prepare"):
                progress("Checking video", None)
                meta = engine.probe(src, stop)
                if meta["duration"] > MAX_SECONDS:
                    raise ValueError(f"Video exceeds the configured {MAX_SECONDS/60:g}-minute limit. It was not shortened.")
                p["meta"] = meta
                preview = d/"preview.mp4"
                if not preview.exists():
                    progress("Preparing browser preview", None)
                    tmp = d/"preview.part.mp4"
                    try:
                        engine.run(["ffmpeg","-y","-v","error","-protocol_whitelist","file,pipe","-format_whitelist",engine.FORMATS,"-i",str(src),
                                    "-map","0:v:0","-map","0:a:0?","-vf",
                                    "scale=540:960:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                                    "-c:v","libx264","-preset","veryfast","-crf","24","-pix_fmt","yuv420p",
                                    "-c:a","aac","-b:a","96k","-movflags","+faststart",str(tmp)], stop)
                        tmp.replace(preview)
                        check_space()
                    finally:
                        tmp.unlink(missing_ok=True)
                p["preview"] = True
                if not meta.get("audio",True):
                    p.update(status="ready",stage="Video has no audio track · edit captions manually",percent=100)
                    return
                progress("Preparing original audio", None)
                wav = d/"speech.wav"
                try:
                    region=p.pop("regen",None)
                    if region:
                        a,b=region
                        engine.run(["ffmpeg","-y","-v","error","-protocol_whitelist","file,pipe","-format_whitelist",engine.FORMATS,
                                    "-i",str(src),"-ss",str(a),"-t",str(b-a),"-map","0:a:0","-vn","-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)],stop)
                    else:
                        engine.extract_audio(src,wav,stop)
                    if not region:
                        p["waveform"] = engine.waveform(wav)
                    check_space()
                    if operation == "prepare":
                        p.update(status="ready",stage="Video ready · generate captions or edit manually",percent=100)
                        return
                    progress("Preparing speech model", None)
                    words, lang, dev, model = engine.transcribe(wav, p["mode"], p["language"],region[1]-region[0] if region else meta["duration"],
                               config.MODELS_DIR/"instagram-whisper",progress,stop)
                    if region and not words:
                        raise ValueError("No speech was found in the selected range. Your previous captions were kept.")
                    if region:
                        a,b=region
                        words=[w for w in p["words"] if w["e"]<=a or w["s"]>=b]+[dict(w,s=w["s"]+a,e=w["e"]+a,uncertain=True) for w in words]
                        words=engine.clean_words(words,meta["duration"])
                    p.update(words=words, detected=lang, device=dev, model=model, exported=False)
                finally:
                    wav.unlink(missing_ok=True)
                p.update(status="ready",stage="Review captions" if p["words"] else "No speech detected",percent=100)
            else:
                progress("Rendering complete video", None)
                tmp = d/"export.part.mp4"
                try:
                    if "scene" in p:
                        scene.render(src,tmp,p["meta"],p["words"],p["style"],p["ratio"],p["resolution"],p["fps"],p["scene"],d/"wallpaper.png",stop,lambda pct:progress("Rendering complete video",pct))
                    else:
                        engine.render_video(src,tmp,p["meta"],p["words"],p["style"],p["ratio"],p["resolution"],p["fps"],stop)
                    check_space()
                    tmp.replace(d/"export.mp4")
                finally:
                    tmp.unlink(missing_ok=True)
                p.update(status="ready",stage="Export ready",percent=100,exported=True)
        except InterruptedError:
            p.update(status="cancelled",stage="Cancelled. You can retry.",percent=None)
        except Exception as exc:
            # Error messages coming from libraries may contain internal paths. Keep the actual private log server-side.
            import logging
            logging.getLogger(__name__).exception("Instagram project failed")
            message = str(exc) if isinstance(exc, ValueError) or isinstance(exc, RuntimeError) and str(exc).startswith("Speech recognition failed.") else (
                str(exc.detail) if isinstance(exc, HTTPException) else "Processing failed. Check the video, model, disk space and FFmpeg, then retry.")
            p.update(status="error",stage="Processing failed",error=message[:250],percent=None)
        finally:
            with _lock:
                save(d,p)
                _active.pop(key,None)

    _pool.submit(ctx.bind(worker))


def register(app, verified, quota):
    @app.get("/api/instagram/font/{name}")
    def font(name:str):
        f=engine.FONT_DIR/name
        if name not in ("Poppins-ExtraBold.ttf","Poppins-Black.ttf","Anton-Regular.ttf","ArchivoBlack-Regular.ttf","BebasNeue-Regular.ttf","NotoSansGurmukhi-ExtraBold.ttf","NotoSansDevanagari-Bold.ttf","NotoSansArabic-ExtraBold.ttf"):
            raise HTTPException(404,"Font not found.")
        return FileResponse(f,media_type="font/ttf")

    @app.get("/api/instagram/presets")
    def get_presets():
        return {"presets":engine.presets(),"fonts":engine.FONTS,"max_mb":MAX_MB,"max_seconds":MAX_SECONDS}

    @app.get("/api/instagram/projects")
    def list_projects():
        return project_list()

    @app.post("/api/instagram/upload")
    def upload(file: UploadFile = File(...), mode: str = Form("balanced"), language: str = Form("auto"), transcribe_now: bool = Form(True)):
        verified()
        quota()
        if mode not in engine.MODES or language not in engine.LANGS:
            raise HTTPException(400,"Choose a valid language and accuracy mode.")
        name = Path((file.filename or "").replace("\\","/")).name
        ext = Path(name).suffix.lower()
        if ext not in engine.VIDEO_EXTS:
            raise HTTPException(400,"Choose an MP4, MOV, MKV or WebM video.")
        pid = uuid.uuid4().hex
        key = (ctx.uid(),pid)
        with _lock:
            slots()
            _active[key] = threading.Event()
        d = root()/pid
        try:
            d.mkdir(parents=True,exist_ok=False)
            size = 0
            check_space(file.size or 0)
            with (d/("source"+ext)).open("wb") as out:
                while chunk := file.file.read(1024*1024):
                    size += len(chunk)
                    if size > MAX_MB*1024*1024:
                        raise HTTPException(413,f"Video exceeds the {MAX_MB} MB limit.")
                    out.write(chunk)
            if not size:
                raise HTTPException(400,"The selected file is empty.")
            check_space()
            p = dict(id=pid,name=name[:180],extension=ext,created=time.time(),status="uploading",
                     mode=mode,language=language,words=[],style=engine.presets()[0],ratio="9:16",resolution=1080,
                     fps="30",percent=None,stage="Uploaded",preview=False,exported=False,waveform=[],scene=scene.default_scene())
            with _lock:
                _active.pop(key,None)
                start(d,p,"listen" if transcribe_now else "prepare")
            return p
        except Exception:
            shutil.rmtree(d,ignore_errors=True)
            raise
        finally:
            with _lock:
                # start() replaces the upload event with a queued worker event.
                if key in _active and not (d/"project.json").exists():
                    _active.pop(key,None)

    @app.get("/api/instagram/templates")
    def templates():
        rows=[]
        with _lock:
            for f in (root()/"templates").glob("*.json"):
                try:rows.append(json.loads(f.read_text(encoding="utf-8")))
                except (OSError,ValueError):continue
        return sorted(rows,key=lambda t:t["name"].casefold())

    def template_path(tid):
        if not isinstance(tid,str) or not re.fullmatch(r"[a-f0-9]{32}",tid):raise HTTPException(404,"Template not found.")
        return root()/"templates"/(tid+".json")

    @app.post("/api/instagram/templates")
    def save_template(body:dict=Body(...)):
        verified()
        with _lock:
            try:
                name=str(body.get("name","")).strip()[:100]
                if not name:raise ValueError("Name your template.")
                settings=scene.clean_scene(body.get("scene",scene.default_scene()))
                # Imported templates cannot reference someone else's media.
                if settings["background"]["kind"]=="image":settings["background"]["kind"]="solid"
                ratio=body.get("ratio","9:16");resolution=body.get("resolution",1080);fps=str(body.get("fps","30"))
                if ratio not in ("9:16","4:5","1:1","16:9","original","custom") or resolution not in (720,1080,1440,2160) or fps not in ("30","60","original"):raise ValueError("Invalid template export settings.")
                tid=body.get("id") or uuid.uuid4().hex
                f=template_path(tid)
                if body.get("id") and not f.exists():raise HTTPException(404,"Template not found.")
                f.parent.mkdir(parents=True,exist_ok=True)
                if not f.exists() and len(list(f.parent.glob("*.json")))>=100:raise ValueError("Save up to 100 templates.")
                data=dict(id=tid,name=name,scene=settings,style=engine.style(body.get("style",{})),ratio=ratio,resolution=resolution,fps=fps,version=1)
                check_space(256*1024)
                tmp=f.with_suffix(".tmp");tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8");tmp.replace(f);ctx.bump()
                return data
            except (TypeError,ValueError) as exc:raise HTTPException(400,str(exc)) from exc

    @app.delete("/api/instagram/templates/{tid}")
    def delete_template(tid:str):
        with _lock:
            f=template_path(tid)
            if not f.exists():raise HTTPException(404,"Template not found.")
            f.unlink();ctx.bump()
        return {"deleted":True}

    @app.post("/api/instagram/projects/{pid}/wallpaper")
    def set_wallpaper(pid:str,file:UploadFile=File(...)):
        verified();quota()
        with _lock:
            d=folder(pid);p=read(d)
            if p["status"] in BUSY:raise HTTPException(409,"Wait until processing finishes.")
            if not file.size or file.size>MAX_WALLPAPER_MB*1024*1024:raise HTTPException(413,"Choose an image up to 20 MB.")
            check_space(file.size)
            tmp=d/"wallpaper.part.png"
            try:
                scene.clean_wallpaper(file.file,tmp)
                check_space()
                tmp.replace(d/"wallpaper.png")
            except (OSError,ValueError,scene.Image.DecompressionBombError) as exc:raise HTTPException(400,"Choose a valid JPG, PNG or WebP wallpaper under 24 megapixels.") from exc
            finally:tmp.unlink(missing_ok=True)
            p["scene"]=scene.clean_scene(p.get("scene",scene.default_scene()))
            p["scene"]["background"]["kind"]="image"
            p.update(wallpaper=True,wallpaper_revision=time.time_ns(),exported=False)
            save(d,p);return p

    @app.get("/api/instagram/projects/{pid}/wallpaper.png")
    def get_wallpaper(pid:str):
        f=folder(pid)/"wallpaper.png"
        if not f.is_file():raise HTTPException(404,"No wallpaper.")
        return FileResponse(f,media_type="image/png",headers={"Cache-Control":"private, no-store"})

    @app.post("/api/instagram/projects/{pid}/duplicate")
    def duplicate(pid:str):
        verified();quota()
        with _lock:
            d=folder(pid);p=read(d)
            if p["status"] in BUSY:raise HTTPException(409,"Wait until processing finishes.")
            files=[f for f in (d/("source"+p["extension"]),d/"preview.mp4",d/"wallpaper.png") if f.is_file()]
            check_space(sum(f.stat().st_size for f in files))
            new=uuid.uuid4().hex;dest=root()/new;dest.mkdir()
            try:
                for f in files:shutil.copy2(f,dest/f.name)
                p.update(id=new,name=(p["name"]+" copy")[:180],created=time.time(),exported=False)
                save(dest,p)
            except Exception:
                shutil.rmtree(dest,ignore_errors=True);raise
            return p

    @app.get("/api/instagram/projects/{pid}")
    def get_project(pid:str):
        return read(folder(pid))

    @app.put("/api/instagram/projects/{pid}")
    def edit(pid:str, body:dict=Body(...)):
        with _lock:
            d=folder(pid)
            p=read(d)
            if p["status"] in BUSY or not p.get("meta"):
                raise HTTPException(409,"Wait for the video to finish processing.")
            try:
                p["words"]=engine.clean_words(body.get("words",p["words"]),p["meta"]["duration"])
                p["style"]=engine.style(body.get("style",p["style"]))
                if body.get("roman"):
                    # Reuse the installed transliteration routine only after a deliberate editor action.
                    p["words"]=[dict(w,w=roman.to_roman(w["w"])) for w in p["words"]]
                ratio=body.get("ratio",p["ratio"])
                resolution=body.get("resolution",p["resolution"])
                fps=str(body.get("fps",p["fps"]))
                if ratio not in ("9:16","4:5","1:1","16:9","original","custom") or resolution not in (720,1080,1440,2160) or fps not in ("30","60","original"):
                    raise ValueError("Invalid export settings.")
                if "scene" in body or ratio=="custom":
                    p["scene"]=scene.clean_scene(body.get("scene",p.get("scene",scene.default_scene())))
                    if p["scene"]["background"]["kind"]=="image" and not (d/"wallpaper.png").is_file():
                        p["scene"]["background"]["kind"]="solid"
                if "name" in body:
                    p["name"]=str(body["name"]).strip()[:180] or p["name"]
                p.update(ratio=ratio,resolution=resolution,fps=fps,exported=False)
                save(d,p)
                return p
            except (ValueError,TypeError) as exc:
                raise HTTPException(400,str(exc)) from exc

    @app.post("/api/instagram/projects/{pid}/transcribe")
    def retry(pid:str, body:dict=Body(default={})):
        verified()
        with _lock:
            d=folder(pid)
            p=read(d)
            mode=body.get("mode",p["mode"])
            lang=body.get("language",p["language"])
            if mode not in engine.MODES or lang not in engine.LANGS:
                raise HTTPException(400,"Invalid recognition settings.")
            p.update(mode=mode,language=lang)
            p.pop("regen",None)
            if "region" in body:
                region=body["region"]
                if not p.get("meta") or not isinstance(region,list) or len(region)!=2:
                    raise HTTPException(400,"Invalid selected range.")
                a=engine.number(region[0],0,p["meta"]["duration"],-1)
                b=engine.number(region[1],0,p["meta"]["duration"],-1)
                if a<0 or b-a<.1:
                    raise HTTPException(400,"Select a valid range.")
                p["regen"]=[a,b]
            start(d,p,"listen")
            return p

    @app.post("/api/instagram/projects/{pid}/export")
    def export(pid:str):
        verified()
        with _lock:
            d=folder(pid)
            p=read(d)
            if not p.get("meta") or not p.get("preview"):
                raise HTTPException(409,"Prepare the video first.")
            p["exported"]=False
            start(d,p,"export")
            return p

    @app.post("/api/instagram/projects/{pid}/cancel")
    def cancel(pid:str):
        folder(pid)
        with _lock:
            event=_active.get((ctx.uid(),pid))
            if event:
                event.set()
        return {"cancel_requested":bool(event)}

    @app.delete("/api/instagram/projects/{pid}")
    def delete(pid:str):
        with _lock:
            d=folder(pid)
            if (ctx.uid(),pid) in _active:
                raise HTTPException(409,"Cancel the job and wait before deleting it.")
            shutil.rmtree(d)
            ctx.bump()
        return {"deleted":True}

    @app.get("/api/instagram/projects/{pid}/video/{kind}")
    def video(pid:str,kind:str):
        d=folder(pid)
        p=read(d)
        if kind not in ("preview","export") or (kind=="export" and not p.get("exported")):
            raise HTTPException(404,"Video not ready.")
        f=d/(kind+".mp4")
        if not f.exists():
            raise HTTPException(404,"Video not ready.")
        return FileResponse(f,media_type="video/mp4",filename="SuluCut-Instagram.mp4" if kind=="export" else None,
                            headers={"Cache-Control":"private, no-store"})

    @app.get("/api/instagram/projects/{pid}/transcript/{fmt}")
    def download(pid:str,fmt:str):
        p=read(folder(pid))
        if fmt not in ("txt","vtt","srt"):
            raise HTTPException(404,"Unknown format.")
        return Response(engine.transcript(p["words"],fmt),media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition":f'attachment; filename="Instagram-captions.{fmt}"'})
