// The workspace: the application with its frames and their objects, the properties of what is chosen, the storyboard, and the bar that leads to the editors.
import {$, ask, send, el, tell, prefer, keep, text, number, check, choose, field} from "/static/common.js";
import {menu} from "/static/menu.js";
import {badge} from "/static/badge.js";

let shell, app = null, chosen = {kind: "application"}, folded = new Set(JSON.parse(sessionStorage.folded ?? "[]")), pictures = {}, past = [], future = [], walking = false, drawn = {};
export const the_app = () => app;
const frames = () => app?.data.frames ?? [], frame_of = file => frames().find(f => f.file === file), title_of = f => f.title || f.file.split("/").at(-1).replace(/\.\w+$/, "");
const button = (textContent, onclick, more = {}) => el("button", {type: "button", textContent, onclick, ...more});
const page_of = file => shell.tabs.get(file)?.page.contentWindow?.page;

export async function look() {
  let fresh; try { fresh = await ask("project"); } catch (problem) { return tell(problem.message, true); }
  if (JSON.stringify(fresh) !== JSON.stringify(app)) { app = fresh; for (const f of frames()) ask("small_picture", {file: f.file}).then(({picture}) => { if (pictures[f.file] !== picture) { pictures[f.file] = picture; storyboard(); } }).catch(() => {}); draw(); }
}
async function save() {
  try { const made = await (await send("save_project", {data: app.data, changed: app.changed})).json(); if (made.conflict) { tell("The application was changed elsewhere, and is loaded again", true); return look(); } app.changed = made.changed; draw(); } catch (problem) { tell(problem.message, true); app = null; look(); }
}
export function draw() { tree(); properties(); storyboard(); bar(); }
export function new_picture(file, picture) { pictures[file] = picture; storyboard(); }

// --- Which frame, and which editor of it --------------------------------------------------------------
const frame_shown = () => frame_of(shell.shown) ?? frames().find(f => f.events.includes(shell.shown)) ?? frame_of(chosen.file) ?? frames()[0];
const kind_shown = () => !shell.shown ? "story" : frame_of(shell.shown) || shell.shown.endsWith(".frame3d") ? "frame" : shell.shown.endsWith(".events") ? (prefer.events_view === "list" ? "list" : "grid") : "";
async function go(kind, file = frame_shown()?.file) {
  const frame = frame_of(file); if (kind === "story") return shell.show(""); if (!frame) return;
  if (kind === "frame") return shell.open_file(file);
  if (!has_events(frame)) return; keep("events_view", kind); let events = frame.events[0] ?? (app.made ? null : app.data.events[0]);
  if (!events) { events = file.replace(/\.frame3d$/, ".events"); try { if (!app.loose.includes(events)) await send("new", {file: events}); frame.events.push(events); await save(); } catch (problem) { return tell(problem.message, true); } }
  shell.open_file(events); page_of(events)?.view?.(kind);
}
const has_events = frame => app.made || !!(frame?.events.length || app.data.events.length);        // A game that is made in code gets no event list by itself
function beside(step) { const all = frames(), at = all.indexOf(frame_shown()) + step; if (all[at]) { chosen = {kind: "frame", file: all[at].file}; go(kind_shown() || "frame", all[at].file); draw(); } }
function bar() {
  const now = kind_shown(), all = frames(), here = frame_shown(), at = all.indexOf(here), pick = el("select", {"aria-label": "Frame", onchange() { chosen = {kind: "frame", file: this.value}; go(now === "story" || !now ? "frame" : now, this.value); draw(); }}, ...all.map((f, n) => el("option", {value: f.file, textContent: `${n + 1} - ${title_of(f)}`, selected: f === here})));
  const key = JSON.stringify([now, has_events(here), at, all.map(title_of), past.length > 1, future.length > 0]); if (drawn.bar === key) return; drawn.bar = key;
  $("bar").replaceChildren(el("span", {className: "set"}, ...[["story", "Storyboard editor"], ["frame", "Frame editor"], ["grid", "Event editor"], ["list", "Event list editor"]].map(([kind, name]) => button(name, () => go(kind), {className: now === kind ? "on" : "", id: "to_" + kind, disabled: kind !== "story" && !here || (kind === "grid" || kind === "list") && !has_events(here)}))),
    el("span", {className: "set"}, button("←", () => walk(past, future), {"aria-label": "Back", disabled: past.length < 2}), button("→", () => walk(future, past), {"aria-label": "Forward", disabled: !future.length})),
    all.length ? el("span", {className: "set"}, pick, button("‹", () => beside(-1), {"aria-label": "Previous frame", disabled: at < 1}), button("›", () => beside(1), {"aria-label": "Next frame", disabled: at < 0 || at >= all.length - 1})) : "");
}
function walk(from, to) { if (from === past) to.push(past.pop()); else past.push(future.pop()); const id = past.at(-1); walking = true; id && !shell.tabs.has(id) && id !== "code" ? shell.open_file(id) : shell.show(id); walking = false; bar(); }
// The window shows something else
export function shown(id) {
  if (!walking && past.at(-1) !== id) { past.push(id); future = []; if (past.length > 60) past.shift(); }
  const frame = frame_of(id) ?? frames().find(f => f.events.includes(id)); if (frame && chosen.file !== frame.file) chosen = {kind: "frame", file: frame.file}; else if (chosen.own && id) chosen = {...chosen, own: false};
  if (!id.endsWith(".frame3d") && chosen.kind === "object") { chosen = {kind: "frame", file: chosen.file}; if (frame_of(chosen.file)) page_of(chosen.file)?.world?.(); } draw();
}

