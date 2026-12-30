// The Events tab: a game without code. Each event is a row of sentences, and what stands in them is changed right there.
import {$, panel, Work, ask, copy, el, file, number, send, session, tell, typing, words} from "/static/common.js";
import {menu} from "/static/menu.js";
import {badge, SYSTEM} from "/static/badge.js";

const start = await ask("events", {file}), work = new Work(start.data, () => draw()), {conditions, actions} = start;
$("title").textContent = file; const list = $("list"); let chosen = [], read = {python: "", lines: [], mistakes: []}, folded = new Set(), problems = [], filter = "", last_thing = "";
const side = panel("left"); let grid = localStorage.events_view !== "list", hidden = new Set();
let page = null; page = session(work, start.changed, () => ask("events", {file}).then(fresh => { Object.assign(start, {...fresh, data: null}); return fresh; }));
const data = () => work.data, row_of = event => rows().find(r => r.event === event);

// --- Rows: every event, group and note has a number, as in the Python and in mistakes -------------------------
function rows(events = null, deep = [], made = []) {
  for (const [at, event] of (events ?? data().events).entries()) { made.push({event, number: made.length + 1, list: events ?? data().events, at, inside: deep}); if ("group" in event) rows(event.events ??= [], [...deep, event], made); }
  return made;
}
const picked = () => { const all = rows(); return chosen.map(n => all[n - 1]).filter(Boolean); };
function choose(number, more = false) { chosen = more ? (chosen.includes(number) ? chosen.filter(n => n !== number) : [...chosen, number].sort((a, b) => a - b)) : [number]; marks(); }
function insert(made, open = true) {
  const at = picked().at(-1); if (at && "group" in at.event && !("group" in made)) at.event.events.unshift(made); else if (at) at.list.splice(at.at + 1, 0, made); else data().events.push(made);
  chosen = [row_of(made).number]; work.done(); list.querySelector(".on")?.scrollIntoView({block: "nearest"}); if (open && made.if) add(made.if, conditions, "is", made);
}
function remove() { const gone = new Set(picked().map(r => r.event)); const clean = events => { for (let n = events.length; n--;) if (gone.has(events[n])) events.splice(n, 1); else if (events[n].events) clean(events[n].events); }; clean(data().events); chosen = []; work.done(); }
const top_only = found => found.filter(r => !r.inside.some(g => found.some(o => o.event === g)));
function move(by) {
  const found = top_only(picked()); if (!found.length || found.some(r => r.list !== found[0].list)) return; const all = found[0].list, first = Math.min(...found.map(r => r.at)), last = Math.max(...found.map(r => r.at)); if (by < 0 ? !first : last === all.length - 1) return;
  const events = found.map(r => r.event), other = all.splice(by < 0 ? first - 1 : last + 1, 1)[0]; all.splice(by < 0 ? last : first, 0, other); chosen = events.map(e => row_of(e).number); work.done("move");
}

