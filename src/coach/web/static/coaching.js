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

  async function refresh() {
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
    } catch (e) {
      box.hidden = true;
    }
  }

  window.addEventListener("coach:turn", () => setTimeout(refresh, 300));
  refresh();
})();
