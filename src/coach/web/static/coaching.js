// Coaching strip under the plan: goals noticed in the chat, the concept being taught,
// and the latest roadmap change. Refreshes after every coach reply ("coach:turn").
(() => {
  const box = document.getElementById("coaching");
  if (!box) return;
  const post = (url, body) => fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined
  });
  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  };
  const button = (label, onClick, cls = "") => {
    const b = node("button", cls, label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };
  const row = (kind, label, ...actions) => {
    const r = node("div", "cs-row " + kind);
    const t = node("span", "cs-txt");
    t.append(node("b", "", kind === "goal" ? "New goal? " : kind === "teach" ? "Learning: " : "Roadmap: "), label);
    const a = node("span", "cs-act");
    a.append(...actions);
    r.append(t, a);
    return r;
  };

  async function refreshProgress() {
    const box = document.getElementById("progress");
    if (!box) return;
    try {
      const view = await fetch("/api/progress").then(r => r.json());
      const rating = view.average_rating == null ? "no rating yet" : "rating " + view.average_rating;
      const trend = view.trend && view.trend !== "none" ? ", " + view.trend : "";
      box.hidden = false;
      box.replaceChildren();
      const streak = node("div", "streak", "Streak " + view.coaching_streak + " day" + (view.coaching_streak === 1 ? "" : "s"));
      const checkins = view.checkins + (view.checkins === 1 ? " check-in" : " check-ins");
      const metrics = node("div", "metrics",
        view.checkin_streak + " day check-in streak · " + view.goals_done + " done · " +
        checkins + " · " + rating + trend);
      box.append(streak, metrics);
      const stripStreak = document.getElementById("stripStreak");
      if (stripStreak) stripStreak.textContent = streak.textContent;
      window.dispatchEvent(new CustomEvent("coach:progress", { detail: view }));
      if (view.due && view.due.length) {
        const due = view.due[0];
        const form = node("form", "cs-act");
        const note = node("input");
        note.name = "note";
        note.placeholder = "Check in on " + due.title;
        note.required = true;
        const ratingPick = node("select");
        ratingPick.name = "rating";
        ratingPick.append(new Option("Rating", ""));
        for (const n of [1, 2, 3, 4, 5]) ratingPick.append(new Option(String(n), String(n)));
        const save = button("Save check-in", () => {}, "yes");
        save.type = "submit";
        form.append(note, ratingPick, save);
        form.addEventListener("submit", async event => {
          event.preventDefault();
          await post("/api/goals/" + due.goal_id + "/checkins", {
            note: note.value, self_rating: ratingPick.value ? Number(ratingPick.value) : null
          });
          refresh();
        });
        box.append(form);
      }
    } catch (e) {
      box.hidden = true;
    }
  }

  async function refresh() {
    refreshProgress();
    try {
      const [proposals, concepts, changes] = await Promise.all([
        fetch("/api/goals/proposals").then(r => r.json()),
        fetch("/api/concepts?limit=12").then(r => r.json()),
        fetch("/api/roadmap/changes").then(r => r.json())
      ]);
      const rows = [];
      for (const p of proposals.slice(-2)) {
        rows.push(row("goal", p.title,
          button("Add goal", async () => {
            await post(`/api/goals/proposals/${encodeURIComponent(p.id)}/accept`);
            if (window.Graph) window.Graph.load();
            refresh();
          }, "yes"),
          button("No", async () => {
            await post(`/api/goals/proposals/${encodeURIComponent(p.id)}/dismiss`);
            refresh();
          })));
      }
      const teaching = concepts.find(c => c.status === "teaching");
      if (teaching) {
        const mark = status => async () => {
          await post("/api/concepts/feedback", { name: teaching.name, status });
          refresh();
        };
        rows.push(row("teach", teaching.name, button("Got it", mark("learned"), "yes"), button("Later", mark("later"))));
      }
      const recent = changes.find(c => Date.now() - Date.parse(c.at) < 2 * 86400e3);
      if (recent) {
        const verb = { added: "added", done: "done", doing: "started", closed: "finished" }[recent.kind] || recent.kind;
        const link = node("a", "", "View");
        link.href = "/roadmap";
        rows.push(row("road", `${recent.title} (${verb})`, link));
      }
      box.replaceChildren(...rows);
      box.hidden = rows.length === 0;
      const review = document.getElementById("stripReview");
      if (review) review.textContent = rows.length ? rows.length + " to review" : "";
    } catch (e) {
      box.hidden = true;
    }
  }

  window.addEventListener("coach:turn", () => setTimeout(refresh, 300));
  refresh();
})();