// --- Fields inside a sentence ------------------------------------------------------------------
const letters = [..."abcdefghijklmnopqrstuvwxyz0123456789"];
function options(kind) {
  const boxes = [...new Set([...Object.keys(data().texts), ...start.boxes])], groups = rows().filter(r => "group" in r.event).map(r => r.event.group), loops = [...new Set([...rows().filter(r => r.event.called).map(r => r.event.group), ...rows().flatMap(r => (r.event.if ?? []).filter(c => c.is === "on loop" && c.loop).map(c => c.loop))])];
  const mine = data(), of = kind => [...new Set([...Object.entries(mine.controls).filter(([, how]) => !kind || how.kind === kind).map(([name]) => name), ...Object.entries(start.controls).filter(([, k]) => !kind || k === kind).map(([name]) => name)])];
  const things = [...Object.keys(mine.kinds), ...start.things];
  return {thing: things, someone: ["Player", ...things], button: of("button"), field: of("field"), list: of("list"), control: of(""), menu: [...new Set([...Object.keys(mine.menus), ...start.menus])], key: [...letters, ...start.keys.filter(k => k.length > 1)], pad: start.pad, mouse: ["left", "right", "middle"], compare: start.compare, part: start.parts, way: start.ways,
    value: [...new Set([...Object.keys(data().values).filter(v => !v.includes(".")), ...Object.keys(start.shared)])], textbox: boxes, material: start.materials, level: start.levels, sound: start.sounds, group: groups, loop: loops}[kind];
}
const shown = (kind, value) => ["level", "sound"].includes(kind) ? value.split("/").at(-1).replace(/\.\w+$/, "") : value;
const NEW = {value: "New value…", textbox: "New text…", group: "New group…", loop: "New loop…", button: "New button…", field: "New field…", list: "New list…", menu: "New menu…"};
const SCREEN = ["button", "field", "list"];
function control(one, name, how, key) {
  if (how.kind === "row") {                               // Which rows there are depends on the menu beside it
    const rows = (data().menus[one.menu]?.rows ?? []).filter(r => typeof r === "string"), now = one[name] ?? ""; return el("select", {"data-key": key, "aria-label": name, className: rows.includes(now) ? "" : "empty", onchange() { one[name] = this.value; work.done(); }}, ...[...(rows.includes(now) ? [] : [now]), ...rows].map(v => el("option", {value: v, textContent: v || "row", selected: v === now})));
  }
  const usual = how.usual, now = String(one[name] ?? usual), set = value => { one[name] = value; if (how.kind === "thing") last_thing = value; work.done(); };
  const more = {"data-key": key, "aria-label": name};
  if (how.kind === "colour") return el("input", {type: "color", value: now, ...more, onchange() { set(this.value); }});
  const known = options(how.kind);
  if (known) {
    const box = el("select", {...more, className: now ? "" : "empty"}, el("option", {value: now, textContent: shown(how.kind, now) || how.kind})); let filled = false;
    const fill = () => { if (filled) return; filled = true; const all = options(how.kind); box.replaceChildren(...(all.includes(now) ? [] : [el("option", {value: now, textContent: shown(how.kind, now)})]), ...all.map(v => el("option", {value: v, textContent: shown(how.kind, v)})), ...NEW[how.kind] ? [el("option", {value: "\0", textContent: NEW[how.kind]})] : []); box.value = now; };
    box.onpointerdown = box.onfocus = fill;
    box.onchange = () => { if (box.value !== "\0") return set(box.value); const made = make(how.kind); if (made) set(made); else box.value = now; }; return box;
  }
  const long = ["words", "code"].includes(how.kind), box = el("input", {type: "text", value: now, spellcheck: false, className: now || how.kind === "words" ? "" : "empty", ...more, onchange() { set(this.value); }, onkeydown(e) { if (e.key === "Enter") this.blur(); if (e.key === "Escape") { this.value = now; this.blur(); } }});
  if (!long) box.setAttribute("list", how.kind === "own" ? "own" : "sums"); const fit = () => box.style.width = `calc(${Math.max(long ? 10 : 2, Math.min(60, box.value.length + 1))}ch + 16px)`; box.addEventListener("input", fit); fit();
  if (how.kind === "code" || how.kind === "own") return box;
  return el("span", {className: "calc"}, box, el("button", {type: "button", className: "sum", textContent: "ƒ", "aria-label": "Expression editor: " + name, onclick(e) { e.stopPropagation(); expression(name, String(one[name] ?? usual), how.kind === "words", set); }}));
}
function make(kind) {
  const name = prompt({value: "The new value:", textbox: "The new text:", group: "The new group:", loop: "The new loop:", button: "The new button:", field: "The new field:", list: "The new list:", menu: "The new menu:", kind: "The new qualifier:"}[kind], {value: "score", textbox: "Hint", group: "Group", loop: "loop", button: "Play", field: "Name", list: "Choices", menu: "Pause", kind: "Enemy"}[kind])?.trim(); if (!name) return "";
  if (kind === "kind") { if (options("thing").includes(name)) { tell(`${name} is there already`, true); return ""; } data().kinds[name] = []; return name; }
  if (options(kind).includes(name) || kind === "loop") return name;
  if (kind === "value") { if (!/^[A-Za-z_]\w*$/.test(name)) { tell("Letters, digits and _ only", true); return ""; } data().values[name] = 0; } else if (kind === "textbox") data().texts[name] = [12, 12 + 28 * Object.keys(data().texts).length, 190, 24]; else if (kind === "group") data().events.push({group: name, called: true, events: []});
  else if (kind === "menu") data().menus[name] = {at: [90, 60, 140, 81], title: name, rows: ["Go on", "Quit"], escape: !Object.keys(data().menus).length};
  else { const n = Object.keys(data().controls).length; data().controls[name] = {kind, at: [110, Math.min(180, 60 + 30 * n), 100, kind === "list" ? 51 : 24], ...(kind === "button" ? {words: name} : kind === "list" ? {rows: ["One", "Two"]} : {hint: name})}; }
  return name;
}
function sentence(one, known, word, key) {
  if (/^or/.test(one[word])) return [el("strong", {textContent: one[word] === "or" ? "OR" : "OR (logical)"})]; const kind = known[one[word]]; if (!kind) return [el("span", {textContent: `${one[word]}?`})];
  return kind.words.split(/(\{\w+\})/).filter(Boolean).map(part => { const name = part.match(/^\{(\w+)\}$/)?.[1]; return name ? control(one, name, kind.fields[name], `${key}.${name}`) : el("span", {textContent: part.trim()}); })
    .concat(one[word] === "run" ? (rows().find(r => r.event.group === one.group)?.event.takes ?? []).flatMap(take => { one.with ??= {}; return [el("span", {textContent: `, ${take}:`}), control(one.with, take, {kind: "number", usual: ""}, `${key}.with.${take}`)]; }) : []);
}

