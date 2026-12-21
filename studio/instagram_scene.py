"""Validated, versioned Reels layout. Coordinates are percentages of the output canvas.

This module is independent of the YouTube/live renderers. No client paths or
FFmpeg syntax are accepted. Old Instagram projects still use the old renderer
until a scene is saved.
"""
import math
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from . import instagram_engine as e

MAX_WALLPAPER_MB = 20
MAX_WALLPAPER_PIXELS = 24_000_000
MAX_TEXT = 12


def default_scene():
    return {"version": 1, "background": {"color":"000000", "color2":"000000", "kind":"solid", "fit":"fill",
            "x":50,"y":50,"w":100,"h":100,"blur":0,"brightness":100,"opacity":100,"darken":0},
            "video": {"x":50,"y":50,"w":100,"h":100,"rotation":0,"opacity":100,"fit":"fit","border":0,"border_color":"FFFFFF","visible":True,"locked":False,"name":"Original video"},
            "caption": {"w":84,"h":30,"rotation":0,"visible":True,"locked":False,"name":"Captions"},
            "texts": [], "order":["video","caption"], "custom_width":1080,"custom_height":1920}


def clean_scene(value):
    if not isinstance(value,dict):
        raise ValueError("Invalid scene.")
    out=default_scene()
    def options(raw, base, nums, choices, colors, flags=()):
        if not isinstance(raw,dict): raise ValueError("Invalid layer.")
        for k,lo,hi in nums:
            base[k]=e.number(raw.get(k),lo,hi,base[k])
        for k,valid in choices:
            if raw.get(k) in valid: base[k]=raw[k]
        for k in colors: base[k]=e.color(raw.get(k),base[k])
        for k in flags:
            if isinstance(raw.get(k),bool): base[k]=raw[k]
        if "name" in base: base["name"]=str(raw.get("name",base["name"]))[:60] or base["name"]
        return base
    geom=[("x",0,100),("y",0,100),("w",1,200),("h",1,200)]
    transform=geom+[("rotation",-180,180),("opacity",0,100)]
    out["background"]=options(value.get("background",{}),out["background"],geom+[("blur",0,40),("brightness",10,200),("opacity",0,100),("darken",0,100)],
                              [("kind",("solid","gradient","image")),("fit",("fit","fill","stretch"))],["color","color2"])
    out["video"]=options(value.get("video",{}),out["video"],transform+[("border",0,30)],[("fit",("fit","fill","stretch"))],["border_color"],("visible","locked"))
    out["caption"]=options(value.get("caption",{}),out["caption"],[("w",1,100),("h",1,100),("rotation",-180,180)],[],[],("visible","locked"))
    texts=value.get("texts",[])
    if not isinstance(texts,list) or len(texts)>MAX_TEXT: raise ValueError(f"Add at most {MAX_TEXT} text layers.")
    ids={"video","caption"}
    for raw in texts:
        if not isinstance(raw,dict): raise ValueError("Invalid text layer.")
        tid=raw.get("id")
        if not isinstance(tid,str) or not re.fullmatch(r"text-[a-zA-Z0-9_-]{1,40}",tid) or tid in ids: raise ValueError("Invalid text layer ID.")
        ids.add(tid)
        base={"id":tid,"name":"Text","text":"Headline","x":50,"y":12,"w":88,"h":16,"rotation":0,"opacity":100,"size":62,"font":e.FONTS[0],"color":"FFFFFF","outline_color":"101010","outline":3,"shadow":False,"background":False,"bg_color":"101010","align":"center","start":0,"end":0,"animation":"none","visible":True,"locked":False}
        base=options(raw,base,transform+[("size",12,200),("outline",0,12),("start",0,86400),("end",0,86400)],[("font",e.FONTS),("align",("left","center","right")),("animation",("none","fade"))],["color","outline_color","bg_color"],("shadow","background","visible","locked"))
        base["text"]=str(raw.get("text",base["text"]))[:500].replace("\r","")
        out["texts"].append(base)
    order=value.get("order",[])
    if not isinstance(order,list): raise ValueError("Invalid layer order.")
    out["order"]=[]
    for item in order+["video","caption"]+[t["id"] for t in out["texts"]]:
        if isinstance(item,str) and item in ids and item not in out["order"]: out["order"].append(item)
    for dim in ("custom_width","custom_height"):
        out[dim]=2*round(e.number(value.get(dim), 320,3840,out[dim])/2)
    if out["custom_width"]*out["custom_height"]>3840*2160: raise ValueError("Custom canvas is too large (maximum 8.3 million pixels).")
    return out


