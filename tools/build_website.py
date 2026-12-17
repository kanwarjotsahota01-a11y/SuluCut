"""Make the public website (the `website` folder) from the app's own landing page.

    python tools/build_website.py

The website only shows SuluCut and how to get it: it can be hosted anywhere that serves plain files, such as Vercel
(vercel.json points there). Making clips needs the app itself, so every "sign up" becomes "download". Run this again
after changing web/landing.html, then commit the website folder."""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, OUT = ROOT / "web", ROOT / "website"
REPO = "https://github.com/kanwarjotsahota01-a11y/SuluCut"
ZIP = REPO + "/archive/refs/heads/main.zip"
IMAGE = "https://raw.githubusercontent.com/kanwarjotsahota01-a11y/SuluCut/main/docs/social-preview.png"
BRAND = ["favicon.svg", "logo-light.svg", "demo-bounce.mp4", "demo-bounce.jpg", "demo-hype.mp4", "demo-hype.jpg", "demo-clean.mp4", "demo-clean.jpg"]


def swap(text: str, old: str, new: str, regex: bool = False, count: int = 1) -> str:
    """Replace, and stop if the landing page no longer holds what is being replaced."""
    got, n = re.subn(old if regex else re.escape(old), lambda _m: new, text, flags=re.S)
    if n != count:
        raise SystemExit(f"Expected {count} of this in web/landing.html, found {n}: {old[:80]}")
    return got


CSS = """
/* ---------- the website's own parts */
.cta2{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}
.cta2 .btn{height:56px;padding:0 26px;border-radius:999px;font-size:16px}
.get{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:32px}
.get .cell{gap:14px}
.get ol{margin:0;padding-left:20px;color:var(--dim);font-size:15px;display:flex;flex-direction:column;gap:12px}
.get ol b{color:var(--ink);font-weight:600}
.code{display:flex;align-items:stretch;margin-top:8px;background:var(--frame);border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.code pre{flex:1;min-width:0;margin:0;padding:14px;font:13px/1.7 ui-monospace,Consolas,monospace;color:var(--text);overflow-x:auto}
.code button{flex:none;width:72px;border:0;border-left:1px solid var(--line);background:var(--muted);color:var(--text);font:600 13px/1 inherit;font-family:inherit;cursor:pointer;transition:background-color .15s ease}
.code button:hover{background:var(--solid)}
.shot{display:block;width:100%;height:auto;border-radius:var(--r-lg);border:1px solid var(--line);margin-top:32px}
header.nav nav a,header.nav .signin{white-space:nowrap}
@media (max-width:1120px){header.nav .wrap{gap:12px}header.nav nav{gap:0;font-size:14px}header.nav nav a{padding:8px 9px}}
@media (max-width:960px){.get{grid-template-columns:1fr}}
@media (max-width:560px){.cta2 .btn{width:100%}}
</style>"""


def code(text: str) -> str:
    return f'<div class="code"><pre>{text}</pre><button type="button" data-copy>Copy</button></div>'


GET = f"""<section id="get" style="padding-top:0"><div class="wrap">
  <p class="kicker reveal">Get SuluCut</p>
  <h2 class="reveal">Install it once, <span>then just paste links.</span></h2>
  <p class="sub reveal">SuluCut runs on your own computer, so your videos stay with you. You need an AI key, or a free model on your own machine.</p>
  <div class="get">
    <div class="cell reveal"><div><h3>Windows</h3></div><ol>
      <li><b>Install Python and Git</b> in PowerShell, then close it and open it again.{code("winget install -e --id Python.Python.3.12" + chr(10) + "winget install -e --id Git.Git")}</li>
      <li><b>Download and set up SuluCut.</b>{code("git clone " + REPO + ".git C:" + chr(92) + "SuluCut" + chr(10) + "cd C:" + chr(92) + "SuluCut" + chr(10) + "." + chr(92) + "INSTALL-WINDOWS.bat")}</li>
      <li><b>Start it.</b> Next time, double-click this file.{code("." + chr(92) + "START-SULUCUT.bat")}</li></ol></div>
    <div class="cell reveal" style="--d:.08s"><div><h3>Mac and Linux</h3></div><ol>
      <li><b>Install ffmpeg and Python 3.10 to 3.13.</b> On Linux, use your package manager.{code("brew install ffmpeg python@3.12 git")}</li>
      <li><b>Download and set up SuluCut.</b>{code("git clone " + REPO + ".git ~/sulucut" + chr(10) + "cd ~/sulucut" + chr(10) + "python3.12 tools/setup_sulucut.py")}</li>
      <li><b>Start it.</b>{code(".venv/bin/python -m studio.launch")}</li></ol></div>
  </div>
  <p class="sub reveal">The first start downloads the speech model once (about 480 MB). Then open the AI page and add your key.</p>
</div></section>

"""

COPY = """
document.querySelectorAll("[data-copy]").forEach(b => b.onclick = async () => {
  try { await navigator.clipboard.writeText(b.previousElementSibling.textContent); b.textContent = "Copied"; } catch { b.textContent = "Press Ctrl+C"; getSelection().selectAllChildren(b.previousElementSibling); }
  setTimeout(() => b.textContent = "Copy", 1600);
});
</script>"""