// --- The list ------------------------------------------------------------------------------
const icon = (textContent, label, onclick, on = false) => el("button", {className: "act" + (on ? " on" : ""), textContent, "aria-label": label, onclick(e) { e.stopPropagation(); onclick(); }});
function lines(event, name, known, word, number) {
  const all = event[name] ??= [], box = el("div", {});
  if (name === "if" && event.any) box.append(el("div", {className: "line"}, el("div", {className: "words"}, el("select", {"aria-label": "How many must be true", "data-key": `${number}.any`, onchange() { if (this.value) event.any = true; else delete event.any; work.done(); }}, el("option", {value: "", textContent: "All are true", selected: !event.any}), el("option", {value: "1", textContent: "One is true", selected: !!event.any})))));
  for (const [n, one] of all.entries()) box.append(el("div", {className: "line", oncontextmenu(e) { if (e.target.closest("input")) return; choose(number); one_menu(e, event, name, n, known, word); }},
    word === "is" && !/^or/.test(one.is) ? icon("not", "Not", () => { if (one.not) delete one.not; else one.not = true; work.done(); }, !!one.not) : null, el("div", {className: "words"}, ...sentence(one, known, word, `${number}.${name}.${n}`)),
    n ? icon("↑", "Up", () => { all.splice(n - 1, 0, all.splice(n, 1)[0]); work.done(); }) : null, icon("×", "Remove", () => { all.splice(n, 1); work.done(); })));
  box.append(el("button", {className: "plus", "data-key": `${number}.${name}.+`, textContent: name === "if" ? "+ New condition" : "+ New action", onclick() { choose(number); add(all, known, word); }})); return box;
}
// The line of a group and of a comment
function group_line(event, mine) {
  const rename = value => { value = value.trim(); if (!value || value === event.group || options("group").includes(value)) return work.show(); for (const r of rows()) for (const one of [...r.event.if ?? [], ...r.event.do ?? []]) if (one.group === event.group) one.group = value; event.group = value; work.done(); };
  const tick = (label, name) => el("label", {}, el("input", {type: "checkbox", checked: !!event[name], onchange() { if (this.checked) event[name] = true; else delete event[name]; work.done(); }}), label);
  return el("div", {className: "row_"}, el("button", {className: "fold", textContent: folded.has(event.group) ? "▸" : "▾", "aria-label": "Fold", onclick() { folded.has(event.group) ? folded.delete(event.group) : folded.add(event.group); draw(); }}), el("input", {type: "text", value: event.group, "aria-label": "Group", "data-key": `${mine}.group`, onchange() { rename(this.value); }}), event.of ? null : tick("Fast loop", "called"), event.called || event.of ? null : tick("Inactive at start", "starts off"),
        event.called ? el("label", {}, "Takes", el("input", {type: "text", value: (event.takes ?? []).join(", "), "data-key": `${mine}.takes`, "aria-label": "What the group takes", className: "takes", onchange() { event.takes = this.value.split(/[\s,]+/).filter(Boolean); if (!event.takes.length) delete event.takes; work.done(); }})) : el("label", {}, "For each", control_of(event, `${mine}.of`)));
}
function note_line(event, mine) { return el("div", {className: "row_"}, el("input", {type: "text", value: event.note, "aria-label": "Comment", "data-key": `${mine}.note`, onchange() { event.note = this.value; work.done(); }})); }
function draw_events(events, first, inside) {
  const made = []; let number = first;
  for (const event of events) {
    const mine = ++number, nr = el("div", {className: "nr", textContent: mine, onpointerdown(e) { pull(e, mine); }, oncontextmenu(e) { if (!chosen.includes(mine)) choose(mine); event_menu(e, event); }}), tag = more => ({"data-number": mine, className: more + (event.off || inside.some(g => g.off) ? " off" : "")});
    if ("group" in event) {
      const [inner, end] = draw_events(event.events ??= [], number, [...inside, event]), shut = folded.has(event.group) && !filter; number = end;
      made.push(el("div", tag("group"), el("header", {}, nr, group_line(event, mine)), shut ? "" : el("div", {}, ...inner)));
    } else if ("note" in event) made.push(el("div", tag("note"), nr, note_line(event, mine)));
    else { const box = el("div", tag("event"), nr, el("div", {className: "both"}, lines(event, "if", conditions, "is", mine), lines(event, "do", actions, "do", mine))); if (!filter || JSON.stringify(event).toLowerCase().includes(filter)) made.push(box); }
  }
  return [made, number];
}
// The thing that a group belongs to, or none
function control_of(event, key) { const all = options("thing"), now = event.of ?? ""; return el("select", {"data-key": key, "aria-label": "For each", onchange() { if (this.value) { event.of = this.value; delete event.called; } else delete event.of; work.done(); }}, ...["", ...(now && !all.includes(now) ? [now] : []), ...all].map(v => el("option", {value: v, textContent: v || "–", selected: v === now}))); }
let waiting = 0;
function draw() {                                        // A moment later: Tab goes from field to field first, and then finds its field again
  page?.buttons(); if (waiting) return; waiting = setTimeout(() => {
    waiting = 0; const key = document.activeElement?.dataset?.key, inside = document.activeElement?.closest?.("dialog") ? "dialog " : "", top = list.scrollTop; const across = list.scrollLeft; list.classList.toggle("grid", grid); list.replaceChildren(...(grid ? draw_grid() : draw_events(data().events, 0, [])[0])); list.scrollTop = top; list.scrollLeft = across; if ($("actions").open) edit_actions(); left(); helpers(); marks();
    if (key) { const again = document.querySelector(`${inside}[data-key="${CSS.escape(key)}"]`); again?.focus({preventScroll: true}); if (again?.type === "text") again.select(); } look_soon();
  }, 0);
}
function marks() {
  const wrong = new Map(read.mistakes); for (const p of problems) { const n = read.lines[p.line - 1]; if (n) wrong.set(n, p.message); }
  for (const box of list.querySelectorAll("[data-number]")) { const n = +box.dataset.number; box.classList.toggle("on", chosen.includes(n)); if (box.classList.contains("event")) { box.classList.toggle("wrong", wrong.has(n)); box.querySelector(".message")?.remove(); if (wrong.has(n)) box.append(el("p", {className: "message", textContent: wrong.get(n)})); } }
  if (!$("code").hidden) show_python(); if (wrong.has(0)) tell(wrong.get(0), true);
}
function show_python() { const box = $("code"), top = box.scrollTop; box.replaceChildren(...read.python.split("\n").map((line, n) => el("div", {className: chosen.includes(read.lines[n]) ? "on" : "", textContent: line || " "}))); box.scrollTop = top; }
let soon = 0, turn = 0;
function look_soon() { clearTimeout(soon); soon = setTimeout(async () => { const mine = ++turn; try { const got = await (await send("read_events", {data: data(), file})).json(); if (mine === turn) { read = got; marks(); } } catch {} }, 250); }
function helpers() {
  const plain = start.things.filter(t => /^[A-Za-z_][\w ]*$/.test(t)).map(part), own = [...new Set(Object.keys(data().values).filter(v => v.includes(".")).map(v => v.split(".").at(-1)))];
  const sums = [...options("value"), ...["Player", ...plain].flatMap(t => ["x", "y", "z", "yaw"].map(p => `${t}.${p}`)), "random(1, 6)", "time", ...options("field").map(f => `typed(${part(f)})`), ...options("list").map(l => `chosen(${part(l)})`), ...plain.map(t => `count(${t})`), ...plain.map(t => `picked(${t})`), "loop"];
  let box = $("sums"); if (!box) { box = el("datalist", {id: "sums"}); document.body.append(box, el("datalist", {id: "own"})); }
  const text = sums.join("\n"); if (box.dataset.now !== text) { box.dataset.now = text; box.replaceChildren(...sums.slice(0, 600).map(value => el("option", {value}))); } $("own").replaceChildren(...(own.length ? own : ["health"]).map(value => el("option", {value})));
}

