// The picture editor, for textures and everything else that is a picture.
import {$, clicks, ask, check, choose, el, field, file, hex, many, number, send, session, tell, typing, Work} from "/static/common.js";

let start;
try { start = await ask("pictures", {file}); } catch (problem) { document.body.textContent = "The file can't be opened: " + problem.message; throw problem; }
$("title").textContent = $("title").title = file;

// --- Pictures never change once they are made: drawing makes a new one, so undo only has to remember numbers ---
const pictures = new Map(); let count = 0;             // number: {w, h, pixels: Uint8ClampedArray}
const keep = (w, h, pixels) => { pictures.set(++count, {w, h, pixels}); return count; };
async function pixels_of(path) {
  const data = new Uint8Array(await (await send("pixels", {path})).arrayBuffer()), end = data.indexOf(10), [w, h] = new TextDecoder().decode(data.subarray(0, end)).split(" ").map(Number);
  return {w, h, pixels: new Uint8ClampedArray(data.slice(end + 1).buffer)};
}
function cut(from, x, y, w, h) {
  const made = new Uint8ClampedArray(w * h * 4);
  for (let r = Math.max(0, -y); r < Math.min(h, from.h - y); ++r) { const a = Math.max(0, x), b = Math.min(from.w, x + w); if (b > a) made.set(from.pixels.subarray(((y + r) * from.w + a) * 4, ((y + r) * from.w + b) * 4), (r * w + a - x) * 4); }
  return made;
}
async function unpack() { const p = await pixels_of(file); return {picture: keep(p.w, p.h, p.pixels)}; }
function pack(data) {
  const p = pictures.get(data.picture); let raw = ""; for (let n = 0; n < p.pixels.length; n += 32768) raw += String.fromCharCode(...p.pixels.subarray(n, n + 32768));
  return {picture: [p.w, p.h, btoa(raw)]};
}
pack.before = () => finish();
const load = async () => { const fresh = await ask("pictures", {file}); return {...fresh, data: await unpack()}; };

let tool = "pencil", ink = [0, 0, 0, 255], other = [255, 255, 255, 255], size = 1, filled = false;
let zoom = 12, corner = [-4, -4], mouse = [0, 0], inside = false, drag = null, stale = true, floating = null, space = false;
const canvas = $("view"), pen = canvas.getContext("2d");
const work = new Work(await unpack(), () => refresh());
const page = session(work, start.changed, load, pack);
const here = () => work.data, pic = () => pictures.get(work.data.picture);

function image_of(p) {                                 // A canvas with a picture, made once
  if (!p.canvas) { p.canvas = document.createElement("canvas"); p.canvas.width = p.w; p.canvas.height = p.h; p.canvas.getContext("2d").putImageData(new ImageData(p.pixels, p.w, p.h), 0, 0); }
  return p.canvas;
}

