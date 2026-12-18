"""Updating a copy installed from the .exe or the ZIP, which has no git: the new files come from GitHub's ZIP of the
newest commit and are swapped in, your videos, clips, keys and settings are never touched, and a version that
doesn't start is undone. GitHub is a stand-in here, so nothing leaves this machine."""
import io, json, os, sys, tempfile, zipfile
from pathlib import Path
os.environ["SULUCUT_DATA"] = tempfile.mkdtemp(prefix="pc-updf-")
os.environ.update(SULUCUT_UPDATE_CHECK="1", SULUCUT_UPDATE_REPO="someone/SuluCut", DATABASE_URL="", SULUCUT_ACCOUNTS="0")
sys.path.insert(0, ".")
from studio import config, updates
fails = []
def check(n, got, want=True):
    ok = want(got) if callable(want) else got == want
    print(("PASS " if ok else "FAIL ") + n + ("" if ok else f"   got {got!r}")); ok or fails.append(n)

OLD, NEW, NEWER = "a" * 40, "b" * 40, "c" * 40
real_root = config.ROOT
root = Path(tempfile.mkdtemp(prefix="pc-exe-"))
config.ROOT = root
def put(rel, text):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text, encoding="utf-8")
put("studio/server.py", "old server")
put("studio/only_old.py", "a file the new version no longer has")
put("requirements.txt", "fastapi\n")
put("START-SULUCUT.bat", "@echo old\r\n")
put("data/users/me/clip.txt", "my clip")
put(".env", "SULUCUT_AI_KEY=mine")
put("storage.json", "{}")
put(".venv/lib/thing.py", "python's own")
(root / "sulucut-build.json").write_text(json.dumps({"repo": "someone/SuluCut", "commit": OLD,
    "files": ["studio/server.py", "studio/only_old.py", "requirements.txt", "START-SULUCUT.bat"]}))

check("a copy from the .exe or the ZIP knows its version without git", updates.current(), OLD)
check("...and which repository it came from", config.build_info(root).get("repo"), "someone/SuluCut")
check("...and can update itself", updates.can_install(), (True, ""))
check("a copy without that file still knows it can't tell", (lambda: ((root / "sulucut-build.json").rename(root / "b.json"),
      updates.current(), (root / "b.json").rename(root / "sulucut-build.json"))[1])(), "")

def github_zip(commit, files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for rel, text in files.items():
            z.writestr(f"SuluCut-{commit}/{rel}", text)
        z.writestr(f"SuluCut-{commit}/studio/", "")
    return b.getvalue()

class R:
    def __init__(self, code, content=b""):
        self.status_code, self.content = code, content
    def iter_bytes(self, n):
        for i in range(0, len(self.content), n):
            yield self.content[i:i + n]
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
gh = {"top": NEW, "zip": b""}
asked = []
def fake_get(url, **k):
    return R(200, b"0000" + gh["top"].encode() + b" refs/heads/main\n0000")
def fake_stream(method, url, **k):
    asked.append(url)
    return R(200, gh["zip"])
updates.httpx.get, updates.httpx.stream = fake_get, fake_stream
updates.REPO = "someone/SuluCut"
started = {"ok": True}
def fake_starts():
    if not started["ok"]:
        raise RuntimeError("The new version did not start, so the one you had was kept.")
updates._starts_ok = fake_starts
pip = []
real_run = updates.subprocess.run
def fake_run(args, **k):
    pip.append(args)
    class P: returncode, stderr, stdout = 0, "", ""
    return P()
updates.subprocess.run = fake_run

gh["zip"] = github_zip(NEW, {"studio/server.py": "new server", "studio/brand_new.py": "new", "requirements.txt": "fastapi\n",
                             "START-SULUCUT.bat": "@echo new\n", "start-sulucut.sh": "#!/bin/sh\r\necho new\r\n",
                             "../evil.txt": "outside", "data/users/me/clip.txt": "overwritten!", ".env": "SULUCUT_AI_KEY=theirs",
                             ".venv/lib/thing.py": "replaced", "sulucut-build.json": "{}"})
check("the update downloads and swaps the files in", updates._download(), True)
check("...from GitHub's ZIP of exactly the newest commit", asked[-1], f"https://codeload.github.com/someone/SuluCut/zip/{NEW}")
check("changed files are new", (root / "studio/server.py").read_text(), "new server")
check("new files are added", (root / "studio/brand_new.py").read_text(), "new")
check("files the new version dropped are gone", (root / "studio/only_old.py").exists(), False)
check(".bat files get Windows line endings", (root / "START-SULUCUT.bat").read_bytes(), b"@echo new\r\n")
check("Mac and Linux scripts get plain ones", (root / "start-sulucut.sh").read_bytes(), b"#!/bin/sh\necho new\n")
check("your clips are never touched", (root / "data/users/me/clip.txt").read_text(), "my clip")
check("...nor your keys", (root / ".env").read_text(), "SULUCUT_AI_KEY=mine")
check("...nor your settings or SuluCut's Python", ((root / "storage.json").read_text(), (root / ".venv/lib/thing.py").read_text()), ("{}", "python's own"))
check("nothing is written outside SuluCut's folder", (root.parent / "evil.txt").exists(), False)
check("the new version is remembered", updates.current(), NEW)
check("...with its list of files, for the next update", "studio/brand_new.py" in config.build_info(root)["files"], True)
check("the same requirements: nothing is reinstalled", pip, [])
check("the download is cleaned away", (config.DATA_DIR / "update-download").exists(), False)
updates.RUNNING = NEW
check("asked again with nothing newer: nothing to do", updates._download(), False)

# ---- a version that doesn't start is undone, files and all
gh.update(top=NEWER, zip=github_zip(NEWER, {"studio/server.py": "broken server", "requirements.txt": "fastapi\nnew-thing\n",
                                            "START-SULUCUT.bat": "@echo new\n"}))
started["ok"] = False
try:
    updates._download()
    check("a version that doesn't start is refused", False)
except RuntimeError as e:
    check("a version that doesn't start is refused, in plain words", "kept" in str(e))
check("...its new requirements were tried", any("requirements.txt" in a for a in pip[-1]), True)
check("...and every file is put back", ((root / "studio/server.py").read_text(), (root / "studio/brand_new.py").read_text(),
      (root / "requirements.txt").read_text()), ("new server", "new", "fastapi\n"))
check("...and the version it had is still the version", updates.current(), NEW)

# ---- a broken or cut-short download changes nothing
started["ok"] = True
gh.update(zip=b"not a zip")
try:
    updates._download(); check("a broken download is refused", False)
except RuntimeError as e:
    check("a broken download is refused, nothing changed", ("broken" in str(e), updates.current()), (True, NEW))
gh.update(zip=github_zip(NEWER, {"README.md": "only this"}))
try:
    updates._download(); check("an incomplete download is refused", False)
except RuntimeError as e:
    check("an incomplete download is refused, nothing changed", ("incomplete" in str(e), (root / "studio/server.py").read_text()), (True, "new server"))

# ---- a git copy keeps updating with git
(root / ".git").mkdir()
check("a folder with git is still updated with git", updates._no_git(), False)
updates.subprocess.run = real_run
config.ROOT = real_root
print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