def canvas_size(meta, ratio, resolution, scene):
    if ratio=="custom": return scene["custom_width"],scene["custom_height"]
    return e.dimensions(meta,ratio,resolution)


def clean_wallpaper(src, dst):
    """Decode, check limits and rewrite only pixels (discard EXIF and other metadata)."""
    with Image.open(src) as im:
        if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>MAX_WALLPAPER_PIXELS:
            raise ValueError("Choose a JPG, PNG or WebP image under 24 megapixels.")
        im=ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((3840,3840),Image.Resampling.LANCZOS)
        im.save(dst,format="PNG")


def wallpaper(path, settings, width, height):
    b=settings
    canvas=Image.new("RGBA",(width,height),"#"+b["color"])
    if b["kind"]=="gradient":
        a=tuple(bytes.fromhex(b["color"])); z=tuple(bytes.fromhex(b["color2"]))
        line=Image.new("RGB",(1,height));line.putdata([tuple(round(x+(y-x)*i/max(1,height-1)) for x,y in zip(a,z)) for i in range(height)])
        canvas=line.resize((width,height)).convert("RGBA")
    if b["kind"]=="image" and path.is_file():
        with Image.open(path) as source:
            pic=source.convert("RGBA")
        w,h=max(1,round(b["w"]*width/100)),max(1,round(b["h"]*height/100))
        if b["fit"]=="stretch":pic=pic.resize((w,h),Image.Resampling.LANCZOS)
        elif b["fit"]=="fill":pic=ImageOps.fit(pic,(w,h),Image.Resampling.LANCZOS)
        else:pic=ImageOps.contain(pic,(w,h),Image.Resampling.LANCZOS)
        pic=ImageEnhance.Brightness(pic).enhance(b["brightness"]/100)
        if b["blur"]:pic=pic.filter(ImageFilter.GaussianBlur(b["blur"]*min(width,height)/1080))
        pic.putalpha(pic.getchannel("A").point(lambda p:round(p*b["opacity"]/100)))
        canvas.alpha_composite(pic,(round(b["x"]*width/100-pic.width/2),round(b["y"]*height/100-pic.height/2)))
    if b["darken"]:canvas=Image.alpha_composite(canvas,Image.new("RGBA",canvas.size,(0,0,0,round(255*b["darken"]/100))))
    return canvas.convert("RGB")


def text_ass(t, width, height, duration):
    # An ASS event is drawn at the same normalized position as the DOM preview.
    size=t["size"]*min(width,height)/1080; outline=t["outline"]*min(width,height)/1080
    alpha=f"{round(255*(1-t['opacity']/100)):02X}"
    align={"left":4,"center":5,"right":6}[t["align"]]
    cx=t["x"]*width/100; cy=t["y"]*height/100; bw=t["w"]*width/100; bh=t["h"]*height/100
    x=cx+({"left":-1,"center":0,"right":1}[t["align"]])*bw/2
    # Match preview overflow clipping and handle script-specific shaping through libass.
    clip=f"\\clip({round(cx-bw/2)},{round(cy-bh/2)},{round(cx+bw/2)},{round(cy+bh/2)})"
    header=e.build_ass([],e.presets()[0],width,height).split("[V4+ Styles]")[0]
    header+="[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
    font=e.font_for(t["text"],t["font"])
    header+=f"Style: Text,{font},{size},&H{alpha}{e.ass_color(t['color'])},&H{alpha}{e.ass_color(t['color'])},&H{alpha}{e.ass_color(t['outline_color'])},&H{alpha}{e.ass_color(t['bg_color'])},-1,0,0,0,100,100,0,0,{3 if t['background'] else 1},{outline},{3 if t['shadow'] else 0},{align},0,0,0,1\n"
    header+="\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    start=min(duration,t["start"]); end=min(duration,t["end"] or duration)
    if end<=start or not t["text"].strip(): return header
    # Strip control characters; literal braces and backslashes cannot introduce ASS tags.
    text=e.safe_text("".join(c for c in t["text"] if c=="\n" or ord(c)>=32)).replace("\n",r"\N")
    tags=f"\\pos({round(x)},{round(cy)})\\frz{-t['rotation']:.2f}\\q2"+clip
    if t["animation"]=="fade":tags+=r"\fad(200,200)"
    return header+f"Dialogue: 0,{e.ass_time(start)},{e.ass_time(end)},Text,,0,0,0,,{{{tags}}}{text}\n"