// --- Drawing on the picture ---------------------------------------------------------------
let draft = null;                                      // The picture while something is drawn: {w, h, pixels}
const begin = () => { const p = pic(); draft = {w: p.w, h: p.h, pixels: new Uint8ClampedArray(p.pixels)}; return draft; };
const commit = (name = "") => { if (!draft) return; here().picture = keep(draft.w, draft.h, draft.pixels); draft = null; work.done(name); prune(); };
function prune() { if (pictures.size < 500) return; const used = new Set(); for (const s of [work.now, work.saved, ...work.past, ...work.future]) for (const m of s.matchAll(/"picture":(\d+)/g)) used.add(+m[1]); for (const k of pictures.keys()) if (!used.has(k)) pictures.delete(k); }
const dot = (p, x, y, c) => { if (x >= 0 && y >= 0 && x < p.w && y < p.h) p.pixels.set(c, (y * p.w + x) * 4); };
const point = (p, x, y, c) => { const o = Math.floor((size - 1) / 2); for (let a = 0; a < size; ++a) for (let b = 0; b < size; ++b) dot(p, x + a - o, y + b - o, c); };
function line(p, [x1, y1], [x2, y2], c) { const far = Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1), 1); for (let n = 0; n <= far; ++n) point(p, Math.round(x1 + (x2 - x1) * n / far), Math.round(y1 + (y2 - y1) * n / far), c); }
function shape(p, kind, [ax, ay], [bx, by], c) {
  if (kind === "line") return line(p, [ax, ay], [bx, by], c);
  const [x1, x2] = ax < bx ? [ax, bx] : [bx, ax], [y1, y2] = ay < by ? [ay, by] : [by, ay];
  if (kind === "box") { for (let y = y1; y <= y2; ++y) for (let x = x1; x <= x2; ++x) if (filled || x < x1 + size || x > x2 - size || y < y1 + size || y > y2 - size) dot(p, x, y, c); return; }
  const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2, rx = (x2 - x1 + 1) / 2, ry = (y2 - y1 + 1) / 2, within = (x, y, a, b) => a > 0 && b > 0 && ((x - cx) / a) ** 2 + ((y - cy) / b) ** 2 <= 1;
  for (let y = y1; y <= y2; ++y) for (let x = x1; x <= x2; ++x) if (within(x, y, rx, ry) && (filled || !within(x, y, rx - size, ry - size))) dot(p, x, y, c);
}
const colour_at = (p, x, y) => [...p.pixels.subarray((y * p.w + x) * 4, (y * p.w + x) * 4 + 4)];
function flood(p, x, y, c) {
  if (x < 0 || y < 0 || x >= p.w || y >= p.h) return; const all = new Uint32Array(p.pixels.buffer), old = all[y * p.w + x], next = new Uint32Array(new Uint8Array(c).buffer)[0]; if (old === next) return; const wait = [y * p.w + x];
  while (wait.length) { const n = wait.pop(); if (all[n] !== old) continue; all[n] = next; const a = n % p.w; if (a) wait.push(n - 1); if (a < p.w - 1) wait.push(n + 1); if (n >= p.w) wait.push(n - p.w); if (n < all.length - p.w) wait.push(n + p.w); }
}

// A chosen part: floating.box, and floating.pixels once it was lifted off the picture
function finish() { if (floating?.pixels) { const p = begin(), [x, y, w, h] = floating.box; paste_into(p, floating.pixels, x, y, w, h); floating = null; commit(); } floating = null; stale = true; }
function paste_into(p, pixels, x, y, w, h) { for (let b = 0; b < h; ++b) for (let a = 0; a < w; ++a) { const c = pixels.subarray((b * w + a) * 4, (b * w + a) * 4 + 4); if (c[3]) dot(p, x + a, y + b, c); } }
function lift(leave = false) { if (floating.pixels) return; const p = begin(), [x, y, w, h] = floating.box; floating.pixels = cut(p, x, y, w, h); if (!leave) { for (let b = 0; b < h; ++b) for (let a = 0; a < w; ++a) dot(p, x + a, y + b, [0, 0, 0, 0]); commit(); } else draft = null; }
let clip = null;