// --- What the game remembers, on the left -----------------------------------------------------------
function left() {
  const values = data().values, texts = data().texts, plus = (label, act) => el("button", {textContent: "+", "aria-label": label, onclick: act});
  const renamed = (all, old, value) => { value = value.trim(); if (!value || value in all) return work.show(); const kept = Object.entries(all); for (const k of Object.keys(all)) delete all[k]; for (const [k, v] of kept) all[k === old ? value : k] = v; for (const r of rows()) for (const one of [...r.event.if ?? [], ...r.event.do ?? []]) { const name = all === values ? "value" : "text"; if (one[name] === old) one[name] = value; } work.done(); };
  const read_value = v => v.trim() !== "" && Number.isFinite(+v) ? +v : v;
  side.replaceChildren(el("h2", {}, "Global values", plus("New value", () => { if (make("value")) work.done(); })), ...Object.entries(values).map(([name, value]) => el("div", {className: "known"}, el("input", {type: "text", value: name, "aria-label": "Name", "data-key": `v.${name}`, onchange() { renamed(values, name, this.value); }}), el("input", {type: "text", value, "aria-label": `${name} at the start`, "data-key": `w.${name}`, onchange() { values[name] = read_value(this.value); work.done(); }}), el("button", {textContent: "×", "aria-label": "Remove " + name, onclick() { delete values[name]; work.done(); }}))),
    el("h2", {}, "Texts", plus("New text", () => { if (make("textbox")) work.done(); })), ...Object.entries(texts).map(([name, place]) => el("div", {className: "known box"}, el("input", {type: "text", value: name, "aria-label": "Name", "data-key": `t.${name}`, onchange() { renamed(texts, name, this.value); }}), el("button", {textContent: "×", "aria-label": "Remove " + name, onclick() { delete texts[name]; work.done(); }}), el("div", {className: "many"}, ...place.map((v, n) => number(v, (to, final) => { place[n] = to; if (final) work.done(); }, {low: 0, high: 430, whole: true, label: `${name} ${["left", "top", "width", "height"][n]}`}))))), ...screen_parts(plus));
}
const spot = (name, at) => el("div", {className: "many"}, ...at.map((v, n) => number(v, (to, final) => { at[n] = to; if (final) work.done(); }, {low: 0, high: 430, whole: true, label: `${name} ${["left", "top", "width", "height"][n]}`})));
const line = (label, value, change, key) => el("label", {className: "field"}, el("span", {textContent: label}), el("input", {type: "text", value, "data-key": key, onchange() { change(this.value); work.done(); }}));
const lines_of = (label, rows, change, key) => el("label", {className: "field"}, el("span", {textContent: label}), el("textarea", {value: rows, rows: Math.max(2, rows.split("\n").length), "data-key": key, onchange() { change(this.value); work.done(); }}));
const head = (all, name, about) => el("div", {className: "known box"}, el("strong", {textContent: name}), el("button", {textContent: "×", "aria-label": "Remove " + name, onclick() { delete all[name]; work.done(); }}), ...about);
const yes = (label, value, change) => el("label", {className: "field"}, el("span", {textContent: label}), el("input", {type: "checkbox", checked: value, onchange() { change(this.checked); work.done(); }}));
// A row of a menu that is a bar for a value is written as  Music = music 0-10
const row_text = r => typeof r === "string" ? r : `${r.words} = ${r.value} ${r.from ?? 0}-${r.to ?? 10}`;
const row_of_text = t => { const bar = t.match(/^(.+?)\s*=\s*(\w+)(?:\s+(\d+)\s*-\s*(\d+))?$/); return bar ? {words: bar[1], value: bar[2], from: +(bar[3] ?? 0), to: +(bar[4] ?? 10)} : t; };
function screen_parts(plus) {
  const {controls, menus, kinds} = data(), made = [], add_new = kind => plus("New " + kind, () => { if (make(kind)) work.done(); });
  for (const kind of SCREEN) made.push(el("h2", {}, {button: "Buttons", field: "Fields", list: "Lists"}[kind], add_new(kind)), ...Object.entries(controls).filter(([, how]) => how.kind === kind).map(([name, how]) => head(controls, name, [spot(name, how.at),
    kind === "button" ? line("Words", how.words ?? name, v => how.words = v, `c.${name}.words`) : kind === "field" ? line("Hint", how.hint ?? "", v => how.hint = v, `c.${name}.hint`) : lines_of("Rows", (how.rows ?? []).join("\n"), v => how.rows = v.split("\n").filter(Boolean), `c.${name}.rows`), yes("Shown", how.shown !== false, v => { if (v) delete how.shown; else how.shown = false; })])));
  made.push(el("h2", {}, "Menus", add_new("menu")), ...Object.entries(menus).map(([name, how]) => head(menus, name, [spot(name, how.at), line("Title", how.title ?? name, v => how.title = v, `m.${name}.title`), lines_of("Rows", (how.rows ?? []).map(row_text).join("\n"), v => how.rows = v.split("\n").filter(Boolean).map(row_of_text), `m.${name}.rows`), yes("Escape opens it", how.escape !== false, v => how.escape = v)])));
  made.push(el("h2", {}, "Qualifiers", add_new("kind")), ...Object.entries(kinds).map(([name, of]) => head(kinds, name, start.things.map(thing => yes(thing, of.includes(thing), v => { if (v) of.push(thing); else of.splice(of.indexOf(thing), 1); })))));
  return made;
}

