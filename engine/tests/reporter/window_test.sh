#!/bin/bash
# window_test.sh PICTURE: the bug reporter in a real window on a hidden screen, with real keys and the real mouse, without sound. After reporter_play.py, which builds the game
set -u
here=$(cd "$(dirname "$0")" && pwd); out=$1; n=79; quiet=$(mktemp); settings=$(mktemp -d)
folder=$(dirname "$(grep -lF "\"$here/reports\"" ~/.cache/lapix/games/Reporter-*/lapix/game.json | head -1)"); rm -f "$here"/reports/0*
printf 'pcm.!default { type null }\nctl.!default { type null }\n' > "$quiet"
Xvfb :$n -screen 0 1280x800x24 >/dev/null 2>&1 & screen=$!
sleep 1; export DISPLAY=:$n; unset WAYLAND_DISPLAY
metacity --sm-disable >/dev/null 2>&1 & manager=$!
sleep 0.5
(cd "$folder" && ALSA_CONFIG_PATH=$quiet XDG_CONFIG_HOME=$settings exec ./lapix .) > "$out.txt" 2>&1 & game=$!
sleep 6
shot() { ffmpeg -y -loglevel error -f x11grab -video_size 1280x800 -i :$n -frames:v 1 "$out.$1.png"; }
xdotool keydown w; sleep 0.3; xdotool keyup w; xdotool mousemove_relative -- 100 0; sleep 0.4; shot 1
xdotool key F8; sleep 0.7
xdotool mousemove 640 330; sleep 0.2; xdotool click 1; sleep 0.2
xdotool mousemove 700 300 mousedown 1; sleep 0.1; xdotool mousemove 760 350; sleep 0.1; xdotool mousemove 900 480; sleep 0.1; xdotool mouseup 1; sleep 0.2
xdotool type --delay 40 "Real keys, 1 & 2"; sleep 0.4; shot 2
xdotool keydown Return; sleep 1; xdotool keyup Return; sleep 0.3
xdotool mousemove_relative -- -150 0; sleep 0.5; shot 3
kill -0 $game 2>/dev/null && echo "the game runs" || echo "FAILED: the game has ended"
grep -q "Real keys, 1 & 2" "$here/reports/001.txt" && grep -q "^2. A box" "$here/reports/001.txt" && [ ! -e "$here/reports/002.txt" ] && echo "the report is there" || echo "FAILED: no report, or two"
head -c 1500 "$out.txt"
kill $game; sleep 0.5; kill $manager $screen 2>/dev/null; rm -rf "$quiet" "$settings"
