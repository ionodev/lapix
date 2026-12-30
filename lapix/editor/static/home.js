// The window: which game, what is open, and playing it. Each file is edited in a page of its own inside it.
import {$, ask, prefer, keep, send, el, picture_address, tell, page_address, words, key} from "/static/common.js";
import * as playing from "/static/play.js";
import * as workspace from "/static/workspace.js";

const tabs = new Map(); let shown = "", game = null, start = null, known = {frames: [], events: [], scripts: [], pictures: [], texts: []}, games = {games: []}, chosen = "", fits = {};      // file, or "code" for all the code: {name, page}
const is_code = file => /\.(py|txt|md|json|toml|ini|cfg|csv|wgsl)$/i.test(file), is_level = file => file.endsWith(".frame3d"), short = file => file.split("/").at(-1);
const inside = tab => tab.page.contentWindow, dirty = tab => !!inside(tab)?.page?.dirty();

// --- Tabs ---------------------------------------------------------------------------
function draw() {
  const one = (id, name, tab) => el("div", {className: id === shown ? "on" : ""}, el("button", {textContent: (tab && dirty(tab) ? "• " : "") + name, onclick() { show(id); }}), tab ? el("button", {className: "close", textContent: "×", "aria-label": "Close " + name, onclick() { close(id); }}) : null);
  const now = [one("", game?.name ?? "Lapix"), ...[...tabs].filter(([id, tab]) => !tab.quiet || dirty(tab)).map(([id, tab]) => one(id, tab.name, tab))], box = $("tabs"), text = now.map(n => n.outerHTML).join();
  if (box.dataset.now !== text) { box.dataset.now = text; box.replaceChildren(...now); box.querySelector(".on")?.scrollIntoView({block: "nearest", inline: "nearest"}); }
}
export function show(id) {
  shown = tabs.has(id) ? id : ""; if (shown) tabs.get(shown).quiet = false; $("home").hidden = !!shown; for (const [other, tab] of tabs) tab.page.hidden = other !== shown;
  draw(); choices(); if (shown) inside(tabs.get(shown)).focus(); else refresh(); workspace.shown(shown);
}
export function close(id) {
  const tab = tabs.get(id); if (!tab || dirty(tab) && !confirm(`${tab.name} has changes that aren't saved. Close it without them?`)) return;
  const all = [...tabs.keys()].filter(k => !tabs.get(k).quiet || k === id), at = all.indexOf(id); tab.page.remove(); tabs.delete(id); if (id === shown) show(all[at + 1] || all[at - 1] || ""); else draw();
}
// quiet: only its page is needed, for the properties of something
export function open_file(file, line = 0, quiet = false) {
  const id = is_code(file) ? "code" : file;
  if (quiet && tabs.has(id)) return; if (tabs.has(id)) { if (id === "code" || line) inside(tabs.get(id)).page?.go?.(file, line); return show(id); }
  const page = el("iframe", {src: page_address(file) + (line ? "&line=" + line : ""), title: file, allow: "clipboard-read; clipboard-write"});
  page.onload = () => { if (shown === id) page.contentWindow.focus(); }; tabs.set(id, {quiet, name: id === "code" ? "Code" : file === "library" ? "Library" : short(file), page}); page.hidden = quiet; $("pages").append(page); if (!quiet) show(id);
}
async function save_all() { for (const tab of tabs.values()) if (dirty(tab) && await inside(tab).page.save_all() === false) return false; return true; }