// --- Objects: each has a column in the grid, and a menu of its own ---------------------------------------
function objects() {
  const of = kind => options(kind).map(name => ({name, kind: {thing: "Object", textbox: "Text", button: "Button", field: "Field", list: "List", menu: "Menu"}[kind]}));
  return [...Object.entries(SYSTEM).map(([kind, name]) => ({kind, name})), ...["thing", "textbox", "button", "field", "list", "menu"].flatMap(of)].map(o => ({...o, id: `${o.kind}:${o.name}`}));
}
const HOLDS = {Object: "thing", Text: "text", Button: "control", Field: "control", List: "control", Control: "control", Menu: "menu"};
// Which object an action belongs to
function object_of(one) { const kind = actions[one.do]?.group.split("/")[0], name = one[HOLDS[kind]]; return !kind ? "" : !HOLDS[kind] ? `${kind}:${SYSTEM[kind]}` : kind === "Control" ? `${{button: "Button", field: "Field", list: "List"}[data().controls[name]?.kind ?? start.controls[name]]}:${name}` : `${kind}:${name}`; }
const mine = (object, known) => Object.entries(known).filter(([, how]) => { const kind = how.group.split("/")[0]; return kind === object.kind || kind === "Control" && ["Button", "Field", "List"].includes(object.kind); });
function made_of(kind, known, word, object) {
  const made = {[word]: kind}; for (const [name, how] of Object.entries(known[kind].fields)) made[name] = how.usual || (how.kind === "thing" || how.kind === "someone" ? (start.things.includes(last_thing) ? last_thing : start.things[0]) : options(how.kind)?.[0]) || "";
  if (object && HOLDS[object.kind]) made[HOLDS[object.kind]] = object.name; return made;
}
// The entries of an object's menu, in submenus as their paths say
function entries(object, known, take) {
  const top = []; for (const [kind, how] of mine(object, known)) { const path = how.group.split("/").slice(1), label = path.pop(); let at = top; for (const part of path) { let sub = at.find(i => i.items && i.label === part); if (!sub) at.push(sub = {label: part, items: []}); at = sub.items; } at.push({label, act: () => take(kind)}); }
  return top;
}
const needs_more = (made, known, word) => Object.keys(known[made[word]].fields).some(name => !["thing", "text", "control", "menu"].includes(name));

