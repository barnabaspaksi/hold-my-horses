// Chat page: streamed coach replies, browser voice, goals panel, and a note when the coach
// adds a topic to the learning graph. Vanilla JS, no build step.
"use strict";

const $ = (id) => document.getElementById(id);
const log = $("log");

// ---- helpers --------------------------------------------------------------

async function api(path, { method = "GET", body } = {}) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work. Check the input and try again.");
  return data;
}

function el(tag, props = {}, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children);
  return e;
}

function scrollDown() { log.scrollTop = log.scrollHeight; }

function addMessage(kind, label, text = "") {
  const body = el("span", { className: "text", textContent: text });
  log.append(el("div", { className: `msg ${kind}` }, el("span", { className: "who-said", textContent: label }), body));
  scrollDown();
  return body;
}

// ---- chat -----------------------------------------------------------------

const COACH = (document.title.split(" · ")[0] || "Coach").trim();
let sending = false;

async function send(text) {
  if (sending) return;
  sending = true;
  $("send").disabled = true;
  addMessage("user", "You", text);
  const out = addMessage("coach pending", COACH, "Thinking…");
  let first = true;
  try {
    const res = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
    });
    if (!res.ok || !res.body) throw new Error();
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = dec.decode(value, { stream: true });
      if (first) { out.textContent = ""; out.parentElement.classList.remove("pending"); first = false; }
      out.textContent += chunk;
      buf = speakSentences(buf + chunk);
      scrollDown();
    }
    speakSentences(buf, true);
    if (first) out.textContent = "(No reply.)";
  } catch {
    out.parentElement.classList.remove("pending");
    out.parentElement.classList.add("error");
    out.textContent = first ? "The coach could not answer. Check that the server is running and try again." : out.textContent;
  } finally {
    sending = false;
    $("send").disabled = false;
    loadSuggestions();
  }
}

// ---- earlier conversation -------------------------------------------------

async function loadHistory() {
  const msgs = await api("/api/messages?limit=30");
  for (const m of msgs) addMessage(m.role === "user" ? "user" : "coach", m.role === "user" ? "You" : COACH, m.content);
  requestAnimationFrame(scrollDown); // after layout, so the latest message is in view
}

// ---- suggested next topics (worked out from the learning graph) ------------

async function loadSuggestions() {
  let items = [];
  try { items = await api("/api/graph/suggestions?limit=3"); } catch { /* graph not reachable: hide */ }
  const list = $("suggest-list");
  list.replaceChildren();
  for (const s of items) {
    const b = el("button", { type: "button", className: "suggest-tile", title: `Ask ${COACH} about ${s.name}` },
      strengthRing(s.level),
      el("span", { className: "name", textContent: s.name }),
      el("span", { className: "status", textContent: `${s.status} · strength ${Math.round(s.level * 100)}%` }),
      el("span", { className: "why", textContent: s.reason }));
    b.addEventListener("click", () => send(`Let's work on ${s.name}. Where should I start?`));
    list.append(b);
  }
  $("suggest").hidden = items.length === 0;
}

$("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("text").value.trim();
  if (v) { $("text").value = ""; send(v); }
});

// ---- browser voice (Web Speech API) ---------------------------------------

const speakBox = $("speak");
function speakSentences(buf, flush = false) {
  if (!speakBox || !speakBox.checked || !("speechSynthesis" in window)) return "";
  const parts = buf.split(/(?<=[.!?])\s+/);
  const rest = flush ? "" : parts.pop();
  for (const p of parts) if (p.trim()) speechSynthesis.speak(new SpeechSynthesisUtterance(p));
  return rest;
}

const SR = window.SpeechRecognition || window.webkitSpeechRecognition, mic = $("mic");
if (mic && SR) {
  const rec = new SR();
  rec.interimResults = true;
  rec.lang = navigator.language;
  rec.onresult = (e) => { $("text").value = Array.from(e.results).map((r) => r[0].transcript).join(""); };
  rec.onend = () => {
    mic.setAttribute("aria-pressed", "false");
    const v = $("text").value.trim();
    if (v) { $("text").value = ""; send(v); }
  };
  mic.addEventListener("pointerdown", () => { speechSynthesis.cancel(); rec.start(); mic.setAttribute("aria-pressed", "true"); });
  mic.addEventListener("pointerup", () => rec.stop());
} else if (mic) {
  mic.disabled = true;
  mic.title = "Speech recognition is not available in this browser";
}