// --- The home page of a game --------------------------------------------------------------
const button = (textContent, onclick, more = {}) => el("button", {textContent, onclick, ...more});
const row = file => el("button", {onclick() { open_file(file); }}, short(file), file.includes("/") ? el("span", {textContent: file.slice(0, file.lastIndexOf("/"))}) : null);
const section = (name, act, ...inside) => el("section", {}, el("h2", {}, name, act), ...inside);
const loose = end => (workspace.the_app()?.loose ?? []).filter(f => f.endsWith(end));
async function refresh() {
  if (!game) return;
  try { [known, games] = [await ask("files"), await ask("games")]; } catch (problem) { return tell(problem.message, true); }
  await workspace.look(); game.name = document.title = known.name = workspace.the_app()?.data.name ?? known.name; draw(); choices(); if (shown) return;
  const home = el("div", {}, el("header", {}, el("h1", {textContent: known.name}), el("span", {className: "gap"}), button("Library", () => open_file("library")), button("Show folder", () => send("show_folder").catch(p => tell(p.message, true))), button("Preferences", preferences), button("Games", start_page)),
    el("section", {id: "story", "aria-label": "Storyboard"}), loose(".frame3d").length ? section("Other frames", null, el("div", {className: "files"}, ...loose(".frame3d").map(row))) : null,
    section("Other events", button("New", () => make("New events", "more", ".events", file => send("new", {file}))), el("div", {className: "files"}, ...loose(".events").map(row))),
    section("Code", button("New", () => make("New file", "rules.py", "", file => send("save_text", {file, text: "", changed: ""}).then(a => a.json()).then(made => { if (made.conflict) throw new Error(`${file} is there already`); }))), el("div", {className: "files"}, ...[...known.scripts, ...known.texts].map(row))),
    section("Pictures", button("New", () => make("New picture", "pictures/new", ".png", file => send("new", {file}))), el("div", {className: "pictures"}, ...known.pictures.slice(0, 400).map(file => el("button", {onclick() { open_file(file); }}, el("img", {src: picture_address(file), loading: "lazy", alt: ""}), short(file))))));
  const text = home.outerHTML, box = $("home"), top = box.scrollTop; if (box.dataset.now !== text) { box.dataset.now = text; box.replaceChildren(home); box.scrollTop = top; workspace.storyboard(); }
}

// --- Dialogs -----------------------------------------------------------------------------
const box = $("ask");
function dialog(title, parts, name, act) {
  const wrong = el("p", {className: "wrong", role: "alert"}), go = el("button", {className: "on", textContent: name});
  const form = el("form", {async onsubmit(e) { e.preventDefault(); go.disabled = true; wrong.textContent = ""; try { await act(); box.close(); } catch (problem) { wrong.textContent = problem.message; } finally { go.disabled = false; } }},
    el("h2", {textContent: title}), ...parts, wrong, el("footer", {}, button("Cancel", () => box.close(), {type: "button"}), go));
  box.replaceChildren(form); box.showModal(); const first = form.querySelector("input:not([type=checkbox])"); first?.focus(); first?.select(); return {go, wrong};
}
const line = (name, value) => { const input = el("input", {type: "text", value, spellcheck: false}); return [el("label", {}, el("span", {textContent: name}), input), input]; };
function make(title, usual, end, act) {
  const [field, input] = line("File", usual + end);
  dialog(title, [field], "Make", async () => { let file = input.value.trim(); if (!file) throw new Error("It needs a name"); if (end && !file.endsWith(end)) file += end; if (!end && !/\.\w+$/.test(file)) file += ".py"; await act(file); open_file(file); });
}
function find_file() {
  if (!game) return; const input = el("input", {type: "search", "aria-label": "Open a file"}), list = el("div", {className: "files"}), all = [...known.frames, ...known.events, ...known.scripts, ...known.texts, ...known.pictures];
  const look = () => { const parts = input.value.toLowerCase().split(/\s+/); list.replaceChildren(...all.filter(f => parts.every(p => f.toLowerCase().includes(p))).slice(0, 12).map(f => { const made = row(f); made.type = "button"; made.addEventListener("click", () => box.close()); return made; })); };
  input.oninput = look; box.replaceChildren(el("form", {onsubmit(e) { e.preventDefault(); list.querySelector("button")?.click(); }}, el("label", {}, input), list)); look(); box.showModal(); input.focus();
}
function export_game() {
  const script = here()?.script || games.games[0]; if (!script) return; const names = {linux: "Linux", windows: "Windows", mac: "Mac", web: "Browser"}, ticks = Object.fromEntries(games.targets.map(t => [t, el("input", {type: "checkbox", checked: true, "aria-label": names[t]})]));
  const name = () => ticks.web?.checked && !games.web ? "Download Python for browsers (7 MB)" : "Export";
  const {go} = dialog("Export", Object.entries(ticks).map(([t, input]) => el("label", {className: "tick"}, input, names[t])), name(), async () => {
    if (ticks.web?.checked && !games.web) { await send("fetch", {what: "python"}); games.web = true; go.textContent = name(); throw new Error(""); }
    const targets = Object.keys(ticks).filter(t => ticks[t].checked); if (!targets.length) throw new Error("Choose one"); if (!await save_all()) throw new Error("Not everything is saved");
    await playing.begin(() => send("export", {script, targets}), () => playing.link("Show folder", () => send("show_folder", {folder: "export"}))); playing.open();
  }); if (ticks.web) ticks.web.onchange = () => go.textContent = name();
}

