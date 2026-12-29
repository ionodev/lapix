#!/bin/bash
# web_test.sh GAME OTHER [PART]: GAME is game.py exported for browsers, OTHER the same with another NAME. Saves in a hidden Firefox, ends it, starts it again and loads;
# the other game on the same address; a damaged save; storage that is full or forbidden; and a gamepad. PART: kept, full, blocked or pad. A start takes about 15 seconds
set -u
here=$(dirname "$(realpath "$0")"); profile=$(mktemp -d); bad=0
export PORT=${PORT:-8461}
# asks FOLDER WANTED CODE ...: what Python says has to have all lines of WANTED
asks() {
  local folder=$1 wanted=$2; shift 2
  local said; said=$(python3 "$here/../web_test.py" "$folder" "" "$@" 2>&1)
  echo "$said" | grep -v "^FAILED: the save" | cut -c1-300            # web_test.py takes every error that is said for a failure. Here they are wanted
  while read -r line; do [[ $said == *"$line"* ]] || { echo "FAILED: no $line"; bad=1; }; done <<< "$wanted"
}
part() { [[ ${only:-$1} == "$1" ]] && echo "--- $1"; }
only=${3:-}
if part kept; then
  export PROFILE=$profile/kept
  asks "$1" $'"value": "[]"\n"value": "(True, True)"' "evening['lanterns']" "(collect('red'), collect('blue'))" "wait 6000"             # Firefox takes a few seconds until it is on the disk
  asks "$1" $'"value": "[\'red\', \'blue\']"\n"value": "[\'evening\']"\n"value": ""\nafter: ' "evening['lanterns']" "list(lapix.saves())" "from js import localStorage; localStorage.setItem('saves-test/saves/evening.json', '{')" "'after: ' + repr(lapix.load('evening')['lanterns'])" "wait 6000"
  asks "$2" $'"value": "([], {})"\n"value": "True"' "(evening['lanterns'], lapix.saves())" "collect('green')"
  asks "$1" $'"value": "[\'red\']"' "evening['lanterns']"
fi
if part full; then
  PROFILE=$profile/full PREFS='user_pref("dom.storage.default_quota", 20);' asks "$1" $'"value": "(True, False)"\n"value": "(400000, 1)"' "(lapix.save('small', 1), lapix.save('large', 'x' * 400000))" "(len(lapix.load('large')), lapix.load('small'))"
fi
if part blocked; then
  for how in 'user_pref("dom.storage.enabled", false);' 'user_pref("network.cookie.cookieBehavior", 2);'; do
    PROFILE=$(mktemp -d -p "$profile") PREFS=$how asks "$1" $'"value": "([], False, [\'red\'], [\'evening\'])"' "(list(evening['lanterns']), collect('red'), lapix.load('evening')['lanterns'], list(lapix.saves()))"
  done
fi
if part pad; then
  # A pad as browsers tell of it. Nobody has a real one here
  pad() { echo "__import__('js').eval(\"globalThis.held = $1; globalThis.axes = [$2]; if (!globalThis.fake) { const one = (o, all) => Object.create(o.prototype, Object.fromEntries(Object.entries(all).map(([k, f]) => [k, {get: f}]))); const buttons = Array.from({length: 17}, (_, n) => one(GamepadButton, {pressed: () => held === n, value: () => held === n ? 1 : 0})); globalThis.fake = one(Gamepad, {connected: () => true, index: () => 1, id: () => 'Test pad', mapping: () => 'standard', buttons: () => buttons, axes: () => axes}); navigator.getGamepads = () => [null, fake, null, null]; } 0\")"; }
  PROFILE=$profile/pad asks "$1" $'"value": "False"\n"value": "(2, \'Test pad\', (0.0, 1.0), {\'x\'})"\n"value": "True"\n"value": "(False, False)"' "lapix.pad.is_there" "$(pad 2 '0, -1, 0, 0')" "wait 1000" "(lapix.pads[0].number, lapix.pads[0].name, lapix.pad.left, seen)" \
    "lapix.player.position[2] > -70 and lapix.player.heading[0] == 0" "$(pad 9 '0, 0, 0, 0')" "wait 300" "lapix.menu('Menu').is_open" "$(pad -1 '0, 0, 0, 0')" "wait 300" "$(pad 1 '0, 0, 0, 0')" "wait 300" \
    "__import__('js').eval('navigator.getGamepads = () => []; 0')" "wait 300" "(lapix.menu('Menu').is_open, lapix.pad.is_there)"
fi
rm -rf "$profile"
[[ $bad == 0 ]] && echo "Everything went well"
exit $bad
