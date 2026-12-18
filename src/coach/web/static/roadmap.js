// Roadmap page (E4-09): current work -> roadmap goals -> guiding star, with zoom into composed nodes.
// Data: /api/curriculum (tree), /api/curriculum/path (ideas, next unit, edges), /api/curriculum/nodes/{id} (zoom).
"use strict";

const $ = (id) => document.getElementById(id);
const stage = $("stage");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const SVG = "http://www.w3.org/2000/svg";
const KIND_LABEL = { star: "Guiding star", roadmap: "Roadmap goal", step: "Step", atomic: "Unit" };
const IDEA_LABEL = { concept: "Next concept", study: "Worth studying", file: "Recently changed", task: "Open task" };
const STATUS_LABEL = { open: "Not started", doing: "In progress", done: "Done" };

let tree = null; // {star, nodes}
let path = null; // {star, ideas, steps_ahead, next_atomic, edges}
let stack = []; // node ids from the star down to the zoomed node; [] = the whole journey

// ---- theme (same key and button as the chat page) ---------------------------
function applyTheme(theme) {
  const next = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("hmh-theme", next); } catch (e) { /* private mode */ }
  const toLight = next === "dark";
  $("theme").textContent = toLight ? "☀" : "☾";
  $("theme").setAttribute("aria-label", toLight ? "Switch to light theme" : "Switch to dark theme");
}
applyTheme(document.documentElement.dataset.theme);
$("theme").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

// ---- helpers ------------------------------------------------------------------
async function api(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let msg = "That did not work. Try again.";
    try { const j = await res.json(); if (typeof j.detail === "string") msg = j.detail; } catch (e) { /* not JSON */ }
    throw new Error(msg);
  }
  return res.json();
}
const post = (url, body) => api(url, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined,
});

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  for (const k of kids) if (k != null) e.append(k);
  return e;
}
const byId = (id) => tree.nodes.find((n) => n.id === id);
const childrenOf = (id) => tree.nodes.filter((n) => n.parent_id === id).sort((a, b) => a.position - b.position);
const fileName = (p) => (p || "").split("/").pop();

function ancestors(id) {
  const chain = [];
  for (let n = byId(id); n; n = n.parent_id == null ? null : byId(n.parent_id)) chain.unshift(n.id);
  return chain;
}
function roadmapOf(id) { // the roadmap goal a node belongs to
  for (const a of ancestors(id)) if (byId(a)?.kind === "roadmap") return a;
  return null;
}
function progress(id) { // done / known children (children appear once a node has been opened)
  const kids = childrenOf(id);
  return { done: kids.filter((k) => k.status === "done").length, total: kids.length };
}

// ---- transitions ----------------------------------------------------------------
// Zoom in: the clicked card and the new header share a view-transition-name, so it morphs.
function clearFocusNames() {
  stage.querySelectorAll(".focus-head").forEach((el) => { el.style.viewTransitionName = ""; });
}

function transition(update, { from = null, back = false } = {}) {
  const run = async () => {
    clearFocusNames();
    await update();
  };
  if (!document.startViewTransition || reduceMotion) { run(); return; }
  document.documentElement.classList.toggle("zoom-back", back);
  clearFocusNames();
  if (from) from.style.viewTransitionName = "focus";
  let applied = false;
  try {
    const vt = document.startViewTransition(async () => {
      applied = true;
      if (from) from.style.viewTransitionName = "";
      await run();
    });
    vt.finished.finally(() => document.documentElement.classList.remove("zoom-back"));
    vt.ready.catch(() => {
      if (from) from.style.viewTransitionName = "";
      if (!applied) run();
    });
  } catch (e) {
    if (from) from.style.viewTransitionName = "";
    run();
  }
}

