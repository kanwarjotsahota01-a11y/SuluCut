"""V4 integration: real uploaded/encoded media, no AI credentials or fake export.

Run standalone; optional Chromium checks use SULUCUT_CHROMIUM or Playwright's browser.
The ASR path is separately covered by test_instagram_http.py using a real model.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio import instagram_engine as e, instagram_scene as scene


def run(*args):
    return subprocess.check_output(args,stderr=subprocess.PIPE)


def frame(path,t):
    return np.frombuffer(run("ffmpeg","-v","error","-ss",str(t),"-i",str(path),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"),np.uint8).reshape(1920,1080,3)


def main():
    with tempfile.TemporaryDirectory(prefix="sc-v4-test-") as tmp:
        d=Path(tmp);source=d/"source.mp4";wall=d/"wall.png"
        # Own synthetic four-second landscape video, timed tones and an original wallpaper.
        e.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","color=0x1555CC:s=320x180:r=30",
               "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-af","volume=0.8:enable='between(t,0.8,2.1)'",
               "-t","4","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)])
        Image.new("RGB",(400,600),(180,25,40)).save(wall)
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}"
        env={**os.environ,"SULUCUT_DATA":str(d/"data"),"SULUCUT_HOST":"127.0.0.1","SULUCUT_PORT":str(port),"SULUCUT_PUBLIC_URL":base,"SULUCUT_ACCOUNTS":"1","SULUCUT_VERIFY_EMAIL":"0","SULUCUT_PRIVATE":"0","SULUCUT_FETCH_MODEL":"0","SULUCUT_UPDATE_CHECK":"0","DATABASE_URL":""}
        with (d/"server.log").open("w") as log:server=subprocess.Popen([sys.executable,"-m","studio.server"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            def client():return httpx.Client(base_url=base,trust_env=False,timeout=60,headers={"Origin":base})
            with client() as guest,client() as a,client() as b:
                for _ in range(100):
                    try:
                        if guest.get("/healthz").is_success:break
                    except httpx.HTTPError:pass
                    if server.poll() is not None:raise RuntimeError((d/"server.log").read_text())
                    time.sleep(.2)
                else:raise RuntimeError("Server did not start")
                prefix="/api/instagram"
                assert guest.get(prefix+"/templates").status_code==401
                for i,c in enumerate((a,b)):
                    cred={"email":f"v4-test-{i}@example.com","password":"private-test-only-123","name":"Test"}
                    assert c.post("/api/auth/signup",json=cred).is_success
                    assert c.post("/api/auth/login",json=cred).is_success
                assert a.get("/app/instagram-captions").is_success
                def upload():
                    r=a.post(prefix+"/upload",files={"file":("source.mp4",source.read_bytes(),"video/mp4")},data={"transcribe_now":"false"});assert r.is_success,r.text
                    return prefix+"/projects/"+r.json()["id"]
                def wait(p):
                    for _ in range(200):
                        x=a.get(p).json()
                        if x["status"] not in ("processing","queued","uploading","exporting"):
                            assert x["status"]=="ready",x
                            return x
                        time.sleep(.2)
                    raise RuntimeError("Job did not finish")
                p=upload();proj=wait(p)
                assert proj["meta"]["audio"] and abs(proj["meta"]["duration"]-4)<.1
                assert b.get(p).status_code==404 and b.get(p+"/wallpaper.png").status_code==404
                bad=a.post(p+"/wallpaper",files={"file":("bad.jpg",b"not an image","image/jpeg")});assert bad.status_code==400,bad.text
                r=a.post(p+"/wallpaper",files={"file":("wall.png",wall.read_bytes(),"image/png")});assert r.is_success,r.text
                proj=r.json();s=proj["scene"];s["video"].update(x=50,y=32,w=80,h=38,fit="fit");s["caption"].update(w=90,h=20)
                s["texts"]=[{"id":"text-head","name":"Headline","text":"PUNJAB","x":50,"y":10,"w":80,"h":12,"size":100},
                            {"id":"text-creator","name":"Creator name","text":"@kanwar.edit","x":50,"y":90,"w":80,"h":10,"size":70}]
                s["order"] += ["text-head","text-creator"]
                st=e.presets()[7];st.update(x=50,y=68,size=78,per=1)
                words=[dict(w=w,s=i,e=i+.98,p=.99) for i,w in enumerate(("ਪੰਜਾਬੀ","हिन्दी","سلام","English"))]
                body=dict(name="Four-script reel",scene=s,style=st,words=words,ratio="9:16",resolution=1080,fps="30")
                r=a.put(p,json=body);assert r.is_success,r.text
                proj=a.get(p).json();assert proj["name"]==body["name"] and proj["scene"]["video"]["y"]==32 and len(proj["words"])==4
                assert not b.get(p+"/wallpaper.png").is_success
                template=a.post(prefix+"/templates",json={**body,"name":"Reusable podcast","source":"private.mp4","wallpaper":"PRIVATE"});assert template.is_success,template.text
                tp=template.json();assert "words" not in tp and "source" not in tp and "wallpaper" not in tp and tp["scene"]["background"]["kind"]=="solid"
                assert not b.get(prefix+"/templates").json() and b.delete(prefix+"/templates/"+tp["id"]).status_code==404
                second=upload();other=wait(second);assert a.put(second,json=tp).is_success;assert a.get(second).json()["scene"]["texts"][0]["text"]=="PUNJAB"
                dup=a.post(p+"/duplicate",json={});assert dup.is_success,dup.text
                assert a.get(prefix+"/projects/"+dup.json()["id"]+"/wallpaper.png").is_success
                assert a.post(p+"/export",json={}).is_success;proj=wait(p);assert proj["exported"]
                out=d/"reel.mp4";out.write_bytes(a.get(p+"/video/export").content)
                streams=json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out)))
                video=next(s for s in streams["streams"] if s["codec_type"]=="video");audio=next(s for s in streams["streams"] if s["codec_type"]=="audio")
                assert (video["width"],video["height"],video["codec_name"],audio["codec_name"])==(1080,1920,"h264","aac")
                assert abs(float(streams["format"]["duration"])-4)<.1
                pixels=frame(out,.5);assert pixels[1000,20,0]>140 and pixels[1000,20,2]<90,"Wallpaper not rendered"
                assert pixels[614,540,2]>140 and pixels[614,540,0]<80,"Video is not positioned correctly"
                # Headline, creator and all four caption scripts produce real near-white pixels in their expected boxes.
                for y in (192,1728):assert np.count_nonzero(np.min(pixels[y-100:y+100],axis=2)>210)>100
                for i in range(4):
                    f=frame(out,i+.5);assert np.count_nonzero(np.min(f[1180:1440],axis=2)>180)>100,f"Caption {i} missing"
                # Audio lengths and signal envelope are preserved to within one frame.
                def samples(path):return np.frombuffer(run("ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-f","f32le","-ac","1","-ar","8000","pipe:1"),dtype=np.float32)
                x,y=samples(source),samples(out);assert abs(len(x)-len(y))<800
                # Compare 20 ms RMS envelopes rather than AAC codec phase.
                n=min(len(x),len(y))//160*160;xx=np.sqrt(np.mean(x[:n].reshape(-1,160)**2,axis=1));yy=np.sqrt(np.mean(y[:n].reshape(-1,160)**2,axis=1));assert np.mean(np.abs(xx-yy))<.025
                assert b.get(p+"/video/export").status_code==404
                print("V4 real HTTP: private assets, templates, duplicate, four rendered scripts, wallpaper, positions, duration, H.264/AAC and audio verified.",flush=True)
                # Optional real browser test: transformed positions and editable controls, desktop and phone widths.
                if os.environ.get("SULUCUT_IG_BROWSER_TEST")=="1":
                    from playwright.sync_api import sync_playwright,expect
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=os.environ.get("SULUCUT_CHROMIUM") or None,args=["--no-sandbox","--disable-dev-shm-usage"])
                        for width in (390,1440):
                            ctx=browser.new_context(viewport={"width":width,"height":900});ctx.add_cookies([{"name":c.name,"value":c.value,"url":base} for c in a.cookies.jar]);page=ctx.new_page();errors=[];page.on("pageerror",lambda exc:errors.append(str(exc)))
                            page.goto(base+"/app/instagram-captions");page.locator("#projects .project").filter(has_text="Four-script reel").last.click();expect(page.locator("#layerTools")).to_be_visible(timeout=15000)
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            expect(page.locator("#wallpaper")).to_be_visible();box=page.locator("#canvasStage").bounding_box();vid=page.locator("#video").bounding_box();assert abs((vid['y']+vid['height']/2-box['y'])/box['height']-.32)<.04
                            page.locator("#moveCaption").uncheck();page.locator("#guides").uncheck()
                            # When the browser has an H.264 decoder, compare the actual preview to the encoded frame.
                            has_decoder=page.locator("#video").evaluate("v=>Boolean(v.canPlayType('video/mp4; codecs=\"avc1.640028, mp4a.40.2\"'))")
                            if has_decoder:
                                page.wait_for_function("()=>document.querySelector('#video').readyState >= 2",timeout=15000)
                                page.locator("#video").evaluate("v=>v.currentTime=0.5");page.wait_for_function("()=>!document.querySelector('#video').seeking",timeout=15000)
                                snap=page.locator("#canvasStage").screenshot();import io
                                preview=np.array(Image.open(io.BytesIO(snap)).convert("RGB"));ph,pw=preview.shape[:2]
                                assert np.max(np.abs(preview[int(ph*.52),int(pw*.02)].astype(int)-pixels[998,21].astype(int)))<30
                                assert np.max(np.abs(preview[int(ph*.32),int(pw*.50)].astype(int)-pixels[614,540].astype(int)))<40
                                print(f"Preview/encoded color and placement match at {width}px",flush=True)
                            else:print("SKIP video pixel comparison: Chromium lacks H.264/AAC decoder",flush=True)
                            expect(page.locator("#v5Timeline")).to_be_visible()
                            page.locator("#v5Target").select_option("word:0")
                            page.locator("#v5Start").fill("0.1")
                            page.locator("#v5End").fill("0.8")
                            page.locator("#v5Apply").click()
                            page.locator("#save").click()
                            expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            saved=a.get(p).json()
                            assert saved["words"][0]["s"]==.1 and saved["words"][0]["e"]==.8
                            page.locator("#v5Target").select_option("text-head")
                            page.locator("#v5Start").fill("0.2")
                            page.locator("#v5End").fill("3.5")
                            page.locator("#v5Apply").click()
                            page.locator("#save").click()
                            expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            assert a.get(p).json()["scene"]["texts"][0]["end"]==3.5
                            page.locator("#undo").click()
                            page.locator("#save").click()
                            expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            page.locator("#redo").click()
                            page.locator("#save").click()
                            expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            assert a.get(p).json()["scene"]["texts"][0]["end"]==3.5
                            page.locator("#addHeadline").click();expect(page.locator("#properties textarea")).to_be_visible();page.locator("#properties textarea").fill("Testing headline");page.locator("#properties textarea").press("Tab");page.locator("#save").click();expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            assert not errors,errors;ctx.close();print(f"Browser canvas verified at {width}px",flush=True)
                        browser.close()
                else:print("SKIP native browser check: set SULUCUT_IG_BROWSER_TEST=1 with Chromium installed.",flush=True)
                assert a.delete(prefix+"/templates/"+tp["id"]).is_success
        finally:
            server.terminate()
            try:server.wait(10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
            if server.returncode not in (0,-15):print((d/"server.log").read_text()[-4000:])


if __name__=="__main__":main()