// ---- goals panel ----------------------------------------------------------

function fmtDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

async function loadGoals() {
  const goals = await api("/api/goals");
  const active = $("goals"), old = $("old-goals");
  active.replaceChildren();
  old.replaceChildren();
  const items = await Promise.all(goals.map(goalItem));
  goals.forEach((g, i) => (g.status === "active" ? active : old).append(items[i]));
  if (!active.children.length) active.append(el("li", { className: "muted", textContent: "No active goals. Add one below, or ask the coach to help you set one." }));
  if (!old.children.length) old.append(el("li", { className: "muted", textContent: "None yet" }));
}

async function goalItem(g) {
  const li = el("li", { className: "tile" }, el("div", { className: "title", textContent: g.title }));
  if (g.why) li.append(el("span", { className: "meta", textContent: g.why }));
  const checkins = await api(`/api/goals/${g.id}/checkins`).catch(() => []);
  const last = checkins.at(-1);
  const progress = checkins.length
    ? `${checkins.length} check-in${checkins.length === 1 ? "" : "s"}, last ${fmtDate(last.created_at)}${last.self_rating ? `, rated ${last.self_rating}/5` : ""}`
    : "No check-ins yet";
  li.append(el("span", { className: "meta", textContent: g.status === "active" ? progress : `${g.status[0].toUpperCase()}${g.status.slice(1)} · ${progress}` }));
  if (g.status !== "active") return li;

  const row = el("div", { className: "row" });
  const logBtn = el("button", { type: "button", textContent: "Log progress" });
  const doneBtn = el("button", { type: "button", textContent: "Done" });
  const dropBtn = el("button", { type: "button", textContent: "Drop" });
  row.append(logBtn, doneBtn, dropBtn);
  li.append(row);

  doneBtn.addEventListener("click", () => setStatus(g.id, "done"));
  dropBtn.addEventListener("click", () => { if (confirm(`Drop "${g.title}"?`)) setStatus(g.id, "dropped"); });
  logBtn.addEventListener("click", () => {
    if (li.querySelector(".checkin")) return;
    const note = el("input", { maxLength: 1000, placeholder: "What did you do?" });
    const rating = el("select", { title: "How did it go? (optional)" },
      el("option", { value: "", textContent: "Rating" }),
      ...[1, 2, 3, 4, 5].map((n) => el("option", { value: n, textContent: `${n}/5` })));
    const save = el("button", { type: "submit", className: "primary", textContent: "Save" });
    const msg = el("p", { className: "error", role: "status" });
    const form = el("form", { className: "checkin" }, note, el("div", { className: "row" }, rating, save), msg);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api(`/api/goals/${g.id}/checkins`, {
          method: "POST", body: { note: note.value, self_rating: rating.value ? Number(rating.value) : null },
        });
        await loadGoals();
      } catch (err) { msg.textContent = err.message; }
    });
    li.append(form);
    note.focus();
  });
  return li;
}

async function setStatus(id, status) {
  await api(`/api/goals/${id}/status/${status}`, { method: "POST" }).catch(() => {});
  await loadGoals();
}

$("goal-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("goal-msg").textContent = "";
  try {
    await api("/api/goals", { method: "POST", body: { title: $("goal-title").value, why: $("goal-why").value } });
    $("goal-title").value = "";
    $("goal-why").value = "";
    await loadGoals();
  } catch (err) { $("goal-msg").textContent = err.message; }
});

loadGoals().catch((err) => console.error("Could not load goals", err));
loadHistory().catch((err) => console.error("Could not load the conversation", err));
loadSuggestions();

// ---- notes when the coach changes the learning graph -----------------------

const events = new EventSource("/api/graph/events");
events.onmessage = async (e) => {
  let ev;
  try { ev = JSON.parse(e.data); } catch { return; }
  if (ev.source !== "chat" || !["topic_added", "session_logged"].includes(ev.kind)) return;
  let name = "a topic";
  try { name = `"${(await api(`/api/graph/topics/${ev.topic_id}`)).topic.name}"`; } catch { /* deleted already */ }
  const text = ev.kind === "topic_added" ? `Added ${name} to your graph.` : `Logged a session for ${name}.`;
  log.append(el("p", { className: "note" }, el("b", { textContent: "Graph" }), text, el("a", { href: "/graph", textContent: "Open" })));
  scrollDown();
  loadSuggestions();
};