function go(nextStack, opts = {}) {
  transition(async () => {
    stack = nextStack;
    const hash = stack.length ? `#n=${stack.at(-1)}` : "#";
    if (location.hash.replace(/^#/, "") !== hash.replace(/^#/, "")) history.pushState(null, "", hash || "#");
    await render(opts.back ? stack.at(-1) ?? null : null);
  }, opts);
}

// ---- rendering --------------------------------------------------------------------
async function load() {
  [tree, path] = await Promise.all([api("/api/curriculum"), api("/api/curriculum/path")]);
}

async function render(markId = null) {
  renderCrumbs();
  if (!tree.star) return renderStarForm();
  $("star-line").textContent = `Guiding star: ${tree.star.title}`;
  if (!stack.length) renderJourney(markId);
  else await renderFocus(stack.at(-1), markId);
}

function renderCrumbs() {
  const nav = $("crumbs");
  nav.replaceChildren();
  if (!tree.star || !stack.length) return; // the header already names the star on the overview
  const items = [{ id: null, title: tree.star.title }, ...stack.slice(1).map((id) => ({ id, title: byId(id)?.title || "…" }))];
  items.forEach((it, i) => {
    if (i) nav.append(el("span", { className: "sep", textContent: "›" }));
    const b = el("button", { type: "button", textContent: it.title, title: it.title });
    if (i === items.length - 1) b.setAttribute("aria-current", "step");
    b.addEventListener("click", () => {
      if (i === items.length - 1) return;
      go(i === 0 ? [] : stack.slice(0, i + 1), { back: true });
    });
    nav.append(b);
  });
}

function renderStarForm() {
  stage.replaceChildren($("star-form-tpl").content.cloneNode(true));
  const form = stage.querySelector("form");
  form.querySelector("input").focus();
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    form.querySelector(".err").textContent = "";
    try {
      await post("/api/curriculum/star", { title: fd.get("title").trim(), why: fd.get("why").trim() });
      await load();
      transition(() => render());
    } catch (err) { form.querySelector(".err").textContent = err.message; }
  });
}

function roadmapGoals() {
  return tree?.star ? childrenOf(tree.star.id).filter((n) => n.kind === "roadmap") : [];
}

function pathComplete() {
  const goals = roadmapGoals();
  return goals.length > 0 && goals.every((g) => g.status === "done");
}

function celebrationCard() {
  return el("section", { className: "next glass celebrate", ariaLabel: "Guiding star reached" },
    el("div", { className: "check", textContent: "✓" }),
    el("div", { className: "label", textContent: "Done" }),
    el("div", { className: "t", textContent: "You reached your guiding star" }),
    el("div", { className: "why", textContent: `Nice work. Every step toward ${tree.star.title} is done.` }));
}

function burstConfetti() {
  if (reduceMotion) return;
  document.querySelector(".confetti")?.remove();
  const layer = el("div", { className: "confetti", ariaHidden: "true" });
  const colors = ["#0E79B2", "#2fb37a", "#e8c36a", "#f4f7fb", "#f08a24"];
  for (let i = 0; i < 48; i++) {
    const bit = el("i");
    bit.style.setProperty("--x", `${Math.random() * 100}vw`);
    bit.style.setProperty("--d", `${0.9 + Math.random() * 1.1}s`);
    bit.style.setProperty("--r", `${Math.random() * 360}deg`);
    bit.style.background = colors[i % colors.length];
    bit.style.animationDelay = `${Math.random() * 0.25}s`;
    layer.append(bit);
  }
  document.body.append(layer);
  setTimeout(() => layer.remove(), 2400);
}

function nextCard() {
  if (pathComplete()) return celebrationCard();
  const u = path.next_atomic;
  if (!u) return null;
  const where = (u.recent_links || [])[0];
  const actions = el("div", { className: "actions" });
  if (u.status !== "doing") actions.append(statusButton(u.id, "doing", "Start"));
  actions.append(statusButton(u.id, "done", "Done", true));
  const open = el("button", { type: "button", className: "btn small", textContent: "Show step" });
  open.addEventListener("click", (e) => go(ancestors(u.parent_id).slice(0), { from: e.currentTarget.closest(".next") }));
  actions.append(open);
  return el("section", { className: "next glass", ariaLabel: "Next up" },
    el("div", { className: "label", textContent: u.status === "doing" ? "In progress" : "Next up" }),
    el("div", { className: "t", textContent: u.title }),
    u.why ? el("div", { className: "why", textContent: u.why }) : null,
    where ? el("div", { className: "where", textContent: `Connects to ${fileName(where)}` }) : null,
    actions);
}