// --- Changing the whole picture ---
function remake(change) { finish(); const made = change(pic()); here().picture = keep(made.w, made.h, made.pixels); work.done(); }      // change(picture) gives {w, h, pixels}
function mapped(p, w, h, from) { const pixels = new Uint8ClampedArray(w * h * 4), a = new Uint32Array(p.pixels.buffer), b = new Uint32Array(pixels.buffer); for (let y = 0; y < h; ++y) for (let x = 0; x < w; ++x) { const [u, v] = from(x, y); if (u >= 0 && v >= 0 && u < p.w && v < p.h) b[y * w + x] = a[v * p.w + u]; } return {w, h, pixels}; }
const mirror = p => mapped(p, p.w, p.h, (x, y) => [p.w - 1 - x, y]);
const flip = p => mapped(p, p.w, p.h, (x, y) => [x, p.h - 1 - y]);
const quarter = p => mapped(p, p.h, p.w, (x, y) => [y, p.h - 1 - x]);
const canvas_size = (p, w, h, dx, dy) => mapped(p, w, h, (x, y) => [x - dx, y - dy]);
function stretch(p, w, h) { return mapped(p, w, h, (x, y) => [Math.floor((x + .5) * p.w / w), Math.floor((y + .5) * p.h / h)]); }
function used_box(p) { let [x1, y1, x2, y2] = [p.w, p.h, -1, -1]; for (let y = 0; y < p.h; ++y) for (let x = 0; x < p.w; ++x) if (p.pixels[(y * p.w + x) * 4 + 3]) { x1 = Math.min(x1, x); x2 = Math.max(x2, x); y1 = Math.min(y1, y); y2 = Math.max(y2, y); } return x2 < 0 ? null : [x1, y1, x2 - x1 + 1, y2 - y1 + 1]; }
// --- The view -------------------------------------------------------------------------------------
const at_pixel = () => [Math.floor(mouse[0] / zoom + corner[0]), Math.floor(mouse[1] / zoom + corner[1])], to_view = ([x, y]) => [(x - corner[0]) * zoom, (y - corner[1]) * zoom];
let checks = null;
function draw() {
  const scale = devicePixelRatio, w = canvas.clientWidth, h = canvas.clientHeight; if (canvas.width !== Math.round(w * scale) || canvas.height !== Math.round(h * scale)) { canvas.width = Math.round(w * scale); canvas.height = Math.round(h * scale); }
  pen.setTransform(scale, 0, 0, scale, 0, 0); pen.fillStyle = "#15171a"; pen.fillRect(0, 0, w, h); const p = pic();
  const [x, y] = to_view([0, 0]), [pw, ph] = [p.w * zoom, p.h * zoom];
  if (!checks) { const c = document.createElement("canvas"); c.width = c.height = 16; const q = c.getContext("2d"); q.fillStyle = "#4a4f55"; q.fillRect(0, 0, 16, 16); q.fillStyle = "#5b6067"; q.fillRect(0, 0, 8, 8); q.fillRect(8, 8, 8, 8); checks = pen.createPattern(c, "repeat"); }
  pen.fillStyle = checks; pen.fillRect(x, y, pw, ph); pen.imageSmoothingEnabled = false;
  const show = (q, at) => pen.drawImage(q, x + at[0] * zoom, y + at[1] * zoom, q.width * zoom, q.height * zoom);
  show(image_of(draft ? {...draft, canvas: null} : p), [0, 0]);
  if (floating) { const [a, b, c, d] = floating.box; if (floating.pixels && c && d) show(image_of({w: c, h: d, pixels: floating.pixels}), [a, b]); pen.setLineDash([4, 4]); pen.strokeStyle = "#fff"; pen.lineWidth = 1; pen.strokeRect(x + a * zoom + .5, y + b * zoom + .5, c * zoom, d * zoom); pen.lineDashOffset = 4; pen.strokeStyle = "#000"; pen.strokeRect(x + a * zoom + .5, y + b * zoom + .5, c * zoom, d * zoom); pen.setLineDash([]); pen.lineDashOffset = 0; }
  if ($("grid").checked && zoom >= 7) { pen.strokeStyle = "#0000003a"; pen.lineWidth = 1; pen.beginPath(); for (let n = 0; n <= p.w; ++n) { pen.moveTo(Math.round(x + n * zoom) + .5, y); pen.lineTo(Math.round(x + n * zoom) + .5, y + ph); } for (let n = 0; n <= p.h; ++n) { pen.moveTo(x, Math.round(y + n * zoom) + .5); pen.lineTo(x + pw, Math.round(y + n * zoom) + .5); } pen.stroke(); }
  pen.strokeStyle = "#9ba3ab"; pen.strokeRect(x - .5, y - .5, pw + 1, ph + 1);
  if (inside && !drag && ["pencil", "eraser", "line"].includes(tool)) { const [a, b] = at_pixel(), o = Math.floor((size - 1) / 2); pen.strokeStyle = "#fff"; pen.lineWidth = 1; pen.strokeRect((a - o - corner[0]) * zoom + .5, (b - o - corner[1]) * zoom + .5, size * zoom, size * zoom); }
}
const set_zoom = to => { zoom = Math.min(64, Math.max(.25, to)); if (zoom > 1) zoom = Math.round(zoom); $("zoom").textContent = Math.round(zoom * 100) + "%"; stale = true; };
function whole() { const p = pic(); const [w, h] = [canvas.clientWidth, canvas.clientHeight]; set_zoom(Math.min(32, Math.floor(Math.min((w - 60) / p.w, (h - 60) / p.h)) || Math.min((w - 60) / p.w, (h - 60) / p.h))); corner = [(p.w - w / zoom) / 2, (p.h - h / zoom) / 2]; }

