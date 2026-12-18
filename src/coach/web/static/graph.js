// The learning graph page. Vanilla JS, no build step.
// Data comes from /api/graph; /api/graph/events tells us when to reload.
"use strict";

// Orbs blend from the canvas colour (weak) to the text colour (strong); both come from theme.css,
// so light and dark mode just work.
const PALETTE = { bg: [0x19, 0x19, 0x23], paper: [0xfb, 0xfe, 0xf9] };
function readPalette() {
  const css = getComputedStyle(document.documentElement);
  const hex = (v) => { const h = v.trim().replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); };
  const bg = hex(css.getPropertyValue("--bg")), fg = hex(css.getPropertyValue("--fg"));
  if (bg.some(Number.isNaN) || fg.some(Number.isNaN)) return;
  PALETTE.bg = bg.map((b, i) => Math.round(b + (fg[i] - b) * 0.06)); // the canvas tile colour
  PALETTE.paper = fg;
}
readPalette();
document.addEventListener("themechange", () => { readPalette(); draw(); });
const ORB_MIN_R = 9, ORB_MAX_R = 30;
const SVG_NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

const state = {
  topics: new Map(), // id -> topic
  links: [],         // [a, b]
  selected: null,
  unseenNew: new Set(),
  view: { x: 0, y: 0, k: 1 },
  fitted: false,
};

// ---- api ------------------------------------------------------------------

async function api(path, { method = "GET", body } = {}) {
  const opts = { method, headers: {} };
  if (method !== "GET") opts.headers["X-Coach"] = "1";
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work. Check the input and try again.");
  return data;
}

// ---- colours & sizes ------------------------------------------------------

function mix(t) { // 0 = background, 1 = paper
  t = Math.max(0, Math.min(1, t));
  const c = PALETTE.bg.map((b, i) => Math.round(b + (PALETTE.paper[i] - b) * t));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}
const radius = (level) => ORB_MIN_R + (ORB_MAX_R - ORB_MIN_R) * Math.max(0, Math.min(1, level));

// ---- force layout (same idea as before: push apart, links pull, drift to centre) ----

const layout = {
  pos: new Map(), vel: new Map(), pinned: new Set(), heat: 1,
  linkLength: 80, repulsion: 14000, gravity: 0.006,

  sync(topics, links) {
    const added = [];
    for (const id of [...this.pos.keys()]) if (!topics.has(id)) { this.pos.delete(id); this.vel.delete(id); }
    for (const id of topics.keys()) {
      if (!this.pos.has(id)) { this.pos.set(id, this.spawn(id, links)); this.vel.set(id, [0, 0]); added.push(id); }
    }
    if (added.length) this.heat = Math.max(this.heat, 1);
    return added;
  },

  spawn(id, links) {
    const rnd = seeded(id); // same topic -> same start, so the layout is stable between launches
    const anchors = links.filter(([a, b]) => a === id || b === id)
      .map(([a, b]) => this.pos.get(a === id ? b : a)).filter(Boolean);
    if (anchors.length) {
      const ax = anchors.reduce((s, p) => s + p[0], 0) / anchors.length;
      const ay = anchors.reduce((s, p) => s + p[1], 0) / anchors.length;
      const ang = rnd() * Math.PI * 2;
      return [ax + Math.cos(ang) * this.linkLength * 0.6, ay + Math.sin(ang) * this.linkLength * 0.6];
    }
    const spread = 80 + 40 * Math.sqrt(this.pos.size + 1);
    return [(rnd() * 2 - 1) * spread, (rnd() * 2 - 1) * spread];
  },

  step() {
    if (this.heat < 0.005 || !this.pos.size) { this.heat = 0; return false; }
    const ids = [...this.pos.keys()];
    const force = new Map(ids.map((id) => [id, [0, 0]]));
    for (let i = 0; i < ids.length; i++) {
      const a = ids[i], pa = this.pos.get(a), ra = radius(state.topics.get(a)?.level ?? 0);
      for (let j = i + 1; j < ids.length; j++) {
        const b = ids[j], pb = this.pos.get(b);
        let dx = pa[0] - pb[0], dy = pa[1] - pb[1], d2 = dx * dx + dy * dy;
        if (d2 < 1e-4) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
        const d = Math.sqrt(d2);
        const gap = ra + radius(state.topics.get(b)?.level ?? 0) + 40;
        const f = this.repulsion / d2 + Math.max(0, gap - d) * 0.5;
        const fa = force.get(a), fb = force.get(b);
        fa[0] += dx / d * f; fa[1] += dy / d * f; fb[0] -= dx / d * f; fb[1] -= dy / d * f;
      }
    }
    for (const [a, b] of state.links) {
      const pa = this.pos.get(a), pb = this.pos.get(b);
      if (!pa || !pb) continue;
      const dx = pb[0] - pa[0], dy = pb[1] - pa[1], d = Math.hypot(dx, dy) || 1;
      const f = (d - this.linkLength) * 0.04;
      const fa = force.get(a), fb = force.get(b);
      fa[0] += dx / d * f; fa[1] += dy / d * f; fb[0] -= dx / d * f; fb[1] -= dy / d * f;
    }
    const limit = 30 * this.heat + 0.5;
    for (const id of ids) {
      const v = this.vel.get(id), p = this.pos.get(id);
      if (this.pinned.has(id)) { v[0] = v[1] = 0; continue; }
      const f = force.get(id);
      v[0] = (v[0] + f[0] - p[0] * this.gravity) * 0.6;
      v[1] = (v[1] + f[1] - p[1] * this.gravity) * 0.6;
      const speed = Math.hypot(v[0], v[1]);
      if (speed > limit) { v[0] *= limit / speed; v[1] *= limit / speed; }
      p[0] += v[0]; p[1] += v[1];
    }
    this.heat *= 0.985;
    return true;
  },

  settle(max = 400) { for (let i = 0; i < max && this.step(); i++); },
};

