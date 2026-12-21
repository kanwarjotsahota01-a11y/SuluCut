"""Real HTTP and browser integration; uses a local multilingual base-model cache, no external services."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT=Path(__file__).resolve().parents[1]


def main():
    cache=os.environ.get("SULUCUT_IG_TEST_MODEL_CACHE")
    if not cache:
        print("SKIP: SULUCUT_IG_TEST_MODEL_CACHE is required for actual speech recognition.")
        return
    with tempfile.TemporaryDirectory(prefix="sc-ig-http-") as tmp:
        d=Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}"
        data=d/"data"; models=data/"models";models.mkdir(parents=True)
        import shutil
        shutil.copytree(cache,models/"instagram-whisper")
        src=d/"speaking.mov"
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","color=c=0x303030:s=360x640:r=30",
                        "-f","lavfi","-i","flite=text='Hello everyone. This is my Instagram caption test.':voice=slt",
                        "-shortest","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(src)],check=True)
        env={**os.environ,"SULUCUT_DATA":str(data),"SULUCUT_MODELS":str(models),"SULUCUT_HOST":"127.0.0.1",
             "SULUCUT_PORT":str(port),"SULUCUT_PUBLIC_URL":base,"SULUCUT_ACCOUNTS":"1","SULUCUT_VERIFY_EMAIL":"0",
             "SULUCUT_PRIVATE":"0","SULUCUT_FETCH_MODEL":"0","SULUCUT_UPDATE_CHECK":"0","SULUCUT_INSTAGRAM_OFFLINE":"1",
             "SULUCUT_RELEASE_NOTICE":"0","SULUCUT_AI_KEY":"","SULUCUT_AI_MODELS":"","DATABASE_URL":""}
        with (d/"server.log").open("w") as log:
            server=subprocess.Popen([sys.executable,"-m","studio.server"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        def client():return httpx.Client(base_url=base,trust_env=False,timeout=45,headers={"Origin":base})
        try:
            with client() as guest, client() as a, client() as b:
                for _ in range(100):
                    try:
                        if guest.get("/healthz").is_success:break
                    except httpx.HTTPError:pass
                    if server.poll() is not None:raise RuntimeError((d/"server.log").read_text())
                    time.sleep(.2)
                else:raise RuntimeError("Server unavailable")
                prefix="/api/instagram"
                assert guest.get(prefix+"/projects").status_code==401
                for n,c in enumerate((a,b)):
                    r=c.post("/api/auth/signup",json={"email":f"tester{n}@example.com","password":"test-very-private-123","name":f"Tester {n}"})
                    assert r.is_success,r.text
                    r=c.post("/api/auth/login",json={"email":f"tester{n}@example.com","password":"test-very-private-123"})
                    assert r.is_success,r.text
                assert a.get(prefix+"/presets").is_success
                assert len(a.get(prefix+"/presets").json()["presets"])==30
                with src.open("rb") as f:
                    r=a.post(prefix+"/upload",files={"file":("speaking.mov",f,"video/quicktime")},data={"mode":"fast","language":"auto"})
                assert r.is_success,r.text
                project=r.json(); p=prefix+"/projects/"+project["id"]
                assert b.get(p).status_code==404 and b.get(p+"/video/preview").status_code==404 and b.get(prefix+"/projects").json()==[]
                assert a.put(p,json={},headers={"Origin":"https://evil.example"}).status_code==403
                def wait():
                    for _ in range(180):
                        result=a.get(p).json()
                        if result["status"] not in ("processing","queued","exporting","uploading"):
                            assert result["status"]=="ready",result
                            return result
                        time.sleep(.4)
                    raise RuntimeError("Job did not finish")
                project=wait()
                assert project["detected"]=="en" and "Instagram" in " ".join(w["w"] for w in project["words"])
                print("Real authenticated MOV upload, offline transcription, private projects and cross-site rejection passed.",flush=True)
                # Browser checks use a real signed-in session and real video.
                try:
                    if os.environ.get("SULUCUT_IG_BROWSER_TEST")!="1":
                        raise ImportError("Browser test not requested")
                    from playwright.sync_api import sync_playwright,expect
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=os.environ.get("SULUCUT_CHROMIUM") or None,args=["--no-sandbox"])
                        for width in (390,1440):
                            ctx=browser.new_context(viewport={"width":width,"height":900})
                            ctx.add_cookies([{"name":c.name,"value":c.value,"url":base} for c in a.cookies.jar])
                            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base) else r.abort())
                            page=ctx.new_page(); errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                            page.goto(base+"/app/instagram",wait_until="domcontentloaded")
                            page.locator("#projects .project").first.click()
                            expect(page.locator("#editor")).to_be_visible(timeout=30000)
                            expect(page.locator("#styles button")).to_have_count(30)
                            expect(page.locator("#wordList input[type=text]").first).to_be_visible()
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            page.locator("#wordList input[type=text]").first.fill("Hello")
                            page.locator("#wordList input[type=text]").first.press("Tab")
                            page.locator("#styles button").nth(4).click()
                            page.locator("#save").click()
                            expect(page.locator("#saved")).to_have_text("Saved",timeout=10000)
                            page.locator("#video").evaluate("(v) => v.currentTime=0.2")
                            page.wait_for_timeout(500)
                            assert not errors,errors
                            ctx.close();print(f"Browser editor passed at {width}px",flush=True)
                        browser.close()
                except ImportError:
                    print("SKIP Chromium: set SULUCUT_IG_BROWSER_TEST=1 with Playwright and Chromium installed.",flush=True)
                project=a.get(p).json()
                r=a.put(p,json={"words":project["words"],"style":project["style"],"ratio":"9:16","resolution":1080,"fps":"30"})
                assert r.is_success,r.text
                assert a.post(p+"/export",json={}).is_success
                project=wait()
                assert project["exported"]
                mp4=a.get(p+"/video/export");assert mp4.is_success and len(mp4.content)>1000
                out=d/"export.mp4";out.write_bytes(mp4.content)
                meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(out)]))
                v=next(s for s in meta["streams"] if s["codec_type"]=="video")
                au=next(s for s in meta["streams"] if s["codec_type"]=="audio")
                assert (v["width"],v["height"],v["codec_name"],au["codec_name"])==(1080,1920,"h264","aac")
                assert abs(float(meta["format"]["duration"])-project["meta"]["duration"])<.35
                assert "Hello" in a.get(p+"/transcript/srt").text and a.get(p+"/transcript/vtt").text.startswith("WEBVTT")
                assert b.get(p+"/video/export").status_code==404
                assert a.delete(p).is_success and a.get(p).status_code==404
                print("Edited project, full 1080x1920 H.264/AAC export, duration, subtitle download and deletion passed.",flush=True)
        finally:
            server.terminate()
            try: server.wait(10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
            if server.returncode not in (0,-15):
                print((d/"server.log").read_text()[-2000:])


if __name__=="__main__":main()
