// Fetches the game, starts Python and then the engine
const build = new URL(import.meta.url).search;
const engine = await import("./lapix.js" + build);

const words = document.getElementById("words");
// Models are packed, which makes them five times smaller. See PACKED in lapix/build.py
const packed = (name) => /\.(ply|solid|b3d)$/i.test(name);
const fetched = async (name) => {
	const answer = await fetch((packed(name) ? name + ".gz" : name).split("/").map(encodeURIComponent).join("/") + build);
	if (!answer.ok) throw new Error(name + ": " + answer.status);
	if (!packed(name)) return new Uint8Array(await answer.arrayBuffer());
	// Some servers say that the file is packed, and then the browser has unpacked it already
	const data = new Uint8Array(await answer.arrayBuffer());
	if (data[0] !== 0x1f || data[1] !== 0x8b) return data;
	return new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
};

// A file for the player, such as a bug report. It stays on this computer
globalThis.lapixDownload = (name, data) => {
	const link = document.createElement("a");
	link.href = URL.createObjectURL(new Blob([data.slice()]));
	link.download = name;
	link.click();
	setTimeout(() => URL.revokeObjectURL(link.href), 60000);
};

// Bug reports wait here until the player wants all of them as one file. The browser stores them too, so that they are still there after loading
// the page again. Given ones stay until the next report, in case the download was lost
async function reportsOf(game) {
	let kept = [], last = 0, store = null;
	const done = (asked) => new Promise((yes, no) => { asked.onsuccess = () => yes(asked.result); asked.onerror = () => no(asked.error); });
	try {
		const asked = indexedDB.open("lapix reports: " + game, 1);
		asked.onupgradeneeded = () => asked.result.createObjectStore("reports", { keyPath: "id" });
		const base = await done(asked);
		store = () => base.transaction("reports", "readwrite").objectStore("reports");
		kept = (await done(store().getAll())).sort((a, b) => a.number - b.number || a.id.localeCompare(b.id));
		last = kept.at(-1)?.number ?? 0;
	} catch (problem) { console.warn("Bug reports are lost when this page is closed: " + problem); }
	const write = (order) => { try { if (store) order(store()).onerror = (e) => console.warn("A bug report isn't stored: " + e.target.error); } catch (problem) { console.warn("A bug report isn't stored: " + problem); } };
	return globalThis.lapixReports = {
		next: () => String(last + 1).padStart(3, "0"),
		waiting: () => kept.filter((one) => !one.given).length,
		add(name, text, picture) {
			for (const one of kept.filter((one) => one.given)) write((s) => s.delete(one.id));
			// Two pages with the same game may use the same number
			const one = { id: name + " " + Date.now() + " " + Math.random(), number: ++last, name, text: text.slice(), picture: picture.slice(), given: false };
			kept = [...kept.filter((one) => !one.given), one];
			write((s) => s.put(one));
		},
		all() {
			const names = new Set();
			return kept.filter((one) => !one.given).flatMap(({ name, text, picture }) => {
				let own = name;
				for (let n = 2; names.has(own); n++) own = name + "-" + n;
				names.add(own);
				return [[own + ".txt", text], [own + ".png", picture]];
			});
		},
		given() { for (const one of kept) if (!one.given) { one.given = true; write((s) => s.put(one)); } },
	};
}

// The browser keeps its own keys: reloading, its tools and zooming. The game takes all others
addEventListener("keydown", (key) => {
	if (/^F(5|12)$/.test(key.key) || (key.ctrlKey || key.metaKey) && /^[r0+-]$/i.test(key.key)) key.stopImmediatePropagation();
}, true);

// A browser can hold sounds back, before the player did something or later on. Every key and click asks for them again
if (globalThis.AudioContext) {
	const made = new Set();
	globalThis.AudioContext = class extends AudioContext { constructor(...how) { super(...how); made.add(this); } };
	const wake = () => { for (const one of made) if (one.state === "closed") made.delete(one); else if (one.state !== "running") one.resume().catch(() => {}); };
	for (const what of ["keydown", "keyup", "pointerdown", "pointerup", "touchend"]) addEventListener(what, wake, true);
}