function seeded(n) { // small deterministic PRNG (mulberry32)
  let s = (n * 2654435761) >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

let ticking = false;
function animate() {
  if (ticking) return;
  ticking = true;
  const frame = () => {
    const moving = layout.step();
    drawPositions();
    if (moving || drag) requestAnimationFrame(frame); else ticking = false;
  };
  requestAnimationFrame(frame);
}

// ---- drawing --------------------------------------------------------------

const svg = $("svg"), world = $("world"), edgesG = $("edges"), orbsG = $("orbs");
const orbEls = new Map(), edgeEls = new Map();

function el(name, attrs = {}) {
  const e = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}

function draw() {
  // orbs
  for (const [id, g] of orbEls) if (!state.topics.has(id)) { g.remove(); orbEls.delete(id); }
  for (const t of state.topics.values()) {
    let g = orbEls.get(t.id);
    if (!g) {
      g = el("g", { class: "orb", tabindex: "0", role: "button" });
      g.dataset.id = t.id;
      g.append(el("circle", { class: "ring" }), el("circle", { class: "body" }), el("text"), el("title"));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") select(t.id); });
      orbsG.append(g);
      orbEls.set(t.id, g);
    }
    const r = radius(t.level), strong = t.level >= 0.5;
    const [ring, body, text, title] = g.children;
    body.setAttribute("r", r);
    body.setAttribute("fill", mix(0.12 + 0.88 * t.level));
    body.setAttribute("stroke", mix(0.35 + 0.65 * t.level));
    body.setAttribute("stroke-width", 1 + 1.2 * t.level);
    const isSel = t.id === state.selected, isNew = state.unseenNew.has(t.id);
    ring.setAttribute("r", r + 5);
    ring.style.display = isSel || isNew ? "" : "none";
    ring.classList.toggle("new", isNew && !isSel);
    text.textContent = t.name.length > 28 ? t.name.slice(0, 27) + "…" : t.name;
    text.setAttribute("y", r + 6);
    drawPositions.lastScale = null; // re-apply label size on the next draw
    text.dataset.size = 12 + 3 * t.level;
    const n = t.session_count;
    title.textContent = `${t.name}\n${t.status} · ${n} session${n === 1 ? "" : "s"}`;
    g.setAttribute("aria-label", `${t.name}, ${t.status}`);
    g.classList.toggle("strong", strong);
    g.classList.toggle("selected", isSel);
  }
  // edges
  const keys = new Set(state.links.map(([a, b]) => `${a}-${b}`));
  for (const [k, line] of edgeEls) if (!keys.has(k)) { line.remove(); edgeEls.delete(k); }
  for (const [a, b] of state.links) {
    const k = `${a}-${b}`;
    let line = edgeEls.get(k);
    if (!line) { line = el("line", { class: "edge" }); edgesG.append(line); edgeEls.set(k, line); }
    line.classList.toggle("active", state.selected === a || state.selected === b);
  }
  drawPositions();
}

function drawPositions() {
  for (const [id, g] of orbEls) {
    const p = layout.pos.get(id);
    if (p) g.setAttribute("transform", `translate(${p[0].toFixed(1)},${p[1].toFixed(1)})`);
  }
  for (const [k, line] of edgeEls) {
    const [a, b] = k.split("-").map(Number), pa = layout.pos.get(a), pb = layout.pos.get(b);
    if (!pa || !pb) continue;
    line.setAttribute("x1", pa[0]); line.setAttribute("y1", pa[1]);
    line.setAttribute("x2", pb[0]); line.setAttribute("y2", pb[1]);
  }
  const v = state.view;
  world.setAttribute("transform", `translate(${v.x},${v.y}) scale(${v.k})`);
  // labels never shrink below their normal on-screen size when zoomed out
  const textScale = 1 / Math.min(1, v.k);
  if (textScale !== drawPositions.lastScale) {
    drawPositions.lastScale = textScale;
    for (const g of orbEls.values()) {
      const text = g.children[2];
      text.style.fontSize = `${Number(text.dataset.size) * textScale}px`;
    }
  }
}

function fit() {
  const box = svg.getBoundingClientRect();
  if (!layout.pos.size || !box.width) { state.view = { x: box.width / 2, y: box.height / 2, k: 1 }; drawPositions(); return; }
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [id, p] of layout.pos) {
    const r = radius(state.topics.get(id)?.level ?? 0) + 70;
    x0 = Math.min(x0, p[0] - r); x1 = Math.max(x1, p[0] + r);
    y0 = Math.min(y0, p[1] - r); y1 = Math.max(y1, p[1] + r + 20);
  }
  const k = Math.min(1.3, box.width / (x1 - x0), box.height / (y1 - y0));
  state.view = { k, x: box.width / 2 - k * (x0 + x1) / 2, y: box.height / 2 - k * (y0 + y1) / 2 };
  drawPositions();
}

