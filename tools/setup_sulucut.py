"""Set SuluCut up in this folder: its own Python environment (.venv), what it needs, and a check for ffmpeg.

    python tools/setup_sulucut.py          (asks before installing ffmpeg)
    python tools/setup_sulucut.py --yes    (installs ffmpeg without asking; SuluCut-Setup.exe uses this)

INSTALL-WINDOWS.bat and install.sh run this. Nothing is installed outside this folder, except ffmpeg if you say yes."""
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
PY = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


AUTO = "--yes" in sys.argv[1:]


def yes(question: str) -> bool:
    if AUTO:
        print(f"  {question} yes")
        return True
    try:
        return input(f"  {question} [y/n] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def stop(text: str):
    print(f"\n  {text}\n")
    raise SystemExit(1)


def main():
    print("\n  Setting up SuluCut\n  ------------------")
    if not (3, 10) <= sys.version_info[:2] <= (3, 13):
        stop(f"SuluCut needs Python 3.10 to 3.13. This is {sys.version.split()[0]}.")
    if not (ROOT / "requirements.txt").is_file():
        stop("Some files are missing. Extract the whole ZIP first, then run this from the extracted folder.")
    if WINDOWS and len(str(ROOT)) > 100:
        stop("This folder's path is too long for Windows to load the speech library.\n  Move the folder to C:\\SuluCut and run this again.")
    if WINDOWS and "\\appdata\\local\\temp\\" in str(ROOT).lower() + "\\":
        stop("This is a temporary folder that Windows cleans up. Move SuluCut to C:\\SuluCut and run this again.")

    if not PY.is_file():
        print("  1/3  Making SuluCut's own Python environment")
        venv.create(ROOT / ".venv", with_pip=True)
    else:
        print("  1/3  The Python environment is already there")
    print("  2/3  Installing what SuluCut needs (a few minutes the first time)")
    if subprocess.run([str(PY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(ROOT / "requirements.txt")]).returncode:
        stop("Installing didn't finish. Check your internet connection and run this again.")

    print("  3/3  Checking ffmpeg, which cuts the videos")
    if not ffmpeg_found():
        if WINDOWS and shutil.which("winget"):
            if yes("ffmpeg is missing. Install it now with winget?"):
                subprocess.run(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--silent",
                                "--accept-package-agreements", "--accept-source-agreements"])
            else:
                print("       Later, run: winget install Gyan.FFmpeg")
        elif sys.platform == "darwin" and shutil.which("brew"):
            if yes("ffmpeg is missing. Install it now with Homebrew?"):
                subprocess.run(["brew", "install", "ffmpeg"])
            else:
                print("       Later, run: brew install ffmpeg")
        else:
            print("       ffmpeg is missing. " + ("Install Homebrew from https://brew.sh, then run: brew install ffmpeg" if sys.platform == "darwin" else
                  "Get it from https://www.gyan.dev/ffmpeg/builds/" if WINDOWS else "Run: sudo apt install ffmpeg"))
    else:
        print("       ffmpeg is there")
    if WINDOWS:
        print("\n  Done. Double-click START-SULUCUT.bat (or the SuluCut icon) to open SuluCut.")
    elif sys.platform == "darwin":
        print("\n  Done. Double-click START-SULUCUT.command to open SuluCut.")
    else:
        print("\n  Done. Start it with: ./start-sulucut.sh")
    print("  The first start downloads the speech model (about 480 MB, once).\n")


def ffmpeg_found() -> bool:
    """On PATH, or where winget puts it (a new install is not on this window's PATH yet)."""
    if shutil.which("ffmpeg"):
        return True
    try:
        sys.path.insert(0, str(ROOT))
        from studio import tools
        return "ffmpeg" not in tools.setup()
    except Exception:  # noqa: BLE001 - only a check
        return False


if __name__ == "__main__":
    main()
