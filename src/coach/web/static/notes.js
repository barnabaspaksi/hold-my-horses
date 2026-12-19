// Notes view and the session bar in the chat. A learning session keeps its whole
// conversation and gets a summary note when it ends (coach/sessions.py).
(() => {
  const $ = id => document.getElementById(id);
  const post = url => fetch(url, { method: "POST" });
  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const when = stamp => new Date(stamp).toLocaleString(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"
  });

  // Small Markdown reader for the summary: headings, lists, code blocks, `code`, **bold**.
  // Everything is escaped first; only these few tags are added back.
  const esc = s => s.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const inline = s => esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  function markdown(text) {
    const out = [];
    let list = null, code = null;
    const closeList = () => { if (list) { out.push(`<${list}>` + listItems.join("") + `</${list}>`); list = null; listItems = []; } };
    let listItems = [];
    for (const line of (text || "").split("\n")) {
      if (code !== null) {
        if (/^```/.test(line)) { out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); code = null; }
        else code.push(line);
        continue;
      }
      if (/^```/.test(line)) { closeList(); code = []; continue; }
      const h = line.match(/^(#{1,4})\s+(.*)$/);
      const ul = line.match(/^\s*[-*]\s+(.*)$/);
      const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (h) { closeList(); out.push(`<h3>${inline(h[2])}</h3>`); }
      else if (ul || ol) {
        const kind = ul ? "ul" : "ol";
        if (list && list !== kind) closeList();
        list = kind;
        listItems.push(`<li>${inline((ul || ol)[1])}</li>`);
      } else if (line.trim()) { closeList(); out.push(`<p>${inline(line)}</p>`); }
      else closeList();
    }
    if (code !== null) out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>");
    closeList();
    return out.join("");
  }

  // ---------- session bar in the chat ----------
  let live = null;
  async function refreshBar() {
    try {
      const res = await fetch("/api/sessions/current");
      live = res.ok ? await res.json() : null;
    } catch (e) { live = null; }
    const bar = $("sessionBar");
    bar.hidden = !live;
    if (live) {
      $("sessionTopic").textContent = live.topic;
      const n = live.transcript.length;
      $("sessionCount").textContent = "· " + n + (n === 1 ? " message" : " messages");
    }
  }
  async function endSession(id, button) {
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Writing the note…";
    try {
      const res = await post(`/api/sessions/${id}/end`);
      if (!res.ok) throw new Error("end");
      await refreshBar();
      window.dispatchEvent(new Event("coach:sessions"));
      openNote(id);
    } catch (e) {
      button.textContent = "Could not end it. Try again.";
      setTimeout(() => { button.textContent = label; }, 2500);
    } finally {
      button.disabled = false;
      if (button.textContent === "Writing the note…") button.textContent = label;
    }
  }
  $("sessionEnd").addEventListener("click", e => { if (live) endSession(live.id, e.currentTarget); });
  $("sessionQuiz").addEventListener("click", () => {
    if (window.startQuiz) window.startQuiz(live && live.kind === "learn" ? live.topic : "");
  });

  // ---------- notes view ----------
  let openId = null;
  async function loadList() {
    const list = $("notesList");
    try {
      const items = await (await fetch("/api/sessions")).json();
      list.replaceChildren(...(items.length ? items.map(item => {
        const li = node("li");
        const b = node("button", "note-item" + (item.id === openId ? " on" : ""));
        b.type = "button";
        b.setAttribute("aria-current", item.id === openId ? "true" : "false");
        b.append(node("strong", "", item.topic),
          node("small", "", when(item.started_at) + " · " + item.messages + (item.messages === 1 ? " message" : " messages")));
        if (window.statusPill) b.append(window.statusPill(item.status === "open" ? "doing" : "done", item.status === "open" ? "In progress" : "Note written"));
        b.addEventListener("click", () => openNote(item.id));
        li.append(b);
        return li;
      }) : [node("li", "t-empty", "No sessions yet.")]));
      if (openId == null && items.length) openNote(items[0].id);
    } catch (e) {
      list.replaceChildren(node("li", "t-empty", "Could not load sessions."));
    }
  }
  async function openNote(id) {
    openId = id;
    for (const b of document.querySelectorAll(".tree-leaf")) b.classList.remove("on");
    loadRail();
    if (window.setView && document.body.dataset.view !== "notes") window.setView("notes");
    loadList();
    const res = await fetch(`/api/sessions/${id}`);
    if (!res.ok) return;
    const item = await res.json();
    $("noteEmpty").hidden = true;
    $("noteBody").hidden = false;
    $("noteTopic").textContent = item.topic;
    const n = item.transcript.length;
    $("noteMeta").textContent = [
      when(item.started_at),
      item.coach,
      n + (n === 1 ? " message" : " messages"),
      item.status === "open" ? "" : "Ended " + when(item.ended_at)
    ].filter(Boolean).join(" · ");
    if (window.statusPill) {
      $("noteMeta").prepend(window.statusPill(item.status === "open" ? "doing" : "done", item.status === "open" ? "In progress" : "Note written"), " ");
    }
    $("noteSummary").innerHTML = item.summary
      ? markdown(item.summary)
      : "<p class=\"muted\">The note is written when the session ends.</p>";
    $("noteEnd").hidden = item.status !== "open";
    $("noteTranscript").replaceChildren(...(n ? item.transcript.map(t => {
      const row = node("div", "nt nt-" + t.role);
      row.append(node("div", "nt-who", t.role === "user" ? "You" : item.coach || "Coach"), node("div", "nt-txt", t.content));
      return row;
    }) : [node("p", "t-empty", "No messages yet.")]));
  }
  window.openNote = openNote;
  $("noteEnd").addEventListener("click", e => { if (openId) endSession(openId, e.currentTarget); });
  $("noteQuiz").addEventListener("click", () => {
    const topic = $("noteTopic").textContent;
    if (window.startQuiz && topic) window.startQuiz(topic);
  });
  $("noteContinue").addEventListener("click", async () => {
    if (!openId) return;
    const res = await post(`/api/sessions/${openId}/resume`);
    if (!res.ok) return;
    const item = await res.json();
    if (typeof showTranscript === "function") showTranscript(item.transcript);
    await refreshBar();
    window.dispatchEvent(new Event("coach:sessions"));
    window.setView("chat", { focus: true });
  });

  // ---------- side panel: a tree of coaches, lessons, chats and goals, with search ----------
  let recent = [];
  const DOC = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3.5H6.5v17h11V7z"/><path d="M14 3.5V7h3.5M9 12h6M9 15.5h6"/></svg>';
  const TARGET = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="3.5"/></svg>';
  function leaf(label, meta, icon, onClick, cls = "") {
    const b = node("button", "tree-leaf " + cls);
    b.type = "button";
    b.title = label;
    const ic = node("span", "leaf-ic");
    ic.innerHTML = icon; // fixed markup above, never user text
    const txt = node("span", "leaf-txt");
    txt.append(node("span", "leaf-label", label));
    if (meta) txt.append(node("span", "leaf-meta", meta));
    b.append(ic, txt);
    b.addEventListener("click", onClick);
    return b;
  }
  function sessionLeaf(item) {
    const meta = item.status === "open"
      ? "now"
      : new Date(item.started_at).toLocaleDateString(undefined, { day: "numeric", month: "short" });
    return leaf(item.topic, meta, DOC, () => openNote(item.id),
      (item.status === "open" ? "live " : "") + (item.id === openId ? "on" : ""));
  }
  async function loadRail() {
    try {
      const res = await fetch("/api/sessions?limit=40");
      if (!res.ok) throw new Error("sessions");
      recent = await res.json();
    } catch (e) {
      recent = [];
    }
    const lessons = recent.filter(r => r.kind === "learn"), chats = recent.filter(r => r.kind !== "learn");
    $("treeLessons").replaceChildren(...(lessons.length ? lessons.map(sessionLeaf) : [node("p", "tree-empty", "Say “teach me” and a topic.")]));
    $("treeChats").replaceChildren(...(chats.length ? chats.map(sessionLeaf) : [node("p", "tree-empty", "No chats yet.")]));
    $("count-lessons").textContent = lessons.length || "";
    $("count-chats").textContent = chats.length || "";
    try {
      const goals = (await (await fetch("/api/goals")).json()).filter(g => g.status === "active");
      $("treeGoals").replaceChildren(...(goals.length
        ? goals.map(g => leaf(g.title, "", TARGET, () => send(`Coach me on my goal "${g.title}". What should I do next?`)))
        : [node("p", "tree-empty", "No active goals.")]));
      $("count-goals").textContent = goals.length || "";
    } catch (e) { /* goals stay as they were */ }
    $("count-coaches").textContent = document.querySelectorAll(".coach-option").length || "";
    filterTree();
    renderProfile();
  }
  for (const head of document.querySelectorAll(".tree-head")) {
    head.addEventListener("click", () => {
      const group = head.closest(".tree-group");
      const open = !group.classList.contains("open");
      group.classList.toggle("open", open);
      head.setAttribute("aria-expanded", String(open));
    });
  }
  function filterTree() {
    const q = $("railSearch").value.trim().toLowerCase();
    let any = false;
    for (const group of document.querySelectorAll(".tree-group")) {
      let hits = 0;
      for (const item of group.querySelectorAll(".tree-leaf, .coach-option")) {
        const show = !q || (item.title || item.textContent).toLowerCase().includes(q);
        item.hidden = !show;
        if (show) hits++;
      }
      group.classList.toggle("searching", !!q);
      group.hidden = !!q && hits === 0;
      if (hits) any = true;
    }
    $("treeNone").hidden = !q || any;
  }
  $("railSearch").addEventListener("input", filterTree);
  // Small screens: the panel opens over the page from the dock.
  $("dockPanel").addEventListener("click", e => {
    const open = document.body.classList.toggle("panel-open");
    e.currentTarget.setAttribute("aria-expanded", String(open));
  });
  document.querySelector(".rail").addEventListener("click", e => {
    if (e.target.closest(".tree-leaf, .coach-option")) {
      document.body.classList.remove("panel-open");
      $("dockPanel").setAttribute("aria-expanded", "false");
    }
  });
  $("railSearch").addEventListener("keydown", e => { if (e.key === "Escape") { e.target.value = ""; filterTree(); } });

  $("newSession").addEventListener("click", async e => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      if (live) await post(`/api/sessions/${live.id}/end`);
      await refreshBar();
      if (typeof log !== "undefined") {
        log.replaceChildren(CoachMessage("New session. Ask me anything, or say “teach me” and a topic."));
        if (typeof showConcepts === "function") showConcepts();
      }
      window.dispatchEvent(new Event("coach:sessions"));
      window.setView("chat", { focus: true });
    } finally {
      btn.disabled = false;
    }
  });

  // ---------- coach profile (header) ----------
  const initial = label => (String(label || "?").replace(/^coach\s+/i, "").trim()[0] || "?").toUpperCase();
  function renderProfile() {
    const p = window.PERSONA_VIEW || {};
    const label = p.label || p.name || "";
    for (const id of ["coachMono", "cpMono"]) {
      $(id).textContent = initial(label);
      $(id).dataset.coach = p.id || "";
    }
    $("cpName").textContent = label;
    $("cpJob").textContent = p.job ? "Coach for a " + p.job : "";
    $("cpBio").textContent = p.bio || "";
    $("cpBio").hidden = !p.bio;
    $("cpFocus").replaceChildren(...(p.focus_all || p.focus_areas || []).map(f => node("span", "tag", f)));
    $("cpConcepts").replaceChildren(...(p.concepts || []).slice(0, 10).map(c => {
      const b = node("button", "chip", c);
      b.type = "button";
      b.addEventListener("click", () => { closeProfile(); teach({ title: c }); });
      return b;
    }));
    const mine = recent.filter(r => r.coach === p.name);
    $("cpStats").textContent = mine.length
      ? `${mine.length} recent session${mine.length === 1 ? "" : "s"} together · last: ${mine[0].topic}`
      : "No sessions together yet.";
  }
  const profile = $("coachProfile"), coachId = $("coachId");
  function closeProfile() { profile.hidden = true; coachId.setAttribute("aria-expanded", "false"); }
  coachId.addEventListener("click", () => {
    profile.hidden = !profile.hidden;
    coachId.setAttribute("aria-expanded", String(!profile.hidden));
    if (!profile.hidden) renderProfile();
  });
  document.addEventListener("click", e => { if (!e.target.closest(".top-left")) closeProfile(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeProfile(); });
  window.addEventListener("coach:persona", renderProfile);
  window.addEventListener("coach:sessions", loadRail);
  loadRail();

  window.addEventListener("coach:view", e => { if (e.detail === "notes") loadList(); });
  window.addEventListener("coach:turn", () => setTimeout(() => {
    refreshBar();
    window.dispatchEvent(new Event("coach:sessions"));
    if (document.body.dataset.view === "notes") loadList();
  }, 300));
  refreshBar();
  if (document.body.dataset.view === "notes") loadList();
})();
