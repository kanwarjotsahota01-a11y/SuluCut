#!/usr/bin/env bash
# Open SuluCut (Mac or Linux). Run ./install.sh once first.
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "  SuluCut is not set up yet. Run ./install.sh first."
  exit 1
fi
echo "  Opening SuluCut... the first start can take a minute."
echo "  To close SuluCut later: Settings, App, Quit."
exec .venv/bin/python -m studio.launch "$@"
