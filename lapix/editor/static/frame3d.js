// The 3D frame editor.
import {$, panel, prefer, rolled, ask, check, choose, colour, copy, copy_reference, reference_button, edit_button, new_picture, open_code, open_file, send, el, field, file, hex, many, number, picture_address, round, session, tell, text, typing, Work} from "/static/common.js";
import {Renderer, View, SIDES, add, angles, around, cross, dot, hit, long, place, row_times, rows_times, sub, times, transform, turning, unit} from "/static/view3d.js";
import {menu} from "/static/menu.js";
import {badge} from "/static/badge.js";

const AXES = ["#f06a5a", "#7ccf5a", "#5aa0f0"], ICONS = {light: "💡", marker: "◆", particles: "✨", text: "T", camera: "🎥"};
const NAMES = {box: "Box", sphere: "Ball", cylinder: "Cylinder", cone: "Cone", ground: "Ground", terrain: "Landscape", water: "Water", billboard: "Billboard", light: "Lamp", particles: "Particles", text: "Text", marker: "Marker"};
const LABELS = {file: "File", both_sides: "Both sides", animated: "Animated", pixels: "Sharp pixels", lit: "Lit by lamps", turning: "Mouse speed", smooth_edges: "Smooth edges", far: "Sees as far as", ambient: "Light everywhere", on: "Walks around"};
const label = name => LABELS[name] || name[0].toUpperCase() + name.slice(1).replace("_", " ");

let start;
try { start = await ask("frame", {file}); } catch (problem) { document.body.textContent = "The frame can't be opened: " + problem.message; throw problem; }
$("title").textContent = file; $("title").title = file;
const kinds = start.kinds;
let chosen = [], tab = "chosen", tool = "move", placing = null, ghost = null, mouse = [0, 0], over = null, held = new Set(), looking = false, drag = null, filter = "", stale = true, speed = 60, picked_material = "";
const spaces = new View("3d"), flat = new View("top");
let layout = "both"; const beside = panel("right");
const scene = $("scene"), canvas = $("over"), pen = canvas.getContext("2d");
const renderer = new Renderer(scene, fresh => { stale = true; if (fresh && focus_later) { const f = focus_later; focus_later = null; f(); } });
let focus_later = null;
const work = new Work(start.data, () => refresh());
const fixed = n => n !== CAMERA && !!object(n).fixed;   // Houses and such: seen, stood on, but not chosen
let status_text = "";
const new_id = () => "you-" + Math.random().toString(36).slice(2, 8);
const page = session(work, start.changed, () => ask("frame", {file}), undefined, {busy: () => !!drag || typing(), async merge(base, mine, theirs) {
  const ids = chosen.map(n => n === CAMERA ? n : thing(n).id), made = await (await send("merge", {base, mine, theirs})).json();
  if (drag) return made.map(m => m.data);
  setTimeout(() => { const all = data().things; chosen = ids.map(id => id === CAMERA ? id : all.findIndex(t => t.id && t.id === id)).filter((n, k) => n >= 0 || ids[k] === CAMERA); refresh(); });
  const lost = made[0].replaced; if (lost.length) { made[0].data.replaced = [...(made[0].data.replaced || []), ...lost].slice(-50); }
  tell(lost.length ? `The script changed the frame. ${lost.length} of your changes gave way: see the right side` : "The script changed the frame"); return made.map(m => m.data);
}, status(now) {
  const text = now.making ? "Working out light and models…" : now.trouble ? data().made_by + ": " + now.trouble.split("\n").at(-1) : "";
  if (text !== status_text) { if (status_text && !text) tell("Up to date"); else if (now.trouble && !now.making) tell(text, true); status_text = text; $("made").textContent = text.slice(0, 120); }
}});
// Models and pictures that change while the page is open are shown at once
const seen = {};
async function look_again() {
  const d = data(), files = new Set(); for (const o of Object.values(d.objects)) if (o.file) files.add(o.file); for (const m of Object.values(d.materials)) if (m.picture) files.add(m.picture);
  for (const known of renderer.pictures.values()) files.add(known.path);
  try { const now = await (await send("changes", {files: [...files]})).json(); for (const [path, when] of Object.entries(now)) { if (seen[path] && when && seen[path] !== when) renderer.changed(path); if (when) seen[path] = when; } } catch {}
  setTimeout(look_again, 1500);
}

const data = () => work.data;
const CAMERA = -1;                                      // Things are known by their number; this is where the player starts
const thing = n => n === CAMERA ? data().camera : data().things[n];
const object = n => n === CAMERA ? {kind: "camera"} : data().objects[data().things[n].object];
const name_of = n => n === CAMERA ? "Camera" : data().things[n].object;
const turned_of = n => n === CAMERA ? [-thing(n).turned[0], thing(n).turned[1], 0] : thing(n).turned;
const FLOORS = ["ground", "terrain", "water"];
const has_shape = o => !(o.kind in ICONS);

function matrix_of(t, o, view) {
  if (o.kind === "box") return place(t.at, t.turned, t.scale.map((s, n) => s * o.size[n] / 10));
  if (o.kind === "billboard") return [...times(view.right, o.width), 0, ...times(view.up, o.height), 0, ...view.ahead, 0, ...t.at, 1];
  if (o.kind === "water") return place(t.at, t.turned, [1, 1, 1]);
  return place(t.at, t.turned, t.scale);
}
function box_of(n) {                                    // Its eight corners in the world
  const o = object(n), t = thing(n), mesh = has_shape(o) && renderer.mesh(o);
  const b = mesh ? mesh.box : [-2, -2, -2, 2, 2, 2], m = mesh ? matrix_of(t, o, spaces) : place(t.at, [0, 0, 0], [1, 1, 1]);
  return [0, 1, 2, 3, 4, 5, 6, 7].map(c => transform(m, [b[c & 1 ? 3 : 0], b[c & 2 ? 4 : 1], b[c & 4 ? 5 : 2]]));
}
const bounds = corners => [[0, 1, 2].map(k => Math.min(...corners.map(c => c[k]))), [0, 1, 2].map(k => Math.max(...corners.map(c => c[k])))];

// --- Drawing -------------------------------------------------------------------
function views() {
  const w = canvas.clientWidth, h = canvas.clientHeight, half = Math.round(w / 2);
  if (layout === "both") { spaces.rect = [0, 0, half - 1, h]; flat.rect = [half + 1, 0, w - half - 1, h]; return [spaces, flat]; }
  const one = layout === "3d" ? spaces : flat; one.rect = [0, 0, w, h]; return [one];
}
const view_at = (x, y) => views().find(v => x >= v.rect[0] && x < v.rect[0] + v.rect[2] && y >= v.rect[1] && y < v.rect[1] + v.rect[3]);

function draw() {
  const scale = devicePixelRatio, w = canvas.clientWidth, h = canvas.clientHeight;
  for (const c of [scene, canvas]) if (c.width !== Math.round(w * scale) || c.height !== Math.round(h * scale)) { c.width = Math.round(w * scale); c.height = Math.round(h * scale); }
  pen.setTransform(scale, 0, 0, scale, 0, 0); pen.clearRect(0, 0, w, h);
  const world = data().world, lamps = data().things.filter(t => data().objects[t.object].kind === "light").map(t => ({at: t.at, turned: t.turned, ...data().objects[t.object]}));
  for (const view of views()) {
    view.setup(world.far); renderer.start(view, world, $("bright").checked || view.flat);
    const items = data().things.flatMap((t, n) => {
      const o = data().objects[t.object], mesh = has_shape(o) && renderer.mesh(o);
      return mesh ? [{mesh, matrix: matrix_of(t, o, view), material: data().materials[o.material], light: t.light, mark: chosen.includes(n) ? [1, .6, .1, .18] : over === n ? [1, 1, 1, .08] : null}] : [];
    });
    if (ghost && has_shape(ghost.object)) { const mesh = renderer.mesh(ghost.object); if (mesh) items.push({mesh, matrix: matrix_of(ghost.thing, ghost.object, view), material: data().materials[ghost.object.material], mark: [.4, .9, .5, .35]}); }
    renderer.surfaces(items, lamps); grid(view);
    for (const n of chosen) if (n === CAMERA || has_shape(object(n))) if (n !== CAMERA) {
      const c = box_of(n); renderer.lines([0, 1, 2, 3, 4, 5, 6, 7].flatMap(a => [1, 2, 4].filter(bit => !(a & bit)).flatMap(bit => [c[a], c[a | bit]])), [1, .65, .15, .9], 0, true);
    }
    pen.save(); pen.beginPath(); pen.rect(...view.rect); pen.clip();
    if (view.flat) rulers(view);
    paths(view); icons(view); if (!placing) gizmo(view);
    pen.restore();
  }
  if (layout === "both") { pen.fillStyle = "#3d4248"; pen.fillRect(Math.round(w / 2) - 1, 0, 2, h); }
  if (drag?.box) { const [a, b] = drag.box; pen.strokeStyle = "#f0a035"; pen.fillStyle = "#f0a03522"; pen.lineWidth = 1; pen.beginPath(); pen.rect(a[0], a[1], b[0] - a[0], b[1] - a[1]); pen.fill(); pen.stroke(); }
}

