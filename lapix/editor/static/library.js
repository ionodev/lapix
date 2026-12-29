// Every model and picture of the game. Models wear their pictures and can be turned.
import {$, rolled, ask, choose, edit_button, el, field, picture_address, send, tell} from "/static/common.js";
import {Renderer, View, add, place, times} from "/static/view3d.js";

const WORLD = {background: [92, 98, 106], ambient: [150, 150, 150], fog: null, sky: "", far: 5000}, LAMP = {at: [4000, 9000, -7000], reach: 1e9, colour: [255, 255, 255], strong: 70};
const GROUPS = {models: "Models", tiles: "Textures", pictures: "Whole pictures"};
let group = "models", chosen = null, known = {models: [], pictures: []}, cards = [], frame = 0, look = "", action = "", playing = false, turned = [-14, 35], near = 1, stale = true;
const file_name = path => path.split("/").at(-1), first_time = {}, thumbs = new Map(), waiting = [];

function sheet_style(tile, picture, when) {                // One part of a sheet, as a background
  const [columns, rows] = tile.grid, [x, y] = tile.at;
  return `background-image: url("${picture_address(picture)}&${when}"); background-size: ${columns * 100}% ${rows * 100}%; background-position: ${columns > 1 ? x / (columns - 1) * 100 : 0}% ${rows > 1 ? y / (rows - 1) * 100 : 0}%`;
}
function make_cards() {
  const models = known.models.map(m => ({...m, id: "m " + m.path, kind: "models", name: file_name(m.path).replace(/\.[^.]*$/, "")}));
  const tiles = known.pictures.filter(p => p.tiles).flatMap(p => Object.entries(p.tiles.names).map(([name, at]) => ({...p, id: "t " + p.path + name, kind: "tiles", name, tile: {grid: p.tiles.grid, at}, used: [...known.models.filter(m => m.parts.some(([a, b]) => a === p.path && b === name)).map(m => file_name(m.path)), ...p.used]})));
  const pictures = known.pictures.map(p => ({...p, id: "p " + p.path, kind: "pictures", name: file_name(p.path)}));
  cards = [...models, ...tiles, ...pictures];
}
function show() {
  const words = $("find").value.toLowerCase().split(/\s+/).filter(Boolean), list = cards.filter(c => c.kind === group && words.every(w => (c.path + " " + c.name).toLowerCase().includes(w)));
  $("groups").replaceChildren(...Object.entries(GROUPS).map(([id, name]) => el("button", {textContent: name, className: id === group ? "on" : "", onclick() { group = id; show(); }})));
  $("count").textContent = `${list.length} of ${cards.filter(c => c.kind === group).length}`;
  const top = $("cards").scrollTop;
  const folder = c => c.path.split("/").slice(0, -1).join("/"), kinds = {}; for (const c of list) (kinds[c.kind === "tiles" ? c.path : folder(c)] ??= []).push(c);
  $("cards").replaceChildren(...Object.entries(kinds).sort((a, b) => group === "tiles" ? 0 : b[1].length - a[1].length).flatMap(([name, some]) => [el("h2", {textContent: name || "The game's folder"}), ...some.map(card)]));
  function card(c) {
    const picture = el("div", {className: "shown"}), fresh = first_time.done && Date.now() - (first_time[c.path]?.new || 0) < 60000;
    if (c.kind === "models") { const made = thumbs.get(c.path + c.changed); if (made) picture.style.backgroundImage = `url("${made}")`; else { picture.dataset.model = c.path; queue(c); } }
    else picture.style = c.tile ? sheet_style(c.tile, c.path, c.changed) : `background-image: url("${picture_address(c.path)}&${c.changed}")`;
    return el("button", {className: "card" + (c.kind === "models" ? " model" : "") + (chosen?.id === c.id ? " on" : "") + (fresh ? " fresh" : ""), title: c.path, onclick() { pick(c); }}, picture, el("span", {textContent: c.name}));
  }
  $("cards").scrollTop = top;
}