def build():
    t = (WEB / "landing.html").read_text(encoding="utf-8")
    down = re.search(r'<span>(<svg[^>]*>(?:(?!</svg>).)*</svg>)Download</span>', t, re.S).group(1)
    # the head: no fixed address is known, so nothing names one; the share picture comes from the repository
    t = swap(t, '<link rel="canonical" href="{{SITE}}/">\n', "")
    t = swap(t, '<meta property="og:url" content="{{SITE}}/">\n', f'<meta property="og:image" content="{IMAGE}">\n<meta name="twitter:image" content="{IMAGE}">\n')
    t = swap(t, '<meta name="twitter:card" content="summary">', '<meta name="twitter:card" content="summary_large_image">')
    t = t.replace("{{SITE}}/brand/logo.svg", IMAGE).replace("{{SITE}}/", REPO)
    t = swap(t, '"operatingSystem": "Web browser"', '"operatingSystem": "Windows, macOS, Linux"')
    t = swap(t, "</style>", CSS)
    # sign-in and the link box belong to the app: here they become downloads
    t = swap(t, '<a class="signin" href="/login" data-auth="in">Sign in</a>', f'<a class="signin" href="{REPO}">GitHub</a>')
    t = swap(t, '<a class="btn primary cta" href="/signup" data-auth="up">Sign up</a>', '<a class="btn primary cta" href="#get">Get SuluCut</a>')
    buttons = f'<div class="cta2"><a class="btn primary" href="#get">{down}Get SuluCut free</a><a class="btn" href="{REPO}">View on GitHub</a></div>'
    t = swap(t, r'<div class="ask reveal" style="--d:\.2s">.*?Upload a video</a></div>', f'<div class="reveal" style="--d:.2s">{buttons}</div>', True)
    t = swap(t, r'<div class="reveal"><div class="bar"><form class="linkform">.*?</form></div></div>', f'<div class="reveal">{buttons}</div>', True)
    t = swap(t, "Paste the link and see what the AI picks. Free and open source, on your own AI key.", "Install it, paste a link and see what the AI picks. Free and open source, on your own AI key.")
    t = swap(t, "Runs on your own server</span>", "Runs on your own computer</span>")
    t = swap(t, '<a href="#features">Features</a>', '<a href="#features">Features</a><a href="#get">Install</a>')
    t = swap(t, '<section id="features" style="padding-top:0"><div class="wrap">', '<section id="look" style="padding-top:0"><div class="wrap"><p class="kicker reveal">The app</p><h2 class="reveal">Everything in one place, <span>on your own computer.</span></h2>'
             '<img class="shot reveal" src="/img/home.jpg" width="1680" height="988" alt="The SuluCut home page: paste a link and press Make clips" loading="lazy"></div></section>\n\n<section id="features" style="padding-top:0"><div class="wrap">')
    t = swap(t, '<section id="faq"', GET + '<section id="faq"')
    # the footer
    t = swap(t, '<a class="fcta" href="/signup">Sign up</a>', '<a class="fcta" href="#get">Get SuluCut</a>')
    t = swap(t, r'<div><h4>Get started</h4>.*?</ul></div>', f'<div><h4>Get started</h4><ul><li><a href="#get">Install</a></li><li><a href="{ZIP}">Download ZIP</a></li><li><a href="{REPO}#readme">Read the guide</a></li></ul></div>', True)
    t = swap(t, r'<div><h4>Legal</h4>.*?</ul></div>', f'<div><h4>Project</h4><ul><li><a href="{REPO}">Source code</a></li><li><a href="{REPO}/issues">Report a problem</a></li><li><a href="{REPO}/blob/main/LICENSE">MIT licence</a></li></ul></div>', True)
    t = swap(t, "<span>Free and open source.</span></div>\n</div></footer>", '<span>Based on <a href="https://github.com/haziqahmedqasmi/peakcut" style="color:inherit">PeakCut</a>, used under the MIT licence.</span></div>\n</div></footer>')
    # the script parts that talk to the app's server
    t = swap(t, r"// the link bar: remember the link.*?\}\)\.catch\(\(\) => \{\}\);\n", "", True)
    i = t.rindex("</script>")
    t = t[:i].rstrip() + COPY + t[i + 9:]
    for left in ("/signup", "/login", "/api/", "{{", "linkform", "/terms", "/privacy"):
        if left in t:
            raise SystemExit("Still on the page: " + left)
    for d in ("brand", "assets", "img"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(t, encoding="utf-8", newline="\n")
    for n in BRAND:
        shutil.copyfile(WEB / "brand" / n, OUT / "brand" / n)
    shutil.copyfile(WEB / "gradient-ascii.js", OUT / "assets" / "gradient-ascii.js")
    shutil.copyfile(ROOT / "docs" / "home.jpg", OUT / "img" / "home.jpg")
    print(f"The website is in {OUT}")


if __name__ == "__main__":
    build()