// --- Which game: recent ones, a new one, any folder -----------------------------------------------
async function start_page() {
  if (!leave()) return;
  try { start = await ask("start"); } catch (problem) { return tell(problem.message, true); }
  for (const id of [...tabs.keys()]) { tabs.get(id).page.remove(); tabs.delete(id); } shown = ""; game = null; document.title = "Lapix"; document.body.className = "start"; $("home").hidden = false; delete $("home").dataset.now;
  $("home").replaceChildren(el("div", {}, el("img", {className: "logo", src: "/static/logo.png", alt: "Lapix"}), el("div", {className: "first"}, button("New game", new_game, {className: "on"}), button("Open folder", () => choose_folder(start.home))),
    start.games.length ? el("section", {}, el("div", {className: "files"}, ...start.games.map(g => el("button", {onclick() { enter("open_game", g.path).catch(p => tell(p.message, true)); }}, g.name, el("span", {textContent: g.path}))))) : null));
}
async function enter(how, folder, more = {}) { await send(how, {folder, ...more}); location.replace("/?k=" + encodeURIComponent(key)); }
function new_game() {
  const [name, called] = line("Name", "my_game"), [place, where] = line("Folder", start.place), how = el("select", {"aria-label": "Rules"}, el("option", {value: "", textContent: "Python"}), el("option", {value: "1", textContent: "Events"})), old = el("input", {type: "checkbox", "aria-label": "PlayStation look"});
  dialog("New game", [name, place, el("label", {}, el("span", {textContent: "Rules"}), how), el("label", {className: "tick"}, old, "PlayStation look")], "Make", () => { const n = called.value.trim().replace(/[\/\\:*?"<>|]+/g, "_"); if (!n) throw new Error("It needs a name"); return enter("new_game", where.value.replace(/\/+$/, "") + "/" + n, {events: !!how.value, ps1: old.checked}); });
}
async function choose_folder(path) {
  let now = null; const list = el("div", {className: "choose files"}), here = el("span"), above = button("Up", () => look(now.above), {type: "button"});
  const {go, wrong} = dialog("Open folder", [el("div", {className: "path"}, above, here), list], "Open", () => enter("open_game", now.path));
  async function look(to) {
    try { now = await ask("folders", {path: to}); } catch (problem) { wrong.textContent = problem.message; return; }
    wrong.textContent = ""; here.textContent = now.path; go.disabled = false; above.disabled = now.above === now.path;
    list.replaceChildren(...now.folders.map(f => button("", () => f.game ? enter("open_game", f.path).catch(p => wrong.textContent = p.message) : look(f.path), {type: "button", textContent: f.name}))); [...list.children].forEach((b, n) => { if (now.folders[n].game) b.append(el("span", {textContent: "Game"})); }); list.scrollTop = 0;
  }
  await look(path);
}

// Everywhere in the application: objects, events, code
function find_all() {
  if (!game) return; const input = el("input", {type: "search", "aria-label": "Find all"}), list = el("div", {className: "files choose"}); let turn = 0;
  const look = async () => { const mine = ++turn, found = input.value.trim().length > 1 ? await ask("find_all", {words: input.value}) : []; if (mine !== turn) return; list.replaceChildren(...found.map(f => button("", () => { box.close(); open_file(f.file, f.line); if (f.where === "Object") workspace.on_page(f.file, p => p.choose(f.text, true)); }, {type: "button", textContent: f.text})), ...(input.value.trim().length > 1 && !found.length ? [el("p", {className: "quiet", textContent: "Nothing"})] : [])); [...list.children].forEach((b, n) => found[n] && b.append(el("span", {textContent: `${short(found[n].file)}, ${found[n].where}`}))); };
  input.oninput = look; box.replaceChildren(el("form", {onsubmit(e) { e.preventDefault(); list.querySelector("button")?.click(); }}, el("h2", {textContent: "Find all"}), el("label", {}, input), list)); box.showModal(); input.focus();
}
function preferences() {
  const choose_ = (name, label, options) => { const s = el("select", {"aria-label": label}, ...options.map(([v, text]) => el("option", {value: v, textContent: text, selected: String(prefer[name]) === String(v)}))); return [el("label", {}, el("span", {textContent: label}), s), () => [name, typeof prefer[name] === "number" ? +s.value : s.value]]; }, editors = [["story", "Storyboard editor"], ["frame", "Frame editor"], ["grid", "Event editor"], ["list", "Event list editor"]];
  const all = [choose_("backups", "Backups of each file", [0, 1, 2, 3, 5, 10, 20].map(n => [n, n])), choose_("undo", "Undo levels", [20, 50, 100, 200, 500, 1000].map(n => [n, n])), choose_("sort", "Order of objects", [["order", "As they were made"], ["name", "By name"], ["kind", "By type"]]), choose_("icons", "Icons of objects", [["large", "Large"], ["small", "Small"]]),
    choose_("event zoom", "Zoom of the event editor", [50, 75, 100, 125, 150].map(n => [n, n + " %"])), choose_("application opens", "Double-click on the application", editors), choose_("frame opens", "Double-click on a frame", editors), choose_("object opens", "Double-click on an object", [["edit", "Frame editor"], ["events", "Event editor"]])];
  dialog("Preferences", all.map(([field]) => field), "OK", async () => { for (const [, read] of all) { const [name, value] = read(); if (prefer[name] !== value) { prefer[name] = value; await send("prefer", {[name]: value}); } } for (const tab of tabs.values()) inside(tab)?.page?.preferred?.(prefer); workspace.draw(); });
}

// --- What is played -------------------------------------------------------------------------
async function choices() {
  if (!game) return; const level = is_level(shown) ? shown : "";
  if (level && !(level in fits)) { fits[level] = []; try { fits[level] = await ask("scripts", {file: level}); } catch {} if (shown !== level) return; }
  const all = [...games.games.map(g => ["script:" + g, g]), ...level ? [["file:" + level, short(level)]] : []], select = $("game"), text = JSON.stringify(all);
  if (select.dataset.now !== text) { select.dataset.now = text; select.replaceChildren(...all.map(([value, textContent]) => el("option", {value, textContent}))); }
  const usual = level && !fits[level].length ? "file:" + level : level && fits[level].length && !fits[level].includes(chosen.slice(7)) ? "script:" + fits[level][0] : chosen;
  select.value = all.some(([v]) => v === usual) ? usual : all[0]?.[0] ?? ""; select.hidden = all.length < 2;
}
$("game").onchange = () => { chosen = $("game").value; };
const here = () => { const v = $("game").value; return v ? {[v.slice(0, v.indexOf(":"))]: v.slice(v.indexOf(":") + 1)} : null; };
let marks = [];
const marked = () => { for (const tab of tabs.values()) inside(tab)?.page?.marks?.(marks); };

// --- Keys, also those that are pressed inside a page: see common.js ---------------------------------------
function pressed(e) {
  if (!game) return; const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey; let act = null;
  if (k === "f5") act = () => playing.play(); else if (k === "f6") act = () => playing.play(true); else if (ctrl && k === "p") act = find_file; else if (ctrl && e.shiftKey && k === "f" && shown !== "code") act = find_all; else if (ctrl && k === "w" && shown) act = () => close(shown);
  else if (ctrl && k === "s" && (e.shiftKey || !shown || $("dock").contains(document.activeElement))) act = () => { document.activeElement?.blur(); save_all(); };
  else if (ctrl && (k === "z" || k === "y") && $("dock").contains(document.activeElement) && !/^(text|search)$/.test(document.activeElement.type)) act = () => { const from = tabs.get(shown) && inside(tabs.get(shown)).page; k === "y" || e.shiftKey ? from?.redo?.() : from?.undo?.(); }; else if (ctrl && k === "tab") act = () => { const all = ["", ...tabs.keys()]; show(all.at((all.indexOf(shown) + (e.shiftKey ? -1 : 1)) % all.length)); };
  if (act) { e.preventDefault(); e.stopPropagation(); act(); }
}
addEventListener("keydown", pressed, true);
$("play").onclick = () => playing.play(); $("play_frame").onclick = () => run_frame(); $("debug").onclick = () => playing.play(true); $("export").onclick = export_game;
const run_frame = (file = workspace.current()) => playing.play(false, file);
window.leave = () => ![...tabs.values()].some(dirty) || confirm("Some changes aren't saved. Go on without them?");               // Also asked by window.py
window.shell = {tabs, workspace, run_frame, open_file, show, close, pressed, marked, save_all, scripts: () => [...known.scripts, ...known.events], pictures: () => known.pictures, what: here, has_game: () => !!games.games.length, marks(found) { marks = found; marked(); }, now: playing.now, get shown() { return shown; }};

start = await ask("start").catch(problem => { tell(problem.message, true); return {}; });
if (!start.open) await start_page();
const storyboard_ = () => { delete $("home").dataset.now; refresh(); };
if (start.open) { game = {}; workspace.join(shell); await refresh(); playing.start(shell); await workspace.start(shell); storyboard_(); if (words.get("open")) open_file(words.get("open"), +words.get("line") || 0); }
setInterval(draw, 400); let looks = 0; setInterval(() => { if (game && !document.hidden && (!shown || ++looks % 5 === 0)) { fits = {}; refresh(); } }, 4000);