const sorted = all => prefer.sort === "name" ? [...all].sort((a, b) => a.name.localeCompare(b.name)) : prefer.sort === "kind" ? [...all].sort((a, b) => a.kind.localeCompare(b.kind) || a.name.localeCompare(b.name)) : all;
// --- The tree -------------------------------------------------------------------------------
function tree() {
  const box = $("tree"), top = box.scrollTop; if (!app) return;
  const line = (deep, one, name, on, act, twice, more, inside = null) => el("div", {className: "leaf" + (on ? " on" : ""), style: `padding-left: ${4 + deep * 16}px`, role: "treeitem", tabIndex: 0, onclick: act, ondblclick: twice, oncontextmenu: more, onkeydown(e) { if (e.key === "Enter") twice(); }},
    inside === null ? el("span", {className: "fold"}) : el("button", {className: "fold", "aria-label": "Fold", textContent: folded.has(inside) ? "▸" : "▾", onclick(e) { e.stopPropagation(); folded.has(inside) ? folded.delete(inside) : folded.add(inside); sessionStorage.folded = JSON.stringify([...folded]); tree(); }}), badge(one), el("span", {className: "name", textContent: name}));
  const made = [line(0, {kind: "application"}, app.data.name, chosen.kind === "application", () => select({kind: "application"}), () => go(prefer["application opens"] ?? "story"), e => menu(e, [{label: "Storyboard editor", act: () => go("story")}, null, {label: "New frame", act: new_frame, off: !app.made}]), "")];
  if (!folded.has("")) for (const f of frames()) {
    const mine = chosen.file === f.file; made.push(line(1, {kind: "frame"}, title_of(f), mine && chosen.kind === "frame", () => select({kind: "frame", file: f.file}), () => go(prefer["frame opens"] ?? "frame", f.file), e => { select({kind: "frame", file: f.file}); frame_menu(e, f); }, f.file));
    if (!folded.has(f.file)) for (const o of sorted(app.objects[f.file] ?? []).slice(0, 600)) made.push(line(2, {kind: o.kind}, o.name, mine && chosen.kind === "object" && chosen.name === o.name, () => select({kind: "object", file: f.file, name: o.name}), () => prefer["object opens"] === "events" ? object_events(f, o.name) : (go("frame", f.file), on_page(f.file, p => p.choose(o.name, true))),
      e => { select({kind: "object", file: f.file, name: o.name}); menu(e, [{label: "Edit", act() { go("frame", f.file); on_page(f.file, p => p.choose(o.name, true)); }}, {label: "Show object events", off: !has_events(f), act: () => object_events(f, o.name)}, {label: "Clone", act: () => on_page(f.file, p => p.act("clone", o.name))}, null, {label: "Delete", act: () => on_page(f.file, p => p.act("delete", o.name))}]); }));
  }
  const key = made.map(m => m.outerHTML).join(); if (drawn.tree === key) return; drawn.tree = key; const had = box.contains(document.activeElement) && [...box.children].indexOf(document.activeElement); box.replaceChildren(...made); box.scrollTop = top; if (had !== false && had >= 0) box.children[had]?.focus({preventScroll: true});
}
export async function object_events(f, name) { await go("grid", f.file); const file = shell.shown; for (let n = 0; n < 100 && !page_of(file)?.show_object; n++) await new Promise(done => setTimeout(done, 50)); page_of(file)?.show_object?.(name); }
function frame_menu(e, f) {
  const no = !app.made; menu(e, [{label: "Frame editor", act: () => go("frame", f.file)}, {label: "Event editor", off: !has_events(f), act: () => go("grid", f.file)}, {label: "Event list editor", off: !has_events(f), act: () => go("list", f.file)}, null, {label: "New frame", off: no, act: new_frame}, {label: "Rename", off: no, act() { const name = prompt("The frame's title:", title_of(f))?.trim(); if (name) { f.title = name; save(); } }}, {label: "Clone", off: no, act: () => new_frame(null, f)}, null, {label: "Run frame", act: () => shell.run_frame(f.file)}, null,
    {label: "Delete", off: no || frames().length < 2, act() { if (confirm(`Take ${title_of(f)} out of the application? Its files stay in the folder.`)) { app.data.frames = frames().filter(o => o !== f); chosen = {kind: "application"}; save().then(look); } }}]);
}
async function new_frame(_, like = null) {
  try { const {file} = await (await send("new_frame", {title: like ? title_of(like) + " 2" : `Frame ${frames().length + 1}`, like: like?.file ?? ""})).json(); await look(); select({kind: "frame", file}); } catch (problem) { tell(problem.message, true); }
}

