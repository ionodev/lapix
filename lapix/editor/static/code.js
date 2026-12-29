// The Code page: Monaco for the text.
import {$, ask, copy_reference, el, field, file as first, open_file, reference_button, round, send, tell, text as text_field, words} from "/static/common.js";

const known = await ask("games");
if (!known.monaco) {
  $("code").replaceChildren(el("div", {className: "missing"}, el("button", {className: "on", textContent: "Download Monaco (15 MB)", async onclick() { this.disabled = true; try { await send("fetch", {what: "monaco"}); location.reload(); } catch (problem) { this.disabled = false; tell(problem.message, true); } }})));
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
const open = new Map(); let shown = "", problems = [];                // file: {model, view, saved (its version when saved), changed (what the disk was like), asked}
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
    el("h2", {textContent: "Levels"}), el("div", {className: "list"}, ...files.frames.map(f => el("div", {className: "row"}, el("button", {textContent: f.split("/").at(-1), title: f, onclick() { open_file(f); }}))))); side.scrollTop = top;
}
async function new_file() {
  let name = prompt("The new file:", "rules.py"); if (!name) return; name = name.trim(); if (!/\.\w+$/.test(name)) name += ".py";
  try { const made = await (await send("save_text", {file: name, text: "", changed: ""})).json(); if (made.conflict) return tell(`${name} is there already`, true); await read_files(); go(name); } catch (problem) { tell(problem.message, true); }
}
function find() {
  $("left").parentElement.classList.remove("listing"); if (finding && !$("left").querySelector(".features")) { finding = null; return left(); }
  const picked = editor.getModel() ? editor.getModel().getValueInRange(editor.getSelection()) : "", found = el("div", {className: "find"}), box = el("input", {type: "search", value: picked.includes("\n") ? "" : picked, "aria-label": "Search in all scripts", style: "width: 100%"}); let wait; finding = box;
  const run = async () => { if (!box.value) return found.replaceChildren(); const got = await ask("search", {words: box.value}); found.replaceChildren(el("p", {className: "quiet", textContent: got.length ? `${got.length} place${got.length === 1 ? "" : "s"}` : "0 places"}), ...got.map(g => el("a", {title: g.text, onclick() { go(g.file, g.line, g.column); }}, el("span", {className: "quiet", textContent: `${g.file}:${g.line} `}), g.text))); };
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
  const box = el("input", {type: "search", value: last_words.text, "aria-label": "Search in the features", style: "width: 100%"}), found = el("div", {className: "found"}), kinds = el("select", {"aria-label": "Kind"}, ...[["", "Everything"], ["function", "What the rules can do"], ["value", "What they can look at and change"], ["making", "Making the game"]].map(([value, textContent]) => el("option", {value, textContent})));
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
    found.replaceChildren(el("p", {className: "quiet", textContent: (good.length > 250 ? `250 of ${good.length}` : `${good.length}`)}), ...rows); found.scrollTop = 0;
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

// --- The bar ------------------------------------------------------------------------
$("save").onclick = () => save(); $("undo").onclick = () => { editor.trigger("bar", "undo"); editor.focus(); }; $("redo").onclick = () => { editor.trigger("bar", "redo"); editor.focus(); }; $("search").onclick = find; $("refer").onclick = refer; $("features").onclick = () => list_features().catch(problem => tell(problem.message, true));
addEventListener("keydown", e => { const k = e.key.toLowerCase(); if ((e.ctrlKey || e.metaKey) && k === "s") { e.preventDefault(); e.shiftKey ? save_all() : save(); } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && k === "f") { e.preventDefault(); if (finding && !$("left").querySelector(".features")) { finding.focus(); finding.select(); } else find(); } }, true);
addEventListener("beforeunload", e => { if ([...open.values()].some(dirty)) e.preventDefault(); });
await read_files(); if (first) await go(first, +words.get("line") || 0);
 setInterval(() => look_at_disk().catch(() => {}), 1500); setInterval(() => read_files().catch(() => {}), 10000);
window.page = {go, save_all, dirty: () => [...open.values()].some(dirty), marks(found) { problems = found; for (const [name, f] of open) mark(f.model, "game", problems.filter(p => p.file === name)); }}; parent.shell?.marked();
window.editor = {refer, list_features, monaco, editor, open, go, save, find, get state() { return {shown, problems}; }};      // For tests