// --- Models. One canvas shows the chosen one, another makes the small pictures ---
const painted = c => c.pictures?.length ? {picture: look && c.pictures.includes(look) ? look : c.pictures[0], colour: [255, 255, 255], glow: [0, 0, 0], shiny: 0, lit: c.path.endsWith(".b3d"), blend: "cutout", repeat: true, pixels: true, both_sides: false} : null;
function draw_model(renderer, view, c, canvas, at_frame = 0) {
  const mesh = renderer.mesh({kind: "model", file: c.path, ...(at_frame ? {frame: at_frame} : {})}), all = painted(c); if (!mesh) return false;
  const b = mesh.box, middle = [0, 1, 2].map(n => (b[n] + b[n + 3]) / 2), size = Math.max(Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]), .1);
  view.rect = [0, 0, canvas.clientWidth || canvas.width, canvas.clientHeight || canvas.height]; view.turned = turned_for(view); view.setup(size * 10); view.at = add(middle, times(view.ahead, -size * .98 * (view === large_view ? near : 1))); view.setup(size * 10);
  const ready = !all || renderer.picture(all.picture, all), own = mesh.parts.map(p => !p.picture || renderer.picture(p.picture)).every(Boolean);
  renderer.start(view, WORLD, false); renderer.surfaces([{mesh, matrix: place([0, 0, 0], [0, 0, 0], [1, 1, 1]), material: all, light: all?.lit ? undefined : c.path.endsWith(".ply") ? [1, 1, 1] : undefined}], [LAMP]);
  return !!ready && own && mesh;
}
const turned_for = view => view === large_view ? turned : [-14, 35];
const large = $("large"), large_view = new View("3d"), renderer = new Renderer(large, () => stale = true);
const small = el("canvas", {width: 160, height: 160}), small_view = new View("3d"); Object.defineProperties(small, {clientWidth: {value: 160}, clientHeight: {value: 160}});
const maker = new Renderer(small, () => {});
function queue(c) { if (!waiting.some(w => w.path === c.path)) waiting.push(c); }
let busy = null, tries = 0;
function make_small() {
  if (!busy) {                                          // What can be seen comes first
    const seen = waiting.findIndex(c => { const box = document.querySelector(`[data-model="${CSS.escape(c.path)}"]`)?.getBoundingClientRect(); return box && box.bottom > 0 && box.top < innerHeight; });
    busy = waiting.splice(Math.max(0, seen), 1)[0] || null; tries = 0;
  }
  if (!busy) return;
  const made = draw_model(maker, small_view, busy, small); if (!made && ++tries < 400) return;
  if (made) { const picture = small.toDataURL(); thumbs.set(busy.path + busy.changed, picture); document.querySelectorAll(`[data-model="${CSS.escape(busy.path)}"]`).forEach(box => box.style.backgroundImage = `url("${picture}")`); }
  for (const mesh of maker.meshes.values()) if (mesh?.corners) maker.drop(mesh); maker.meshes.clear(); busy = null;
}