// --- Properties: of the application and the frames here, of objects from the page of their frame -------------------------
// Waits for the page of a frame, which may load out of sight
export async function on_page(file, act) { shell.open_file(file, 0, true); for (let n = 0; n < 200; n++) { const page = page_of(file); if (page?.choose) return act(page); await new Promise(done => setTimeout(done, 50)); } }
export async function select(what) {
  what.own = true; chosen = what; tree(); properties(); bar(); if (what.kind === "application") return; await on_page(what.file, page => { if (chosen === what) what.kind === "object" ? page.choose(what.name) : page.world(); }); properties();
}
// The page of a frame tells what was chosen in it
export function chose(file, name) { if (shell.shown !== file) return; const now = name ? {kind: "object", file, name} : {kind: "frame", file}; if (chosen.file !== file || chosen.name !== now.name) { chosen = now; tree(); properties(); } }
const set = (owner, name) => (value, final = true) => { owner[name] = value; if (final) save(); };
const read_value = v => v.trim() !== "" && Number.isFinite(+v) ? +v : v;
function values_of(d) {
  const add = () => { const name = prompt("The new global value:", "score")?.trim(); if (!name) return; if (!/^[A-Za-z_]\w*$/.test(name)) return tell("Letters, digits and _ only", true); d.values[name] ??= 0; save(); };
  return el("div", {}, el("h2", {}, "Global values", button("+", add, {"aria-label": "New global value"})), ...Object.entries(d.values).map(([name, value]) => el("div", {className: "known"}, el("span", {textContent: name}), text(String(value), v => { d.values[name] = read_value(v); save(); }, name), button("×", () => { delete d.values[name]; save(); }, {"aria-label": "Remove " + name}))));
}
function events_of(owner) {
  const free = app.loose.filter(f => f.endsWith(".events")); const fresh = async () => { const usual = owner === app.data ? "global.events" : owner.file.replace(/\.frame3d$/, ".events"); let path = usual, n = 2; while (owner.events.includes(path) || Object.values(app.data.frames).some(f => f.events.includes(path))) path = usual.replace(/\.events$/, `_${n++}.events`); try { if (!app.loose.includes(path)) await send("new", {file: path}); owner.events.push(path); await save(); await look(); shell.open_file(path); } catch (problem) { tell(problem.message, true); } };
  return el("div", {className: "field"}, el("span", {textContent: owner === app.data ? "Global events" : "Events"}), el("div", {}, button("New", fresh), ...owner.events.map(file => el("div", {className: "row"}, button(file.split("/").at(-1), () => shell.open_file(file)), button("×", () => { owner.events = owner.events.filter(f => f !== file); save().then(look); }, {"aria-label": "Remove " + file}))),
    free.length ? el("select", {"aria-label": "Add events", onchange() { owner.events.push(this.value); save().then(look); }}, el("option", {textContent: "+"}), ...free.map(f => el("option", {value: f, textContent: f}))) : null));
}
function properties() {
  if (!app) return; const box = $("about"), f = frame_of(chosen.file), hosted = shell.shown.endsWith(".events") && !chosen.own ? page_of(shell.shown)?.panel : chosen.kind === "application" ? null : frame_of(chosen.file) && page_of(chosen.file)?.panel, d = app.data, made = [];
  $("properties_of").textContent = chosen.kind === "application" ? d.name : chosen.kind === "object" ? chosen.name : f ? title_of(f) : "";
  if (chosen.kind === "application" && app.made) made.push(field("Name", text(d.name, v => { d.name = v.trim() || d.name; save(); }, "Name")), field("Window", el("div", {className: "many"}, ...["Width", "Height"].map((label, n) => number(d.window[n], (v, final) => { d.window[n] = v; if (final) save(); }, {low: 160, high: 7680, whole: true, step: 10, label})))),
    field("Look", choose(d.look, [["plain", "Modern"], ["ps1", "PlayStation"]], set(d, "look"), "Look")), field("Full screen", check(d["full screen"], set(d, "full screen"), "Full screen")),
    el("h2", {textContent: "Window"}), ...[["title bar", "Title bar"], ["resizable", "Resizable"], ["maximized", "Maximized at start"]].map(([name, label]) => field(label, check(d[name], set(d, name), label))), field("Frame rate", number(d["frame rate"], set(d, "frame rate"), {low: 0, high: 500, whole: true, label: "Frame rate"})), field("Icon", choose(d.icon, [["", "None"], ...shell.pictures().map(p => [p, p.split("/").at(-1)])], set(d, "icon"), "Icon")),
    el("h2", {textContent: "Player"}), field("Initial score", number(d.score, set(d, "score"), {label: "Initial score"})), field("Initial lives", number(d.lives, set(d, "lives"), {low: 0, whole: true, label: "Initial lives"})), ...["up", "down", "left", "right", "jump"].map(way => field(way[0].toUpperCase() + way.slice(1), text(d.keys[way] ?? "", v => { v = v.trim().toLowerCase(); if (v) d.keys[way] = v; else delete d.keys[way]; save(); }, "Key " + way))), ...[2, 3, 4].map(n => el("details", {}, el("summary", {textContent: "Player " + n}), ...["up", "down", "left", "right", "jump"].map(way => field(way[0].toUpperCase() + way.slice(1), text(d["keys of others"][n]?.[way] ?? "", v => { v = v.trim().toLowerCase(); const keys = d["keys of others"][n] ??= {}; if (v) keys[way] = v; else delete keys[way]; save(); }, `Key ${way} of player ${n}`))))),
    values_of(d), el("h2", {textContent: "Events"}), events_of(d), el("h2", {textContent: "About"}), field("Author", text(d.author, set(d, "author"), "Author")), field("Copyright", text(d.copyright, set(d, "copyright"), "Copyright")));
  if (chosen.kind === "frame" && f && app.made) made.push(field("Title", text(title_of(f), v => { f.title = v.trim(); save(); }, "Title")), field("Fade in", number(f["fade in"], set(f, "fade in"), {low: 0, high: 20, step: .1, label: "Fade in"})), field("Fade out", number(f["fade out"], set(f, "fade out"), {low: 0, high: 20, step: .1, label: "Fade out"})), field("Password", text(f.password, set(f, "password"), "Password")), field("Global events", check(f["global events"], set(f, "global events"), "Global events")), events_of(f));
  const key = JSON.stringify([chosen, made.length && d, app.loose]); if (drawn.about === key && box.lastChild === (hosted ?? drawn.end)) return; drawn.about = key; const same = JSON.stringify([chosen.kind, chosen.file, chosen.name]), top = drawn.of === same ? box.scrollTop : 0; drawn.of = same;
  drawn.end = hosted ?? el("span"); box.replaceChildren(...made.filter(Boolean), drawn.end); box.scrollTop = top;
}

