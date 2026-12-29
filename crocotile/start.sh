#!/bin/bash
# Starts Crocotile 3D on a hidden screen (:8), so that croc.mjs can work in it. Uses your own settings and licence.
n=${CROC_SCREEN:-8}; port=${CROC_PORT:-9333}
folder=${CROCOTILE:-$HOME/Crocotile3D_v2.7.5_linux64}
if curl -s "localhost:$port/json" >/dev/null; then echo "Crocotile 3D is already open."; exit 0; fi
if pgrep -x crocotile3d >/dev/null; then echo "Close the Crocotile 3D that is open first." >&2; exit 1; fi
if [ ! -e "/tmp/.X11-unix/X$n" ]; then
  setsid Xvfb ":$n" -screen 0 1600x900x24 -nolisten tcp >/dev/null 2>&1 &
  sleep 1
  DISPLAY=":$n" setsid metacity --sm-disable >/dev/null 2>&1 &
fi
cd "$folder" || exit 1
DISPLAY=":$n" setsid nohup ./crocotile3d --remote-debugging-port="$port" --ignore-gpu-blocklist >/dev/null 2>&1 &
for _ in $(seq 60); do sleep 0.5; curl -s "localhost:$port/json" | grep -q index.html && { sleep 3; echo "Crocotile 3D is ready."; exit 0; }; done
echo "Crocotile 3D didn't start." >&2; exit 1