const track = e => { const r = canvas.getBoundingClientRect(); mouse = [e.clientX - r.left, e.clientY - r.top]; inside = true; stale = true; };
canvas.oncontextmenu = e => e.preventDefault();
canvas.onpointerdown = e => {
  track(e); if (typing()) document.activeElement.blur(); canvas.focus(); canvas.setPointerCapture(e.pointerId); if (e.button === 1 || space) { drag = {pan: [...corner], from: [...mouse]}; return; }
  const at = at_pixel(), colour = tool === "eraser" ? [0, 0, 0, 0] : e.button === 2 ? other : ink, p = pic();
  if (tool === "pick" || e.altKey) { if (at[0] >= 0 && at[1] >= 0 && at[0] < p.w && at[1] < p.h) { const c = colour_at(p, ...at); e.button === 2 ? other = c : ink = c; refresh(); } return; }
  if (tool === "select") {
    if (floating) { const [x, y, w, h] = floating.box; if (at[0] >= x && at[1] >= y && at[0] < x + w && at[1] < y + h) { lift(e.ctrlKey); drag = {carry: [...floating.box], from: at}; return; } finish(); }
    drag = {choose: at}; floating = {box: [...at, 0, 0]}; return;
  }
  finish(); if (tool === "fill") { flood(begin(), ...at, colour); commit(); return; }
  drag = {tool, from: at, last: at, colour}; begin(); if (tool === "pencil" || tool === "eraser") point(draft, ...at, colour); else shape(draft, tool, at, at, colour);
};
canvas.onpointermove = e => {
  track(e); const at = at_pixel(), p = pic(); $("where").textContent = p ? `${at.join(", ")}   ${p.w} × ${p.h}` : ""; if (!drag) return;
  if (drag.pan) corner = [drag.pan[0] - (mouse[0] - drag.from[0]) / zoom, drag.pan[1] - (mouse[1] - drag.from[1]) / zoom];
  else if (drag.carry) floating.box = [drag.carry[0] + at[0] - drag.from[0], drag.carry[1] + at[1] - drag.from[1], drag.carry[2], drag.carry[3]];
  else if (drag.choose) { const c = [Math.min(Math.max(at[0], 0), p.w - 1), Math.min(Math.max(at[1], 0), p.h - 1)], d = drag.choose.map((n, k) => Math.min(Math.max(n, 0), [p.w, p.h][k] - 1)); floating.box = [Math.min(c[0], d[0]), Math.min(c[1], d[1]), Math.abs(c[0] - d[0]) + 1, Math.abs(c[1] - d[1]) + 1]; }
  else if (drag.tool === "pencil" || drag.tool === "eraser") { line(draft, drag.last, at, drag.colour); drag.last = at; }
  else { begin(); let to = at; if (e.shiftKey) { const dx = at[0] - drag.from[0], dy = at[1] - drag.from[1], far = Math.max(Math.abs(dx), Math.abs(dy)); to = drag.tool === "line" && Math.min(Math.abs(dx), Math.abs(dy)) * 2 < far ? (Math.abs(dx) > Math.abs(dy) ? [at[0], drag.from[1]] : [drag.from[0], at[1]]) : [drag.from[0] + (Math.sign(dx) || 1) * far, drag.from[1] + (Math.sign(dy) || 1) * far]; } shape(draft, drag.tool, drag.from, to, drag.colour); }
};
canvas.onpointerup = canvas.onpointercancel = () => { const was = drag; drag = null; stale = true; if (!was) return; if (was.tool) commit(); if (was.choose && floating.box[2] * floating.box[3] < 2) floating = null; if (was.choose) left(); };
canvas.onpointerleave = () => { inside = false; stale = true; };
canvas.onwheel = e => { e.preventDefault(); track(e); const way = clicks(e); if (!way) return; const at = [mouse[0] / zoom + corner[0], mouse[1] / zoom + corner[1]]; set_zoom(way < 0 ? Math.max(zoom * 1.25, zoom >= 1 ? zoom + 1 : 0) : zoom > 1 ? Math.max(1, Math.min(zoom * .8, zoom - 1)) : zoom * .8); corner = [at[0] - mouse[0] / zoom, at[1] - mouse[1] / zoom]; };
const KEYS = {b: "pencil", e: "eraser", l: "line", r: "box", o: "ellipse", g: "fill", i: "pick", m: "select"};
addEventListener("keydown", e => {
  if (typing() || $("import").open) { if (e.key === "Escape") document.activeElement.blur(); return; } const k = e.key.toLowerCase();
  if (e.ctrlKey || e.metaKey) {
    if (k === "c" && pic()) { const [x, y, w, h] = floating?.box || [0, 0, pic().w, pic().h]; clip = {w, h, pixels: floating?.pixels ? new Uint8ClampedArray(floating.pixels) : cut(pic(), x, y, w, h), at: [x, y]}; tell("Copied"); }
    else if (k === "x" && floating) { lift(); clip = {w: floating.box[2], h: floating.box[3], pixels: floating.pixels, at: floating.box.slice(0, 2)}; floating = null; stale = true; }
    else if (k === "v" && clip && pic()) { finish(); tool = "select"; floating = {box: [...clip.at, clip.w, clip.h], pixels: new Uint8ClampedArray(clip.pixels)}; refresh(); }
    else if (k === "a" && pic()) { e.preventDefault(); finish(); tool = "select"; floating = {box: [0, 0, pic().w, pic().h]}; refresh(); } return;
  }
  if (e.key === " " && document.activeElement?.tagName !== "BUTTON") { e.preventDefault(); space = true; } else if (k === "delete" && floating) { lift(); floating = null; stale = true; } else if (k === "escape") finish(); else if (k === "x") { [ink, other] = [other, ink]; refresh(); }
  else if (KEYS[k]) use(KEYS[k]);
});
addEventListener("keyup", e => { if (e.key === " ") space = false; });
function use(which) { if (which !== "select") finish(); tool = which; refresh(); }