function centerOn(id) {
  const p = layout.pos.get(id), box = svg.getBoundingClientRect();
  if (!p) return;
  state.view.x = box.width / 2 - p[0] * state.view.k;
  state.view.y = box.height / 2 - p[1] * state.view.k;
  drawPositions();
}

// ---- loading --------------------------------------------------------------

async function load({ markNewFromOutside = false } = {}) {
  const g = await api("/api/graph");
  const before = new Set(state.topics.keys());
  state.topics = new Map(g.topics.map((t) => [t.id, t]));
  state.links = g.links;
  if (markNewFromOutside && before.size) for (const id of state.topics.keys()) if (!before.has(id)) state.unseenNew.add(id);
  for (const id of [...state.unseenNew]) if (!state.topics.has(id)) state.unseenNew.delete(id);
  if (state.selected !== null && !state.topics.has(state.selected)) state.selected = null;
  const added = layout.sync(state.topics, state.links);
  const n = state.topics.size;
  $("count").textContent = `${n} topic${n === 1 ? "" : "s"}`;
  $("empty").hidden = n > 0;
  if (!state.fitted && n) { layout.settle(); state.fitted = true; draw(); fit(); }
  else { draw(); if (added.length) animate(); }
  await fillPanel();
}

// ---- panel ----------------------------------------------------------------

function ago(iso) {
  if (iso == null) return "never";
  const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  const d = Math.floor(s / 86400);
  return d === 1 ? "yesterday" : `${d} days ago`;
}

let noteLoadedFor = null;

