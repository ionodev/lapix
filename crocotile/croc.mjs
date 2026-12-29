// Runs JavaScript inside a Crocotile 3D that was started with --remote-debugging-port=9333.
//   node croc.mjs file.js        node croc.mjs -e "expression"
import fs from "node:fs";
const port = process.env.CROC_PORT || 9333;
const pages = await (await fetch(`http://localhost:${port}/json`)).json();
const page = pages.find((p) => p.type === "page" && p.url.includes(process.env.CROC_PAGE || "index.html"));
if (!page) { console.error("Crocotile 3D has no open window"); process.exit(1); }
const code = process.argv[2] === "-e" ? process.argv[3] : fs.readFileSync(process.argv[2], "utf8");
const socket = new WebSocket(page.webSocketDebuggerUrl);
socket.onopen = () => socket.send(JSON.stringify({ id: 1, method: "Runtime.evaluate",
  params: { expression: code, awaitPromise: true, returnByValue: true, replMode: true, allowUnsafeEvalBlockedByCSP: true } }));
socket.onmessage = (message) => {
  const answer = JSON.parse(message.data);
  if (answer.id !== 1) return;
  const { result, exceptionDetails } = answer.result ?? {};
  if (exceptionDetails) { console.error(exceptionDetails.exception?.description ?? exceptionDetails.text); process.exitCode = 1; }
  else if (result?.value !== undefined) console.log(typeof result.value === "string" ? result.value : JSON.stringify(result.value, null, 1));
  else console.log(result?.description ?? "undefined", answer.error ?? "");
  socket.close();
};