const nice = n => { const ten = 10 ** Math.floor(Math.log10(n)); return ten * (n / ten < 2 ? 2 : n / ten < 5 ? 5 : 10); };
function grid(view) {
  if (!view.flat) {
    const step = nice(Math.max(Math.abs(view.eye[1]), 15) / 6), reach = 40, [mx, , mz] = view.eye.map(n => Math.round(n / step) * step), lines = [];
    for (let n = -reach; n <= reach; ++n) lines.push([mx + n * step, 0, mz - reach * step], [mx + n * step, 0, mz + reach * step], [mx - reach * step, 0, mz + n * step], [mx + reach * step, 0, mz + n * step]);
    renderer.lines(lines, [1, 1, 1, .16], reach * step * .8);
    renderer.lines([[-1e4, 0, 0], [1e4, 0, 0]], [.94, .42, .35, .5]); renderer.lines([[0, 0, -1e4], [0, 0, 1e4]], [.35, .63, .94, .5]);
    return;
  }
  const step = nice(view.size / view.rect[3] * 40), small = [], u = view.right, v = view.up, a = dot(view.middle, u), b = dot(view.middle, v), depth = times(view.ahead, -9e3);
  const line = (x1, y1, x2, y2) => small.push(add(depth, add(times(u, x1), times(v, y1))), add(depth, add(times(u, x2), times(v, y2))));
  for (let x = Math.ceil((a - view.wide) / step) * step; x < a + view.wide; x += step) line(x, b - view.high, x, b + view.high);
  for (let y = Math.ceil((b - view.high) / step) * step; y < b + view.high; y += step) line(a - view.wide, y, a + view.wide, y);
  renderer.lines(small, [1, 1, 1, .09]);
  const main = small.splice(0); line(0, b - view.high, 0, b + view.high); line(a - view.wide, 0, a + view.wide, 0);
  renderer.lines(small, [1, 1, 1, .3]);
}
function rulers(view) {
  const step = nice(view.size / view.rect[3] * 40), [x, y, w, h] = view.rect, a = dot(view.middle, view.right), b = dot(view.middle, view.up);
  pen.font = "11px system-ui"; pen.fillStyle = "#9ba3ab"; pen.textAlign = "center";
  for (let n = Math.ceil((a - view.wide) / step) * step; n < a + view.wide; n += step) pen.fillText(round(n), x + ((n - a) / view.wide + 1) / 2 * w, y + h - 6);
  pen.textAlign = "left";
  for (let n = Math.ceil((b - view.high) / step) * step; n < b + view.high; n += step) { const at = y + (1 - (n - b) / view.high) / 2 * h; if (at < h - 20 && at > 44) pen.fillText(round(n), x + 4, at + 4); }
}

// The paths of what is chosen, from where it stands
function paths(view) {
  for (const n of chosen) { const o = n !== CAMERA && object(n), m = o && (o.movements ?? []).find(m => m.kind === "path"); if (!m) continue; const from = thing(n).at, all = [from, ...(m.nodes ?? []).map(node => add(from, node.at))].map(p => view.point(p)?.slice(0, 2)); pen.strokeStyle = "#7cc4ff"; pen.fillStyle = "#7cc4ff"; pen.lineWidth = 2;
    for (let k = 1; k < all.length; k++) if (all[k] && all[k - 1]) { pen.beginPath(); pen.moveTo(...all[k - 1]); pen.lineTo(...all[k]); pen.stroke(); pen.beginPath(); pen.arc(...all[k], 4, 0, 7); pen.fill(); } if (m.loop && !m.turns_back && all[0] && all.at(-1) && all.length > 2) { pen.setLineDash([5, 5]); pen.beginPath(); pen.moveTo(...all.at(-1)); pen.lineTo(...all[0]); pen.stroke(); pen.setLineDash([]); } }
}
function icon_things() {
  const found = data().things.flatMap((t, n) => data().objects[t.object].kind in ICONS ? [[n, t.at, data().objects[t.object]]] : []);
  return [...found, [CAMERA, data().camera.at, {kind: "camera"}]];
}
function icons(view) {
  pen.textAlign = "center"; pen.textBaseline = "middle";
  const all = icon_things(); if (ghost && !has_shape(ghost.object)) all.push([null, ghost.thing.at, ghost.object]);
  for (const [n, at, o] of all) {
    const p = view.point(at); if (!p) continue;
    const on = n === null || chosen.includes(n);
    if (on && o.kind === "light") ring(view, at, o.reach);
    if (n === CAMERA) {                                 // Where it looks
      const ahead = turning(turned_of(n))[2], to = view.point(add(at, times(ahead, view.unit_at(at) * 40)));
      if (to) { pen.strokeStyle = on ? "#f0a035" : "#e6e8ea"; pen.lineWidth = 2; pen.beginPath(); pen.moveTo(p[0], p[1]); pen.lineTo(to[0], to[1]); pen.stroke(); }
    }
    pen.beginPath(); pen.arc(p[0], p[1], 11, 0, 7); pen.fillStyle = o.kind === "light" ? hex(o.colour) + "cc" : "#26292ddd"; pen.fill();
    pen.lineWidth = on ? 2.5 : 1; pen.strokeStyle = on ? "#f0a035" : over === n ? "#fff" : "#9ba3ab"; pen.stroke();
    pen.font = "12px system-ui"; pen.fillStyle = "#fff"; pen.fillText(ICONS[o.kind], p[0], p[1] + 1);
    if (o.kind === "text") { pen.font = "bold 13px system-ui"; pen.fillStyle = hex(o.colour); pen.fillText(o.words.slice(0, 60), p[0], p[1] - 20); }
    else if (on || over === n || o.kind === "marker") { pen.font = "11px system-ui"; pen.fillStyle = "#e6e8ea"; pen.fillText(n === null ? "" : name_of(n), p[0], p[1] + 21); }
  }
  pen.textBaseline = "alphabetic";
}
function ring(view, at, reach) {
  const p = view.point(at); if (!p || !view.flat) return;
  pen.beginPath(); pen.arc(p[0], p[1], reach / view.unit_at(at), 0, 7); pen.strokeStyle = "#f0a03588"; pen.lineWidth = 1; pen.stroke();
}