// Everything that the rules read has to be there at once: a browser can't wait for a file in the middle of a tick
const files = new Map();
async function fetchAll(names) {
	let done = 0;
	const waiting = names.filter((name) => !files.has(name));
	const all = waiting.length;
	await Promise.all(Array.from({ length: 12 }, async () => {
		for (let name = waiting.pop(); name !== undefined; name = waiting.pop()) {
			files.set(name, await fetched(name));
			words.textContent = "Loading " + Math.round(100 * ++done / all) + " %";
		}
	}));
}

const BEFORE = `
def _pack(value):
    if isinstance(value, str):
        return "n" if value == "\\0" else "s" + value.replace("\\x1e", "").replace("\\0", "")
    if isinstance(value, int):
        return "i%d" % value
    return "f%r" % value if isinstance(value, float) else "n"

def _unpack(text):
    return {"i": int, "f": float, "s": str}.get(text[:1], lambda _: "\\0")(text[1:])

def _access(*args):
    return _unpack(_web_access("\\x1e".join(map(_pack, args))))

def _host(iid, kind, name):
    if kind == 3:
        _web_problem(trace_text(iid))
`;

async function python(code) {
	const { loadPyodide } = await import("./python/pyodide.mjs");
	const py = await loadPyodide();
	const names = py.globals.get("dict")();
	names.set("__name__", "_lapix_rules");
	names.set("_web_access", engine.access);
	names.set("_web_moves", (orders) => {
		const seen = orders.getBuffer("f64");
		try { engine.moves(seen.data); } finally { seen.release(); }
	});
	names.set("_web_problem", (text) => console.error(text));
	names.set("_web_read", (path) => {
		const data = files.get(path.replace(/^\/+/, ""));
		if (!data) throw new Error("there is no file " + path);
		return data;
	});
	names.set("_web_write", (path, data) => {
		const seen = data.getBuffer("u8");
		try { engine.keep(path, seen.data.slice()); } finally { seen.release(); }
	});
	py.runPython(BEFORE, { globals: names, filename: "<web>" });
	py.runPython(engine.library(), { globals: names, filename: "<lapix>" });
	const dispatch = names.get("_dispatch");
	const iid = dispatch("new");
	dispatch("start", iid, code);
	globalThis.askPython = (text) => dispatch("debug_ask", iid, text);      // For tests
	return globalThis.tickPython = () => dispatch("tick", iid);
}

try {
	await engine.default({ module_or_path: new URL("lapix_bg.wasm" + build, import.meta.url) });
	const game = await fetched("game.json");
	const project = JSON.parse(new TextDecoder().decode(game));
	document.title = project.name;
	if (project.reporter) await reportsOf(project.name);
	await fetchAll([...new Set([...engine.needs(game), ...(project.files || [])])]);
	const bag = new engine.Bag();
	const pictures = (project.files || []).filter((name) => /\.(png|tga)$/i.test(name));      // The rules choose some of them later
	const model = (name) => /\.(ply|b3d)$/i.test(name);
	for (const name of new Set([...engine.needs(game), ...pictures])) if (!model(name)) bag.put(name, files.get(name));
	// The engine takes the models one by one and gives them to the graphics card. Large ones are needed only once
	globalThis.lapixModel = (name) => {
		const data = files.get(name);
		if (/\.ply$/i.test(name) && data?.length > 300000) files.delete(name);      // Small ones stay, for what the mouse points at. A large one is there once
		return data;
	};
	engine.prepare(game, bag);
	let tick;
	if (project.rules) {
		words.textContent = "Starting Python";
		tick = await python(new TextDecoder().decode(files.get(project.rules)));
	}
	engine.start(tick);
	globalThis.askTimes = engine.times;      // For tests: how long the rules, the world and drawing took since the last time
	words.remove();
	document.getElementById("game").focus();
} catch (problem) {
	words.textContent = "The game can't start.\n" + problem;
	throw problem;
}
