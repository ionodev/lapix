// What all the editors share: talking to lapix, undo, fields, saving and playing.
export const words = new URLSearchParams(location.search), key = words.get("k") || "", file = words.get("file") || "";
export const $ = id => document.getElementById(id);
export const copy = value => JSON.parse(JSON.stringify(value));

export function el(tag, more = {}, ...inside) {
  const made = document.createElement(tag);
  for (const [name, value] of Object.entries(more)) name in made ? made[name] = value : made.setAttribute(name, value);
  made.append(...inside.filter(i => i !== null && i !== undefined));
  return made;
}

async function answer(response) {
  if (response.ok) return response;
  let text = await response.text();
  try { text = JSON.parse(text).problem || text; } catch {}
  throw new Error(text);
}
export const ask = async (name, given = {}) => (await answer(await fetch(`/api/${name}?` + new URLSearchParams(given), {headers: {"X-Key": key}}))).json();
export const send = async (name, given = {}) => answer(await fetch("/api/" + name, {method: "POST", headers: {"X-Key": key}, body: JSON.stringify(given)}));
export const picture_address = path => `/picture?path=${encodeURIComponent(path)}&k=${key}`;
export const page_address = path => `/edit?file=${encodeURIComponent(path)}&k=${key}`;

// Shows a file in its editor: in a tab of the window that all editors share, or in a new one when this page stands alone
export function open_file(path, line = 0) {
  if (parent !== window) parent.postMessage({open: path, line}, location.origin);
  else open(page_address(path) + (line ? "&line=" + line : ""), "_blank");
}
// Goes to the code that has to do with an object. Again: to the next place
const visits = {};
export async function open_code(name) {
  try {
    const places = await ask("uses", {name});
    if (!places.length) return tell(`No code mentions ${name} yet`);
    const one = places[(visits[name] = (visits[name] ?? -1) + 1) % places.length]; open_file(one.file, one.line);
  } catch (problem) { tell(problem.message, true); }
}

let toast;
export function tell(text, bad = false) {
  toast?.remove();
  toast = el("div", {className: "toast" + (bad ? " bad" : ""), textContent: text, role: "status"});
  document.body.append(toast);
  const mine = toast;
  setTimeout(() => mine.remove(), bad ? 7000 : 2500);
}

// Copies what an object, an area, a mistake or some code is and where, to paste it where you talk with Claude. references.py makes the text
export async function copy_reference(what, given = {}) {
  try {
    const {text} = await (await send("reference", {what, ...given})).json();
    try { await navigator.clipboard.writeText(text); } catch {                // Some browsers only copy what is chosen on the page
      const box = el("textarea", {value: text, style: "position: fixed; opacity: 0"}); document.body.append(box); box.select(); const done = document.execCommand("copy"); box.remove();
      if (!done) throw new Error("The browser doesn't let the editor copy");
    }
    tell(`Copied for Claude: ${text.split("\n")[0]}`); return text;
  } catch (problem) { tell(problem.message, true); }
}
export const reference_button = (act, title) => el("button", {textContent: "Copy for Claude", title: title + " Nothing is sent: paste it where you like", onclick: act});

// The document that is edited, with undo. Change it, then call done(). name groups steps like dragging into one.
export class Work {
  constructor(data, show) { this.data = data; this.show = show; this.past = []; this.future = []; this.now = this.saved = JSON.stringify(data); this.last = ""; this.when = 0; }
  get dirty() { return this.now !== this.saved; }
  done(name = "") {
    const next = JSON.stringify(this.data);
    if (next !== this.now) {
      if (!name || name !== this.last || Date.now() - this.when > 1500) { this.past.push(this.now); if (this.past.length > 200) this.past.shift(); }
      this.last = name; this.when = Date.now(); this.now = next; this.future = [];
    }
    this.show();
  }
  step(from, to) {
    if (!from.length) return;
    to.push(this.now); this.now = from.pop(); this.data = JSON.parse(this.now); this.last = ""; this.show();
  }
  undo() { this.step(this.past, this.future); }
  redo() { this.step(this.future, this.past); }
  rebase(saved, [now, ...past]) { this.data = now; this.now = JSON.stringify(now); this.saved = JSON.stringify(saved); this.past = past.reverse().map(p => JSON.stringify(p)); this.future = []; this.last = ""; this.show(); }
  replace(data) { this.data = data; this.now = this.saved = JSON.stringify(data); this.last = ""; this.show(); }
}