function renderJourney(markId) {
  const ideas = el("div", { className: "ideas enter" });
  path.ideas.slice(0, 9).forEach((idea, i) => {
    const card = el("div", { className: "idea glass", title: idea.location || idea.title },
      el("span", { className: "kind", textContent: IDEA_LABEL[idea.kind] || idea.kind }),
      el("span", { className: "t", textContent: idea.title }));
    card.dataset.idea = idea.id;
    card.style.setProperty("--i", i);
    ideas.append(card);
  });

  const goals = roadmapGoals();
  const current = goals.find((g) => g.status !== "done");
  const track = el("ol", { className: "track enter" });
  goals.forEach((g, i) => track.append(station(g, i, g === current)));
  const star = el("li", { className: `station star glass${pathComplete() ? " done" : ""}` },
    el("span", { className: "num", textContent: "★" }),
    el("span", {}, el("span", { className: "title", textContent: tree.star.title }), el("br"),
      el("span", { className: "why", textContent: tree.star.why || "Your guiding star" })),
    el("span", { className: "meta", textContent: `${goals.filter((g) => g.status === "done").length} of ${goals.length} goals done` }));
  star.style.setProperty("--i", goals.length);
  track.append(star);

  const wrap = el("div", { className: "track-wrap" }, track);
  const journey = el("div", { className: "journey" },
    el("aside", { className: "now" }, el("h2", { textContent: "Now" }),
      path.ideas.length ? ideas : el("p", { className: "mute", textContent: "Nothing recent yet. Your work and notes show up here." })),
    el("section", {}, el("h2", { className: "section-title", textContent: "Your roadmap" }), wrap));
  stage.replaceChildren(...[nextCard(), journey].filter(Boolean));

  requestAnimationFrame(() => drawRail(wrap, goals.indexOf(current)));
  if (markId) track.querySelector(`[data-node="${markId}"]`)?.scrollIntoView({ block: "nearest" });
}

function station(g, i, isCurrent) {
  const p = progress(g.id);
  const meta = el("span", { className: "meta" },
    el("b", { textContent: STATUS_LABEL[g.status] || g.status }),
    p.total ? `${p.done}/${p.total} steps` : "Open to see steps");
  const li = el("li", { className: `station glass ${g.status}${isCurrent ? " current" : ""}`, tabIndex: 0, role: "button" },
    el("span", { className: "num", textContent: g.status === "done" ? "✓" : String(i + 1) }),
    el("span", {}, el("span", { className: "title", textContent: g.title }), el("br"),
      el("span", { className: "why", textContent: g.why })),
    meta);
  li.dataset.node = g.id;
  li.style.setProperty("--i", i);
  li.setAttribute("aria-label", `${g.title}, ${STATUS_LABEL[g.status] || g.status}. Open.`);
  const open = () => go([tree.star.id, g.id], { from: li });
  li.addEventListener("click", open);
  li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
  li.addEventListener("mouseenter", () => showLinks(g.id));
  li.addEventListener("mouseleave", hideLinks);
  li.addEventListener("focus", () => showLinks(g.id));
  li.addEventListener("blur", hideLinks);
  return li;
}

// the rail through the station numbers; the solid part ends at the current goal
function drawRail(wrap, currentIndex) {
  wrap.querySelector(".track-line")?.remove();
  const box = wrap.getBoundingClientRect();
  const pts = [...wrap.querySelectorAll(".station .num")].map((n) => {
    const r = n.getBoundingClientRect();
    return [r.left - box.left + r.width / 2, r.top - box.top + r.height / 2];
  });
  if (pts.length < 2) return;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "track-line");
  const line = (to, cls) => {
    const p = document.createElementNS(SVG, "path");
    p.setAttribute("d", "M" + pts.slice(0, to + 1).map((q) => q.join(",")).join(" L"));
    p.setAttribute("class", cls);
    return p;
  };
  const rail = line(pts.length - 1, "rail");
  svg.append(rail);
  const upto = currentIndex < 0 ? pts.length - 1 : currentIndex;
  if (upto > 0) svg.append(line(upto, "progress"));
  wrap.prepend(svg);
  if (!reduceMotion) {
    for (const p of svg.querySelectorAll("path")) {
      const len = p.getTotalLength();
      p.style.strokeDasharray = `${len}`;
      p.style.strokeDashoffset = `${len}`;
      p.classList.add("draw");
    }
  }
}

// hovering a goal shows which current work feeds it
function showLinks(goalId) {
  const journey = stage.querySelector(".journey");
  if (!journey) return;
  const sources = new Set(path.edges
    .filter((e) => e.kind === "idea_to_step" && roadmapOf(Number(String(e.target).replace("node:", ""))) === goalId)
    .map((e) => e.source));
  if (!sources.size) return;
  journey.classList.add("linking");
  const target = journey.querySelector(`[data-node="${goalId}"] .num`).getBoundingClientRect();
  const box = journey.getBoundingClientRect();
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "links");
  for (const card of journey.querySelectorAll(".idea")) {
    if (!sources.has(card.dataset.idea)) continue;
    card.classList.add("lit");
    const r = card.getBoundingClientRect();
    const x1 = r.right - box.left, y1 = r.top - box.top + r.height / 2;
    const x2 = target.left - box.left, y2 = target.top - box.top + target.height / 2;
    const p = document.createElementNS(SVG, "path");
    const mid = (x1 + x2) / 2;
    p.setAttribute("d", `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`);
    svg.append(p);
  }
  journey.style.position = "relative";
  journey.append(svg);
}
function hideLinks() {
  const journey = stage.querySelector(".journey");
  if (!journey) return;
  journey.classList.remove("linking");
  journey.querySelector(".links")?.remove();
  journey.querySelectorAll(".idea.lit").forEach((c) => c.classList.remove("lit"));
}