// --- The storyboard ----------------------------------------------------------------------------
export function storyboard() {
  const box = document.getElementById("story"); if (!box || !app) return; if (box.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
  const rows = frames().map((f, n) => {
    const open = () => go("frame", f.file), on = chosen.file === f.file && chosen.kind !== "application", small = pictures[f.file];
    return el("div", {className: "board" + (on ? " on" : ""), "data-file": f.file, oncontextmenu(e) { if (e.target.tagName !== "INPUT") { select({kind: "frame", file: f.file}); frame_menu(e, f); } }}, button(n + 1, open, {className: "nr", "aria-label": "Frame editor of " + title_of(f)}),
      el("div", {className: "small", onpointerdown: e => pull(e, n), ondblclick: open}, small ? el("img", {src: small, alt: "", draggable: false}) : badge({kind: "frame"})),
      app.made ? el("div", {className: "facts"}, text(title_of(f), v => { f.title = v.trim(); save(); }, "Title"), ...["fade in", "fade out"].map(name => el("label", {}, name === "fade in" ? "Fade in" : "Fade out", number(f[name], set(f, name), {low: 0, high: 20, step: .1, label: name})))) : el("div", {className: "facts"}, el("strong", {textContent: title_of(f)})),
      el("span", {className: "set"}, button("Frame", open), has_events(f) ? button("Events", () => go("grid", f.file)) : null));
  });
  box.replaceChildren(...rows, app.made ? el("div", {className: "board"}, el("span", {className: "nr", textContent: frames().length + 1}), button("New frame", () => new_frame(), {id: "new_frame"})) : "");
}
function pull(e, from) {
  if (e.button) return; e.preventDefault(); select({kind: "frame", file: frames()[from].file}); if (!app.made) return; const start_ = e.clientY; let to = from, moved = false;
  const rows = () => [...document.querySelectorAll("#story .board[data-file]")], over = m => { if (!moved && Math.abs(m.clientY - start_) < 6) return; moved = true; to = rows().filter(r => { const b = r.getBoundingClientRect(); return m.clientY > b.y + b.height / 2; }).length; rows().forEach((r, n) => { r.classList.toggle("before", n === to); r.classList.toggle("after", n === to - 1 && to === rows().length); }); };
  const up = () => { removeEventListener("pointermove", over); removeEventListener("pointerup", up); if (!moved) return; const all = frames(), [one] = all.splice(from, 1); all.splice(to > from ? to - 1 : to, 0, one); save(); storyboard(); }; addEventListener("pointermove", over); addEventListener("pointerup", up);
}

export const show_events = (file, name) => object_events(frame_of(file) ?? frames()[0], name);
export const frame_with = events => frames().find(f => f.events.includes(events))?.file ?? frame_shown()?.file;
export const join = of => shell = of, current = () => frame_shown()?.file;
export function start(of) {
  shell = of; const wide = v => document.body.style.setProperty("--dock", v + "px"), tall = v => document.body.style.setProperty("--tree", v + "%"); if (prefer.dock) wide(prefer.dock); if (prefer.tree) tall(prefer.tree);
  const grip = (id, act) => $(id).onpointerdown = e => { e.preventDefault(); document.body.classList.add("pulled"); const up = () => { removeEventListener("pointermove", act); removeEventListener("pointerup", up); document.body.classList.remove("pulled"); }; addEventListener("pointermove", act); addEventListener("pointerup", up); };
  grip("dock_grip", e => { const v = Math.round(Math.max(180, Math.min(innerWidth * .5, e.clientX))); wide(v); keep("dock", v); }); grip("tree_grip", e => { const b = $("dock").getBoundingClientRect(); { const v = Math.round(Math.max(12, Math.min(85, (e.clientY - b.y) / b.height * 100))); tall(v); keep("tree", v); } });
  setInterval(() => { if (!document.hidden) { properties(); } }, 500);
  return look();
}