// --- Wheel and touchpad. A touchpad sends many small steps, a wheel few large ones: 1 is one click of a wheel. Pinching comes as a wheel with Ctrl ---
export function rolled(e) {
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) return 0;
  const pixels = e.deltaY * [1, 33, 400][e.deltaMode] * (e.ctrlKey && Math.abs(e.deltaY) < 50 ? 8 : 1); return Math.max(-1.5, Math.min(1.5, pixels / 100));
}
let rest = 0;
export function clicks(e) { const by = rolled(e); if (by * rest < 0) rest = 0; rest += by; const whole = Math.trunc(rest * 2.001); if (whole) rest = 0; return Math.sign(whole); }      // For a zoom with fixed steps

// --- Fields. Each calls change(value, final): final is false while a number is being dragged ---
export const round = (n, places = 4) => +(+n).toFixed(places) + 0;
export function number(value, change, {step = 1, low = -Infinity, high = Infinity, whole = false, label = ""} = {}) {
  const box = el("input", {type: "text", inputMode: "decimal", value: round(value), title: "Drag sideways to change it", "aria-label": label});
  const fit = n => { n = Math.min(high, Math.max(low, n)); return whole ? Math.round(n) : round(n); };
  const read = () => { const n = parseFloat(box.value.replace(",", ".")); return Number.isFinite(n) ? fit(n) : null; };
  box.onchange = () => { const n = read(); if (n === null) box.value = round(value); else { value = n; box.value = n; change(n, true); } };
  box.onkeydown = e => {
    if (e.key === "Enter") box.blur();
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault(); value = fit((read() ?? value) + (e.key === "ArrowUp" ? 1 : -1) * step * (e.shiftKey ? 10 : 1)); box.value = value; change(value, true);
    }
  };
  box.onpointerdown = e => {
    if (document.activeElement === box || e.button) return;
    const x = e.clientX, from = read() ?? value; let moved = false;
    const move = m => { if (!moved && Math.abs(m.clientX - x) < 4) return; moved = true; value = fit(from + Math.round((m.clientX - x) / 4) * step); box.value = value; change(value, false); };
    const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); if (moved) { box.blur(); change(value, true); } else box.select(); };
    addEventListener("pointermove", move); addEventListener("pointerup", up);
  };
  return box;
}
export const many = (values, change, more = {}) => el("div", {className: "many"}, ...values.map((v, n) =>
  number(v, (made, final) => { values[n] = made; change(values, final); }, {...more, label: `${more.label || ""} ${more.names?.[n] ?? "xyz"[n] ?? n + 1}`})));
export const hex = c => "#" + c.map(n => Math.round(n).toString(16).padStart(2, "0")).join("");
export const colour = (value, change, label = "") => {
  const box = el("input", {type: "color", value: hex(value), "aria-label": label}), read = () => [1, 3, 5].map(n => parseInt(box.value.slice(n, n + 2), 16));
  box.oninput = () => change(read(), false); box.onchange = () => change(read(), true); return box;
};
export const check = (value, change, label = "") => el("input", {type: "checkbox", checked: value, "aria-label": label, onchange() { change(this.checked, true); }});
export const text = (value, change, label = "") => el("input", {type: "text", value, "aria-label": label, onchange() { change(this.value, true); }, onkeydown(e) { if (e.key === "Enter") this.blur(); }});
export const choose = (value, options, change, label = "") => {
  const list = options.map(o => Array.isArray(o) ? o : [o, o]);
  if (!list.some(([v]) => v === value)) list.unshift([value, value + " (missing)"]);
  const box = el("select", {"aria-label": label, onchange() { change(list[this.selectedIndex][0], true); }}, ...list.map(([v, name]) => el("option", {textContent: name, value: v})));
  box.selectedIndex = list.findIndex(([v]) => v === value); return box;
};
export const field = (name, box, title = "") => el("label", {className: "field", title}, el("span", {textContent: name}), box);

export const typing = () => /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) && document.activeElement.type !== "checkbox";

// Opens a picture in its own editor, and makes new ones there
const drawable = path => /\.(png|jpe?g|bmp)$/i.test(path);
export const edit_button = path => drawable(path) ? el("button", {textContent: "Edit the picture", title: "Opens the picture editor", onclick() { open_file(path); }}) : null;
export async function new_picture(usual, more = {}) {
  let path = prompt("The new picture's file:", usual); if (!path) return null;
  path = path.trim().replace(/\.png$/, "") + ".png";
  try { await send("new", {file: path, ...more}); } catch (problem) { tell(problem.message, true); return null; }
  open_file(path); return path;
}

