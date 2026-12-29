#!/bin/bash
# window_test.sh FOLDER: starts a game that was made with QUITS=1 three times in a window on a hidden screen. Each time it has to know what it saved before
set -u
n=78; home=$(mktemp -d); quiet=$home/asound; bad=0
printf 'pcm.!default { type null }\nctl.!default { type null }\n' > "$quiet"
Xvfb :$n -screen 0 1280x800x24 >/dev/null 2>&1 & screen=$!
sleep 1; unset WAYLAND_DISPLAY
for wanted in "['l0']" "['l0', 'l1']" "['l0', 'l1', 'l2']"; do
  said=$(cd "$1" && DISPLAY=:$n ALSA_CONFIG_PATH=$quiet XDG_CONFIG_HOME=$home/config XDG_DATA_HOME=$home/data timeout 60 ./lapix . 2>&1)
  echo "$said"
  [[ $said == *"kept: True, all: $wanted"* ]] || { echo "FAILED: not $wanted"; bad=1; }
done
find "$home/data" -type f | sed "s|$home/||"
kill $screen; rm -rf "$home"
exit $bad
