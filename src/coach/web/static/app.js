const log = document.getElementById("log");
const form = document.getElementById("f");
const input = document.getElementById("t");

function addMessage(cls, text) {
  const wrap = document.createElement("div");
  wrap.className = "msg " + cls;
  const span = document.createElement("span");
  span.textContent = text;
  wrap.append(span);
  log.append(wrap);
  log.scrollTop = log.scrollHeight;
  return span;
}

async function send(text) {
  addMessage("user", text);
  const out = addMessage("coach", "");
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const chunk = decoder.decode(value, { stream: true });
    out.textContent += chunk;
    buf += chunk;
    buf = speakSentences(buf);
    log.scrollTop = log.scrollHeight;
  }
  speakSentences(buf, true);
  await loadPlan();
}

window.coachAsk = (text) => {
  if (text) send(text);
};

form.onsubmit = (event) => {
  event.preventDefault();
  const value = input.value.trim();
  if (!value) return;
  input.value = "";
  send(value);
};

const speakBox = document.getElementById("speak");
function speakSentences(buf, flush = false) {
  if (!speakBox || !speakBox.checked || !("speechSynthesis" in window)) return "";
  const parts = buf.split(/(?<=[.!?])\s+/);
  const rest = flush ? "" : parts.pop();
  for (const part of parts) if (part.trim()) speechSynthesis.speak(new SpeechSynthesisUtterance(part));
  return rest;
}
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
const mic = document.getElementById("mic");
if (mic && Speech) {
  const rec = new Speech();
  rec.interimResults = true;
  rec.lang = navigator.language;
  rec.onresult = (event) => {
    input.value = Array.from(event.results).map((result) => result[0].transcript).join("");
  };
  rec.onend = () => {
    const value = input.value.trim();
    if (value) {
      input.value = "";
      send(value);
    }
  };
  mic.onpointerdown = () => {
    speechSynthesis.cancel();
    rec.start();
  };
  mic.onpointerup = () => rec.stop();
} else if (mic) {
  mic.disabled = true;
  mic.title = "Speech recognition is not available in this browser";
}

function ago(ts) {
  if (!ts) return "";
  const days = Math.floor((Date.now() / 1000 - ts) / 86400);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return days + " days ago";
}

async function loadPlan() {
  const plan = await fetch("/api/plan").then((res) => res.json());
  const graph = await fetch("/api/graph").then((res) => res.json());
  window.coachGraph.setData(graph);
  const next = document.getElementById("next");
  const step = (plan.next_actions || [])[0];
  next.innerHTML = step
    ? `<strong>${escapeHtml(step.title)}</strong><div class="muted">${escapeHtml(step.why)}</div>`
    : "<span class='muted'>No next step yet. Add a project folder or a goal.</span>";
  document.getElementById("stats").textContent =
    `${plan.changed_files} files changed in ${plan.recent_days} days · ${plan.open_tasks.length} open tasks · ${plan.files_read} files re-read`;
  const concept = document.getElementById("concept");
  concept.textContent = plan.next_concept
    ? `Next concept: ${plan.next_concept}. ${plan.next_concept_why}`
    : "";
  const tasks = document.getElementById("tasks");
  tasks.innerHTML = "";
  for (const task of (plan.open_tasks || []).slice(0, 6)) {
    const row = document.createElement("div");
    row.className = "taskline";
    row.textContent = `${task.status}: ${task.title} · ${ago(task.touched_at)}`;
    tasks.append(row);
  }
  const proposals = document.getElementById("proposals");
  proposals.innerHTML = "";
  for (const goal of plan.proposed_goals || []) {
    const row = document.createElement("div");
    row.className = "proposal";
    row.innerHTML = `<strong>${escapeHtml(goal.title)}</strong><div class="muted">${escapeHtml(goal.why || "")}</div>`;
    const button = document.createElement("button");
    button.textContent = "Adopt goal";
    button.onclick = () => addGoal(goal.title, goal.why || "");
    row.append(button);
    proposals.append(row);
  }
  const roots = document.getElementById("roots");
  const notes = (plan.notes_roots || []).length
    ? plan.notes_roots.join(", ")
    : "No notes vault found. Set COACH_NOTES to an Obsidian folder.";
  roots.textContent = `Projects: ${(plan.workspace_roots || []).join(", ") || "none"}. Notes: ${notes}`;
}

async function loadGoals() {
  const goals = await fetch("/api/goals").then((res) => res.json());
  const box = document.getElementById("goals");
  box.innerHTML = "";
  if (!goals.length) {
    box.innerHTML = "<p class='muted'>No goals yet. Adopt a proposal or add one.</p>";
    return;
  }
  for (const goal of goals) {
    const card = document.createElement("div");
    card.className = "goal" + (goal.status === "active" ? "" : " done");
    card.innerHTML = `<strong>${escapeHtml(goal.title)}</strong><div class="muted">${escapeHtml(goal.why || goal.status)}</div>`;
    if (goal.status === "active") {
      const row = document.createElement("div");
      row.className = "row";
      const done = document.createElement("button");
      done.textContent = "Mark done";
      done.onclick = async () => {
        await fetch(`/api/goals/${goal.id}/status/done`, { method: "POST" });
        await refreshAll();
      };
      row.append(done);
      card.append(row);
      const check = document.createElement("form");
      check.className = "checkin";
      check.innerHTML = `<input name="note" placeholder="Check-in note"><input name="rating" type="number" min="1" max="5" placeholder="Rating 1-5">`;
      const save = document.createElement("button");
      save.type = "submit";
      save.textContent = "Save check-in";
      check.append(save);
      check.onsubmit = async (event) => {
        event.preventDefault();
        const note = check.note.value.trim();
        if (!note) return;
        const rating = check.rating.value ? Number(check.rating.value) : null;
        await fetch(`/api/goals/${goal.id}/checkins`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ note, self_rating: rating }),
        });
        check.reset();
        status.textContent = "Check-in saved";
      };
      const status = document.createElement("div");
      status.className = "muted";
      card.append(check);
      card.append(status);
    }
    box.append(card);
  }
}

async function addGoal(title, why) {
  await fetch("/api/goals", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, why }),
  });
  await refreshAll();
}

document.getElementById("goal-form").onsubmit = async (event) => {
  event.preventDefault();
  const title = document.getElementById("goal-title").value.trim();
  const why = document.getElementById("goal-why").value.trim();
  if (!title) return;
  document.getElementById("goal-title").value = "";
  document.getElementById("goal-why").value = "";
  await addGoal(title, why);
};

document.getElementById("refresh").onclick = async () => {
  await fetch("/api/plan/refresh", { method: "POST" });
  await refreshAll();
};

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

async function refreshAll() {
  await loadGoals();
  await loadPlan();
}

refreshAll();
