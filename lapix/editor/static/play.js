// Playing: the output of the game and its debugger, below whatever is open.
import {$, ask, copy_reference, el, field, reference_button, round, send, tell, text as text_field} from "/static/common.js";
let shell;                                              // What the window knows: what is played, saving, opening files

let kind = "output", count = 0, playing = false, debugging = false, state = null, chosen = null, mine = false, problems = [], trace = null, state_of_events = [], watches = JSON.parse(sessionStorage.watches || "[]"), closed = false, failed = false, after = null, high = false;
const output = el("pre", {id: "output"}); 
export async function play(debug = false, frame = "") {
  if (playing) return stop();
  const what = shell.what(); if (!what || !await shell.save_all()) return;
  await begin(() => send("play", {...what, debugging: debug && !!what.script, frame})); debugging = debug;
}
export const stop = () => send("stop").catch(problem => tell(problem.message, true));
// A program that says something: the game, or an export. then: when it is done well
export async function begin(start, then = null) {
  output.replaceChildren(); problems = []; failed = false; trace = null; state = null; chosen = null; state_of_events = []; shell.marks([]); after = then;
  try { await start(); playing = mine = true; choose_kind("output", false); poll(); return true; } catch (problem) { tell(problem.message, true); return false; }
}
const inside = path => shell.scripts().find(f => path === f || path.endsWith("/" + f) && !path.includes("/lapix/lapix/"));
function read_line(line) {                               // Finds the place of a mistake in Python's own words
  const row = el("div"), place = line.match(/^\s*(?:lapix: )?File "(.+?)", line (\d+)/), here = place && inside(place[1]);
  if (here) { trace = {file: here, line: +place[2]}; const at = trace; row.append(line.slice(0, line.indexOf(place[1])), el("a", {textContent: `${place[1]}", line ${place[2]}`, onclick() { shell.open_file(at.file, at.line); }}), line.slice(line.indexOf(`line ${place[2]}`) + `line ${place[2]}`.length)); }
  else { row.textContent = line || " "; if (/^\w*(Error|Exception|Interrupt|Exit)\b/.test(line)) { row.className = "bad"; if (trace && mine) {          // Not those of a game from before this page was open
    problems.push({...trace, message: line, bad: true}); shell.marks(problems); if (problems.length === 1) shell.open_file(trace.file, trace.line); trace = null; } } else if (/^(lapix: .*(couldn't|can't|, line \d+:)|Traceback)/.test(line)) row.className = "bad"; }
  if (row.className === "bad" && !failed) { failed = true; heads(); if (mine) choose_kind("output"); }
  output.append(row); while (output.childElementCount > 2000) output.firstChild.remove();
}
export async function poll() {
  let now; try { now = await ask("output", {since: count}); closed = false; } catch { if (!closed) { closed = true; $("play").disabled = $("debug").disabled = true; tell("Lapix was closed", true); } return; }
  const panel = $("panel"), low = panel.scrollHeight - panel.scrollTop - panel.clientHeight < 40; if (count === 0 && now.lines.length) output.replaceChildren(); now.lines.forEach(read_line); count = now.count; if (low && now.lines.length && kind === "output") panel.scrollTop = panel.scrollHeight;
  const was = playing; playing = now.playing; debugging = now.debugging; if (was && !playing) { state = null; heads(); show(); if (now.code > 0) choose_kind("output"); else if (now.code === 0 && after) after(); after = null; }
  $("play").textContent = playing ? "Stop" : "Run application"; $("play_frame").hidden = playing || !shell.workspace.the_app()?.made || !shell.what()?.script; $("play").classList.toggle("on", !playing); const some = !!shell.what(); $("play").disabled = !playing && !some; $("debug").disabled = playing || !shell.what()?.script; $("export").disabled = playing || !shell.has_game();
}
const debug = async (what, ...given) => (await send("debug", {do: what, given})).json();
let looking = false;
async function look() {
  if (!debugging || looking || document.hidden) return; looking = true;
  try { const first_time = !state; state = await debug("look", watches); if (first_time) { await debug("watch_events", true); if (kind === "output" && !failed) choose_kind("objects"); }
    for (const one of state.fired) { const last = state_of_events[0]; if (last && last.file === one.file && last.line === one.line && last.function === one.function) { last.times += one.times; last.took += one.took; last.tick = one.tick; } else if (one.always) { const old = state_of_events.findIndex(e => e.always && e.file === one.file && e.line === one.line && e.function === one.function); if (old >= 0) state_of_events[old] = {...one, times: one.times + state_of_events[old].times, took: one.took + state_of_events[old].took}; else state_of_events.unshift(one); } else state_of_events.unshift(one); } state_of_events.length = Math.min(state_of_events.length, 400);
    heads(); show(); } catch (problem) { if (state) { state = null; heads(); } } finally { looking = false; }
}
const act = (what, ...given) => async () => { try { await debug(what, ...given); await look(); } catch (problem) { tell(problem.message, true); } };
// opened: whether the panel is opened for it
function choose_kind(which, opened = true) { kind = which; if (opened) lift(true); heads(); show(true); if (which === "output") $("panel").scrollTop = $("panel").scrollHeight; }
function heads() {
  const s = state, names = {output: "Output", objects: s ? `Objects ${s.count}` : "Objects", values: "Values", events: "Functions"};
  const said = kind === "output" && failed ? [reference_button(() => copy_reference("mistake"), "")] : [];
  const made = [...Object.entries(names).map(([id, name]) => el("button", {className: "kind" + (kind === id && high ? " on" : ""), textContent: name, onclick() { if (kind === id && high) { lift(false); heads(); } else choose_kind(id); }})), el("span", {className: "gap"}), ...said, ...(s ? [el("span", {className: "quiet", textContent: `${s.frame?.name ?? ""}   ${s.paused ? "paused" : s.fps + " FPS"}   tick ${s.tick}   ${(s.timer / 1000).toFixed(1)} s`}), s.paused ? el("button", {textContent: "Go on", className: "on", onclick: act("go")}) : el("button", {textContent: "Pause", onclick: act("pause")}), el("button", {textContent: "One tick", onclick: act("step", 1)}), el("button", {textContent: "10 ticks", onclick: act("step", 10)})] : [])], text = made.map(m => m.outerHTML).join(), box = $("heads");
  if (box.dataset.now !== text) { box.dataset.now = text; box.replaceChildren(...made); }
}
const plain = v => typeof v === "number" ? String(round(v, 3)) : Array.isArray(v) ? v.map(plain).join(", ") : v === true ? "yes" : v === false ? "no" : v ?? "";
const set = spot => async value => { try { await debug("set", spot, value); await look(); } catch (problem) { tell(problem.message, true); } };
const change = (name, spot, value) => field(name, typeof value === "boolean" ? el("input", {type: "checkbox", checked: value, "aria-label": name, onchange() { set(spot)(this.checked ? 1 : 0); }}) : text_field(plain(value), set(spot), name));
const busy = () => $("panel").contains(document.activeElement) && document.activeElement.tagName === "INPUT" && document.activeElement.type !== "checkbox";
function show(whole = false) {
  const panel = $("panel"); if (!whole && (kind === "output" || busy())) return; if (kind === "output") return panel.replaceChildren(output);
  if (!state && kind !== "events") return panel.replaceChildren();
  const old = [...panel.querySelectorAll("[data-scroll]")].map(e => e.scrollTop), top = panel.scrollTop; if (kind === "objects") panel.replaceChildren(objects()); else if (kind === "values") panel.replaceChildren(values()); else panel.replaceChildren(events());
  [...panel.querySelectorAll("[data-scroll]")].forEach((e, n) => e.scrollTop = old[n] || 0); panel.scrollTop = top;
}
const label = o => o.name + (state.objects.some(p => p.name === o.name && p !== o) ? "#" + o.which : ""), spot_of = o => `${o.name}#${o.which}`;
function objects() {
  const one = state.objects.find(o => o.id === chosen), rows = state.objects.map(o => el("tr", {className: o.id === chosen ? "on" : "", onclick() { chosen = o.id; show(); }, ondblclick: async () => { const places = await ask("uses", {name: o.name}); if (places.length) shell.open_file(places[0].file, places[0].line); }}, ...[label(o), plain(o.place ?? [o.x, o.y, o.z]), o.speed, o.text, o.visible === false ? "hidden" : ""].map(v => el("td", {textContent: plain(v)}))));
  const table = el("table", {}, el("thead", {}, el("tr", {}, ...["Object", "Place", "Speed", "Shows", ""].map(t => el("th", {textContent: t})))), el("tbody", {}, ...rows)), detail = el("div", {"data-scroll": ""});
  if (one) { const s = spot_of(one), has = k => k in one; detail.append(el("strong", {textContent: label(one)}), " ", reference_button(() => copy_reference("running", {one, tick: state.tick}), ""), ...(one.place ? [el("p", {className: "quiet", textContent: `At ${plain(one.place)} in 3D`})] : [change("x", s + ".x", one.x), change("y", s + ".y", one.y)]), ...["visible"].filter(has).map(k => change(k[0].toUpperCase() + k.slice(1), `${s}.${k}`, one[k]))); }
  return el("div", {className: "split"}, el("div", {"data-scroll": ""}, table), detail);
}
function values() {
  const add = el("input", {placeholder: "Player.x, or Python such as points", "aria-label": "Watch", style: "width: 100%", onkeydown(e) { if (e.key === "Enter" && this.value.trim()) { watches.push(this.value.trim()); sessionStorage.watches = JSON.stringify(watches); this.blur(); look(); } }});
  return el("div", {className: "values"}, el("div", {}, el("h2", {textContent: "Watching"}), ...(state.watched || []).map(w => el("div", {className: "field"}, el("span", {}, el("button", {textContent: "×", "aria-label": "Stop watching " + w.spot, onclick() { watches = watches.filter(o => o !== w.spot); sessionStorage.watches = JSON.stringify(watches); look(); }}), " " + w.spot), w.python || w.problem || Array.isArray(w.value) ? el("span", {className: w.problem ? "quiet" : "", style: w.problem ? "" : "color: var(--text)", textContent: w.problem || plain(w.value)}) : text_field(plain(w.value), set(w.spot), w.spot))), add));
}
function events() {
  return el("div", {}, el("table", {}, el("tbody", {}, ...state_of_events.map(e => el("tr", {onclick() { if (e.file) shell.open_file(e.file, e.line); }}, ...[`tick ${e.tick}`, `${e.file}:${e.line}`, e.function + "()", `${(e.took / e.times).toFixed(3)} ms`, e.always ? "on every tick" : e.times > 1 ? `${e.times} times` : ""].map(t => el("td", {textContent: t})))))));
}

function lift(up) { high = up; $("below").classList.toggle("high", up); }
$("grip").onpointerdown = e => { if (!high) return; const from = e.clientY, was = $("below").clientHeight, move = m => document.body.style.setProperty("--below", Math.max(90, Math.min(innerHeight - 220, was + from - m.clientY)) + "px"), up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); document.body.classList.remove("pulled"); }; document.body.classList.add("pulled"); addEventListener("pointermove", move); addEventListener("pointerup", up); };
export function start(of) { shell = of; heads(); show(true); poll(); setInterval(poll, 700); setInterval(look, 300); }
export const open = () => { lift(true); heads(); };
export function link(textContent, onclick) { output.append(el("div", {}, el("a", {textContent, onclick}))); $("panel").scrollTop = $("panel").scrollHeight; }
export const now = () => ({kind, high, playing, debugging, state, problems, failed, text: output.textContent, events: state_of_events});
