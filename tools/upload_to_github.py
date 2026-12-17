"""Put this folder on your own GitHub, and send later changes the same way.

    python tools/upload_to_github.py

UPLOAD-TO-GITHUB.bat runs this. Git itself signs you in, in your browser: this never asks for or sees a password.
Your .env, keys, videos and clips stay on this computer: it stops if any of them would be uploaded."""
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACE = "YOUR-USERNAME/SuluCut"          # what README.md says until it is uploaded for the first time
PRIVATE = re.compile(r"(^|/)(\.env(\.(?!example$).*)?|storage\.json|secrets/.*|data/.*|\.venv/.*|[^/]*\.(pem|key|db|sqlite\d?)|[^/]*client_secret[^/]*\.json)$", re.I)
ABOUT = "AI clipping for long videos and live streams. Self-hosted, bring your own AI key."


def git(*args, show=False, ok=False) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, text=True, encoding="utf-8", errors="replace", capture_output=not show)
    if r.returncode and not ok:
        raise SystemExit("\n  Git said: " + ((r.stderr or r.stdout or "").strip()[-400:] or "that didn't work") + "\n")
    return (r.stdout or "").strip() if not r.returncode else ""


def ask(question: str, pattern: str, default: str = "", why: str = "") -> str:
    while True:
        got = input(f"  {question}" + (f" [{default}]" if default else "") + ": ").strip() or default
        if re.fullmatch(pattern, got):
            return got
        print("  " + (why or "That doesn't look right. Try again."))


def main():
    print("\n  Upload SuluCut to your GitHub\n  -----------------------------")
    if not (ROOT / ".git").exists():
        git("init", "-q")
        git("symbolic-ref", "HEAD", "refs/heads/main")
    elif Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise SystemExit("  This folder is inside another Git project. Move it to its own place first, such as C:\\SuluCut.")
    origin = git("config", "--get", "remote.origin.url", ok=True)
    first = not origin
    if first:
        user = ask("Your GitHub username", r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}", why="Only the name, as in github.com/NAME.")
        repo = ask("Name for the repository", r"[A-Za-z0-9._-]{1,100}", "SuluCut", "Letters, numbers, - _ and . only.")
        slug, origin = f"{user}/{repo}", f"https://github.com/{user}/{repo}.git"
        readme = ROOT / "README.md"
        text = readme.read_text(encoding="utf-8")
        if PLACE in text:
            readme.write_text(text.replace(PLACE, slug), encoding="utf-8", newline="\n")
    else:
        slug = re.sub(r"^.*github\.com[:/]|\.git$", "", origin)
        print(f"  Sending your changes to {slug}")
    if not git("config", "user.name", ok=True):
        git("config", "user.name", slug.split("/")[0])
    if not git("config", "user.email", ok=True):       # GitHub's own no-reply address, so no real email is published
        git("config", "user.email", slug.split("/")[0] + "@users.noreply.github.com")

    git("add", "-A")
    bad = [f for f in git("ls-files").splitlines() if PRIVATE.search(f)]
    if bad:
        git("reset", "-q", ok=True)
        raise SystemExit("  Stopped: these private files would have been uploaded:\n    " + "\n    ".join(bad[:10]))
    if git("status", "--porcelain"):
        said = "SuluCut: first version" if first else (input("  What changed, in a few words? [Update SuluCut]: ").strip() or "Update SuluCut")
        git("commit", "-q", "-m", said)
    if first:
        page = f"https://github.com/new?name={slug.split('/')[1]}&description={ABOUT.replace(' ', '+')}"
        print(f"""
  Now make the empty repository on GitHub. The page opens in your browser:
    - Choose Public or Private
    - Do NOT tick "Add a README", .gitignore or license (they are already here)
    - Press Create repository
  {page}
""")
        webbrowser.open(page)
        input("  When it is made, come back here and press Enter... ")
        git("remote", "add", "origin", origin)
    print("\n  Uploading. If a GitHub sign-in window opens, sign in there.\n")
    if subprocess.run(["git", "push", "-u", "origin", "HEAD:main"], cwd=ROOT).returncode:
        if first:
            git("remote", "remove", "origin", ok=True)      # so the next try asks for the name again
            readme.write_text(readme.read_text(encoding="utf-8").replace(slug, PLACE), encoding="utf-8", newline="\n")
        print("""
  The upload didn't go through. Usually it is one of these:
    - The repository isn't made yet, or the username or name was typed differently
    - You ticked "Add a README": delete that repository on GitHub and make it again, empty
    - The sign-in window was closed
  Fix it and run this again. Nothing is lost.
""")
        return 1
    print(f"\n  Done! Your project is at https://github.com/{slug}\n")
    if first:
        webbrowser.open(f"https://github.com/{slug}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\n  Stopped. Nothing else was sent.")
