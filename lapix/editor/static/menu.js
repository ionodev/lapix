// Menus that open with a click: [{label, act, off}, {label, items: [...]}, null for a line]
import {el} from "/static/common.js";
let open = null;
export function close_menu() { open?.remove(); open = null; removeEventListener("pointerdown", outside, true); }
const outside = e => { if (!open?.contains(e.target)) close_menu(); };
function box_of(items) {
  const box = el("div", {className: "menu", role: "menu"});
  for (const item of items) {
    if (!item) { box.append(el("hr")); continue; }
    const sub = item.items && box_of(item.items), show = () => { for (const other of box.querySelectorAll(":scope > .entry > .menu")) other.hidden = other !== sub; if (sub) { sub.hidden = false; fit(sub, true); } };
    const one = el("button", {type: "button", role: "menuitem", textContent: item.label, disabled: !!item.off, onclick(e) { e.stopPropagation(); if (sub) return show(), sub.querySelector("button")?.focus(); close_menu(); item.act(); }});
    const entry = el("div", {className: "entry" + (sub ? " more" : ""), onpointerenter: show}, one); if (sub) { sub.hidden = true; entry.append(sub); } box.append(entry);
  }
  box.onkeydown = e => {
    const all = [...box.querySelectorAll(":scope > .entry > button:not(:disabled)")], at = all.indexOf(document.activeElement); if (at < 0) return;
    if (e.key === "ArrowDown") all[(at + 1) % all.length].focus(); else if (e.key === "ArrowUp") all.at(at - 1).focus(); else if (e.key === "ArrowRight" && all[at].nextSibling) all[at].click();
    else if (e.key === "ArrowLeft" && box.parentElement.classList.contains("entry")) { box.hidden = true; box.previousSibling.focus(); } else if (e.key === "Escape") close_menu(); else return;
    e.preventDefault(); e.stopPropagation();
  };
  return box;
}
function fit(box, sub) {                                  // Inside the window: to the other side, or higher
  box.style.top = box.style.left = box.style.right = ""; if (sub) { if (box.getBoundingClientRect().right > innerWidth) { box.style.left = "auto"; box.style.right = "100%"; } const under = box.getBoundingClientRect().bottom - innerHeight; if (under > 0) box.style.top = `${-under - 6}px`; }
}
export function menu(e, items) {
  e.preventDefault(); e.stopPropagation(); close_menu(); open = box_of(items); (e.target?.closest?.("dialog") ?? document.activeElement?.closest?.("dialog[open]") ?? [...document.querySelectorAll("dialog[open]")].at(-1) ?? document.body).append(open);
  const {width, height} = open.getBoundingClientRect(); open.style.left = `${Math.max(4, Math.min(e.clientX, innerWidth - width - 6))}px`; open.style.top = `${Math.max(4, Math.min(e.clientY, innerHeight - height - 6))}px`;
  addEventListener("pointerdown", outside, true); open.querySelector("button:not(:disabled)")?.focus();
}
