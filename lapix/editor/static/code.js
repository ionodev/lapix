// The Code page: Monaco for the text, the game's output and its debugger below.
import {$, ask, copy_reference, el, field, file as first, open_file, reference_button, round, send, tell, text as text_field, words} from "/static/common.js";

const known = await ask("games");
if (!known.monaco) {
  $("code").replaceChildren(el("div", {className: "missing"}, el("h2", {textContent: "The code editor isn't there yet"}), el("p", {}, "Run ", el("code", {textContent: "lapix get-monaco"}), " once in a terminal. It downloads Monaco, the editor of VS Code (15 MB). Then load this page again.")));
  throw new Error("no Monaco");
}
await new Promise((done, failed) => { const s = el("script", {src: "/monaco/vs/loader.js", onload: done, onerror: failed}); document.head.append(s); });
require.config({paths: {vs: "/monaco/vs"}});
const monaco = window.monaco = await new Promise((done, failed) => require(["vs/editor/editor.main"], made => done(window.monaco || made), failed));
monaco.editor.defineTheme("lapix", {base: "vs-dark", inherit: true, rules: [], colors: {"editor.background": "#1d1f22", "editorGutter.background": "#1d1f22", "editor.lineHighlightBackground": "#26292d", "focusBorder": "#f0a035"}});
// Monaco's Python, but the rules in  add_python("Rules", """ ... """)  look like the code that they are
let python = "python";
try {
  const {conf, language} = await new Promise((done, failed) => require(["vs/python-Cma5OvNe"], done, failed)), parts = {};
  for (const [name, rules] of Object.entries(language.tokenizer)) parts[name] = rules.map(r => !Array.isArray(r) || r[2] !== "@popall" ? r : name === "strings" ? [r[0], r[1]] : [r[0], r[1], "@pop"]);
  const opening = [/(add_python)(\(.*)("""|''')\s*$/, ["identifier", "", {token: "string", next: "@rules"}]];
  monaco.languages.register({id: "lapix"}); monaco.languages.setLanguageConfiguration("lapix", conf);
  monaco.languages.setMonarchTokensProvider("lapix", {...language, tokenPostfix: ".python", tokenizer: {...parts, root: [opening, ...parts.root], rules: [[/"""|'''/, "string", "@pop"], ...parts.root]}}); python = "lapix";
} catch (problem) { console.warn("plain Python colours:", problem); }
const editor = monaco.editor.create($("code"), {theme: "lapix", automaticLayout: true, fontSize: 13, minimap: {enabled: false}, scrollBeyondLastLine: false, wordBasedSuggestions: "off", fixedOverflowWidgets: true, renderWhitespace: "selection", rulers: [], padding: {top: 6}, model: null, quickSuggestions: {other: true, strings: true, comments: false}});

// --- Files -------------------------------------------------------------------------
const open = new Map(); let shown = "";                // file: {model, view, saved (its version when saved), changed (what the disk was like), asked}
const dirty = f => f.model.getAlternativeVersionId() !== f.saved, current = () => open.get(shown);
const language = name => ({py: python, json: "json", md: "markdown", ini: "ini", toml: "ini", cfg: "ini"})[name.split(".").at(-1).toLowerCase()] || "plaintext";
async function go(name, line = 0, column = 1) {
  if (!open.has(name)) {
    let got; try { got = await ask("text", {file: name}); } catch (problem) { return tell(`${name}: ${problem.message}`, true); }
    if (!open.has(name)) add(name, got.text, got.changed);
  }
  if (shown !== name) { if (current()) current().view = editor.saveViewState(); shown = name; const f = current(); editor.setModel(f.model); if (f.view) editor.restoreViewState(f.view); }
  if (line) { line = Math.min(line, current().model.getLineCount()); editor.setPosition({lineNumber: line, column}); editor.revealLineInCenterIfOutsideViewport(line); }
  editor.focus(); buttons(); left();
}
function add(name, text, changed) {
  const model = monaco.editor.createModel(text, language(name), monaco.Uri.from({scheme: "game", path: "/" + name})), f = {model, changed}; f.saved = model.getAlternativeVersionId(); open.set(name, f); let wait;
  model.onDidChangeContent(() => { buttons(); clearTimeout(wait); wait = setTimeout(() => check(name), 500); monaco.editor.setModelMarkers(model, "game", []); }); check(name);
  mark(model, "game", problems.filter(p => p.file === name));
}
function close(name) {
  const f = open.get(name); if (dirty(f) && !confirm(`${name} has changes that aren't saved. Close it without them?`)) return;
  open.delete(name); if (shown === name) { shown = ""; editor.setModel(null); const next = [...open.keys()].at(-1); if (next) go(next); } f.model.dispose(); buttons(); left();
}
async function save(name = shown, force = false) {
  const f = open.get(name); if (!f) return true; const version = f.model.getAlternativeVersionId();
  try {
    const made = await (await send("save_text", {file: name, text: f.model.getValue(undefined, true), ...(force ? {} : {changed: f.changed})})).json();
    if (made.conflict) return confirm(`${name} was changed outside the editor. Overwrite that with your version?`) ? save(name, true) : false;
    f.changed = made.changed; f.saved = version; f.asked = false; buttons(); return true;
  } catch (problem) { tell(`${name} isn't saved: ${problem.message}`, true); return false; }
}
async function save_all() { for (const [name, f] of open) if (dirty(f) && !await save(name)) return false; return true; }
async function look_at_disk() {                         // Other programs, such as VS Code, may work on the same files
  if (!open.size) return; const now = await (await send("changes", {files: [...open.keys()]})).json();
  for (const [name, f] of open) {
    if (!now[name] || now[name] === f.changed) continue;
    if (dirty(f)) { if (!f.asked) { f.asked = true; tell(`${name} was changed outside the editor. Saving will ask before it overwrites that.`, true); } continue; }
    const fresh = await ask("text", {file: name}); if (dirty(f)) continue;
    f.changed = fresh.changed; if (fresh.text !== f.model.getValue(undefined, true)) { f.model.pushEditOperations([], [{range: f.model.getFullModelRange(), text: fresh.text}], () => null); tell(`Loaded ${name} again: it was changed outside the editor`); } f.saved = f.model.getAlternativeVersionId(); buttons();
  }
}
async function check(name) {
  const f = open.get(name); if (!f || !name.endsWith(".py")) return; const version = f.model.getVersionId();
  try { const found = await (await send("check", {file: name, text: f.model.getValue()})).json(); if (!f.model.isDisposed() && f.model.getVersionId() === version) mark(f.model, "check", found); } catch {}
}
function mark(model, owner, found) {
  monaco.editor.setModelMarkers(model, owner, found.map(m => { const line = Math.min(m.line, model.getLineCount()), end = Math.min(m.end_line || line, model.getLineCount()), start = m.column || model.getLineFirstNonWhitespaceColumn(line) || 1; return {startLineNumber: line, startColumn: start, endLineNumber: end, endColumn: Math.max(m.end_column || model.getLineMaxColumn(end), start + 1), message: m.message, severity: monaco.MarkerSeverity[m.bad ? "Error" : "Warning"]}; }));
}
function buttons() {
  const f = current(), some = [...open.values()].some(dirty); $("save").disabled = !f || !dirty(f); $("undo").disabled = !f?.model.canUndo(); $("redo").disabled = !f?.model.canRedo(); $("title").textContent = shown || "Code"; document.title = (some ? "• " : "") + (shown || "Code");
  $("open").replaceChildren(...[...open].map(([name, o]) => el("div", {className: name === shown ? "on" : ""}, el("button", {role: "tab", textContent: (dirty(o) ? "• " : "") + name.split("/").at(-1), title: name, onclick() { go(name); }}), el("button", {className: "close", textContent: "×", "aria-label": "Close " + name, onclick() { close(name); }}))));
}

let files = null, finding = null;
async function read_files() { files = await ask("files"); left(); }
function left() {
  if (!files || finding) return; const side = $("left"), top = side.scrollTop, all = [...files.scripts, ...files.texts].sort(), groups = {}; for (const f of all) (groups[f.includes("/") ? f.slice(0, f.lastIndexOf("/")) : ""] ??= []).push(f);
  const row = f => el("div", {className: "row" + (f === shown ? " on" : "")}, el("button", {textContent: f.split("/").at(-1), title: f, onclick() { go(f); }}));
  side.replaceChildren(el("h2", {}, "Files", el("button", {textContent: "+", title: "New file", "aria-label": "New file", onclick: new_file})), ...Object.entries(groups).sort().flatMap(([folder, inside]) => [folder ? el("div", {className: "folder", textContent: folder}) : "", el("div", {className: "list"}, ...inside.map(row))]),
    el("h2", {textContent: "Frames"}), el("div", {className: "list"}, ...files.frames.map(f => el("div", {className: "row"}, el("button", {textContent: f.split("/").at(-1), title: f, onclick() { open_file(f); }}))))); side.scrollTop = top;
}
async function new_file() {
  let name = prompt("The new file:", "rules.py"); if (!name) return; name = name.trim(); if (!/\.\w+$/.test(name)) name += ".py";
  try { const made = await (await send("save_text", {file: name, text: "", changed: ""})).json(); if (made.conflict) return tell(`${name} is there already`, true); await read_files(); go(name); } catch (problem) { tell(problem.message, true); }
}
function find() {
  $("left").parentElement.classList.remove("listing"); if (finding && !$("left").querySelector(".features")) { finding = null; return left(); }
  const picked = editor.getModel() ? editor.getModel().getValueInRange(editor.getSelection()) : "", found = el("div", {className: "find"}), box = el("input", {type: "search", value: picked.includes("\n") ? "" : picked, placeholder: "In all scripts", "aria-label": "Search in all scripts", style: "width: 100%"}); let wait; finding = box;
  const run = async () => { if (!box.value) return found.replaceChildren(); const got = await ask("search", {words: box.value}); found.replaceChildren(el("p", {className: "quiet", textContent: got.length ? `${got.length} place${got.length === 1 ? "" : "s"}` : "Nothing found. Files that aren't saved are searched as they are on the disk."}), ...got.map(g => el("a", {title: g.text, onclick() { go(g.file, g.line, g.column); }}, el("span", {className: "quiet", textContent: `${g.file}:${g.line} `}), g.text))); };
  box.oninput = () => { clearTimeout(wait); wait = setTimeout(run, 200); }; box.onkeydown = e => { if (e.key === "Escape") { find(); editor.focus(); } };
  $("left").replaceChildren(el("h2", {}, "Search", el("button", {textContent: "×", "aria-label": "Close the search", onclick: find})), box, found); box.focus(); box.select(); run();
}

// --- For Claude: the chosen lines, or the one with the cursor, with the mistakes that are marked there
function refer() {
  const f = current(), at = editor.getSelection(); if (!f) return tell("Open a file first", true); const last = at.endLineNumber - (at.endColumn === 1 && at.endLineNumber > at.startLineNumber ? 1 : 0);
  const mistakes = monaco.editor.getModelMarkers({resource: f.model.uri}).filter(m => m.startLineNumber <= last && m.endLineNumber >= at.startLineNumber).map(m => [m.startLineNumber, m.message]);
  return copy_reference("lines", {file: shown, text: f.model.getValue(monaco.editor.EndOfLinePreference.LF), first: at.startLineNumber, last, mistakes, saved: !dirty(f)});
}

// --- Features --------------------------------------------------------------------
let all_features = null; const last_words = {text: "", kind: ""};
async function list_features() {
  if ($("left").querySelector(".features")) { finding = null; $("left").parentElement.classList.remove("listing"); left(); return editor.focus(); }
  all_features ??= await ask("features"); $("left").parentElement.classList.add("listing");
  const box = el("input", {type: "search", value: last_words.text, placeholder: "Such as jump, lamp, save, volume", "aria-label": "Search in the features", style: "width: 100%"}), found = el("div", {className: "found"}), kinds = el("select", {"aria-label": "Kind"}, ...[["", "Everything"], ["function", "What the rules can do"], ["value", "What they can look at and change"], ["making", "Making the game"]].map(([value, textContent]) => el("option", {value, textContent})));
  kinds.value = last_words.kind; finding = box; let around = null, wait;
  const show = () => {
    last_words.text = box.value; last_words.kind = kinds.value; const words = box.value.toLowerCase().replaceAll("_", " ").split(/[\s.()]+/).filter(Boolean), good = [];
    for (const f of all_features) {
      if (kinds.value && f.kind !== kinds.value || around && f.rules !== around.rules) continue;
      const name = f.name.replaceAll("_", " ").toLowerCase(), rest = `${f.group} ${f.doc} ${f.words}`.toLowerCase(); let points = 0;
      if (words.every(w => { const at = name === w ? 40 : name.split(" ").includes(w) ? 25 : name.includes(w) ? 12 : new RegExp("\\b" + w.replace(/[^\w]/g, "\\$&")).test(rest) ? 6 : 0; points += at; return at; })) good.push([points, f]);
    }
    if (words.length) good.sort((a, b) => b[0] - a[0]); const rows = []; let group = "";
    for (const [, f] of good.slice(0, 250)) {
      if (!words.length && f.group !== group) rows.push(el("div", {className: "folder", textContent: group = f.group}));
      rows.push(el("button", {className: "feature", title: words.length ? f.group : "", onclick() { insert(f); }}, el("small", {textContent: words.length ? f.group.replace("In the rules: ", "") : f.kind}), el("b", {textContent: f.name}), el("i", {textContent: f.signature.length > 90 ? f.signature.slice(0, 88) + "…)" : f.signature}), f.doc ? el("span", {textContent: f.doc}) : null));
    }
    found.replaceChildren(el("p", {className: "quiet", textContent: (around?.rules ? "For the rules, inside the game. " : "For making the game. ") + (good.length > 250 ? `The first 250 of ${good.length}: search for more.` : `${good.length} found.`)}), ...rows); found.scrollTop = 0;
  };
  const place = async () => { const at = editor.getPosition(), model = editor.getModel(); if (!model) return show(); const now = await (await send("around", {text: model.getValue(monaco.editor.EndOfLinePreference.LF), line: (at?.lineNumber || 1) - 1})).json(), other = now.rules !== around?.rules; around = now; if (other) show(); };
  const insert = async f => {
    const model = editor.getModel(); if (!model) return tell("Open a script first", true); await place(); if (f.rules !== around.rules) return tell(f.rules ? "This belongs inside the rules" : "This belongs outside the rules", true);
    const at = editor.getPosition(), before = model.getLineContent(at.lineNumber).slice(0, at.column - 1), after_dot = /[\w\])]\.\w*$/.test(before); let text = f.insert;
    if (f.owner && !after_dot) {
      const mine = around.names[f.owner] || [];
      const safe = t => t.replace(/[\\$},|]/g, "\\$&"), fits = f.owner === "Things" ? Object.keys(around.objects) : [],
        whom = mine.length ? mine : fits.map(o => `lapix.objects[${JSON.stringify(o)}]`);
      text = (whom.length > 1 ? "${1|" + whom.map(safe).join(",") + "|}" : "${1:" + safe(whom[0] || f.example || "thing") + "}") + "." + text;
    } else if (after_dot && !f.owner) text = f.insert.replace(/^.*?\.(?=\w+(\(|$))/, "");
    editor.focus(); editor.getContribution("snippetController2").insert(text, {overwriteBefore: after_dot ? before.match(/\w*$/)[0].length : 0});
  };
  box.oninput = () => { clearTimeout(wait); wait = setTimeout(show, 120); }; kinds.onchange = show; box.onkeydown = e => { if (e.key === "Escape") list_features(); if (e.key === "ArrowDown") { e.preventDefault(); found.querySelector("button")?.focus(); } };
  found.onkeydown = e => { const next = {ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling"}[e.key]; if (next) { e.preventDefault(); let to = document.activeElement[next]; while (to && to.tagName !== "BUTTON") to = to[next]; (to || box).focus(); } if (e.key === "Escape") list_features(); };
  $("left").replaceChildren(el("div", {className: "features"}, el("h2", {}, "Features", el("button", {textContent: "×", "aria-label": "Close the features", onclick: list_features})), box, kinds, found)); box.focus(); box.select(); await place(); show();
  const moved = editor.onDidChangeCursorPosition(() => { if (!box.isConnected) return moved.dispose(); clearTimeout(moved.wait); moved.wait = setTimeout(() => place().catch(() => {}), 400); });
}

// --- Completions -----------------------------------------------------------------
const kinds = monaco.languages.CompletionItemKind, kind_of = {method: kinds.Method, function: kinds.Function, property: kinds.Property, class: kinds.Class, variable: kinds.Variable, object: kinds.Value, keyword: kinds.Keyword, text: kinds.Text};
monaco.languages.registerCompletionItemProvider(python, {triggerCharacters: [".", '"', "'"], async provideCompletionItems(model, at, _, stop) {
  const word = model.getWordUntilPosition(at), range = {startLineNumber: at.lineNumber, endLineNumber: at.lineNumber, startColumn: word.startColumn, endColumn: at.column}; let found;
  try { found = await (await send("complete", {text: model.getValue(monaco.editor.EndOfLinePreference.LF), line: at.lineNumber - 1, column: at.column - 1})).json(); } catch { return {suggestions: []}; }
  if (stop.isCancellationRequested) return {suggestions: []}; const line = model.getLineContent(at.lineNumber), quote = Math.max(line.lastIndexOf('"', at.column - 2), line.lastIndexOf("'", at.column - 2)) + 2;
  return {suggestions: found.map(f => ({label: f.detail && !["object", "text"].includes(f.kind) ? {label: f.label, detail: f.kind === "class" ? "" : f.detail.length > 60 ? f.detail.slice(0, 57) + "…" : f.detail} : f.label, kind: kind_of[f.kind] ?? kinds.Variable, insertText: f.label, filterText: f.label, detail: f.detail, documentation: f.doc, sortText: (f.kind === "keyword" ? "z" : f.kind === "class" ? "m" : "a") + f.label, range: ["object", "text"].includes(f.kind) ? {...range, startColumn: quote} : range}))};
}});

// --- Playing ------------------------------------------------------------------------
let kind = "output", count = 0, playing = false, debugging = false, state = null, chosen = null, mine = false, problems = [], trace = null, state_of_events = [], watches = JSON.parse(sessionStorage.watches || "[]"), closed = false, failed = false;
const output = el("pre", {id: "output"}); output.textContent = "What the game prints and its mistakes come here.";
async function play(debug) {
  if (playing) { await send("stop").catch(problem => tell(problem.message, true)); return; }
  if (!$("game").value) return tell("No script here makes a Game()", true); if (!await save_all()) return;
  output.replaceChildren(); problems = []; failed = false; trace = null; state = null; chosen = null; state_of_events = []; for (const f of open.values()) monaco.editor.setModelMarkers(f.model, "game", []);
  try { await send("play", {script: $("game").value, debugging: debug}); playing = mine = true; debugging = debug; choose_kind("output"); poll(); } catch (problem) { tell(problem.message, true); }
}
const inside = path => [...files.scripts].find(f => path === f || path.endsWith("/" + f) && !path.includes("/lapix/lapix/"));
function read_line(line) {                               // Finds the place of a mistake in Python's own words
  const row = el("div"), place = line.match(/^\s*(?:lapix: )?File "(.+?)", line (\d+)/), here = place && inside(place[1]);
  if (here) { trace = {file: here, line: +place[2]}; const at = trace; row.append(line.slice(0, line.indexOf(place[1])), el("a", {textContent: `${place[1]}", line ${place[2]}`, onclick() { go(at.file, at.line); }}), line.slice(line.indexOf(`line ${place[2]}`) + `line ${place[2]}`.length)); }
  else { row.textContent = line || " "; if (/^\w*(Error|Exception|Interrupt|Exit)\b/.test(line)) { row.className = "bad"; if (trace && mine) {          // Not those of a game from before this page was open
    problems.push({...trace, message: line, bad: true}); const f = open.get(trace.file); if (f) mark(f.model, "game", problems.filter(p => p.file === trace.file)); else if (problems.length === 1) go(trace.file, trace.line); trace = null; } } else if (/^(lapix: .*(couldn't|can't|, line \d+:)|Traceback)/.test(line)) row.className = "bad"; }
  if (row.className === "bad" && !failed) { failed = true; heads(); }
  output.append(row); while (output.childElementCount > 2000) output.firstChild.remove();
}
async function poll() {
  let now; try { now = await ask("output", {since: count}); closed = false; } catch { if (!closed) { closed = true; $("play").disabled = $("debug").disabled = true; tell("The editor was closed. Start it again with lapix edit.", true); } return; }
  const panel = $("panel"), low = panel.scrollHeight - panel.scrollTop - panel.clientHeight < 40; if (count === 0 && now.lines.length) output.replaceChildren(); now.lines.forEach(read_line); count = now.count; if (low && now.lines.length && kind === "output") panel.scrollTop = panel.scrollHeight;
  const was = playing; playing = now.playing; debugging = now.debugging; if (was && !playing) { state = null; heads(); show(); if (now.code > 0) choose_kind("output"); }
  $("play").textContent = playing ? "Stop" : "Play"; $("play").classList.toggle("on", !playing); $("play").disabled = false; $("debug").disabled = playing;
}
const debug = async (what, ...given) => (await send("debug", {do: what, given})).json();
let looking = false;
async function look() {
  if (!debugging || looking || document.hidden) return; looking = true;
  try { const first_time = !state; state = await debug("look", watches); if (first_time) { await debug("watch_events", true); if (kind === "output") choose_kind("objects"); }
    for (const one of state.fired) { const last = state_of_events[0]; if (last && last.file === one.file && last.line === one.line && last.function === one.function) { last.times += one.times; last.tick = one.tick; } else if (one.always) { const old = state_of_events.findIndex(e => e.always && e.file === one.file && e.line === one.line && e.function === one.function); if (old >= 0) state_of_events[old] = {...one, times: one.times + state_of_events[old].times}; else state_of_events.unshift(one); } else state_of_events.unshift(one); } state_of_events.length = Math.min(state_of_events.length, 400);
    heads(); show(); } catch (problem) { if (state) { state = null; heads(); } } finally { looking = false; }
}
const act = (what, ...given) => async () => { try { await debug(what, ...given); await look(); } catch (problem) { tell(problem.message, true); } };
function choose_kind(which) { kind = which; heads(); show(true); if (which === "output") $("panel").scrollTop = $("panel").scrollHeight; }
function heads() {
  const s = state, names = {output: "Output", objects: s ? `Objects ${s.count}` : "Objects", values: "Values", events: "Functions"};
  const said = kind === "output" && failed ? [reference_button(() => copy_reference("mistake"), "The last mistake, and the code around it.")] : [];
  const made = [...Object.entries(names).map(([id, name]) => el("button", {className: "kind" + (kind === id ? " on" : ""), textContent: name, onclick() { choose_kind(id); }})), el("span", {className: "gap"}), ...said, ...(s ? [el("span", {className: "quiet", textContent: `${s.frame?.name ?? ""}   ${s.paused ? "paused" : s.fps + " FPS"}   tick ${s.tick}   ${(s.timer / 1000).toFixed(1)} s`}), s.paused ? el("button", {textContent: "Go on", className: "on", onclick: act("go")}) : el("button", {textContent: "Pause", onclick: act("pause")}), el("button", {textContent: "One tick", onclick: act("step", 1)}), el("button", {textContent: "10 ticks", onclick: act("step", 10)})] : [])], text = made.map(m => m.outerHTML).join(), box = $("heads");
  if (box.dataset.now !== text) { box.dataset.now = text; box.replaceChildren(...made); }
}
const plain = v => typeof v === "number" ? String(round(v, 3)) : Array.isArray(v) ? v.map(plain).join(", ") : v === true ? "yes" : v === false ? "no" : v ?? "";
const set = spot => async value => { try { await debug("set", spot, value); await look(); } catch (problem) { tell(problem.message, true); } };
const change = (name, spot, value) => field(name, typeof value === "boolean" ? el("input", {type: "checkbox", checked: value, "aria-label": name, onchange() { set(spot)(this.checked ? 1 : 0); }}) : text_field(plain(value), set(spot), name));
const busy = () => $("panel").contains(document.activeElement) && document.activeElement.tagName === "INPUT" && document.activeElement.type !== "checkbox";
function show(whole = false) {
  const panel = $("panel"); if (!whole && (kind === "output" || busy())) return; if (kind === "output") return panel.replaceChildren(output);
  if (!state && kind !== "events") return panel.replaceChildren(el("p", {className: "quiet", style: "padding: 0 12px", textContent: debugging ? "Waiting for the game…" : "Press Debug to see what is inside the running game."}));
  const old = [...panel.querySelectorAll("[data-scroll]")].map(e => e.scrollTop), top = panel.scrollTop; if (kind === "objects") panel.replaceChildren(objects()); else if (kind === "values") panel.replaceChildren(values()); else panel.replaceChildren(events());
  [...panel.querySelectorAll("[data-scroll]")].forEach((e, n) => e.scrollTop = old[n] || 0); panel.scrollTop = top;
}
const label = o => o.name + (state.objects.some(p => p.name === o.name && p !== o) ? "#" + o.which : ""), spot_of = o => `${o.name}#${o.which}`;
function objects() {
  const one = state.objects.find(o => o.id === chosen), rows = state.objects.map(o => el("tr", {className: o.id === chosen ? "on" : "", onclick() { chosen = o.id; show(); }, ondblclick: async () => { const places = await ask("uses", {name: o.name}); if (places.length) go(places[0].file, places[0].line); }}, ...[label(o), plain(o.place ?? [o.x, o.y, o.z]), o.speed, o.text, o.visible === false ? "hidden" : ""].map(v => el("td", {textContent: plain(v)}))));
  const table = el("table", {}, el("thead", {}, el("tr", {}, ...["Object", "Place", "Speed", "Shows", ""].map(t => el("th", {textContent: t})))), el("tbody", {}, ...rows)), detail = el("div", {"data-scroll": ""});
  if (one) { const s = spot_of(one), has = k => k in one; detail.append(el("strong", {textContent: label(one)}), " ", reference_button(() => copy_reference("running", {one, tick: state.tick}), "What this is right now, and the code that has to do with it."), ...(one.place ? [el("p", {className: "quiet", textContent: `At ${plain(one.place)} in 3D`})] : [change("x", s + ".x", one.x), change("y", s + ".y", one.y)]), ...["visible"].filter(has).map(k => change(k[0].toUpperCase() + k.slice(1), `${s}.${k}`, one[k]))); }
  else detail.append(el("p", {className: "quiet", textContent: "Click an object to see and change everything about it. Double-click goes to its code."}));
  return el("div", {className: "split"}, el("div", {"data-scroll": ""}, table), detail);
}
function values() {
  const add = el("input", {placeholder: "Player.x, or Python such as points", "aria-label": "Watch", style: "width: 100%", onkeydown(e) { if (e.key === "Enter" && this.value.trim()) { watches.push(this.value.trim()); sessionStorage.watches = JSON.stringify(watches); this.blur(); look(); } }});
  return el("div", {className: "values"}, el("div", {}, el("h2", {textContent: "Watching"}), ...(state.watched || []).map(w => el("div", {className: "field"}, el("span", {}, el("button", {textContent: "×", "aria-label": "Stop watching " + w.spot, onclick() { watches = watches.filter(o => o !== w.spot); sessionStorage.watches = JSON.stringify(watches); look(); }}), " " + w.spot), w.python || w.problem || Array.isArray(w.value) ? el("span", {className: w.problem ? "quiet" : "", style: w.problem ? "" : "color: var(--text)", textContent: w.problem || plain(w.value)}) : text_field(plain(w.value), set(w.spot), w.spot))), add));
}
function events() {
  return el("div", {}, el("table", {}, el("tbody", {}, ...state_of_events.map(e => el("tr", {onclick() { if (e.file) go(e.file, e.line); }}, ...[`tick ${e.tick}`, `${e.file}:${e.line}`, e.function + "()", e.always ? "on every tick" : e.times > 1 ? `${e.times} times` : ""].map(t => el("td", {textContent: t})))))));
}

// --- The bar ------------------------------------------------------------------------
$("save").onclick = () => save(); $("undo").onclick = () => { editor.trigger("bar", "undo"); editor.focus(); }; $("redo").onclick = () => { editor.trigger("bar", "redo"); editor.focus(); }; $("search").onclick = find; $("refer").onclick = refer; $("features").onclick = () => list_features().catch(problem => tell(problem.message, true)); $("play").onclick = () => play(false); $("debug").onclick = () => play(true);
addEventListener("keydown", e => { const k = e.key.toLowerCase(); if ((e.ctrlKey || e.metaKey) && k === "s") { e.preventDefault(); e.shiftKey ? save_all() : save(); } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && k === "f") { e.preventDefault(); if (finding && !$("left").querySelector(".features")) { finding.focus(); finding.select(); } else find(); } else if (e.key === "F5" || e.key === "F6") { e.preventDefault(); play(e.key === "F6"); } }, true);
addEventListener("beforeunload", e => { if ([...open.values()].some(dirty)) e.preventDefault(); });
addEventListener("message", e => { if (e.origin === location.origin && e.data?.goto) go(e.data.goto, e.data.line); });
$("grip").onpointerdown = e => { const from = e.clientY, high = $("panel").parentElement.clientHeight, move = m => $("middle").style.setProperty("--below", Math.max(60, Math.min(innerHeight - 220, high + from - m.clientY)) + "px"), up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); }; addEventListener("pointermove", move); addEventListener("pointerup", up); };
$("game").replaceChildren(...known.games.map(g => el("option", {value: g, textContent: g}))); if (known.games.includes(sessionStorage.game)) $("game").value = sessionStorage.game; $("game").onchange = () => sessionStorage.game = $("game").value;
heads(); show(true); await read_files(); if (first) await go(first, +words.get("line") || 0); poll();
setInterval(() => { poll(); }, 700); setInterval(look, 300); setInterval(() => look_at_disk().catch(() => {}), 1500); setInterval(() => read_files().catch(() => {}), 10000);
window.editor = {refer, list_features, monaco, editor, open, go, save, find, play, get state() { return {shown, kind, playing, debugging, state, problems, events: state_of_events}; }};      // For tests