// --- Panels ---------------------------------------------------------------------------------------------
const button = (name, act, title = "", more = {}) => el("button", {textContent: name, onclick: act, title, ...more});
const TOOLS = {pencil: "Pencil", eraser: "Eraser", line: "Line", box: "Rectangle", ellipse: "Ellipse", fill: "Fill", pick: "Take colour", select: "Select"};
const HINTS = {pencil: "Left and right button draw with the two colours. Alt+click takes a colour.", select: "Drag around something, then drag it. Ctrl+C, Ctrl+V: copy, also to other pictures.", line: "Shift: straight.", box: "Shift: a square.", ellipse: "Shift: a circle."};
const PALETTE = ["#000000", "#1d2b53", "#7e2553", "#008751", "#ab5236", "#5f574f", "#c2c3c7", "#ffffff", "#ff004d", "#ffa300", "#ffec27", "#00e436", "#29adff", "#83769c", "#ff77a8", "#ffccaa", "#291814", "#422136", "#125359", "#742f29", "#49333b", "#a28879", "#f3ef7d", "#be1250", "#ff6c24", "#a8e72e", "#00b543", "#065ab5", "#754665", "#ff6e59", "#ff9d81", "#2e2e38"];
const parse = h => [1, 3, 5].map(n => parseInt(h.slice(n, n + 2), 16));
function left() {
  const side = $("left"), top = side.scrollTop, p = pic();
  const one = (c, set, name) => field(name, el("div", {className: "many"}, el("input", {type: "color", value: hex(c.slice(0, 3)), "aria-label": name, onchange() { set([...parse(this.value), c[3] || 255]); refresh(); }}), number(c[3], v => { set([...c.slice(0, 3), v]); refresh(); }, {low: 0, high: 255, whole: true, label: name + " visibility"})), "The number is how visible it is: 0 to 255");
  const palette = el("div", {className: "palette"}, ...PALETTE.map(h => el("button", {style: `background: ${h}`, title: "Right click: second colour", "aria-label": h, onclick() { ink = [...parse(h), 255]; refresh(); }, oncontextmenu(e) { e.preventDefault(); other = [...parse(h), 255]; refresh(); }})));
  const parts = [el("h2", {textContent: "Tools"}), el("div", {className: "tools"}, ...Object.entries(TOOLS).map(([id, name]) => button(name, () => use(id), Object.keys(KEYS).find(k => KEYS[k] === id).toUpperCase(), {className: tool === id ? "on" : ""}))),
    field("Pen size", number(size, v => { size = v; stale = true; }, {low: 1, high: 64, whole: true, label: "Pen size"})), ["box", "ellipse"].includes(tool) ? field("Filled", check(filled, v => { filled = v; }, "Filled")) : null,
    el("h2", {}, "Colours", button("⇄", () => { [ink, other] = [other, ink]; refresh(); }, "X: swaps them", {"aria-label": "Swap colours"})), one(ink, v => ink = v, "Left button"), one(other, v => other = v, "Right button"), palette];
  parts.push(el("h2", {textContent: "Picture"}),
    field("Size", many([p.w, p.h], () => {}, {low: 1, high: 4096, whole: true, label: "Size", names: ["across", "down"]})), el("div", {className: "buttons"}, button("Room", () => { const [w, h] = new_size(); remake(q => canvas_size(q, w, h, (w - q.w) >> 1, (h - q.h) >> 1)); }, "Gives it this size without changing what is drawn"), button("Stretch", () => { const [w, h] = new_size(); remake(q => stretch(q, w, h)); }, "Stretches it to this size"),
      button("Trim", () => { const box = used_box(pic()); if (!box) return; const [x, y, w, h] = box; remake(q => canvas_size(q, w, h, -x, -y)); }, "Cuts off empty edges")),
    el("div", {className: "buttons"}, button("Mirror", () => remake(mirror)), button("Upside down", () => remake(flip)), button("Turn 90°", () => remake(quarter)), button("Clear", () => remake(q => ({w: q.w, h: q.h, pixels: new Uint8ClampedArray(q.w * q.h * 4)})))));
  side.replaceChildren(...parts.filter(Boolean)); side.scrollTop = top;
}
const new_size = () => ["across", "down"].map(n => Math.max(1, parseInt(document.querySelector(`#left [aria-label="Size ${n}"]`).value) || 1));

