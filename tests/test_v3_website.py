"""Browser checks for the V3 website against a real, temporary FastAPI studio.

Run: pip install playwright; playwright install chromium; python tests/test_v3_website.py
Set SULUCUT_CHROMIUM to an installed Chromium binary if needed. No AI key is used.
The test creates two sample video records and real MP4/cover media using ffmpeg.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent


def run():
    with tempfile.TemporaryDirectory(prefix="sulucut-v3-web-") as folder:
        data = Path(folder)
        sample = data / "sample.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=24", "-f", "lavfi", "-i", "sine=f=440", "-t", "4", "-c:v", "libx264", "-threads", "2", "-c:a", "aac", str(sample)], check=True)
        user = data / "users" / "u_local"
        (user / "accounts").mkdir(parents=True)
        (user / "accounts/settings.json").write_text(json.dumps({"tour_done":True,"os_seen":True,"rated":True}))
        for jid, title, state, created in [("sample-ready", "Gaming highlights", "done", 2), ("sample-error", "Podcast recording", "error", 1)]:
            jobdir = user / "jobs" / jid
            jobdir.mkdir(parents=True)
            clips = []
            if state == "done":
                (jobdir / "clips").mkdir()
                shutil.copyfile(sample, jobdir / "clips/clip01.mp4")
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(sample), "-frames:v", "1", "-threads", "1", str(jobdir / "clips/clip01.jpg")], check=True)
                clips = [{"id":"clip01", "status":"done", "version":1, "title":"Winning moment", "hook":"Winning moment", "description":"A sample clip", "hashtags":[], "posts":{}, "start":0, "end":4, "score":79, "file":"clip01.mp4", "cover":"clip01.jpg", "drawn_words":[{"w":"hello", "s":0.2, "e":0.7}]}]
            (jobdir / "job.json").write_text(json.dumps({"id":jid, "kind":"video", "created":time.time()-1000+created, "title":title, "status":state, "stage":"Finished" if state == "done" else "Stopped", "progress":1 if state == "done" else 0.2, "source":{"type":"file", "name":title}, "duration":4, "clips":clips, "options":{"captions":True}, "error":None if state == "done" else "Sample failed video"}))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "SULUCUT_DATA":str(data), "SULUCUT_HOST":"127.0.0.1", "SULUCUT_PORT":str(port), "SULUCUT_PUBLIC_URL":base, "SULUCUT_ACCOUNTS":"0", "SULUCUT_PRIVATE":"0", "SULUCUT_FETCH_MODEL":"0", "SULUCUT_RELEASE_NOTICE":"0", "SULUCUT_UPDATE_CHECK":"0", "SULUCUT_AI_KEY":"", "SULUCUT_AI_KEY_FILE":"", "SULUCUT_AI_MODELS":"", "DATABASE_URL":""}
        log = data / "server.log"
        with log.open("w") as output:
            server = subprocess.Popen([sys.executable, "-m", "studio.server"], cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(base + "/healthz", timeout=1).close(); break
                except OSError:
                    if server.poll() is not None: raise RuntimeError(log.read_text())
                    time.sleep(0.5)
            else: raise RuntimeError("Test server did not start")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("SULUCUT_CHROMIUM") or None, args=["--no-sandbox"])
                for width in (390, 768, 1440):
                    ctx = browser.new_context(viewport={"width":width,"height":900}, reduced_motion="reduce")
                    # External fonts and streams are not needed for these tests.
                    ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                    ctx.add_init_script("try { if (location.origin === " + json.dumps(base) + ") localStorage.setItem('wn_seen','2026-12-20'); } catch {}")
                    page = ctx.new_page(); errors=[]; page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(base + "/app", wait_until="domcontentloaded")
                    # The existing first-use tour may start; close it without changing our media.
                    page.locator("#homeRecent .v3-project").first.wait_for(timeout=30000)
                    if page.locator("#tour").count(): page.keyboard.press("Escape")
                    expect(page.locator("#homeRecent .v3-project")).to_have_count(2)
                    expect(page.locator("#url")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    if os.getenv("SULUCUT_V3_SCREENSHOTS"):
                        page.screenshot(path=str(Path(os.environ["SULUCUT_V3_SCREENSHOTS"]) / f"home-{width}.png"))
                    # Recent video opens the actual library; filtering doesn't select hidden items.
                    page.get_by_role("button", name="Gaming highlights", exact=False).first.click()
                    expect(page.locator("#v3Count")).to_have_text("2 of 2 videos")
                    page.locator("#v3Search").fill("winning moment")
                    expect(page.locator("#jobs section[data-job]")).to_have_count(1)
                    expect(page.locator("#v3Count")).to_have_text("1 of 2 videos")
                    page.locator("#jobs [data-sel='j:sample-ready']").check()
                    page.locator("#selbar [data-act=selall]").click()
                    expect(page.locator("#selbar b")).to_have_text("1 selected")
                    page.locator("#v3Search").fill("not a real title")
                    expect(page.get_by_text("No videos match")).to_be_visible()
                    expect(page.locator("#selbar")).not_to_be_visible()
                    page.locator("[data-act=v3reset]").first.click()
                    page.locator("#v3Filter").select_option("error")
                    expect(page.locator("#jobs section[data-job]")).to_have_count(1)
                    expect(page.get_by_text("Podcast recording", exact=True)).to_be_visible()
                    page.locator("#v3Filter").select_option("all")
                    page.locator("#v3Sort").select_option("oldest")
                    expect(page.locator("#jobs section[data-job]").first).to_have_attribute("data-job", "sample-error")
                    page.locator("#v3Sort").select_option("newest")
                    expect(page.locator("#jobs section[data-job]").first).to_have_attribute("data-job", "sample-ready")
                    expect(page.locator("#jobs .shot img").first).to_be_visible()
                    assert ctx.request.get(base + "/media/sample-ready/clip01.mp4").ok
                    assert ctx.request.get(base + "/media/sample-ready/clip01.jpg").ok
                    if os.getenv("SULUCUT_V3_SCREENSHOTS"):
                        page.screenshot(path=str(Path(os.environ["SULUCUT_V3_SCREENSHOTS"]) / f"library-{width}.png"))
                    page.locator("#jobs [data-act=openclip].shot").first.click()
                    expect(page.locator("#clipdlg")).to_be_visible()
                    expect(page.locator("#stage video")).to_be_visible()
                    for _ in range(40):
                        if page.locator("#stage video").evaluate("(v) => v.readyState >= 1"): break
                        time.sleep(0.25)
                    else: raise AssertionError("Video metadata did not load")
                    expect(page.locator("#clipdlg #xp_f")).to_be_visible()
                    page.get_by_role("button", name="Edit words").click()
                    expect(page.locator("#capedit [data-cw=w]").first).to_have_value("hello")
                    url = base + "/api/jobs/sample-ready/clips/clip01/captions.srt"
                    response = ctx.request.get(url)
                    assert response.ok and "hello" in response.text()
                    if os.getenv("SULUCUT_V3_SCREENSHOTS"):
                        page.screenshot(path=str(Path(os.environ["SULUCUT_V3_SCREENSHOTS"]) / f"editor-{width}.png"))
                    page.locator("#clipdlg [data-act=closedlg]").click()
                    page.goto(base + "/app/settings/look", wait_until="domcontentloaded")
                    page.get_by_role("button", name="Classic violet").click()
                    expect(page.locator("html")).to_have_attribute("data-theme", "violet")
                    page.reload(wait_until="domcontentloaded")
                    expect(page.locator("html")).to_have_attribute("data-theme", "violet")
                    page.get_by_role("button", name="Silver (SuluCut V2)").click()
                    expect(page.locator("html")).to_have_attribute("data-theme", "silver")
                    if width <= 900:
                        page.locator("#menuBtn").click()
                        expect(page.locator("#menuBtn")).to_have_attribute("aria-expanded", "true")
                        assert page.evaluate("document.querySelector('#main').inert")
                        page.keyboard.press("Escape")
                        expect(page.locator("#menuBtn")).to_have_attribute("aria-expanded", "false")
                        page.locator("#mobileNav [data-v=overview]").click()
                        expect(page.locator("#homeRecent .v3-project")).to_have_count(2)
                    assert not errors, errors
                    print(f"PASS {width}px: dashboard, search, status, sorting, selection, real clip and captions, persistent themes and navigation", flush=True)
                    ctx.close()
                browser.close()
        finally:
            server.terminate()
            try: server.wait(timeout=15)
            except subprocess.TimeoutExpired: server.kill(); server.wait()


if __name__ == "__main__":
    run()