async function renderFocus(id, markId) {
  let data;
  try { data = await api(`/api/curriculum/nodes/${id}`); }
  catch (e) { stack = []; renderJourney(); return; }
  tree = await api("/api/curriculum"); // zooming may have created the children
  renderCrumbs();
  const n = data.node;
  const head = el("section", { className: "focus-head glass" },
    el("span", { className: "kind", textContent: `${KIND_LABEL[n.kind] || n.kind} · ${STATUS_LABEL[n.status] || n.status}` }),
    el("h1", { textContent: n.title }),
    n.why ? el("p", { className: "why", textContent: n.why }) : null);
  head.style.viewTransitionName = "focus";

  const list = el("ul", { className: "children enter" });
  data.children.forEach((c, i) => {
    const kids = progress(c.id);
    const foot = el("div", { className: "foot" }, el("span", { className: `status ${c.status}`, textContent: STATUS_LABEL[c.status] || c.status }));
    if (c.atomic) {
      if (c.status !== "doing" && c.status !== "done") foot.append(statusButton(c.id, "doing", "Start"));
      if (c.status !== "done") foot.append(statusButton(c.id, "done", "Done", true));
      else foot.append(statusButton(c.id, "open", "Reopen"));
      if (c.recent_links?.length) foot.append(el("span", { className: "mute", textContent: `· ${fileName(c.recent_links[0])}` }));
    } else {
      foot.append(el("span", { className: "mute", textContent: kids.total ? `${kids.done}/${kids.total} done · open →` : "Open →" }));
    }
    const li = el("li", { className: `child glass ${c.status}${c.atomic ? "" : " zoomable"}` },
      el("span", { className: "t", textContent: c.title }),
      c.why ? el("span", { className: "why", textContent: c.why }) : null, foot);
    li.dataset.node = c.id;
    li.style.setProperty("--i", i);
    if (!c.atomic) {
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      const open = (e) => { if (e.target.closest("button")) return; go([...stack, c.id], { from: li }); };
      li.addEventListener("click", open);
      li.addEventListener("keydown", (e) => { if (e.key === "Enter") open(e); });
    }
    list.append(li);
  });
  const hint = el("p", { className: "hint", textContent: data.atomic
    ? "This is one small unit: start it, finish it, done."
    : "Each card is smaller than the one above. Keep opening until you reach a unit you can do in one sitting. Esc goes back." });
  stage.replaceChildren(head, list, hint);
  if (markId) list.querySelector(`[data-node="${markId}"]`)?.focus();
}

function statusButton(id, status, label, primary = false) {
  const b = el("button", { type: "button", className: `btn small${primary ? " primary" : ""}`, textContent: label });
  b.addEventListener("click", async (e) => {
    e.stopPropagation();
    b.disabled = true;
    try {
      const finishing = status === "done" && !pathComplete();
      await post(`/api/curriculum/nodes/${id}/status/${status}`);
      await load();
      if (status === "done" && pathComplete()) {
        stack = [];
        if (location.hash && location.hash !== "#") history.replaceState(null, "", "#");
      }
      await render(status === "done" && path.next_atomic ? path.next_atomic.id : id);
      if (finishing && pathComplete()) burstConfetti();
    } catch (err) { b.disabled = false; b.textContent = "Try again"; }
  });
  return b;
}

// ---- navigation ------------------------------------------------------------------
function stackFromHash() {
  const m = location.hash.match(/n=(\d+)/);
  if (!m || !tree?.star) return [];
  const id = Number(m[1]);
  return byId(id) ? ancestors(id) : [];
}
window.addEventListener("popstate", () => {
  const next = stackFromHash();
  const back = next.length < stack.length;
  const from = stack.at(-1);
  transition(async () => { stack = next; await render(back ? from : null); }, { back });
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && stack.length) go(stack.length > 2 ? stack.slice(0, -1) : [], { back: true });
});
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (!stack.length && tree?.star) render(); }, 150);
});

(async () => {
  try {
    await load();
    stack = stackFromHash();
    await render();
  } catch (e) {
    stage.replaceChildren(el("p", { className: "err", textContent: "Could not load the roadmap. Is the server running?" }));
  }
})();