function right() { $("right").replaceChildren(el("h2", {textContent: "Another picture"}), el("p", {className: "quiet", textContent: "Puts a picture from the game's folder or this computer in the place of this one."}), el("div", {className: "buttons"}, button("Import…", open_import))); }

// --- Importing: a picture from the game's folder or the computer ---
function open_import() {
  finish(); const box = $("import"); let source = null;
  const files = start.pictures.filter(f => f !== file), show = el("p", {className: "quiet"});
  const describe = () => { show.textContent = source ? `${source.w} × ${source.h}` : "Choose a picture."; go.disabled = !source; };
  const go = button("Import", () => { here().picture = keep(source.w, source.h, source.pixels); box.close(); work.done(); whole(); }, "", {disabled: true});
  const from_file = el("input", {type: "file", accept: "image/*", "aria-label": "From this computer", async onchange() { const f = this.files[0]; if (!f) return; try { const bitmap = await createImageBitmap(f), c = el("canvas"); c.width = bitmap.width; c.height = bitmap.height; const p = c.getContext("2d"); p.drawImage(bitmap, 0, 0); source = {w: c.width, h: c.height, pixels: p.getImageData(0, 0, c.width, c.height).data}; } catch { tell("That isn't a picture", true); } describe(); }});
  box.replaceChildren(el("h2", {textContent: "Import a picture", style: "margin-top: 0"}), files.length ? field("From the game", choose("", [["", "Choose"], ...files], async v => { if (!v) return; try { source = await pixels_of(v); } catch (problem) { tell(problem.message, true); } describe(); }, "From the game")) : "", field("From this computer", from_file),
    show, el("div", {className: "buttons"}, go, button("Cancel", () => box.close())));
  describe(); box.showModal();
}

function refresh() {
  page?.buttons(); stale = true; left(); right();
  $("hint").textContent = HINTS[tool] || ""; canvas.style.cursor = "crosshair";
}
$("grid").onchange = () => stale = true; $("whole").onclick = whole;
new ResizeObserver(() => stale = true).observe(canvas); refresh(); requestAnimationFrame(whole);
(function tick() { if (stale) { stale = false; draw(); } requestAnimationFrame(tick); })();
window.editor = {work, pictures, to_view, pic, here, get state() { return {tool, floating}; }};       // For tests