// --- The handles of what is chosen -------------------------------------------------
const middle_of = () => times(chosen.map(n => thing(n).at).reduce(add), 1 / chosen.length);
function handles(view) {                                // [{part, path: points on the canvas}]
  if (!chosen.length) return [];
  const at = middle_of(), size = view.unit_at(at) * 80, p = view.point(at); if (!p) return [];
  const made = [], rows = tool === "scale" ? turning(turned_of(chosen[0])) : [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  if (tool === "scale" && chosen.every(n => n === CAMERA || object(n).kind in ICONS)) return [];
  for (let n = 0; n < 3; ++n) {
    if (tool === "turn") {
      const u = rows[(n + 1) % 3], v = rows[(n + 2) % 3], path = [];
      if (chosen.includes(CAMERA) && n !== 1) continue;
      for (let k = 0; k <= 48; ++k) path.push(view.point(add(at, times(add(times(u, Math.cos(k * Math.PI / 24)), times(v, Math.sin(k * Math.PI / 24))), size))));
      if (path.every(Boolean)) made.push({part: n, path});
    } else {
      const to = view.point(add(at, times(rows[n], size)));
      if (to && Math.hypot(to[0] - p[0], to[1] - p[1]) > 12) made.push({part: n, path: [p, to], end: true});
    }
  }
  if (tool !== "turn") made.push({part: "all", path: [p], end: true});
  return made;
}
function gizmo(view) {
  const near = drag?.view === view ? drag.part : drag ? null : handle_at(view, ...mouse)?.part;
  for (const {part, path, end} of handles(view)) {
    pen.strokeStyle = pen.fillStyle = near === part ? "#ffe08a" : part === "all" ? "#e6e8ea" : AXES[part]; pen.lineWidth = near === part ? 4 : 2.5;
    pen.beginPath(); path.forEach(([x, y], n) => n ? pen.lineTo(x, y) : pen.moveTo(x, y)); pen.stroke();
    const [x, y] = path.at(-1); if (!end) continue;
    if (tool === "scale" || part === "all") pen.fillRect(x - 5, y - 5, 10, 10);
    else { const a = Math.atan2(y - path[0][1], x - path[0][0]); pen.beginPath(); for (const [d, r] of [[0, 9], [2.4, 8], [-2.4, 8]]) pen.lineTo(x + Math.cos(a + d) * r, y + Math.sin(a + d) * r); pen.fill(); }
  }
}
function handle_at(view, x, y) {
  let best = null;
  if (view) for (const h of handles(view)) {
    let near = h.path.length === 1 ? Math.max(0, Math.hypot(h.path[0][0] - x, h.path[0][1] - y) - 3) : Infinity;
    for (let n = 1; n < h.path.length; ++n) {
      const [a, b] = [h.path[n - 1], h.path[n]], u = [b[0] - a[0], b[1] - a[1]], t = Math.min(1, Math.max(0, ((x - a[0]) * u[0] + (y - a[1]) * u[1]) / (u[0] ** 2 + u[1] ** 2 || 1)));
      near = Math.min(near, Math.hypot(a[0] + u[0] * t - x, a[1] + u[1] * t - y));
    }
    if (near < 8 && (!best || near < best.near)) best = {...h, near};
  }
  return best;
}

// --- What is under the pointer ----------------------------------------------------
function under(view, x, y, without = []) {
  let best = null;
  for (const [n, at] of icon_things()) { const p = view.point(at); if (p && !without.includes(n) && Math.hypot(p[0] - x, p[1] - y) < 13 && (!best || p[2] < best.depth)) best = {n, depth: p[2], icon: true, at}; }
  if (best) return best;
  const ray = view.ray(x, y);
  data().things.forEach((t, n) => {
    const o = data().objects[t.object]; if (without.includes(n) || !has_shape(o)) return;
    const mesh = renderer.mesh(o); if (!mesh) return;
    const found = hit(ray, mesh, matrix_of(t, o, view), data().materials[o.material]?.both_sides); if (found && (!best || found.far < best.far)) best = {...found, n};
  });
  return best && {...best, at: add(ray.from, times(ray.way, best.far))};
}
function on_plane(ray, at, normal) { const slope = dot(ray.way, normal); if (Math.abs(slope) < 1e-4) return null; const far = dot(sub(at, ray.from), normal) / slope; return far > 0 && far < 1e6 ? add(ray.from, times(ray.way, far)) : null; }
const steps = (value, size, free) => free || !size ? round(value) : round(Math.round(value / size) * size);
const snap = () => +$("snap").value, snap_angle = () => +$("snap_angle").value;

// --- Placing new things ----------------------------------------------------------
const free_name = (wish, known) => { const taken = Object.keys(known).map(k => k.toLowerCase()); let name = wish; for (let n = 2; taken.includes(name.toLowerCase()); ++n) name = wish.replace(/ \d+$/, "") + " " + n; return name; };
function new_object(kind, more = {}, name = NAMES[kind]) {
  const made = {kind, ...copy(kinds[kind]), ...more};
  if (start.painted.includes(kind)) made.material = kind === "model" ? "" : picked_material in data().materials ? picked_material : Object.keys(data().materials)[0] || "";
  if (start.solid.includes(kind)) made.solid = "still";
  begin(free_name(name, data().objects), made);
}
function begin(name, object, like = null) { placing = {name, object, like}; chosen = []; tab = "chosen"; canvas.focus(); show_ghost(false); refresh(); }
function stop_placing() { placing = ghost = null; refresh(); }
function show_ghost(free) {
  ghost = null; const view = placing && view_at(...mouse); stale = true; if (!view) return;
  const o = placing.object, t = {at: [0, 0, 0], turned: copy(placing.like?.turned || [0, 0, 0]), scale: copy(placing.like?.scale || [1, 1, 1])}, ray = view.ray(...mouse);
  let place_at = null, normal = [0, 1, 0];
  const found = view.kind === "3d" || view.kind === "top" ? under(view, ...mouse) : null;
  if (found && !found.icon) { place_at = found.at; normal = found.normal; } else place_at = view.flat ? on_plane(ray, view.kind === "top" ? [0, 0, 0] : view.middle, view.ahead) : on_plane(ray, [0, 0, 0], [0, 1, 0]);
  if (!place_at || long(sub(place_at, view.eye)) > 2e4) return;
  place_at = place_at.map((n, k) => Math.abs(normal[k]) > .9 ? n : steps(n, snap(), free));
  const mesh = has_shape(o) && renderer.mesh(o);
  if (mesh && o.kind !== "ground" && o.kind !== "terrain" && o.kind !== "water") {   // It rests on what it is put on
    const b = mesh.box, m = matrix_of(t, o, view); let low = Infinity;
    for (let c = 0; c < 8; ++c) low = Math.min(low, dot(transform(m, [b[c & 1 ? 3 : 0], b[c & 2 ? 4 : 1], b[c & 4 ? 5 : 2]]), normal));
    if (view.kind === "3d" || view.kind === "top") place_at = sub(place_at, times(normal, low));
  } else if (o.kind === "light" && found) place_at = add(place_at, times(normal, 20));
  t.at = place_at.map(n => round(n)); ghost = {thing: t, object: o};
}
function fresh_id(at) {                                 // And until the script knows better, the light of what stands nearest
  let near = null; if (data().made_by) for (const t of data().things) if (t.light) { const far = long(sub(t.at, at)); if (!near || far < near.far) near = {far, light: t.light}; }
  return {id: new_id(), ...(near ? {light: [...near.light]} : {})};
}
function put(more) {
  if (!ghost) return;
  const {name, object} = placing; if (!(name in data().objects)) data().objects[name] = copy(object);
  data().things.push({object: name, ...ghost.thing, ...fresh_id(ghost.thing.at)}); chosen = [data().things.length - 1]; tab = "chosen";
  if (!more) placing = ghost = null;
  work.done();
}

// --- Mouse --------------------------------------------------------------------------
function where(e) { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
canvas.oncontextmenu = e => e.preventDefault();
canvas.onpointerdown = e => {
  mouse = where(e); const view = view_at(...mouse); if (!view) return;
  if (typing()) document.activeElement.blur();
  canvas.focus(); canvas.setPointerCapture(e.pointerId); const [x, y] = mouse;
  if (e.button === 2 || e.button === 1) { drag = {kind: "look", view, last: mouse, moved: 0, button: e.button}; looking = !view.flat && e.button === 2; return; }
  if (e.button) return;
  if (placing) { show_ghost(e.ctrlKey); put(e.shiftKey); return; }
  const handle = handle_at(view, x, y);
  if (handle) return grab(view, handle.part);
  let found = under(view, x, y); if (found && !found.icon && fixed(found.n)) found = null;
  const again = e.shiftKey || e.ctrlKey;
  // Dragging with Shift chooses everything in a box, also over a floor
  const floor = found && !found.icon && FLOORS.includes(object(found.n).kind) && !chosen.includes(found.n);
  if (again && (!found || floor)) { drag = {kind: "box", view, from: mouse, before: [...chosen], box: null, click: floor ? found.n : null}; return; }
  // Without a second button: dragging looks around, a click chooses, and only what is chosen can be dragged away
  if (!again && !(found && chosen.includes(found.n))) { drag = {kind: "look", view, last: mouse, moved: 0, button: 0, click: found ? found.n : null}; return; }
  if (again) chosen = chosen.includes(found.n) ? chosen.filter(n => n !== found.n) : [...chosen.filter(n => n !== CAMERA), found.n];
  tab = "chosen"; refresh();
  if (chosen.includes(found.n)) grab(view, "body", found.at);
};
function grab(view, part, at = middle_of()) {
  const middle = middle_of(), rows = tool === "scale" ? turning(turned_of(chosen[0])) : [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  drag = {kind: part === "body" ? "move" : tool, part, view, from: mouse, at, middle, rows, moved: false, before: chosen.map(n => copy({...thing(n), turned: turned_of(n)})), start: null, total: 0, last: mouse};
}
function along(ray, at, axis) {                         // Where on a line the pointer is
  const w = sub(at, ray.from), b = dot(axis, ray.way), d = 1 - b * b; return Math.abs(d) < 1e-6 ? null : (b * dot(w, ray.way) - dot(w, axis)) / d;
}
function set_turned(n, turned) { if (n === CAMERA) thing(n).turned = [round(-turned[0]), round(turned[1])]; else thing(n).turned = turned.map(a => round(a, 3)); }

canvas.onpointermove = e => {
  const old = mouse; mouse = where(e); stale = true;
  if (!drag) {
    const view = view_at(...mouse); if (placing) return show_ghost(e.ctrlKey);
    const found = view && !handle_at(view, ...mouse) ? under(view, ...mouse) : null; over = found && !fixed(found.n) ? found.n : null; canvas.style.cursor = over !== null ? "pointer" : "default";
    $("where").textContent = found ? `${name_of(found.n)} at ${found.at.map(n => round(n, 1)).join(", ")}` : ""; return;
  }
  const {view} = drag, dx = mouse[0] - old[0], dy = mouse[1] - old[1];
  if (drag.kind === "look") {
    drag.moved += Math.abs(dx) + Math.abs(dy); if (!drag.button && drag.moved < 4) return;
    canvas.style.cursor = "grabbing";
    if (view.flat) { const s = view.size / view.rect[3]; view.middle = add(view.middle, add(times(view.right, -dx * s), times(view.up, dy * s))); }
    else if (drag.button === 1) { const s = speed / 200; view.at = add(view.at, add(times(view.right, -dx * s), times(view.up, dy * s))); }
    else view.turned = [Math.max(-89, Math.min(89, view.turned[0] - dy * .2)), view.turned[1] + dx * .2];
    return;
  }
  if (drag.kind === "box") {
    if (!drag.box && Math.hypot(mouse[0] - drag.from[0], mouse[1] - drag.from[1]) < 5) return;
    drag.box = [drag.from, mouse]; const [x1, x2] = [drag.from[0], mouse[0]].sort((a, b) => a - b), [y1, y2] = [drag.from[1], mouse[1]].sort((a, b) => a - b);
    chosen = [...new Set([...drag.before, ...data().things.flatMap((t, n) => { const p = view.point(t.at); return !FLOORS.includes(data().objects[t.object].kind) && !fixed(n) && p && p[0] >= x1 && p[0] <= x2 && p[1] >= y1 && p[1] <= y2 ? [n] : []; })])]; return;
  }
  if (!drag.moved && Math.hypot(mouse[0] - drag.from[0], mouse[1] - drag.from[1]) < 4) return;
  drag.moved = true; const ray = view.ray(...mouse), free = e.ctrlKey, {part, before, middle} = drag;
  if (drag.kind === "move") {
    let by;
    if (part === "body" || part === "all") {
      const normal = view.flat ? view.ahead : [0, 1, 0], first = drag.start ??= on_plane(view.ray(...drag.from), drag.at, normal), now = on_plane(ray, drag.at, normal);
      if (!first || !now) return; by = sub(now, first);
    } else { const first = drag.start ??= along(view.ray(...drag.from), middle, drag.rows[part]), now = along(ray, middle, drag.rows[part]); if (now === null || first === null) return; by = times(drag.rows[part], now - first); }
    // The first one goes to round places, the others keep their distance to it
    const to = before[0].at.map((n, k) => Math.abs(by[k]) < 1e-6 ? n : steps(n + by[k], snap(), free)); by = sub(to, before[0].at);
    chosen.forEach((n, k) => thing(n).at = add(before[k].at, by).map(v => round(v)));
  } else if (drag.kind === "turn") {
    const p = view.point(middle), way = -Math.sign(dot(drag.rows[part], view.flat ? view.ahead : sub(middle, view.eye))) || 1;
    let by = Math.atan2(mouse[1] - p[1], mouse[0] - p[0]) - Math.atan2(drag.last[1] - p[1], drag.last[0] - p[0]); by = (by + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
    drag.total += by * 180 / Math.PI * way; drag.last = mouse; const turn = around(part, steps(drag.total, snap_angle(), free));
    chosen.forEach((n, k) => { thing(n).at = add(middle, row_times(sub(before[k].at, middle), turn)).map(v => round(v)); set_turned(n, angles(rows_times(turning(before[k].turned), turn))); });
  } else {
    let factor;
    if (part === "all") factor = Math.exp((mouse[0] - drag.from[0] - mouse[1] + drag.from[1]) / 150);
    else { const first = drag.start ??= along(view.ray(...drag.from), middle, drag.rows[part]), now = along(ray, middle, drag.rows[part]); if (now === null || !first) return; factor = Math.max(.01, now / first); }
    if (!free) factor = Math.max(.1, Math.round(factor * 10) / 10);
    chosen.forEach((n, k) => { if (n !== CAMERA) { thing(n).scale = before[k].scale.map((s, a) => part === "all" || a === part ? round(s * factor) : s); if (part === "all") thing(n).at = add(middle, times(sub(before[k].at, middle), factor)).map(v => round(v)); } });
  }
  show_numbers();
};
canvas.onpointerup = canvas.onpointercancel = e => {
  const was = drag; drag = null; looking = false; stale = true; if (!was) return;
  if (was.kind === "look") { canvas.style.cursor = "default"; if (was.moved >= 4) return; if (was.button === 2) { if (placing) stop_placing(); else { const found = under(was.view, ...where(e)); if (found && (found.icon || !fixed(found.n)) && !chosen.includes(found.n)) { chosen = [found.n]; tab = "chosen"; refresh(); } object_menu(e); } } if (!was.button) { chosen = was.click === null ? [] : [was.click]; tab = "chosen"; refresh(); } return; }
  if (was.kind === "box") { if (was.click !== null && !was.box) chosen = [...was.before, was.click]; if (was.box || was.click !== null) { tab = "chosen"; refresh(); } return; }
  if (was.moved) work.done();
};
canvas.onwheel = e => {
  e.preventDefault(); mouse = where(e); const view = view_at(...mouse); if (!view) return; stale = true;
  const way = rolled(e); if (!way) return;
  if (looking) { speed = Math.min(2000, Math.max(5, speed * .8 ** way)); $("where").textContent = `Flies ${Math.round(speed)} per second`; return; }
  if (view.flat) { view.setup(data().world.far); const before = view.ray(...mouse).from; view.size = Math.min(2e4, Math.max(4, view.size * 1.18 ** way)); view.setup(data().world.far); view.middle = add(view.middle, sub(before, view.ray(...mouse).from)); }
  else { const found = under(view, ...mouse), far = found && !found.icon ? found.far : 80; view.at = add(view.at, times(view.ray(...mouse).way, -way * Math.max(2, Math.min(200, far * .15)))); }
};
canvas.ondblclick = () => { if (chosen.length === 1 && chosen[0] !== CAMERA && !placing) open_code(data().things[chosen[0]].object); };
canvas.onpointerleave = () => { over = null; if (!drag) { ghost = null; stale = true; } };

// --- Keys --------------------------------------------------------------------------
const LOOK = {arrowleft: [0, -1], arrowright: [0, 1], arrowup: [1, 0], arrowdown: [-1, 0]};
const FLY = {KeyW: [0, 0, 1], KeyS: [0, 0, -1], KeyA: [-1, 0, 0], KeyD: [1, 0, 0], KeyE: [0, 1, 0], KeyQ: [0, -1, 0]};
addEventListener("keydown", e => {
  if (typing()) { if (e.key === "Escape") document.activeElement.blur(); return; }
  const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
  if (ctrl) {
    if (k === "d") { e.preventDefault(); duplicate(); } else if (k === "a") { e.preventDefault(); chosen = data().things.map((_, n) => n).filter(n => !fixed(n)); refresh(); }
    else if (k === "c") keep(); else if (k === "x") { keep(); remove(); } else if (k === "i") { e.preventDefault(); insert_object(); }
    else if (k === "v") paste();
    return;
  }
  if (e.code in FLY && !e.altKey) { held.add(e.code); e.shiftKey ? held.add("fast") : held.delete("fast"); return; }
  if (e.key === "Shift") held.add("fast");
  if (k in LOOK && !chosen.length && document.activeElement?.tagName !== "BUTTON") { e.preventDefault(); held.add(k); if (!e.repeat) go(.04); return; }
  const act = {1: () => use("move"), 2: () => use("turn"), 3: () => use("scale"), f: focus, delete: remove, backspace: remove, end: drop, escape: () => { if (placing) stop_placing(); else { chosen = []; refresh(); } },
    arrowleft: () => nudge([-1, 0, 0]), arrowright: () => nudge([1, 0, 0]), arrowup: () => nudge([0, 0, 1]), arrowdown: () => nudge([0, 0, -1]), pageup: () => nudge([0, 1, 0]), pagedown: () => nudge([0, -1, 0])}[k];
  if (act && !(document.activeElement?.tagName === "BUTTON" && k.startsWith("arrow"))) { e.preventDefault(); act(); }
});
addEventListener("keyup", e => { held.delete(e.code); held.delete(e.key.toLowerCase()); if (e.key === "Shift") held.delete("fast"); });
addEventListener("blur", () => held.clear());
let clip = [];
function use(which) { tool = which; refresh(); }
function nudge(way) { if (!chosen.length) return; for (const n of chosen) thing(n).at = add(thing(n).at, times(way, snap() || 1)).map(v => round(v)); work.done("nudge"); }
function remove() {
  const gone = new Set(chosen.filter(n => n !== CAMERA)); if (!gone.size) return;
  data().things = data().things.filter((_, n) => !gone.has(n)); chosen = []; work.done();
}
function duplicate() {
  const from = chosen.filter(n => n !== CAMERA); if (!from.length) return; const step = snap() || 5;
  chosen = from.map(n => data().things.push({...copy(thing(n)), at: add(thing(n).at, [step, 0, 0]), id: new_id()}) - 1); work.done(); tell("Made copies next to them");
}
function paste() {
  if (!clip.length) return;
  chosen = clip.map(([name, o, t]) => { data().objects[name] ??= copy(o); if (o.material && !(o.material in data().materials)) data().objects[name].material = ""; return data().things.push({...copy(t), at: add(t.at, [snap() || 5, 0, 0]), id: new_id()}) - 1; });
  clip = chosen.map(n => copy([name_of(n), object(n), thing(n)])); work.done();
}
function drop() {                                       // Down to what is below
  for (const n of chosen.filter(n => n !== CAMERA)) {
    const [low, high] = bounds(box_of(n)), t = thing(n), from = [(low[0] + high[0]) / 2, low[1] + .5, (low[2] + high[2]) / 2]; let best = null;
    data().things.forEach((other, k) => {
      const o = data().objects[other.object], mesh = !chosen.includes(k) && has_shape(o) && renderer.mesh(o); if (!mesh) return;
      const found = hit({from, way: [0, -1, 0]}, mesh, matrix_of(other, o, spaces)); if (found && (best === null || found.far < best)) best = found.far;
    });
    const lift = has_shape(object(n)) ? low[1] : t.at[1]; t.at = [t.at[0], round(t.at[1] + (best === null ? -lift : from[1] - best - lift)), t.at[2]];
  }
  work.done();
}
function focus() {
  const what = chosen.length ? chosen : data().things.map((_, n) => n); if (!what.length) return;
  const [low, high] = bounds(what.flatMap(box_of)), middle = times(add(low, high), .5), size = Math.max(long(sub(high, low)), 10);
  spaces.setup(data().world.far); spaces.at = sub(middle, times(spaces.ahead, size * .95)); flat.middle = middle; flat.size = size * 1.6; stale = true;
}

let last = performance.now();
function tick(now) {
  go(Math.min(.1, (now - last) / 1000)); last = now;
  if (stale) { stale = false; draw(); }
  requestAnimationFrame(tick);
}
function go(passed) {                                       // What the held keys do
  const ways = [...held].filter(k => k in FLY), turns = [...held].filter(k => k in LOOK), here = view_at(...mouse) || views()[0];
  if (here.flat && (ways.length || turns.length)) {         // Over the flat view the same keys move it
    const [x, y] = [...ways.map(k => [FLY[k][0], FLY[k][2]]), ...turns.map(k => [LOOK[k][1], LOOK[k][0]])].reduce((a, b) => [a[0] + b[0], a[1] + b[1]]), by = here.size * passed * (held.has("fast") ? 2 : .7);
    here.middle = add(here.middle, add(times(here.right, x * by), times(here.up, y * by))); stale = true;
  } else if (turns.length) { const [up, side] = turns.map(k => LOOK[k]).reduce((a, b) => [a[0] + b[0], a[1] + b[1]]); spaces.turned = [Math.max(-89, Math.min(89, spaces.turned[0] + up * 60 * passed)), spaces.turned[1] + side * 90 * passed]; stale = true; }
  if (ways.length && !here.flat) {
    const [x, y, z] = ways.map(k => FLY[k]).reduce(add), by = speed * passed * (held.has("fast") ? 4 : 1);
    spaces.at = add(spaces.at, times(add(add(times(spaces.right, x), [0, y, 0]), times(spaces.ahead, z)), by)); stale = true; if (placing) show_ghost(false);
  }
}

// --- The panels ------------------------------------------------------------------------
function refresh() {
  chosen = chosen.filter(n => n === CAMERA || n < data().things.length); if (chosen.length > 1) chosen = chosen.filter(n => n !== CAMERA);
  if (placing?.object.material && !(placing.object.material in data().materials)) placing.object.material = "";
  page?.buttons(); stale = true; left(); right();
  document.querySelectorAll("[data-tool]").forEach(b => b.classList.toggle("on", b.dataset.tool === tool)); document.querySelectorAll("[data-views]").forEach(b => b.classList.toggle("on", b.dataset.views === layout));
  small_picture(); if (chosen.length || !placing) parent.shell?.workspace.chose(file, tab === "world" || !chosen.length ? "" : name_of(chosen[0]));
  $("flat_side").hidden = layout === "3d"; $("flat_side").style.left = layout === "both" ? "calc(50% + 8px)" : "8px";
}
const button = (name, act, _ = "", more = {}) => el("button", {textContent: name, onclick: act, ...more});

function left() {
  const side = $("left"), list = side.querySelector(".objects"), top = list?.scrollTop ?? 0, counts = {}; data().things.forEach(t => counts[t.object] = (counts[t.object] || 0) + 1);
  const search = el("input", {type: "search", placeholder: "Find", value: filter, "aria-label": "Find an object", oninput() { filter = this.value; left(); const box = side.querySelector("input"); box.focus(); box.setSelectionRange(filter.length, filter.length); }}), on = new Set(chosen.map(name_of));
  const one = (name, kind, act, more, place = null) => el("button", {type: "button", className: on.has(name) || placing?.name === name ? "on" : "", onclick: act, oncontextmenu: more, onpointerdown: place && (e => carry(e, place)), "aria-label": name}, badge({kind}), el("span", {textContent: name + ((counts[name] ?? 1) === 1 ? "" : ` ×${counts[name]}`)}));
  const known = Object.entries(data().objects).filter(([name, o]) => !o.fixed && name.toLowerCase().includes(filter.toLowerCase())).sort((a, b) => prefer.sort === "name" ? a[0].localeCompare(b[0]) : prefer.sort === "kind" ? a[1].kind.localeCompare(b[1].kind) || a[0].localeCompare(b[0]) : 0).map(([name, o]) => one(name, o.kind, () => { choose_object(name); if (!chosen.length) begin(name, o); }, e => { choose_object(name); object_menu(e); }, () => begin(name, o)));
  side.replaceChildren(button("Insert object", insert_object, "", {id: "insert", className: "on"}), search, el("div", {className: "objects" + (prefer.icons === "small" ? " small" : "")}, one("Camera", "camera", () => { placing = ghost = null; chosen = [CAMERA]; tab = "chosen"; refresh(); }, e => e.preventDefault()), ...known), button("Library", () => open_file("library"))); side.querySelector(".objects").scrollTop = top;
}
function choose_object(name) { placing = ghost = null; chosen = data().things.flatMap((t, n) => t.object === name ? [n] : []); tab = "chosen"; refresh(); }
// Dragged from the list into the frame: another one of the same object
function carry(e, place) {
  if (e.button) return; const [x, y] = [e.clientX, e.clientY]; let begun = false;
  const move = m => { if (!begun && Math.hypot(m.clientX - x, m.clientY - y) > 8) { begun = true; place(); } if (begun) { mouse = where(m); show_ghost(m.ctrlKey); } }, up = m => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); if (!begun) return; const r = canvas.getBoundingClientRect(); mouse = where(m); if (m.clientX > r.left && m.clientX < r.right && m.clientY > r.top && m.clientY < r.bottom) { show_ghost(m.ctrlKey); put(false); } else stop_placing(); };
  addEventListener("pointermove", move); addEventListener("pointerup", up);
}
// Choose what it is, and then click where it goes
function insert_object() {
  const box = $("insert_box"), placeable = new Set(Object.values(data().objects).filter(o => o.fixed).map(o => o.file)), search = el("input", {type: "search", "aria-label": "Find"}), found = el("div", {id: "kinds", className: "objects"});
  const all = [...Object.entries(NAMES).map(([kind, name]) => ({kind, name, act: () => new_object(kind)})), ...start.models.filter(path => !placeable.has(path)).map(path => { const name = path.split("/").at(-1).replace(/\.[^.]*$/, ""); return {kind: "model", name, act: () => new_object("model", {file: path}, name)}; })];
  const show = () => { const parts = search.value.toLowerCase().split(/\s+/); found.replaceChildren(...all.filter(o => parts.every(p => o.name.toLowerCase().includes(p))).slice(0, 400).map(o => button("", () => { box.close(); o.act(); }, "", {type: "button"})).map((b, n, made) => b)); [...found.children].forEach((b, n) => { const o = all.filter(o => parts.every(p => o.name.toLowerCase().includes(p)))[n]; b.append(badge(o), el("span", {textContent: o.name})); }); };
  search.oninput = show; box.replaceChildren(el("h2", {textContent: "New object"}), el("form", {onsubmit(e) { e.preventDefault(); found.querySelector("button")?.click(); }}, search), found, el("footer", {}, button("New picture", async () => { box.close(); await new_picture("pictures/new", {size: [64, 64]}); }), button("Cancel", () => box.close()))); show(); box.showModal(); search.focus();
}
function clone() {                                      // New objects with settings of their own
  const from = chosen.filter(n => n !== CAMERA); if (!from.length) return; const step = snap() || 5, called = {};
  for (const n of from) { const name = name_of(n); if (!(name in called)) { called[name] = free_name(name, data().objects); data().objects[called[name]] = copy(object(n)); } }
  chosen = from.map(n => data().things.push({...copy(thing(n)), object: called[name_of(n)], at: add(thing(n).at, [step, 0, 0]), id: new_id()}) - 1); work.done();
}
const keep = () => clip = chosen.filter(n => n !== CAMERA).map(n => copy([name_of(n), object(n), thing(n)]));
function remove_object(name) { data().things = data().things.filter(t => t.object !== name); delete data().objects[name]; chosen = []; work.done(); }
function object_menu(e) {
  const some = chosen.some(n => n !== CAMERA);
  menu(e, [{label: "Insert object", act: insert_object}, null, {label: "Duplicate", off: !some, act: duplicate}, {label: "Clone", off: !some, act: clone}, null, {label: "Cut", off: !some, act() { keep(); remove(); }}, {label: "Copy", off: !some, act: keep}, {label: "Paste", off: !clip.length, act: paste}, {label: "Delete", off: !some, act: remove}, null, {label: "To the ground", off: !some, act: drop}, {label: "Center", act: focus}, null, {label: "Show object events", off: !some, act: () => parent.shell?.workspace.show_events(file, name_of(chosen[0]))}, {label: "Select all instances of the object", off: !some, act: () => choose_object(name_of(chosen[0]))}, {label: "Select all objects with the same qualifiers", off: !some, act() { const same = JSON.stringify([...(object(chosen[0]).qualifiers ?? [])].sort()); chosen = data().things.flatMap((t, n) => JSON.stringify([...(data().objects[t.object].qualifiers ?? [])].sort()) === same && !fixed(n) ? [n] : []); refresh(); }}, {label: "Select all", act() { chosen = data().things.map((_, n) => n).filter(n => !fixed(n)); refresh(); }}]);
}
// What the start of the frame looks like, for the storyboard
let small_soon = 0;
function small_picture() {
  clearTimeout(small_soon); small_soon = setTimeout(() => {
    if (!canvas.clientWidth || drag) return; const w = scene.width, h = scene.height, view = new View("3d"), ratio = scene.width / canvas.clientWidth; view.at = [...data().camera.at]; view.turned = [...data().camera.turned]; view.rect = [0, 0, 320 / ratio, 180 / ratio]; if (w < 320 || h < 180) return;
    view.setup(data().world.far); renderer.start(view, data().world, false); const lamps = data().things.filter(t => data().objects[t.object].kind === "light").map(t => ({at: t.at, turned: t.turned, ...data().objects[t.object]}));
    renderer.surfaces(data().things.flatMap(t => { const o = data().objects[t.object], mesh = has_shape(o) && renderer.mesh(o); return mesh ? [{mesh, matrix: matrix_of(t, o, view), material: data().materials[o.material], light: t.light, mark: null}] : []; }), lamps);
    const small = el("canvas", {width: 320, height: 180}); small.getContext("2d").drawImage(scene, 0, 0, 320, 180, 0, 0, 320, 180); stale = true; const picture = small.toDataURL("image/jpeg", .8); send("small_picture", {file, picture}).then(() => parent.shell?.workspace.new_picture(file, picture)).catch(() => {});
  }, 900);
}
async function files_again() { Object.assign(start, await ask("files")); refresh(); }

let numbers = () => {};                                // Shows new numbers while something is dragged
function show_numbers() { numbers(); }
function right() {
  const side = beside, top = side.scrollTop;
  const tabs = el("div", {className: "tabs"}, ...[["chosen", "Object"], ["materials", "Materials"], ["world", "Frame"]].map(([id, name]) => button(name, () => { tab = id; refresh(); }, "", {className: tab === id ? "on" : ""})));
  const lost = data().replaced || [], says = v => v === null ? "removed" : Array.isArray(v) ? v.map(x => round(x, 1)).join(", ") : typeof v === "object" ? "changed" : String(v);
  const news = lost.length ? [el("h2", {textContent: "Your changes that gave way"}), el("div", {className: "list models"}, ...lost.map(r => el("div", {className: "row"},
    button(`${r.name}${r.setting ? " " + r.setting : ""}: ${says(r.yours)} → ${says(r.now)}`, () => { const n = data().things.findIndex(t => t.id === r.name); if (n >= 0) { chosen = [n]; tab = "chosen"; refresh(); focus(); } })))), button("Clear this list", () => { delete data().replaced; work.done(); })] : [];
  numbers = () => {}; side.replaceChildren(tabs, ...news, ...(tab === "chosen" ? chosen_panel() : tab === "materials" ? materials_panel() : world_panel()).filter(Boolean)); side.scrollTop = top;
}
const live = (set, name) => (value, final) => { set(value); stale = true; final ? work.done(name) : 0; };

// A field for a setting, by what kind of value it has
function setting(owner, name, more = {}) {
  const value = owner[name], change = live(v => owner[name] = v), title = label(name);
  if (/colour|glow|ambient|background/.test(name) && !Array.isArray(value[0])) return field(title, colour(value, change, title));
  if (name === "colours") return field("Colours", el("div", {className: "many"}, ...value.map((c, n) => colour(c, live(v => value[n] = v), "Colour " + (n + 1)))), "Each particle gets one between these");
  if (typeof value === "boolean") return field(title, check(value, change, title));
  if (Array.isArray(value)) return field(title, many(value, change, {label: title, names: {size: owner.kind === "box" ? ["across", "up", "deep"] : ["from", "to"], seconds: ["from", "to"]}[name], step: name === "seconds" ? .1 : name === "direction" ? .1 : 1, ...more}));
  if (typeof value === "number") return field(title, number(value, change, {label: title, low: ["gravity"].includes(name) ? -Infinity : 0, whole: name === "detail", ...more}));
  return field(title, text(value, change, title));
}
const file_choice = (owner, name, files, title, none) => field(title, choose(owner[name], [...(none ? [["", none]] : []), ...files.map(f => [f, f.split("/").at(-1)])], v => { owner[name] = v; work.done(); }, title), owner[name]);
// What is chosen, and the space around it if that is more than one thing. With nothing chosen: what the flat view shows
function refer() {
  let area = null;
  if (chosen.length > 1) area = bounds(chosen.flatMap(box_of)).map(corner => corner.map(v => round(v, 2)));
  else if (!chosen.length) {
    const [x, y, w, h] = flat.rect || [0, 0, 1, 1]; if (layout === "3d") return tell("Show the flat view: it says which area is meant", true);
    flat.setup(data().world.far); const corners = [flat.ray(x, y).from, flat.ray(x + w, y + h).from];
    area = bounds(corners).map(corner => corner.map((v, n) => Math.abs(flat.ahead[n]) > .5 ? null : round(v, 2)));
  }
  return copy_reference("things", {file, data: data(), chosen, area, saved: !work.dirty});
}
const LOWEST = {width: .1, depth: .1, height: .1, radius: .1, size: .1, reach: 1};

function chosen_panel() {
  if (placing) return [el("p", {textContent: `Placing ${placing.name}`}), button("Stop", stop_placing)];
  if (!chosen.length) return [reference_button(refer, "The area that the flat view shows, with everything in it.")];
  if (chosen[0] === CAMERA) return camera_panel();
  const names = [...new Set(chosen.map(name_of))], name = names[0], o = data().objects[name], one = names.length === 1, places = data().things.filter(t => t.object === name).length, made = [];
  if (one) {
    made.push(el("h2", {textContent: "Object"}), field("Name", text(name, v => rename(name, v.trim()), "Name"), "Python finds it by this name"));
    if (chosen.length < places) made.push(el("p", {className: "quiet", textContent: `It stands in ${places} places, and they all change with it.`}), el("div", {className: "buttons"}, button("Make this its own object", () => split(name), "Gives what is chosen a name and settings of its own")));
    if ("material" in o) made.push(material_field(o));
    for (const key of Object.keys(kinds[o.kind])) {
      if (key === "file") made.push(file_choice(o, "file", o.kind === "terrain" ? start.pictures : start.models, o.kind === "terrain" ? "Heights" : "File"));
      else if (key === "words") made.push(field("Words", el("textarea", {value: o.words, "aria-label": "Words", onchange() { o.words = this.value; work.done(); }})));
      else made.push(setting(o, key, {low: LOWEST[key] ?? (["area"].includes(key) ? 0 : key === "direction" || key === "gravity" ? -Infinity : 0), ...(key === "detail" ? {low: 1, high: 128} : {})}));
    }
    if ("solid" in o) made.push(field("Solid", choose(o.solid, [["still", "Yes, it stays there"], ["moves", "Yes, Python moves it"], ["", "No"]], v => { o.solid = v; work.done(); }, "Solid"), "What the player walks on and bumps into. What moves counts as a box"));
  } else made.push(el("h2", {textContent: `${chosen.length} things`}), el("p", {className: "quiet", textContent: names.slice(0, 12).join(", ")}));
  if (chosen.length === 1) made.push(...place_panel(chosen[0]));
  if (one) made.push(...start_fields(o), ...movement_fields(o), ...body_fields(o), ...value_fields(o), ...animation_fields(o), ...event_fields(o, name));
  made.push(el("h2", {textContent: "Do"}), el("div", {className: "buttons"}, button("Duplicate", duplicate, "Ctrl+D"), button("Clone", clone), button("To the ground", drop, "End"), button("Center", focus, "F"), button("Delete", remove, "Delete")),
    el("div", {className: "buttons"}, reference_button(refer, chosen.length === 1 ? "What this is, where it stands, and the code that has to do with it." : "This area and what is in it.")));
  if (one && chosen.length === places) made.push(el("div", {className: "buttons"}, button("Delete the object", () => remove_object(name))));
  return made;
}
// --- What an object has besides its shape: movements, a body, values, animations, qualifiers and behaviours -----------------
const MOVES = {static: ["Static", {}], ball: ["Bouncing ball", {speed: 40, ways: [], up: 0, gravity: 0, keeps: 1}], path: ["Path", {speed: 30, loop: true, turns_back: false, nodes: []}], mouse: ["Mouse controlled", {smooth: 0}], eight: ["Eight directions", {speed: 40, gain: 160, loss: 240, turns: true, camera: true, player: 1}],
  race: ["Race car", {speed: 60, gain: 40, loss: 30, turning: 120, player: 1}], platform: ["Platform", {speed: 40, gain: 200, loss: 300, gravity: 150, jump: 60, camera: true, player: 1}], circle: ["Circle", {speed: 90, radius: 20}], vector: ["Straight", {speed: 60, yaw: 0, up: 0, gravity: 0}], chase: ["Follow", {speed: 25, goal: "Player", near: 8}]};
const SAID = {speed: "Speed", gain: "Acceleration", loss: "Deceleration", turning: "Rotating speed", gravity: "Gravity", jump: "Jump strength", radius: "Radius", yaw: "Direction", up: "Upwards", keeps: "Keeps its speed", smooth: "Smoothness", near: "Distance", ways: "Initial directions", loop: "Loop the movement", turns_back: "Reverse at end", turns: "Turns to its way", camera: "As the camera looks", goal: "Follows", player: "Player", running: "Moving at start"};
const add_button = (name, act) => el("button", {type: "button", textContent: "+", "aria-label": name, onclick: act}), away = (name, act) => el("button", {type: "button", textContent: "×", "aria-label": name, onclick: act});
const list_of = (o, name) => o[name] ??= [], tidy = (o, name) => { if (!(Array.isArray(o[name]) ? o[name].length : Object.keys(o[name] ?? {}).length)) delete o[name]; };
let moving_at = 0;
function movement_fields(o) {
  const all = o.movements ?? [], made = [el("h2", {}, "Movement", add_button("New movement", () => { list_of(o, "movements").push({kind: "ball", ...copy(MOVES.ball[1])}); moving_at = o.movements.length - 1; work.done(); }))]; if (!all.length) return made;
  moving_at = Math.min(moving_at, all.length - 1); const m = all[moving_at], change = (key, value) => { m[key] = value; work.done(); };
  if (all.length > 1) made.push(field("Number", choose(moving_at, all.map((one, n) => [n, `${n} - ${MOVES[one.kind][0]}`]), v => { moving_at = v; refresh(); }, "Number of the movement")));
  made.push(el("div", {className: "row"}, field("Type", choose(m.kind, Object.entries(MOVES).map(([k, [name]]) => [k, name]), v => { all[moving_at] = {kind: v, ...copy(MOVES[v][1])}; work.done(); }, "Type of movement")), away("Remove this movement", () => { all.splice(moving_at, 1); tidy(o, "movements"); work.done(); })));
  for (const [key, usual] of Object.entries(MOVES[m.kind][1])) {
    const now = m[key] ?? usual, name = SAID[key]; if (key === "nodes") continue;
    if (key === "player") made.push(field(name, choose(now, [1, 2, 3, 4], v => change(key, +v), name))); else if (key === "ways") made.push(field(name, text(now.join(", "), v => change(key, v.split(/[\s,]+/).filter(Boolean).map(Number).filter(Number.isFinite)), name))); else if (key === "goal") made.push(field(name, choose(now, ["Player", ...Object.keys(data().objects)], v => change(key, v), name)));
    else if (typeof usual === "boolean") made.push(field(name, check(now, v => change(key, v), name))); else made.push(field(name, number(now, live(v => m[key] = v, key), {label: name, low: ["yaw", "up", "speed"].includes(key) ? -Infinity : 0, step: key === "keeps" ? .05 : 1})));
  }
  made.push(field(SAID.running, check(m.running !== false, v => { if (v) delete m.running; else m.running = false; work.done(); }, SAID.running)));
  if (m.kind === "path") {
    m.nodes ??= []; made.push(el("h2", {}, "Nodes", add_button("New node", () => { const last = m.nodes.at(-1)?.at ?? [0, 0, 0]; m.nodes.push({at: [last[0], last[1], last[2] + 30]}); work.done(); })));
    m.nodes.forEach((node, n) => made.push(el("div", {className: "known box"}, el("div", {}, many(node.at, live(() => {}, "node"), {label: `Node ${n + 1}`, step: snap() || 1})), away("Remove this node", () => { m.nodes.splice(n, 1); work.done(); }), el("div", {className: "many"}, text(node.name ?? "", v => { if (v.trim()) node.name = v.trim(); else delete node.name; work.done(); }, "Name"), number(node.speed ?? m.speed, live(v => node.speed = v, "node speed"), {label: "Speed", low: 0}), number(node.pause ?? 0, live(v => { if (v) node.pause = v; else delete node.pause; }, "node pause"), {label: "Pause", low: 0, step: .1})))));
  }
  return made;
}
function body_fields(o) {
  const kinds_ = [["", "None"], ["falls", "Falls"], ["moved", "Moved by events"], ["still", "Still"], ["touch", "Only notices"]], b = o.body, made = [el("h2", {textContent: "Physics"}), field("Body", choose(b?.kind ?? "", kinds_, v => { if (v) { o.body = {weight: 1, bounce: 0, grip: .5, shape: o.kind === "sphere" ? "ball" : "box", ...b, kind: v}; if ("solid" in o && ["falls", "touch"].includes(v)) o.solid = ""; } else delete o.body; work.done(); }, "Body"))];
  if (b) made.push(field("Shape", choose(b.shape, [["box", "Box"], ["ball", "Ball"], ["cylinder", "Cylinder"], ["capsule", "Capsule"], ["hull", "Hull"]], v => { b.shape = v; work.done(); }, "Shape")), field("Weight", number(b.weight, live(v => b.weight = v, "weight"), {low: .01, label: "Weight", step: .5})), field("Elasticity", number(b.bounce, live(v => b.bounce = v, "bounce"), {low: 0, high: 1, step: .05, label: "Elasticity"})), field("Friction", number(b.grip, live(v => b.grip = v, "grip"), {low: 0, high: 2, step: .05, label: "Friction"})));
  const f = o.force, ways = ["up", "down", "to the right", "to the left", "away", "closer"].map(w => [w, w[0].toUpperCase() + w.slice(1)]);
  made.push(field("Force", choose(f?.kind ?? "", [["", "None"], ["blow", "Fan"], ["pull", "Magnet"], ["carry", "Treadmill"]], v => { if (v) o.force = {strength: v === "carry" ? 20 : 100, ...(v === "carry" ? {} : {reach: 60}), ...(v === "pull" ? {} : {way: v === "blow" ? "up" : "to the right"}), kind: v}; else delete o.force; work.done(); }, "Force")));
  if (f) made.push(field(f.kind === "carry" ? "Speed" : "Strength", number(f.strength, live(v => f.strength = v, "strength"), {label: "Strength", step: 5})), "reach" in f ? field("Reach", number(f.reach, live(v => f.reach = v, "reach"), {low: 1, label: "Reach", step: 5})) : null, "way" in f ? field("Direction", choose(f.way, ways, v => { f.way = v; work.done(); }, "Direction of the force")) : null, field("Active at start", check(!f.off, v => { if (v) delete f.off; else f.off = true; work.done(); }, "Active at start")));
  return made.filter(Boolean);
}
const plain_value = v => /^true$/i.test(v) ? true : /^false$/i.test(v) ? false : v.trim() !== "" && Number.isFinite(+v) ? +v : v;
function value_fields(o) {
  const put = (usual, ask_) => { const name = prompt(ask_, usual)?.trim(); if (!name) return; if (!/^[A-Za-z_]\w*$/.test(name)) return tell("Letters, digits and _ only", true); return name; }, make = (usual, ask_, first) => { const name = put(usual, ask_); if (!name) return; (o.values ??= {})[name] ??= first; work.done(); };
  const rows = kind => Object.entries(o.values ?? {}).filter(([, v]) => typeof v === kind), drop_ = name => away("Remove " + name, () => { delete o.values[name]; tidy(o, "values"); work.done(); });
  return [["Alterable values", "number", "health", "The new alterable value:", 0], ["Alterable strings", "string", "title", "The new alterable string:", ""], ["Flags", "boolean", "awake", "The new flag:", false]].flatMap(([title, kind, usual, ask_, first]) => [el("h2", {}, title, add_button("New: " + title, () => make(usual, ask_, first))),
    ...rows(kind).map(([name, v]) => el("div", {className: "known"}, el("span", {textContent: name}), kind === "boolean" ? check(v, on => { o.values[name] = on; work.done(); }, name) : text(String(v), now => { o.values[name] = kind === "number" ? +now || 0 : now; work.done(); }, name), drop_(name)))]);
}
function animation_fields(o) {
  if (o.kind !== "model") return []; const all = o.animations ?? {};
  return [el("h2", {}, "Animations", add_button("New animation", () => { const name = prompt("The new animation:", "Walking")?.trim(); if (name) { (o.animations ??= {})[name] ??= [0, 20, 25, true]; work.done(); } })), ...Object.entries(all).map(([name, a]) => el("div", {className: "known box"}, el("strong", {textContent: name}), away("Remove " + name, () => { delete all[name]; tidy(o, "animations"); work.done(); }),
    field("Frames", many([a[0], a[1]], ([x, y], final) => { [a[0], a[1]] = [x, y]; if (final) work.done(); }, {names: ["first", "last"], whole: true, low: 0, label: name})), field("Speed", number(a[2], live(v => a[2] = v, "speed"), {low: 0, label: "Frames per second"})), field("Loop", check(a[3] !== false, v => { a[3] = v; work.done(); }, "Loop"))))];
}
function event_fields(o, name) {
  const known = [...new Set(Object.values(data().objects).flatMap(one => one.qualifiers ?? []))], lists = o.events ?? [];
  return [el("h2", {textContent: "Events"}), field("Qualifiers", text((o.qualifiers ?? []).join(", "), v => { o.qualifiers = [...new Set(v.split(",").map(q => q.trim()).filter(Boolean))]; tidy(o, "qualifiers"); work.done(); }, "Qualifiers")), known.length ? el("div", {className: "buttons"}, ...known.filter(q => !(o.qualifiers ?? []).includes(q)).map(q => button(q, () => { list_of(o, "qualifiers").push(q); work.done(); }))) : null,
    el("h2", {}, "Behaviours", add_button("New behaviour", async () => {
      const path = `behaviours/${name.replace(/[^\w-]+/g, "_").toLowerCase()}${lists.length ? "_" + (lists.length + 1) : ""}.events`; try { if (!start.events.includes(path)) { await send("new", {file: path}); start.events.push(path); } } catch (problem) { return tell(problem.message, true); } list_of(o, "events").push(path); work.done(); open_file(path);
    })), ...lists.map(path => el("div", {className: "row"}, button(path.split("/").at(-1), () => open_file(path)), away("Remove this behaviour", () => { o.events = lists.filter(p => p !== path); tidy(o, "events"); work.done(); }))),
    start.events.filter(p => p.startsWith("behaviours/") && !lists.includes(p)).length ? choose("", [["", "+"], ...start.events.filter(p => p.startsWith("behaviours/") && !lists.includes(p)).map(p => [p, p.split("/").at(-1)])], v => { if (v) { list_of(o, "events").push(v); work.done(); } }, "Add a behaviour") : null];
}
function start_fields(o) {
  const turn = (name, key) => field(name, check(!o[key], v => { if (v) delete o[key]; else o[key] = true; work.done(); }, name)); return [el("h2", {textContent: "Runtime"}), turn("Visible at start", "hidden"), turn("Created at start", "absent")];
}
function place_panel(n) {
  const t = thing(n), rows = [["Place", "at", snap() || 1], ["Turned", "turned", snap_angle() || 1]]; if (n !== CAMERA && !(object(n).kind in ICONS) && !["billboard", "water"].includes(object(n).kind)) rows.push(["Scale", "scale", .1]);
  const boxes = rows.map(([title, key, step]) => [key, many(t[key], live(() => {}, key), {step, label: title, names: key === "turned" && n === CAMERA ? ["up", "around"] : undefined})]);
  numbers = () => boxes.forEach(([key, box]) => [...box.children].forEach((input, k) => input.value = round(thing(n)[key][k])));
  return [el("h2", {textContent: "Here"}), ...boxes.map(([, box], k) => field(rows[k][0], box))];
}
function camera_panel() {
  return [el("h2", {textContent: "Camera"}), ...place_panel(CAMERA),
    el("div", {className: "buttons"}, button("Put it where I am", () => { data().camera = {at: spaces.at.map(v => round(v, 2)), turned: spaces.turned.map(v => round(v, 2))}; work.done(); }), button("Look through it", () => { spaces.at = [...thing(CAMERA).at]; spaces.turned = [...thing(CAMERA).turned]; if (layout === "flat") layout = "both"; refresh(); }), reference_button(refer, "Where the game starts.")),
    el("h2", {textContent: "Player"}), ...Object.keys(data().player).filter(k => k === "on" || data().player.on).filter(k => k !== "distance" || data().player.figure).map(k => k === "figure" ? field("Seen from behind", choose(data().player.figure, [["", "–"], ...Object.entries(data().objects).filter(([, o]) => o.kind === "model").map(([name]) => [name, name])], v => { data().player.figure = v; work.done(); }, "Seen from behind")) : setting(data().player, k, k === "turning" ? {step: .01} : {}))];
}
function rename(from, to) {
  if (!to || to === from) return refresh();
  if (to in data().objects || to === "Camera") { tell(`There already is something called ${to}`, true); return refresh(); }
  data().objects = Object.fromEntries(Object.entries(data().objects).map(([k, v]) => [k === from ? to : k, v])); for (const t of data().things) if (t.object === from) t.object = to; work.done();
}
function split(name) { const made = free_name(name, data().objects); data().objects[made] = copy(data().objects[name]); for (const n of chosen) thing(n).object = made; work.done(); }

const swatch = m => el("span", {className: "swatch", style: `background-color: ${hex(m.colour)};` + (m.picture ? `background-image: url("${picture_address(m.picture)}")` : "")});
const material_names = () => Object.keys(data().materials);
function material_field(o) { return field("Material", choose(o.material, [["", o.kind === "model" ? "The model's own" : "None"], ...material_names()], v => { o.material = picked_material = v; work.done(); }, "Material")); }
function materials_panel() {
  const all = data().materials, name = picked_material in all ? picked_material : material_names()[0], m = all[name];
  const list = el("div", {className: "list"}, ...material_names().map(k => el("div", {className: "row" + (k === name ? " on" : "")}, swatch(all[k]), button(k, () => { picked_material = k; refresh(); }))));
  list.querySelectorAll(".row").forEach(r => r.append(r.firstChild));
  const made = [list, el("div", {className: "buttons"}, button("New material", () => { const k = free_name("material", all); all[k] = copy(start.material); picked_material = k; work.done(); }),
    chosen.some(n => n !== CAMERA && "material" in object(n)) && m ? button("Use for what is chosen", () => { for (const n of chosen) if (n !== CAMERA && "material" in object(n)) object(n).material = name; work.done(); }) : null)];
  if (!m) return made;
  made.push(el("h2", {textContent: "Material"}), field("Name", text(name, v => {
    v = v.trim(); if (!v || v === name) return refresh(); if (v in all) { tell(`There already is a material ${v}`, true); return refresh(); }
    data().materials = Object.fromEntries(Object.entries(all).map(([k, x]) => [k === name ? v : k, x])); for (const o of Object.values(data().objects)) if (o.material === name) o.material = v; picked_material = v; work.done(); }, "Name")),
    setting(m, "colour"), file_choice(m, "picture", start.pictures, "Picture", "None"), el("div", {className: "buttons"}, edit_button(m.picture), button("Draw a new one", async () => { const made = await new_picture("pictures/" + name, {size: [64, 64]}); if (made) { m.picture = made; start.pictures.push(made); work.done(); } })), setting(m, "shiny", {high: 128}), setting(m, "glow"),
    field("See-through", choose(m.blend, [["", "No"], ["picture", "Like the picture"], ["cutout", "Holes, such as leaves"], ["add", "Light, such as fire"]], v => { m.blend = v; work.done(); }, "See-through")),
    setting(m, "lit"), setting(m, "repeat"), setting(m, "pixels"), setting(m, "both_sides"));
  const users = Object.entries(data().objects).filter(([, o]) => o.material === name).map(([k]) => k);
  made.push(el("p", {className: "quiet", textContent: users.length ? "Used by " + users.join(", ") : "Not used"}), el("div", {className: "buttons"}, button("Remove", () => { for (const k of users) data().objects[k].material = ""; delete all[name]; picked_material = ""; work.done(); })));
  return made;
}
function world_panel() {
  const w = data().world;
  return [el("h2", {textContent: "Frame"}), setting(w, "background"), setting(w, "ambient"), file_choice(w, "sky", start.pictures, "Sky", "None"),
    field("Fog", check(!!w.fog, on => { w.fog = on ? [100, 600] : null; work.done(); }, "Fog")), w.fog && field("From, to", many(w.fog, live(() => {}), {label: "Fog", names: ["from", "to"], step: 10, low: 0})),
    setting(w, "far", {low: 50, step: 50}), field("Gravity", number(w.gravity, live(v => w.gravity = v, "gravity"), {label: "Gravity", step: 5})), field("Smooth edges", choose(w.smooth_edges, [0, 2, 4, 6, 8], v => { w.smooth_edges = v; work.done(); }, "Smooth edges"))];
}

addEventListener("focus", () => files_again().catch(() => {}));                                   // A picture may have been changed in its editor

// --- The bar -----------------------------------------------------------------------------
$("snap").append(...[["0", "free"], "0.5", "1", "2", "5", "10", "20", "50"].map(o => el("option", {value: Array.isArray(o) ? o[0] : o, textContent: Array.isArray(o) ? o[1] : o}))); $("snap").value = "5";
$("snap_angle").append(...[["0", "free"], ["5", "5°"], ["15", "15°"], ["45", "45°"], ["90", "90°"]].map(([v, t]) => el("option", {value: v, textContent: t}))); $("snap_angle").value = "15";
for (const id of ["snap", "snap_angle", "bright"]) $(id).onchange = function () { this.blur(); refresh(); };
document.querySelectorAll("[data-tool]").forEach(b => b.onclick = () => use(b.dataset.tool)); document.querySelectorAll("[data-views]").forEach(b => b.onclick = () => { layout = b.dataset.views; refresh(); });
$("side").onchange = function () { flat.kind = this.value; this.blur(); refresh(); };
new ResizeObserver(() => stale = true).observe($("stage"));
spaces.turned = [-15, data().camera.turned[1]]; { const a = spaces.turned[1] * Math.PI / 180; spaces.at = add(data().camera.at, [-40 * Math.sin(a), 40, -40 * Math.cos(a)]); }
flat.middle = [...data().camera.at]; flat.size = 400;
refresh(); requestAnimationFrame(tick); look_again();
Object.assign(window.page, {panel: beside, preferred(all) { Object.assign(prefer, all); refresh(); }, choose(name, center = false) { choose_object(name); if (center && chosen.length) focus(); }, world() { placing = ghost = null; chosen = []; tab = "world"; refresh(); },
  act(what, name) { choose_object(name); if (what === "clone") clone(); else remove_object(name); }});
window.editor = {refer, work, renderer, spaces, flat, box_of, get chosen() { return chosen; }, set chosen(v) { chosen = v; refresh(); }};       // For tests
