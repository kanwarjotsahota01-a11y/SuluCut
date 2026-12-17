"""Set SuluCut up in this folder: its own Python environment (.venv), what it needs, and a check for ffmpeg.

    python tools/setup_sulucut.py

INSTALL-WINDOWS.bat runs this. Nothing is installed outside this folder, except ffmpeg if you say yes to it."""
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
PY = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def yes(question: str) -> bool:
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
    if not shutil.which("ffmpeg"):
        if WINDOWS and shutil.which("winget"):
            if yes("ffmpeg is missing. Install it now with winget?"):
                subprocess.run(["winget", "install", "-e", "--id", "Gyan.FFmpeg"])
            else:
                print("       Later, run: winget install Gyan.FFmpeg")
        else:
            print("       ffmpeg is missing. " + ("Run: brew install ffmpeg" if sys.platform == "darwin" else
                  "Get it from https://www.gyan.dev/ffmpeg/builds/" if WINDOWS else "Run: sudo apt install ffmpeg"))
    print("\n  Done. " + ("Double-click START-SULUCUT.bat to open SuluCut." if WINDOWS else "Start it with: .venv/bin/python -m studio.launch"))
    print("  The first start downloads the speech model (about 480 MB, once).\n")


if __name__ == "__main__":
    main()