async function loadSuggestions() {
  let items = [];
  try { items = await api("/api/graph/suggestions?limit=3"); } catch { return; }
  const ul = $("suggestions");
  ul.replaceChildren();
  for (const s of items) {
    const li = document.createElement("li");
    li.className = "tile";
    li.tabIndex = 0;
    li.append(strengthRing(s.level),
      Object.assign(document.createElement("span"), { className: "name", textContent: s.name }),
      Object.assign(document.createElement("span"), { className: "status", textContent: `${s.status} · strength ${Math.round(s.level * 100)}%` }),
      Object.assign(document.createElement("span"), { className: "why", textContent: s.reason }));
    li.addEventListener("click", () => select(s.topic_id, true));
    li.addEventListener("keydown", (e) => { if (e.key === "Enter") select(s.topic_id, true); });
    ul.append(li);
  }
  if (!items.length) ul.append(Object.assign(document.createElement("li"), { className: "muted", textContent: "Add a few topics and log some study to get suggestions." }));
}

async function fillPanel() {
  const id = state.selected;
  $("help").hidden = id !== null;
  $("detail").hidden = id === null;
  if (id === null) { loadSuggestions(); return; }
  let d;
  try { d = await api(`/api/graph/topics/${id}`); } catch { return; }
  if (state.selected !== id) return;
  const t = d.topic, n = t.session_count;
  $("d-ring").replaceChildren(strengthRing(t.level, 46));
  $("d-name").textContent = t.name;
  $("d-status").replaceChildren(Object.assign(document.createElement("b"), { textContent: t.status }),
    ` · strength ${Math.round(t.level * 100)}%`);
  const origin = t.source === "chat" ? "Added by the coach" : "Added by you";
  $("d-meta").textContent = `${n} session${n === 1 ? "" : "s"}, last ${ago(t.last_at)}. ${origin} ${ago(t.created_at)}.`;
  if (noteLoadedFor !== id || document.activeElement !== $("d-note")) { $("d-note").value = t.note; noteLoadedFor = id; }

  const links = $("d-links");
  links.replaceChildren();
  for (const nb of d.neighbors) {
    const li = document.createElement("li");
    li.className = "chip";
    li.tabIndex = 0;
    li.title = `${nb.status} · strength ${Math.round(nb.level * 100)}%`;
    const dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = mix(0.12 + 0.88 * nb.level);
    li.append(dot, nb.name, Object.assign(document.createElement("small"), { textContent: nb.status }));
    li.addEventListener("click", () => select(nb.id, true));
    li.addEventListener("keydown", (e) => { if (e.key === "Enter") select(nb.id, true); });
    links.append(li);
  }
  if (!d.neighbors.length) links.append(Object.assign(document.createElement("li"), { className: "muted", textContent: "No links yet" }));

  const linked = new Set([id, ...d.neighbors.map((x) => x.id)]);
  const sel = $("link-select");
  sel.replaceChildren();
  [...state.topics.values()].filter((x) => !linked.has(x.id))
    .sort((a, b) => a.name.localeCompare(b.name))
    .forEach((x) => sel.append(new Option(x.name, x.id)));
  sel.disabled = $("link-btn").disabled = sel.options.length === 0;

  const sessions = $("d-sessions");
  sessions.replaceChildren();
  for (const s of d.sessions) {
    const li = document.createElement("li");
    const kind = s.weight >= 2 ? "long session" : s.weight >= 1 ? "session" : "short mention";
    const when = new Date(s.at).toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
    li.textContent = `${when} · ${kind}${s.source === "chat" ? " (coach)" : ""}`;
    if (s.note) li.append(Object.assign(document.createElement("small"), { textContent: s.note }));
    sessions.append(li);
  }
  if (!d.sessions.length) sessions.append(Object.assign(document.createElement("li"), { className: "muted", textContent: "None yet" }));
}

function select(id, center = false) {
  state.selected = id;
  if (id !== null) state.unseenNew.delete(id);
  $("d-error").textContent = "";
  $("note-msg").textContent = "";
  noteLoadedFor = null;
  draw();
  if (center && id !== null) centerOn(id);
  fillPanel();
}

// ---- input ----------------------------------------------------------------

let drag = null; // { id } or { pan: true }
let press = null;

function toWorld(e) {
  const box = svg.getBoundingClientRect(), v = state.view;
  return [(e.clientX - box.left - v.x) / v.k, (e.clientY - box.top - v.y) / v.k];
}