def render(src,dst,meta,words,style,ratio,resolution,fps,scene,wallpaper_path,stop,progress=None):
    scene=clean_scene(scene);w,h=canvas_size(meta,ratio,resolution,scene)
    v=scene["video"]
    with tempfile.TemporaryDirectory(prefix="sc-ig-scene-") as temp:
        work=Path(temp);shutil.copytree(e.FONT_DIR,work/"fonts")
        wallpaper(wallpaper_path,scene["background"],w,h).save(work/"wall.png")
        # The source is the timeline clock; a static PNG is held for its entire duration.
        graph=["[0:v:0]split=2[clock][original]" if v["visible"] else "[0:v:0]null[clock]",
               f"[clock]scale={w}:{h},setsar=1[blank]", "[blank][1:v:0]overlay=0:0:repeatlast=1[base]"]
        current="base"
        for idx,layer in enumerate(scene["order"]):
            nxt=f"layer{idx}"
            if layer=="video":
                if not v["visible"]:continue
                vw=max(2,2*round(w*v["w"]/200));vh=max(2,2*round(h*v["h"]/200))
                if v["fit"]=="fill":filt=f"scale={vw}:{vh}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={vw}:{vh},format=rgba"
                elif v["fit"]=="fit":filt=f"scale={vw}:{vh}:force_original_aspect_ratio=decrease:force_divisible_by=2,format=rgba,pad={vw}:{vh}:(ow-iw)/2:(oh-ih)/2:color=black@0"
                else:filt=f"scale={vw}:{vh},format=rgba"
                if v["border"]:filt+=f",drawbox=x=0:y=0:w=iw:h=ih:t={max(1,round(v['border']*min(w,h)/1080))}:color=0x{v['border_color']}"
                angle=math.radians(v["rotation"])
                if angle:filt+=f",rotate={angle:.9f}:ow=rotw({angle:.9f}):oh=roth({angle:.9f}):c=none"
                filt+=f",colorchannelmixer=aa={v['opacity']/100:.4f},setsar=1"
                graph.append(f"[original]{filt}[videoLayer]")
                graph.append(f"[{current}][videoLayer]overlay=x={v['x']*w/100:.3f}-overlay_w/2:y={v['y']*h/100:.3f}-overlay_h/2:format=auto[{nxt}]")
            else:
                if layer=="caption":
                    if not scene["caption"]["visible"]:continue
                    ass=e.build_ass(words,style,w,h,scene["caption"])
                else:
                    t=next(t for t in scene["texts"] if t["id"]==layer)
                    if not t["visible"]:continue
                    ass=text_ass(t,w,h,meta["duration"])
                filename=f"layer{idx}.ass";(work/filename).write_text(ass,encoding="utf-8")
                graph.append(f"[{current}]ass={filename}:fontsdir=fonts:shaping=complex[{nxt}]")
            current=nxt
        graph.append(f"[{current}]format=yuv420p"+(f",fps={int(fps)}" if fps!="original" else "")+"[out]")
        cmd=["ffmpeg","-y","-v","error","-protocol_whitelist","file,pipe","-format_whitelist",e.FORMATS,"-i",str(src.resolve()),"-i",str(work/"wall.png"),
             "-filter_complex_threads","2","-filter_complex",";".join(graph),"-map","[out]","-map","0:a:0?", "-c:v","libx264","-threads","4","-preset","fast","-crf","18","-c:a","aac","-b:a","192k","-movflags","+faststart"]
        e.run(cmd+[str(dst.resolve())],stop,cwd=work,progress=progress,duration=meta["duration"])
    check=e.probe(dst,stop)
    if abs(check["duration"]-meta["duration"])>.35 or (check["width"],check["height"])!=(w,h):raise RuntimeError("Export did not preserve the complete video or requested size.")
    return check
