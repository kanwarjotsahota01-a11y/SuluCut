#!/usr/bin/env bash
# SuluCut setup for a Mac or Linux.   ./install.sh        (asks before installing ffmpeg)
#                                     ./install.sh --yes  (answers yes to everything)
# Everything goes into this folder (.venv), except Python or ffmpeg if they are missing and you say yes.
set -e
cd "$(dirname "$0")"

find_python() {
  PY=""
  for v in python3.12 python3.13 python3.11 python3.10 python3; do
    if command -v "$v" >/dev/null 2>&1 && "$v" -c 'import sys, venv; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)' >/dev/null 2>&1; then
      PY="$v"; return
    fi
  done
}

find_python
if [ -z "$PY" ]; then
  echo
  echo "  SuluCut needs Python 3.10 to 3.13 (with venv), and it was not found."
  if [ "$(uname)" = "Darwin" ]; then
    if command -v brew >/dev/null 2>&1; then
      echo "  Installing it with Homebrew..."; brew install python@3.12
    else
      echo "  Install Homebrew from https://brew.sh, then run:  brew install python@3.12 ffmpeg"; exit 1
    fi
  elif command -v apt-get >/dev/null 2>&1; then
    echo "  Installing it with apt (your password may be asked)..."; sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip ffmpeg
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3 python3-pip ffmpeg
  elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -S --needed python python-pip ffmpeg
  else
    echo "  Install Python 3.12 and ffmpeg with your system's package manager, then run this again."; exit 1
  fi
  find_python
  [ -z "$PY" ] && { echo "  Python still wasn't found. Open a new terminal and run ./install.sh again."; exit 1; }
fi

# Linux: ffmpeg from the package manager, when it is missing
if [ "$(uname)" != "Darwin" ] && ! command -v ffmpeg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
  echo "  Installing ffmpeg with apt (your password may be asked)..."
  sudo apt-get install -y ffmpeg || true
fi

chmod +x start-sulucut.sh start-sulucut-wifi.sh START-SULUCUT.command 2>/dev/null || true
"$PY" tools/setup_sulucut.py "$@"