svg.addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  press = [e.clientX, e.clientY];
  const orb = e.target.closest(".orb");
  svg.setPointerCapture(e.pointerId);
  if (orb) { drag = { id: Number(orb.dataset.id) }; layout.pinned.add(drag.id); }
  else { drag = { pan: true, last: press }; svg.classList.add("panning"); }
});

svg.addEventListener("pointermove", (e) => {
  if (!drag) return;
  if (drag.pan) {
    state.view.x += e.clientX - drag.last[0];
    state.view.y += e.clientY - drag.last[1];
    drag.last = [e.clientX, e.clientY];
    drawPositions();
  } else {
    layout.pos.set(drag.id, toWorld(e));
    layout.heat = Math.max(layout.heat, 0.3);
    animate();
  }
});

svg.addEventListener("pointerup", (e) => {
  if (!drag) return;
  const moved = press && Math.abs(e.clientX - press[0]) + Math.abs(e.clientY - press[1]) > 4;
  if (drag.pan) { svg.classList.remove("panning"); if (!moved) select(null); }
  else { layout.pinned.delete(drag.id); if (!moved) select(drag.id); }
  drag = null;
  press = null;
});

svg.addEventListener("wheel", (e) => {
  e.preventDefault();
  const v = state.view, factor = Math.pow(1.0015, -e.deltaY), k = v.k * factor;
  if (k < 0.2 || k > 3) return;
  const box = svg.getBoundingClientRect(), mx = e.clientX - box.left, my = e.clientY - box.top;
  v.x = mx - (mx - v.x) * factor;
  v.y = my - (my - v.y) * factor;
  v.k = k;
  drawPositions();
}, { passive: false });

$("fit").addEventListener("click", fit);
window.addEventListener("resize", () => { if (!state.fitted) fit(); });

$("add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("add-msg"), input = $("add-input");
  msg.textContent = "";
  try {
    const r = await api("/api/graph/topics", { method: "POST", body: { name: input.value } });
    input.value = "";
    if (!r.created) msg.textContent = `"${r.topic.name}" is already in the graph.`;
    await load();
    select(r.topic.id, r.created);
  } catch (err) { msg.textContent = err.message; }
});

async function act(fn, errorEl = $("d-error")) {
  try { await fn(); } catch (err) { errorEl.textContent = err.message; }
}

$("log-1").addEventListener("click", () => act(() => api(`/api/graph/topics/${state.selected}/sessions`, { method: "POST", body: { weight: 1 } })));
$("log-3").addEventListener("click", () => act(() => api(`/api/graph/topics/${state.selected}/sessions`, { method: "POST", body: { weight: 3 } })));
$("save-note").addEventListener("click", () => act(async () => {
  await api(`/api/graph/topics/${state.selected}`, { method: "PATCH", body: { note: $("d-note").value } });
  $("note-msg").textContent = "Saved";
}, $("note-msg")));
$("link-btn").addEventListener("click", () => act(() => api("/api/graph/links", { method: "POST", body: { a: state.selected, b: Number($("link-select").value) } })));
$("delete").addEventListener("click", () => act(async () => {
  const t = state.topics.get(state.selected);
  if (!t || !confirm(`Delete "${t.name}" and its ${t.session_count} logged sessions? This cannot be undone.`)) return;
  await api(`/api/graph/topics/${t.id}`, { method: "DELETE" });
}));

// ---- live updates ---------------------------------------------------------

let reloading = null;
function scheduleReload(opts) {
  clearTimeout(reloading);
  reloading = setTimeout(() => load(opts).catch(() => {}), 60);
}

const events = new EventSource("/api/graph/events");
events.onmessage = (e) => {
  let ev = {};
  try { ev = JSON.parse(e.data); } catch { return; }
  if (ev.kind === "topic_added" && ev.source && ev.source !== "manual") state.unseenNew.add(ev.topic_id);
  scheduleReload({ markNewFromOutside: ev.kind === "external" });
};

setInterval(() => load().catch(() => {}), 60_000); // strength fades with time

load().catch((err) => { $("empty").hidden = false; $("empty").textContent = err.message; });
