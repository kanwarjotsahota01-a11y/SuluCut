#!/usr/bin/env bash
# Double-click on a Mac to open SuluCut. The first time it sets SuluCut up.
# If macOS says it can't be opened: right-click it, choose Open, then Open again.
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  bash ./install.sh || { echo; read -r -p "  Press Return to close."; exit 1; }
fi
bash ./start-sulucut.sh
