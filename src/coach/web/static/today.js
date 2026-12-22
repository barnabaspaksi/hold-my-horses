// Today dashboard and the Today | Chat | Map switch. Uses send(), teach() and loadConcepts()
// from the page script. Every number on it comes from /api/plan, /api/progress or /api/goals.
(() => {
  const $ = id => document.getElementById(id);
  const VIEWS = ["today", "chat", "map", "notes", "roadmap", "settings"];
  const tabs = [...document.querySelectorAll(".views [data-view]")];

  function setView(view, { focus = false } = {}) {
    if (!VIEWS.includes(view)) view = "today";
    document.body.dataset.view = view;
    for (const tab of tabs) tab.setAttribute("aria-pressed", String(tab.dataset.view === view));
    for (const btn of document.querySelectorAll(".dock [data-go]")) {
      if (btn.dataset.go === view) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    }
    history.replaceState(null, "", view === "today" ? location.pathname : "#" + view);
    window.dispatchEvent(new CustomEvent("coach:view", { detail: view }));
    if (view === "chat") {
      const log = $("log");
      if (log) requestAnimationFrame(() => log.scrollTo({ top: log.scrollHeight }));
      if (focus) $("t")?.focus();
    }
  }
  window.setView = setView;
  for (const tab of tabs) tab.addEventListener("click", () => setView(tab.dataset.view, { focus: true }));
  for (const btn of document.querySelectorAll(".dock [data-go]")) btn.addEventListener("click", () => setView(btn.dataset.go));
  setView(location.hash.slice(1));

  const post = (url, body) => fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined
  });
  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const button = (label, onClick, cls = "") => {
    const b = node("button", cls, label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const ago = seconds => {
    const mins = Math.max(0, Math.round((Date.now() / 1000 - seconds) / 60));
    if (mins < 60) return mins + "m ago";
    if (mins < 60 * 24) return Math.round(mins / 60) + "h ago";
    return Math.round(mins / 1440) + "d ago";
  };
  function stat(id, value, fraction, sub) {
    $(id).textContent = value;
    $(id + "Bar").style.width = Math.round(Math.max(0, Math.min(1, fraction)) * 100) + "%";
    $(id + "Sub").textContent = sub;
  }

  // ---------- header ----------
  const now = new Date();
  const hour = now.getHours();
  $("todayHello").textContent = hour < 5 ? "Good night" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  $("todayDate").textContent = now.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  $("todayDay").textContent = now.toLocaleDateString(undefined, { weekday: "long" });

  // ---------- plan: next step, files, tasks, projects, recent work ----------
  let nextTitle = "";
  function showPlan(plan) {
    $("tNextTalk").disabled = false;
    if (!plan) {
      nextTitle = "";
      $("tNextTitle").textContent = "No next step yet";
      $("tNextWhy").textContent = "Add a goal, or tell the coach what you are working on.";
      for (const id of ["tTasks", "tRecent"]) $(id).replaceChildren(node("li", "t-empty", "Could not read the local work."));
      $("tProjects").replaceChildren(node("div", "t-empty", "Could not read the local work."));
      return;
    }
    const pick = (plan.recommendations || [])[0];
    const step = (plan.next_actions || [])[0];
    nextTitle = (pick && pick.title) || plan.working_on || (step && step.title) || "";
    $("tNextTitle").textContent = nextTitle || "No next step yet";
    $("tNextWhy").textContent = (pick && pick.reason) || (step && step.why) || "";
    const then = [...(plan.recommendations || []).slice(1), ...(plan.next_actions || [])]
      .filter((item, i, all) => item.title && item.title !== nextTitle && all.findIndex(o => o.title === item.title) === i)
      .slice(0, 3);
    $("tThenWrap").hidden = !then.length;
    $("tThen").replaceChildren(...then.map((item, i) => {
      const li = node("li");
      const b = button("", () => send(`Help me with this step: ${item.title}. Where do I start?`), "row-btn");
      const txt = node("span", "row-txt");
      txt.append(node("strong", "", item.title), node("small", "", item.why || item.reason || ""));
      b.append(node("span", "idx", String(i + 2).padStart(2, "0")), txt);
      li.append(b);
      return li;
    }));

    const projects = [...(plan.projects || [])].sort((a, b) => b.recent_files - a.recent_files);
    const busiest = Math.max(1, ...projects.map(p => p.recent_files));
    stat("sFiles", plan.changed_files, plan.files_seen ? plan.changed_files / plan.files_seen : 0,
      `Last ${plan.recent_days} days · ${plan.files_seen} indexed`);

    const tasks = plan.open_tasks || [];
    $("tTaskCount").textContent = tasks.length ? String(tasks.length) : "";
    $("tTasks").replaceChildren(...(tasks.length ? tasks.slice(0, 5).map((task, i) => {
      const li = node("li");
      const b = button("", () => send(`Help me with this open task: "${task.title}" (${task.path}). Where do I start?`), "row-btn");
      const txt = node("span", "row-txt");
      txt.append(node("strong", "", task.title), node("small", "", task.project + " · " + task.status));
      b.append(node("span", "idx", String(i + 1).padStart(2, "0")), txt);
      li.append(b);
      return li;
    }) : [node("li", "t-empty", "No open tasks in your notes or projects.")]));

    $("tProjDays").textContent = `Last ${plan.recent_days} days`;
    $("tProjects").replaceChildren(...(projects.length ? projects.slice(0, 6).map(p => {
      const row = node("div", "tr proj");
      row.setAttribute("role", "row");
      const name = node("span", "cell-name", p.name);
      const bar = node("span", "cell-bar");
      const track = node("span", "bar");
      const fill = node("b");
      fill.style.width = Math.round(p.recent_files / busiest * 100) + "%";
      track.append(fill);
      bar.append(node("span", "n", String(p.recent_files)), track);
      row.append(name, bar, node("span", "n", String(p.open_tasks)));
      for (const c of row.children) c.setAttribute("role", "cell");
      return row;
    }) : [node("div", "t-empty", "No project folders set. Set COACH_CONTEXT_SOURCES to add one.")]));

    const recent = plan.recent_files || [];
    $("tRecent").replaceChildren(...(recent.length ? recent.slice(0, 6).map(f => {
      const li = node("li", "plain");
      const txt = node("span", "row-txt");
      txt.append(node("strong", "", f.title || f.relpath), node("small", "", f.project + " · " + f.relpath));
      li.append(txt, node("span", "when", ago(f.touched_at)));
      return li;
    }) : [node("li", "t-empty", "Nothing changed recently.")]));
  }
  $("tNextTalk").addEventListener("click", () => {
    send(nextTitle
      ? `Help me with my next step: ${nextTitle}. Where do I start?`
      : "I am not sure what to work on next. Ask me a few questions and help me pick.");
  });
  $("tNextMap").addEventListener("click", () => setView("map"));
  window.addEventListener("coach:plan", e => showPlan(e.detail));
  if ("lastPlan" in window) showPlan(window.lastPlan);

  // ---------- progress and goals ----------
  let progressByGoal = new Map();
  window.addEventListener("coach:progress", e => {
    const v = e.detail || {};
    stat("sStreak", v.coaching_streak, v.coaching_streak / 7,
      `${Math.min(v.coaching_streak, 7)} of 7 days · check-in streak ${v.checkin_streak}`);
    stat("sCheckins", v.checkins, Math.min(1, v.checkins / Math.max(1, v.goals_active * 4)),
      v.average_rating == null ? "No rating yet" : `Average rating ${v.average_rating} of 5`);
    const total = v.goals_active + v.goals_done;
    stat("sGoals", v.goals_active, total ? v.goals_done / total : 0,
      `${v.goals_done} done · ${plural((v.due || []).length, "check-in")} due`);
    progressByGoal = new Map((v.goals || []).map(g => [g.goal_id, g]));
    loadGoals();
  });

  function goalRow(goal) {
    const info = progressByGoal.get(goal.id) || {};
    const wrap = node("div", "goal");
    const row = node("div", "tr" + (info.due ? " due" : ""));
    row.setAttribute("role", "row");
    const name = node("span", "cell-name");
    name.append(node("strong", "", goal.title));
    if (info.due) name.append(window.statusPill ? window.statusPill("due") : node("small", "flag", "Check-in due"));
    const form = node("form", "t-checkin");
    form.hidden = !info.due;
    const note = node("input");
    note.required = true;
    note.placeholder = "What moved?";
    note.setAttribute("aria-label", "Check-in for " + goal.title);
    const rating = node("select");
    rating.setAttribute("aria-label", "How is it going, 1 to 5");
    rating.append(new Option("Rating", ""));
    for (const r of [1, 2, 3, 4, 5]) rating.append(new Option(String(r), String(r)));
    const save = node("button", "primary", "Save");
    form.append(note, rating, save);
    form.addEventListener("submit", async e => {
      e.preventDefault();
      save.disabled = true;
      await post(`/api/goals/${goal.id}/checkins`, {
        note: note.value, self_rating: rating.value ? Number(rating.value) : null
      });
      window.dispatchEvent(new Event("coach:turn"));
    });
    const actions = node("span", "cell-act");
    actions.append(
      button(form.hidden ? "Check in" : "Hide", e => {
        form.hidden = !form.hidden;
        e.target.textContent = form.hidden ? "Check in" : "Hide";
        if (!form.hidden) note.focus();
      }),
      button("Ask", () => send(`Coach me on my goal "${goal.title}". What should I do next?`)),
      button("Done", async () => {
        await post(`/api/goals/${goal.id}/status/done`);
        if (window.Graph) window.Graph.load();
        window.dispatchEvent(new Event("coach:turn"));
      })
    );
    row.append(name, node("span", "muted", info.last_checkin || "None yet"),
      node("span", "n", info.last_rating ? info.last_rating + "/5" : "–"), actions);
    for (const c of row.children) c.setAttribute("role", "cell");
    wrap.append(row, form);
    return wrap;
  }
  async function loadGoals() {
    const list = $("tGoals");
    try {
      const goals = (await fetch("/api/goals").then(r => r.json())).filter(g => g.status === "active");
      list.replaceChildren(...(goals.length
        ? goals.map(goalRow)
        : [node("div", "t-empty", "No active goals. Add one below, or mention one in the chat.")]));
    } catch (e) {
      list.replaceChildren(node("div", "t-empty", "Could not load goals."));
    }
  }
  $("tGoalForm").addEventListener("submit", async e => {
    e.preventDefault();
    const input = $("tGoalTitle"), title = input.value.trim();
    if (!title) return;
    input.value = "";
    await post("/api/goals", { title, why: "" });
    if (window.Graph) window.Graph.load();
    window.dispatchEvent(new Event("coach:turn"));
  });

  // ---------- learn today ----------
  let topic = null;
  async function loadTopics() {
    const topics = await loadConcepts();
    topic = topics[0] || null;
    $("tTopic").textContent = topic ? topic.title : "No topic yet";
    $("tTopicWhy").textContent = topic ? topic.reason || "" : "";
    $("tTeach").disabled = !topic;
    $("tQuiz").disabled = !topic;
    $("tMoreTopics").replaceChildren(...topics.slice(1, 4).map((t, i) => {
      const li = node("li");
      const b = button("", () => teach(t), "row-btn");
      const txt = node("span", "row-txt");
      txt.append(node("strong", "", t.title));
      b.append(node("span", "idx", String(i + 2).padStart(2, "0")), txt);
      li.append(b);
      return li;
    }));
  }
  $("tTeach").addEventListener("click", () => { if (topic) teach(topic); });
  $("tQuiz").addEventListener("click", () => { if (topic && window.startQuiz) window.startQuiz(topic.title); });
  $("tTopics").addEventListener("click", () => setView("chat"));
  $("tTopicForm").addEventListener("submit", e => {
    e.preventDefault();
    const input = $("tTopicInput"), title = input.value.trim();
    if (title.length < 2) return;
    input.value = "";
    teach({ title });
  });

  // ---------- learning sessions ----------
  const day = stamp => new Date(stamp).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  async function loadSessions() {
    const list = $("tSessions");
    try {
      const items = await fetch("/api/sessions?limit=5").then(r => r.json());
      list.replaceChildren(...(items.length ? items.map(item => {
        const li = node("li");
        const b = button("", () => window.openNote && window.openNote(item.id), "row-btn");
        const txt = node("span", "row-txt");
        txt.append(node("strong", "", item.topic),
          node("small", "", `${day(item.started_at)} · ${plural(item.messages, "message")}${item.status === "open" ? " · in progress" : ""}`));
        b.append(txt);
        li.append(b);
        return li;
      }) : [node("li", "t-empty", "No sessions yet. Pick a topic above and press Teach me.")]));
    } catch (e) {
      list.replaceChildren(node("li", "t-empty", "Could not load sessions."));
    }
  }
  $("tAllNotes").addEventListener("click", () => setView("notes"));
  window.addEventListener("coach:sessions", loadSessions);

  // ---------- spaced repetition: the tile stays hidden until something is due ----------
  let reviewCard = null;
  async function loadReviews() {
    const tile = $("tReviewsTile");
    if (!tile) return;
    try {
      const data = await fetch("/api/reviews").then(r => r.json());
      const cards = data.cards || [];
      reviewCard = cards[0] || null;
      if (!reviewCard) {
        tile.hidden = true;
        return;
      }
      tile.hidden = false;
      $("tReviewCount").textContent = String(data.due || cards.length);
      $("tReviewPrompt").textContent = reviewCard.item.prompt;
      $("tReviewWhy").textContent = reviewCard.item.answer ? "Recall the answer, then grade yourself." : "";
    } catch (e) {
      tile.hidden = true;
    }
  }
  $("tReviewActions")?.addEventListener("click", async e => {
    const rating = e.target.closest("button")?.dataset.rating;
    if (!rating || !reviewCard) return;
    await post(`/api/reviews/${reviewCard.item.id}/grade`, { rating });
    loadReviews();
  });

  function refresh() {
    $("todayCoach").textContent = $("coachTitle")?.textContent || "";
    loadGoals();
    loadTopics();
    loadSessions();
    loadReviews();
  }
  window.addEventListener("coach:turn", () => setTimeout(refresh, 300));
  refresh();
})();