// --- Saving, playing and noticing that someone else changed the file. The page has the buttons save, play, undo and redo ---
// pack turns the work into what is sent, if that is more than its data. merge(now, base, versions, theirs) brings together what
// was changed here and elsewhere, instead of asking which of them counts; busy() says that this isn't the moment.
export function session(work, changed, load, pack = data => ({data}), {merge, busy, status} = {}) {
  const plays = !!$("play");
  let playing = false, log = null, closed = true, asked = false;
  async function save(force = false) {
    pack.before?.(); const text = work.now;
    try {
      const made = await (await send("save", {file, ...pack(JSON.parse(text)), ...(force ? {} : {changed})})).json();
      if (made.conflict && merge) return await take() && save();
      if (made.conflict) {
        if (confirm("The file was changed outside the editor. Overwrite that with your version?")) return save(true);
        return false;
      }
      changed = made.changed; work.saved = text; buttons(); return true;
    } catch (problem) { tell("Not saved: " + problem.message, true); return false; }
  }
  function buttons() {
    $("save").disabled = !work.dirty; $("undo").disabled = !work.past.length; $("redo").disabled = !work.future.length;
    document.title = (work.dirty ? "• " : "") + file;
  }
  async function play() {
    if (playing) return send("stop").catch(problem => tell(problem.message, true));
    if (work.dirty && !await save()) return;
    try { await send("play", {file, script: $("script").value}); closed = false; look(); } catch (problem) { tell(problem.message, true); }
  }
  function show_log(now) {
    if (closed) { log?.remove(); log = null; return; }
    if (!log) { log = el("section", {className: "log"}, el("header", {}, el("span"), el("button", {textContent: "Close", onclick() { closed = true; show_log(now); }})), el("pre")); document.body.append(log); }
    const text = now.lines.join("\n"), pre = log.querySelector("pre");
    log.querySelector("span").textContent = now.playing ? "Building and playing" : now.failed ? "It didn't work" : "The game was closed";
    if (pre.textContent !== text) { pre.textContent = text; pre.scrollTop = pre.scrollHeight; }
  }
  async function take() {                                // What someone else changed, together with what was changed here
    const fresh = await load(), before = work.now;
    const made = await merge(JSON.parse(work.saved), [before, ...work.past.slice(-20).reverse()].map(v => JSON.parse(v)), fresh.data);
    if (work.now !== before || busy?.()) return false;      // Changed again meanwhile: the next look does it
    changed = fresh.changed; work.rebase(fresh.data, made); return true;
  }
  async function look() {
    let now;
    try { now = await ask("status", {file}); } catch { if (plays) { $("play").disabled = true; $("play").textContent = "The editor was closed"; } return; }
    if (plays) show_play(now);
    status?.(now);
    if (merge) { if (now.changed && now.changed !== changed && !busy?.()) try { await take(); } catch (problem) { tell(problem.message, true); } return; }
    if (now.changed && now.changed !== changed && !asked) {
      if (!work.dirty) { const fresh = await load(); changed = fresh.changed; work.replace(fresh.data); tell("Loaded the file again: it was changed outside the editor"); }
      else { asked = true; tell("The file was changed outside the editor. Saving will ask before it overwrites that.", true); }
    }
  }
  function show_play(now) {
    playing = now.playing; $("play").disabled = false; $("play").textContent = playing ? "Stop" : "Play"; $("play").classList.toggle("on", !playing);
    const scripts = ["", ...now.scripts], box = $("script");
    if (box.dataset.known !== JSON.stringify(scripts)) {
      box.dataset.known = JSON.stringify(scripts);
      box.replaceChildren(...scripts.map(s => el("option", {value: s, textContent: s || "only this frame"})));
      if (now.scripts.length) box.value = now.scripts[0];
    }
    show_log(now);
  }
  $("save").onclick = () => save(); if (plays) $("play").onclick = play; $("undo").onclick = () => work.undo(); $("redo").onclick = () => work.redo();
  addEventListener("keydown", e => {
    if (!(e.ctrlKey || e.metaKey)) return;
    const k = e.key.toLowerCase();
    if (k === "s") { e.preventDefault(); document.activeElement?.blur(); save(); }
    else if (!typing() && k === "z") { e.preventDefault(); e.shiftKey ? work.redo() : work.undo(); }
    else if (!typing() && k === "y") { e.preventDefault(); work.redo(); }
  });
  addEventListener("beforeunload", e => { if (work.dirty) e.preventDefault(); });
  setInterval(look, 1200); look(); buttons();
  return {buttons, save};
}
