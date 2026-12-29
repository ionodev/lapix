#!/bin/bash
# window_test.sh FOLDER PICTURE.png: opens a game's window on a hidden screen, without sound, walks and turns with real keys and the real mouse
set -u
folder=$1; out=$2; n=77; quiet=$(mktemp); settings=$(mktemp -d)
printf 'pcm.!default { type null }\nctl.!default { type null }\n' > "$quiet"
Xvfb :$n -screen 0 1280x800x24 >/dev/null 2>&1 & screen=$!
sleep 1; export DISPLAY=:$n; unset WAYLAND_DISPLAY
metacity --sm-disable >/dev/null 2>&1 & manager=$!
sleep 0.5
(cd "$folder" && ALSA_CONFIG_PATH=$quiet XDG_CONFIG_HOME=$settings XDG_DATA_HOME=$settings RUST_LOG=info,wgpu_core=warn,wgpu_hal=warn,naga=warn exec ./lapix .) > "$out.txt" 2>&1 & game=$!
sleep 7
shot() { ffmpeg -y -loglevel error -f x11grab -video_size 1280x800 -i :$n -frames:v 1 "$out.$1.png"; }
shot 1
xdotool keydown w; sleep 1; xdotool keyup w; xdotool mousemove_relative -- 200 0; sleep 0.5; shot 2
kill -0 $game 2>/dev/null && echo "the game runs" || echo "FAILED: the game has ended"
head -c 1500 "$out.txt"
xdotool search --onlyvisible --name "" 2>/dev/null | while read -r w; do xdotool getwindowname "$w"; done | sort | uniq | head -5
kill $game; sleep 0.5; kill $manager $screen 2>/dev/null; rm -rf "$quiet" "$settings"