// --- Choosing a condition or an action: first the object, then from its menu ---------------------------------
function add(all, known, word, fresh = null, at = all.length, instead = 0, first = []) {
  const box = $("choose"), search = el("input", {type: "search", "aria-label": "Find"}), found = el("div", {id: "kinds"}); let taken = false;
  const take = (kind, object) => { taken = true; const made = made_of(kind, known, word, object); all.splice(at, instead, ...first, made); box.close(); work.done(); if (word === "do" && grid && needs_more(made, known, word)) edit_actions(); };
  const show = () => {
    const parts = search.value.toLowerCase().split(/\s+/).filter(Boolean); found.className = parts.length ? "" : "objects";
    if (!parts.length) return found.replaceChildren(...objects().filter(o => mine(o, known).length).map(o => { const go = e => menu(e.clientX ? e : {preventDefault() {}, stopPropagation() {}, clientX: e.target.getBoundingClientRect().right, clientY: e.target.getBoundingClientRect().top}, entries(o, known, kind => take(kind, o))); return el("button", {type: "button", onclick: go, oncontextmenu: go}, badge(o), el("span", {textContent: o.name})); }));
    const made = []; let group = ""; for (const [kind, how] of Object.entries(known)) { if (!parts.every(p => (how.group + " " + how.words).toLowerCase().includes(p))) continue; const [top, ...path] = how.group.split("/"); if (top !== group) made.push(el("h3", {textContent: SYSTEM[group = top] ?? top})); made.push(el("button", {type: "button", textContent: path.join(" › "), onclick() { take(kind); }})); } found.replaceChildren(...made);
  };
  search.oninput = show; search.onkeydown = e => { if (e.key === "ArrowDown") { e.preventDefault(); found.querySelector("button")?.focus(); } };
  found.onkeydown = e => { const way = {ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling"}[e.key]; if (!way) return; e.preventDefault(); let to = document.activeElement[way]; while (to && to.tagName !== "BUTTON") to = to[way]; (to || search).focus(); };
  box.onclose = () => { if (!taken && fresh && !fresh.if.length && !fresh.do.length) { const r = row_of(fresh); if (r) { r.list.splice(r.at, 1); chosen = []; work.done(); } } };       // Nothing chosen: no empty event
  box.replaceChildren(el("h2", {textContent: word === "is" ? "New condition" : "New action"}), el("form", {onsubmit(e) { e.preventDefault(); if (search.value) found.querySelector("button")?.click(); }}, search), found); show(); box.showModal(); search.focus();
}

// --- The expression editor: a field, a keypad, functions, and the values of every object ------------------------------
const part = name => name.replaceAll(" ", "_");
// The values that an object can give, as a menu
function values_of(object, put) {
  const n = part(object.name), one = (label, words) => ({label, act: () => put(words)}), some = (label, items) => ({label, items}), own = [...new Set(Object.keys(data().values).filter(v => v.includes(".")).filter(v => part(v.slice(0, v.lastIndexOf("."))) === n || object.kind === "Object").map(v => v.split(".").at(-1)))];
  for (const {event} of rows()) for (const o of [...event.if ?? [], ...event.do ?? []]) if (o.thing === object.name && /own|flag|string/.test(o.is ?? o.do) && o.value && !own.includes(o.value)) own.push(o.value);
  const xyz = prefix => ["x", "y", "z"].map(a => one(`${a.toUpperCase()} coordinate`, `${prefix}.${a}`));
  return {Special: () => [some("Random numbers", [one("Random number within range", "random(1, 6)")]), some("Retrieve a global value", options("value").map(v => one(v, v))), one("Loop index", "loop"), one("Distance between two objects", `distance(${part(start.things[0] ?? "Player")}, Player)`),
      some("Strings", [one("Convert number to string", "text(0)"), one("Convert string to number", 'number("0")'), one("Left part", 'left("Hello", 2)'), one("Right part", 'right("Hello", 2)'), one("Middle part", 'mid("Hello", 1, 3)'), one("Length", 'length("Hello")'), one("Upper case", 'upper("Hello")'), one("Lower case", 'lower("Hello")')])],
    Storyboard: () => [one("Current frame", "level")], Timer: () => [one("Seconds since the start", "time")], Keyboard: () => [one("X position of the mouse", "Mouse.x"), one("Y position of the mouse", "Mouse.y")],
    Player: () => [some("Position", xyz("Player")), some("Direction", [one("Angle", "Player.yaw"), one("Up and down", "Player.pitch")]), some("Movement", [one("Speed", "Player.speed"), one("Falling speed", "Player.falling"), one("Distance walked", "Player.walked")])],
    Object: () => [some("Position", xyz(n)), some("Angle", [one("Around", `${n}.yaw`), one("Up and down", `${n}.pitch`), one("Sideways", `${n}.roll`)]), some("Distance", [one("To the player", `distance(${n}, Player)`)]), some("Count", [one("Number of objects", `count(${n})`), one("Number of selected objects", `picked(${n})`)]), some("Alterable values", (own.length ? own : ["health"]).map(v => one(v, `${n}.${v}`)))],
    Field: () => [one("Get text", `typed(${n})`)], List: () => [one("Get text of the selected line", `chosen(${n})`), one("Get number of the selected line", `row(${n})`)]}[object.kind]?.();
}
function expression(name, now, in_words, done) {
  const box = $("sum"), input = el("textarea", {value: now, rows: 3, spellcheck: false, "aria-label": "Expression"}), state = el("p", {className: "valid", role: "status"}), ok = el("button", {className: "on", textContent: "OK"}); let turn = 0;
  const check = async () => { const mine = ++turn; try { const {problem} = await (await send("check_expression", {words: input.value, data: data(), kind: in_words ? "words" : "number", file})).json(); if (mine === turn) { state.textContent = problem || "Valid expression"; state.classList.toggle("bad", !!problem); } } catch {} };
  const put = words => {                                // What was put in has its first number or word chosen, to change it at once
    const [a, b] = [input.selectionStart, input.selectionEnd], before = input.value.slice(0, a), inside = before.lastIndexOf("{") > before.lastIndexOf("}"), full = in_words && !inside && words.length > 1 ? `{${words}}` : words; input.setRangeText(full, a, b, "end");
    const first = full.match(/\(("?)([^,()"]+)/); if (first) { const from = a + first.index + 1 + first[1].length; input.setSelectionRange(from, from + first[2].length); } input.focus(); check();
  };
  const key = (label, words = label) => el("button", {type: "button", textContent: label, onclick() { put(words); }}), pad = el("div", {className: "pad"}, ...["7", "8", "9", "-", "4", "5", "6", "+", "1", "2", "3", "/", "0", ".", ",", "*", "(", ")"].map(k => key(k, "-+*/".includes(k) ? ` ${k} ` : k === "," ? ", " : k)), key("Mod", " % "), key("^", " ** "));
  const functions = el("div", {className: "functions"}, ...[["Sin", "sin(0)"], ["Cos", "cos(0)"], ["Tan", "tan(0)"], ["Pi", "pi"], ["Sqr", "sqrt(2)"], ["Log", "log(1)"], ["Exp", "exp(1)"], ["Abs", "abs(0)"], ["Floor", "floor(0)"], ["Ceil", "ceil(0)"], ["Round", "round(0)"], ["Angle", "atan2(0, 1)"], ["Min", "min(0, 1)"], ["Max", "max(0, 1)"], ["Random", "random(1, 6)"], ["Str", "text(0)"], ["Val", 'number("0")'], ["Left", 'left("Hello", 2)'], ["Mid", 'mid("Hello", 1, 3)'], ["Right", 'right("Hello", 2)'], ["Len", 'length("Hello")']].map(([label, words]) => key(label, words)));
  const all = el("div", {id: "kinds", className: "objects"}, ...objects().map(o => [o, values_of(o, put)]).filter(([, items]) => items?.length).map(([o, items]) => { const go = e => menu(e, items); return el("button", {type: "button", onclick: go, oncontextmenu: go}, badge(o), el("span", {textContent: o.name})); }));
  box.replaceChildren(el("h2", {textContent: name[0].toUpperCase() + name.slice(1)}), el("form", {onsubmit(e) { e.preventDefault(); box.close(); done(input.value.trim()); }}, input, state, el("div", {className: "keys"}, pad, functions), all, el("footer", {}, el("button", {type: "button", textContent: "Cancel", onclick() { box.close(); }}), ok)));
  input.oninput = check; input.onkeydown = e => { if (e.key === "Enter" && !(in_words && e.shiftKey)) { e.preventDefault(); ok.click(); } }; const under = document.querySelector("dialog[open]:not(#sum)"); box.showModal(); void under; input.focus(); input.select(); check();
}

// --- The grid: conditions on the left, a column for each object, and a mark where it has actions -----------------
const columns = () => objects().filter(o => !hidden.has(o.id));
function draw_grid() {
  const across = columns(), wide = {style: `grid-template-columns: 38px var(--conditions) repeat(${across.length}, 32px)`}, made = [], shut = new Set();
  const head = el("div", {className: "erow head", ...wide}, el("div", {className: "corner"}), ...across.map(o => el("div", {className: "column", oncontextmenu: e => column_menu(e, o)}, el("span", {className: "name", textContent: o.name}), badge(o))));
  for (const {event, number, inside} of rows()) {
    if (inside.some(g => shut.has(g)) || filter && event.if && !JSON.stringify(event).toLowerCase().includes(filter)) continue;
    const off = event.off || inside.some(g => g.off) ? " off" : "", nr = el("div", {className: "nr", textContent: number, onpointerdown(e) { pull(e, number); }, oncontextmenu(e) { if (!chosen.includes(number)) choose(number); event_menu(e, event); }}), deep = `padding-left: ${8 + 18 * inside.length}px`;
    if ("group" in event) { if (folded.has(event.group) && !filter) shut.add(event); made.push(el("div", {"data-number": number, className: "erow group" + off}, nr, el("header", {style: deep}, group_line(event, number)))); }
    else if ("note" in event) made.push(el("div", {"data-number": number, className: "erow note" + off}, nr, el("div", {style: deep}, note_line(event, number))));
    else {
      const has = new Map(); for (const one of event.do ??= []) { const id = object_of(one); has.set(id, (has.get(id) ?? 0) + 1); }
      const conditions_ = lines(event, "if", conditions, "is", number); conditions_.className = "conditions"; conditions_.style = deep;
      made.push(el("div", {"data-number": number, className: "erow event" + off, ...wide}, nr, conditions_, ...across.map(o => el("button", {className: "cell" + (has.get(o.id) ? " has" : ""), "data-key": `${number}.${o.id}`, "aria-label": `${o.name}, ${number}`, textContent: has.get(o.id) ? "✓" : "",
        onclick(e) { choose(number); if (has.get(o.id)) edit_actions(); else cell_menu(e, event, o); }, oncontextmenu(e) { choose(number); cell_menu(e, event, o); }}))));
    }
  }
  return [head, ...made, el("div", {className: "erow"}, el("div", {className: "nr", textContent: rows().length + 1}), el("button", {className: "new", textContent: "New condition", onclick() { chosen = []; insert({if: [], do: []}); }}))];
}
function cell_menu(e, event, object) {
  const here = (event.do ?? []).filter(one => object_of(one) === object.id), take = kind => { const made = made_of(kind, actions, "do", object); event.do.push(made); work.done(); if (needs_more(made, actions, "do")) edit_actions(); }, all = entries(object, actions, take);
  if (here.length) all.push(null, {label: "Edit", act: edit_actions}, {label: "Delete", act() { event.do = event.do.filter(one => !here.includes(one)); work.done(); }}); if (all.length) menu(e, all); else e.preventDefault();
}
function column_menu(e, object) {
  menu(e, [{label: "Hide", act() { hidden.add(object.id); draw(); }}, {label: "Insert hidden object", off: !hidden.size, items: hidden.size ? objects().filter(o => hidden.has(o.id)).map(o => ({label: o.name, act() { hidden.delete(o.id); draw(); }})) : undefined}, null,
    {label: "Delete any action in column", act() { for (const {event} of rows()) if (event.do) event.do = event.do.filter(one => object_of(one) !== object.id); work.done(); }}]);
}
// The actions of the chosen event, in their order
function edit_actions() {
  const at = picked().at(-1), box = $("actions"); box.onclose = () => box.replaceChildren(); if (!at?.event.do) return box.open && box.close();
  box.replaceChildren(el("h2", {textContent: `Event ${at.number}`}), lines(at.event, "do", actions, "do", at.number), el("footer", {}, el("button", {type: "button", textContent: "OK", onclick() { box.close(); }}))); if (!box.open) box.showModal();
}

// --- Menus of an event and of what stands in it ----------------------------------------------------------
const held = word => { try { return JSON.parse(sessionStorage["held " + word] ?? "null"); } catch { return null; } };
function one_menu(e, event, name, n, known, word) {
  const all = event[name], one = all[n], keep = () => sessionStorage["held " + word] = JSON.stringify(one), gone = () => { all.splice(n, 1); work.done(); }, line = e.currentTarget;
  if (/^or/.test(one[word])) return menu(e, [{label: "OR operator (filtered)", act() { one.is = "or"; work.done(); }}, {label: "OR operator (logical)", act() { one.is = "or logical"; work.done(); }}, null, {label: "Delete", act: gone}]);
  menu(e, [{label: "Edit", off: !Object.keys(known[one[word]]?.fields ?? {}).length, act() { line.querySelector(".words select, .words input")?.focus(); }}, {label: "Replace", act() { add(all, known, word, null, n, 1); }}, {label: "Insert", act() { add(all, known, word, null, n + 1); }}, ...(word === "is" ? [{label: "Negate", act() { if (one.not) delete one.not; else one.not = true; work.done(); }}, null, {label: "OR operator (filtered)", act() { delete event.any; add(all, known, word, null, n + 1, 0, [{is: "or"}]); }}, {label: "OR operator (logical)", act() { delete event.any; add(all, known, word, null, n + 1, 0, [{is: "or logical"}]); }}] : []), null,
    {label: "Cut", act() { keep(); gone(); }}, {label: "Copy", act: keep}, {label: "Paste", off: !held(word), act() { all.splice(n + 1, 0, held(word)); work.done(); }}, {label: "Delete", act: gone}]);
}
function event_menu(e, event) {
  const events = top_only(picked()).map(r => r.event), plain = "if" in event || "do" in event;
  menu(e, [...(plain ? [{label: "Edit the actions", act: edit_actions}, {label: "Add a new condition", act() { add(event.if ??= [], conditions, "is"); }}] : []), {label: "Insert", items: [{label: "A new comment", act: add_note}, {label: "A new event", act() { insert({if: [], do: []}); }}, {label: "A group of events", act: add_group}]}, null,
    {label: "Activate / Inactivate line", act: () => switch_off(events)}, null, {label: "Cut", act() { keep_events(events); remove(); }}, {label: "Copy", act: () => keep_events(events)}, {label: "Paste", off: !sessionStorage.events, act() { paste(JSON.parse(sessionStorage.events)); }}, {label: "Delete", act: remove}]);
}
const keep_events = events => { sessionStorage.events = JSON.stringify(events); navigator.clipboard?.writeText(sessionStorage.events).catch(() => {}); };
const switch_off = events => { const off = !events[0]?.off; for (const one of events) if (off) one.off = true; else delete one.off; work.done(); };

// --- Moving rows with the mouse, by their number ---------------------------------------------------------
function pull(e, mine) {
  if (e.button) return; e.preventDefault(); document.activeElement?.blur(); list.focus({preventScroll: true}); if (e.ctrlKey || e.shiftKey || !chosen.includes(mine)) choose(mine, e.ctrlKey || e.shiftKey); const from = e.clientY; let goal = null, moved = false;
  const over = m => { if (!moved && Math.abs(m.clientY - from) < 6) return; moved = true; list.querySelector(".drop")?.classList.remove("drop"); const box = document.elementFromPoint(m.clientX, m.clientY)?.closest?.("[data-number]"); goal = box ? +box.dataset.number : null; (box?.classList.contains("group") ? box.querySelector("header") : box)?.classList.add("drop"); if (m.clientY < 80) list.scrollTop -= 14; if (m.clientY > innerHeight - 40) list.scrollTop += 14; };
  const up = () => { removeEventListener("pointermove", over); removeEventListener("pointerup", up); list.querySelector(".drop")?.classList.remove("drop"); if (!moved || !goal || chosen.includes(goal)) return; const there = rows()[goal - 1], going = top_only(picked()); if (there.inside.some(g => going.some(r => r.event === g))) return;
    const events = going.map(r => r.event); for (const one of events) { const r = row_of(one); r.list.splice(r.at, 1); } const to = row_of(there.event); to.list.splice(to.at, 0, ...events); chosen = events.map(o => row_of(o).number); work.done(); };
  addEventListener("pointermove", over); addEventListener("pointerup", up);
}

// --- Keys and the bar ---------------------------------------------------------------------------
const paste = made => { const at = picked().at(-1); const events = copy(made); for (const e of events) if ("group" in e) { let n = 2, name = e.group; while (options("group").includes(name)) name = `${e.group} ${n++}`; e.group = name; } (at ? at.list : data().events).splice(at ? at.at + 1 : data().events.length, 0, ...events); chosen = events.map(e => row_of(e).number); work.done(); };
addEventListener("keydown", async e => {
  if (typing() || document.querySelector("dialog[open], .menu")) return; const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, found = top_only(picked()).map(r => r.event);
  if (k === "delete" || k === "backspace") remove(); else if (ctrl && (k === "c" || k === "x") && !getSelection().toString()) { if (!found.length) return; keep_events(found); if (k === "x") remove(); }
  else if (ctrl && k === "v") { try { paste(JSON.parse(sessionStorage.events || "[]")); } catch {} } else if (ctrl && k === "d") { if (found.length) paste(found); } else if (ctrl && k === "a") { chosen = rows().map(r => r.number); marks(); }
  else if (e.altKey && (k === "arrowup" || k === "arrowdown")) move(k === "arrowup" ? -1 : 1); else if (k === "arrowup" || k === "arrowdown") { const n = Math.max(1, Math.min(rows().length, (chosen.at(-1) ?? 0) + (k === "arrowup" ? -1 : 1))); choose(n); list.querySelector(".on")?.scrollIntoView({block: "nearest"}); }
  else if (k === "insert") insert({if: [], do: []}); else if (ctrl && k === "f") { $("find").focus(); } else if (k === "o" && !ctrl && found.length) switch_off(found); else return;
  e.preventDefault();
});
list.onclick = e => { if (e.target.closest("button, input, select, label, .menu")) return; const box = e.target.closest("[data-number]"); if (box && !e.target.closest(".nr")) choose(+box.dataset.number, e.ctrlKey || e.shiftKey); };
$("add_event").onclick = () => insert({if: [], do: []}); function add_note() { insert({note: ""}, false); setTimeout(() => list.querySelector(".on input")?.focus(), 30); };
$("add_note").onclick = add_note; function add_group() { let n = 1; while (options("group").includes("Group " + n)) n++; insert({group: "Group " + n, events: []}, false); setTimeout(() => list.querySelector(".on input")?.select(), 30); };
$("add_group").onclick = add_group;
for (const view of ["grid", "list"]) $("view_" + view).onclick = () => { grid = view === "grid"; localStorage.events_view = view; views(); draw(); parent.shell?.workspace.draw(); };
function views() { $("view_grid").classList.toggle("on", grid); $("view_list").classList.toggle("on", !grid); }
views(); $("python").onclick = () => { const box = $("code"); box.hidden = !box.hidden; document.querySelector(".work").classList.toggle("python", !box.hidden); $("python").classList.toggle("on", !box.hidden); if (!box.hidden) { show_python(); box.querySelector(".on")?.scrollIntoView({block: "center"}); } };
$("find").oninput = () => { filter = $("find").value.toLowerCase(); draw(); };
Object.assign(window.page, {panel: side, view(name) { grid = name === "grid"; views(); draw(); }, async go(_, line) { if (!read.lines.length) read = await (await send("read_events", {data: data(), file})).json(); const n = read.lines[line - 1]; if (n) { choose(n); list.querySelector(".on")?.scrollIntoView({block: "center"}); } }, marks(found) { problems = found.filter(p => p.file === file); marks(); }});
draw(); setInterval(async () => { if (document.hidden || typing()) return; try { const fresh = await ask("events", {file}); for (const name of ["things", "materials", "boxes", "levels", "sounds", "controls", "menus"]) start[name] = fresh[name]; helpers(); } catch {} }, 6000);
parent.shell?.marked(); if (+words.get("line")) setTimeout(() => window.page.go(file, +words.get("line")), 400);
window.editor = {work, rows, choose, get chosen() { return chosen; }, get read() { return read; }, insert, start};       // For tests