function pick(c) { if (chosen?.id !== c.id) { look = ""; action = ""; frame = 0; playing = false; near = 1; turned = [-14, 35]; } chosen = c; stale = true; about(); document.querySelectorAll(".card.on").forEach(b => b.classList.remove("on")); show(); }
function about() {
  const c = chosen, is_model = c?.kind === "models"; large.hidden = !is_model; $("flat").hidden = is_model || !c; if (!c) return;
  if (!is_model) $("flat").style = c.tile ? sheet_style(c.tile, c.path, c.changed) + "; aspect-ratio: 1; height: auto" : `background-image: url("${picture_address(c.path)}&${c.changed}")`;
  const made = [el("h2", {textContent: c.name}), el("p", {className: "quiet", textContent: c.path})];
  if (is_model) {
    made.push(el("p", {className: "quiet", textContent: "Drag to turn it, wheel to come closer."}));
    if (c.pictures.length > 1) made.push(field("Picture", choose(look || c.pictures[0], c.pictures.map(p => [p, file_name(p)]), v => { look = v; stale = true; }, "Picture")));
    const actions = Object.keys(c.actions || {}); if (actions.length) made.push(field("Movement", choose(action, [["", "Stands still"], ...actions], v => { action = v; playing = !!v; frame = v ? c.actions[v][0] : 0; stale = true; }, "Movement")));
    if (c.pictures.length) made.push(el("h2", {textContent: "Its pictures"}), el("div", {className: "tiles"}, ...c.pictures.slice(0, 8).map(p => el("button", {textContent: file_name(p), onclick() { const other = cards.find(x => x.id === "p " + p); if (other) { group = "pictures"; pick(other); } }}))));
    if (c.parts.length) made.push(el("h2", {textContent: "Made of"}), el("div", {className: "parts"}, ...c.parts.map(([path, name]) => { const t = cards.find(x => x.id === "t " + path + name); return t && el("button", {title: path, onclick() { group = "tiles"; pick(t); }}, el("div", {className: "shown", style: sheet_style(t.tile, path, t.changed)}), el("span", {textContent: name})); }).filter(Boolean)));
  } else made.push(el("div", {className: "buttons"}, edit_button(c.path)));
  made.push(el("h2", {textContent: "Used by"}), c.used.length ? el("ul", {}, ...c.used.map(u => el("li", {textContent: u}))) : el("p", {className: "quiet", textContent: "Nothing that I can find"}));
  $("about").replaceChildren(...made);
}
large.onpointerdown = e => { large.setPointerCapture(e.pointerId); large.onpointermove = m => { turned = [Math.max(-89, Math.min(89, turned[0] - m.movementY * .5)), turned[1] + m.movementX * .5]; stale = true; }; };
large.onpointerup = large.onpointercancel = () => large.onpointermove = null;
large.onwheel = e => { e.preventDefault(); near = Math.min(4, Math.max(.25, near * 1.12 ** rolled(e))); stale = true; };

let last = 0;
function tick(now) {
  make_small();
  if (chosen?.kind === "models") {
    if (playing && action && now - last > 80) { last = now; const [a, b] = chosen.actions[action], step = Math.max(1, Math.round((b - a) / 24)); frame = frame + step > b ? a : frame + step; stale = true; }
    if (stale) { stale = false; const w = large.clientWidth, h = large.clientHeight; if (large.width !== w || large.height !== h) { large.width = w; large.height = h; } if (!draw_model(renderer, large_view, chosen, large, Math.round(frame)) && !playing) setTimeout(() => stale = true, 60); }
  }
  requestAnimationFrame(tick);
}

async function look_again() {
  try {
    const now = await ask("library"), text = JSON.stringify(now);
    if (text !== known.text) {
      for (const c of [...now.models, ...now.pictures]) {
        const old = first_time[c.path]; if (old?.changed !== c.changed) { first_time[c.path] = {changed: c.changed, new: first_time.done ? Date.now() : 0}; if (old) { renderer.changed(c.path); maker.changed(c.path); if (/\.(png|jpe?g|bmp|tga)$/i.test(c.path)) for (const m of now.models) if (m.pictures.includes(c.path)) thumbs.delete(m.path + m.changed); } }
      }
      known = {...now, text}; first_time.done = true; make_cards(); if (chosen) chosen = cards.find(c => c.id === chosen.id) || null; if (chosen) about(); show(); stale = true;
    }
  } catch (problem) { if (!known.text) tell(problem.message, true); }
  setTimeout(look_again, 2500);
}
$("find").oninput = show; about(); show(); await look_again(); requestAnimationFrame(tick);
window.library = {get cards() { return cards; }, pick, thumbs, waiting, set group(v) { group = v; show(); }};               // For tests
