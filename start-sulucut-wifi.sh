#!/usr/bin/env bash
# Run SuluCut so phones, tablets and other computers on the same Wi-Fi can open it in their browser.
# Sign-in is off, so anyone on this Wi-Fi can use it (and your AI key). Use it on your home Wi-Fi only.
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "  SuluCut is not set up yet. Run ./install.sh first."
  exit 1
fi
PORT="${SULUCUT_PORT:-8765}"
IP="$(.venv/bin/python -c 'import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); print(s.getsockname()[0])' 2>/dev/null || echo "this-computer")"
echo
echo "  On your phone or tablet (same Wi-Fi), open:   http://$IP:$PORT"
echo "  On this computer:                             http://127.0.0.1:$PORT"
echo "  Anyone on this Wi-Fi can use it. Close this window to stop SuluCut."
echo
PYTHONWARNINGS=ignore::DeprecationWarning SULUCUT_HOST=0.0.0.0 SULUCUT_PORT="$PORT" exec .venv/bin/python -m studio.server
