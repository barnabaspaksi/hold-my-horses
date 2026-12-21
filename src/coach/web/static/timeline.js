// Roadmap tab: the guiding-star curriculum as a plan. Step names on the left, one row
// per step, bars on a calendar that fits the width, a "Now" line, the guiding star as a
// milestone. Clicking a step opens a side panel: how to do it (written once, then saved),
// ask the coach about it, its parts, its length, and Start / Done / "I know this".
(() => {
  const $ = id => document.getElementById(id);
  const DAY = 86400000;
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
  const post = (url, body) => fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined
  });
  const day = d => new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const daysText = n => (n === 1 ? "1 day" : (Number.isInteger(n) ? n : n.toFixed(1)) + " days");
  const STATUS = { open: "Not started", doing: "In progress", done: "Done" };

  // Guides are short Markdown: a sentence, a numbered list, "Done when: ...". Built with
  // DOM nodes and textContent only, so model text can never become HTML.
  // `code` spans become <code> nodes; everything else stays plain text.
  function inline(text) {
    const parts = String(text).replace(/\*\*/g, "").split("`");
    return parts.map((part, i) => (i % 2 ? node("code", "", part) : document.createTextNode(part)));
  }
  function guideNodes(text) {
    const out = [];
    let list = null;
    for (const raw of String(text || "").split("\n")) {
      const line = raw.trim();
      if (!line) { list = null; continue; }
      const item = line.match(/^(?:\d+[.)]|[-*])\s+(.*)$/);
      const done = line.match(/^\**done when:?\**\s*(.*)$/i);
      if (item) {
        if (!list) { list = node("ol", "g-steps"); out.push(list); }
        const li = node("li");
        li.append(...inline(item[1]));
        list.append(li);
      } else if (done) {
        list = null;
        const p = node("p", "g-done");
        p.append(node("strong", "", "Done when "), ...inline(done[1]));
        out.push(p);
      } else {
        list = null;
        const para = node("p", "g-text");
        para.append(...inline(line));
        out.push(para);
      }
    }
    return out;
  }

  let data = null, tree = null, selected = null, estimating = false;

  // Steps the coach has not sized yet: one call gives each its own length by difficulty.
  async function estimateOnce() {
    if (estimating || !data || !data.live || !data.unestimated) return;
    estimating = true;
    $("tlDone").textContent = "Estimating each step from its difficulty…";
    try {
      const res = await post("/api/roadmap/estimate");
      if (res.ok) await load();
    } finally {
      estimating = false;
    }
  }

  async function load() {
    try {
      const [t, c] = await Promise.all([
        fetch("/api/roadmap/timeline").then(r => r.json()),
        fetch("/api/curriculum").then(r => r.json())
      ]);
      data = t; tree = c;
    } catch (e) {
      $("tlStar").textContent = "Could not read the roadmap.";
      return;
    }
    if (!data.star) {
      $("tlStar").textContent = "No guiding star yet.";
      $("tlMain").hidden = true;
      $("tlStarForm").hidden = false;
      $("tlSpan").textContent = $("tlDone").textContent = "";
      return;
    }
    $("tlStarForm").hidden = true;
    $("tlMain").hidden = false;
    $("tlStar").textContent = "Guiding star: " + data.star.title;
    const span = (new Date(data.end) - new Date(data.now)) / DAY;
    $("tlSpan").textContent = span < 1 ? "" : span < 60 ? `≈ ${Math.round(span)} days to go` : `≈ ${(span / 30.4).toFixed(1)} months to go`;
    $("tlDone").textContent = `${data.bars_done} of ${data.bars_total} steps done`;
    $("tlReached").hidden = !data.reached;
    $("tlReached").textContent = data.reached ? "You reached your guiding star: " + data.star.title + "." : "";
    draw();
    footer();
    if (selected && findBar(selected)) openDetail(selected, false);
    else closeDetail();
    estimateOnce();
  }

  function footer() {
    const last = data.rows[data.rows.length - 1];
    $("tlFoot").hidden = !last;
    if (!last) return;
    $("tlEnds").textContent = `${data.stretches} stretches · the roadmap ends with “${last.title}”.`;
    $("tlMore").textContent = "Plan further toward " + data.star.title;
    $("tlMore").disabled = !data.live;
    $("tlMore").title = data.live ? "Adds the next, harder stretches after the last one. Nothing is removed." : "Needs the model (DeepSeek) to plan further.";
  }
  $("tlMore").addEventListener("click", async e => {
    const btn = e.currentTarget;
    btn.disabled = true;
    $("tlMoreStatus").textContent = "Planning the next stretches…";
    try {
      const res = await post("/api/roadmap/extend");
      if (!res.ok) throw new Error("extend");
      const out = await res.json();
      $("tlMoreStatus").textContent = out.complete
        ? "The coach thinks the roadmap already reaches your guiding star."
        : `Added ${out.added.length}: ${out.added.join(", ")}.`;
      await load();
    } catch (err) {
      $("tlMoreStatus").textContent = "Could not plan further. Try again.";
    } finally {
      btn.disabled = !data.live;
    }
  });

  // Text width for packing: a canvas measure with the page font, no layout reads.
  const measure = (() => {
    const ctx = document.createElement("canvas").getContext("2d");
    return (text, size = 14) => {
      ctx.font = `${size}px "IBM Plex Sans", system-ui, sans-serif`;
      return ctx.measureText(text).width;
    };
  })();
  const nextId = () => {
    for (const r of data.rows) for (const b of r.bars) if (b.status === "open") return b.id;
    return null;
  };

  function draw() {
    const board = $("tlBoard");
    const startT = new Date(data.start).getTime() - 3 * DAY;
    const endT = new Date(data.end).getTime() + 10 * DAY;
    const days = (endT - startT) / DAY;
    const room = Math.max(320, board.clientWidth);
    const ppd = Math.max(9, room / days);
    const x = t => ((new Date(t).getTime() - startT) / DAY) * ppd;
    const upNext = nextId();

    // Lay the bars out first: each stage packs its steps into rows, a short bar carries
    // its title beside it, and nothing may overlap a bar or a title.
    const ROW = 48, BAR = 36, STAGE_GAP = 22, TOP = 64;
    const placed = [];
    let y = TOP, widest = 0;
    for (const row of data.rows) {
      const ends = [];
      for (const bar of [...row.bars].sort((a, b) => new Date(a.start) - new Date(b.start))) {
        const own = bar.id === row.id;
        const title = own ? row.title : bar.title;
        const pill = (bar.estimated && bar.status !== "done" ? "≈ " : "") + daysText(bar.days);
        // A bar starts on its date and is at least as wide as its title (the pill keeps the
        // true length), like the reference: every bar carries its own name.
        const left = x(bar.start);
        const w = Math.max(x(bar.end) - left - 6, Math.min(420, measure(title) + measure(pill, 11) + 50));
        const inside = true;
        const span = w;
        let track = ends.findIndex(e => e <= left);
        if (track < 0) { track = ends.length; ends.push(0); }
        ends[track] = left + span + 8;
        widest = Math.max(widest, left + span);
        placed.push({ bar, row, left, w, inside, title, pill, top: y + track * ROW });
      }
      y += Math.max(1, ends.length) * ROW + STAGE_GAP;
    }
    const starX = x(data.star.date);
    const width = Math.ceil(Math.max(room, widest + 24, starX + 40 + measure(data.star.title) + 24));
    const height = y + 40;

    const canvas = node("div", "tl-canvas");
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";

    // dates, about 90px apart
    const every = [7, 14, 28, 56, 112].find(d => d * ppd >= 90) || 112;
    const first = new Date(startT); first.setHours(0, 0, 0, 0);
    const nowX = x(data.now);
    for (let t = first.getTime() + DAY; t < endT; t += every * DAY) {
      if (Math.abs(x(t) - nowX) < 52) continue; // keep clear of "Now"
      const tick = node("span", "tl-tick", day(t));
      tick.style.left = x(t) + "px";
      canvas.append(tick);
    }
    const now = node("div", "tl-now");
    now.style.left = nowX + "px";
    now.append(node("span", "tl-now-tri"), node("span", "tl-now-pill", "Now"), node("span", "tl-now-line"));
    canvas.append(now);

    for (const p of placed) {
      const { bar } = p;
      const shown = bar.id === upNext ? "next" : bar.status;
      const b = button("", () => openDetail(bar.id), `tl-bar ${bar.status}${shown === "next" ? " next" : ""}${p.inside ? "" : " short"}${bar.id === selected ? " on" : ""}`);
      b.dataset.id = bar.id;
      b.style.left = p.left + "px";
      b.style.top = p.top + "px";
      b.style.width = p.w + "px";
      b.style.height = BAR + "px";
      b.title = `${bar.title} · ${STATUS[bar.status]} · ${day(bar.start)} – ${day(bar.end)}`;
      b.setAttribute("aria-label", `${bar.title}, ${shown === "next" ? "up next" : STATUS[bar.status]}, ${day(bar.start)} to ${day(bar.end)}`);
      if (p.inside) b.append(node("span", "tl-bar-title", p.title), node("span", "tl-pill", p.pill));
      canvas.append(b);
      if (!p.inside) {
        const label = button("", () => openDetail(bar.id), "tl-label" + (bar.id === selected ? " on" : ""));
        label.tabIndex = -1;
        label.dataset.id = bar.id;
        label.setAttribute("aria-hidden", "true");
        label.style.left = (p.left + p.w + 10) + "px";
        label.style.top = p.top + "px";
        label.style.height = BAR + "px";
        label.append(node("span", "tl-bar-title", p.title), node("span", "tl-pill", p.pill));
        canvas.append(label);
      }
    }

    const star = node("div", "tl-milestone");
    star.style.left = starX + "px";
    star.style.top = (height - 46) + "px";
    star.append(node("span", "tl-diamond" + (data.reached ? " reached" : "")), node("span", "tl-ms-txt", data.star.title));
    star.title = "Guiding star · planned around " + day(data.star.date);
    canvas.append(star);

    const scrolled = board.scrollLeft;
    board.replaceChildren(canvas);
    board.scrollLeft = scrolled || Math.max(0, nowX - 80);
  }

  const kids = id => (tree.nodes || []).filter(n => n.parent_id === id).sort((a, b) => a.position - b.position || a.id - b.id);
  function findBar(id) {
    for (const r of data.rows) for (const b of r.bars) if (b.id === id) return { bar: b, row: r };
    return null;
  }

  async function setStatus(id, status) {
    await post(`/api/curriculum/nodes/${id}/status/${status}`);
    window.dispatchEvent(new Event("coach:turn"));
    await load();
  }

  function closeDetail() {
    selected = null;
    $("tlDetail").hidden = true;
    const wasOpen = $("tlMain").classList.contains("with-detail");
    $("tlMain").classList.remove("with-detail");
    if (wasOpen && data && data.star) draw();
  }

  async function loadGuide(id, box, fresh = false) {
    box.replaceChildren(node("p", "g-wait", fresh ? "Rewriting the steps…" : "Writing the steps…"));
    try {
      const res = await fetch(`/api/curriculum/nodes/${id}/guide${fresh ? "?fresh=1" : ""}`);
      if (!res.ok) throw new Error("guide");
      box.replaceChildren(...guideNodes((await res.json()).guide));
    } catch (e) {
      box.replaceChildren(node("p", "g-wait", "Could not write the steps. Try again."), button("Try again", () => loadGuide(id, box)));
    }
  }

  async function openDetail(id, scroll = true) {
    const found = findBar(id);
    if (!found) return;
    const { bar, row } = found;
    selected = id;
    const opening = !$("tlMain").classList.contains("with-detail");
    $("tlMain").classList.add("with-detail");
    if (opening) draw(); // the timeline just got narrower: lay it out again
    for (const el of document.querySelectorAll(".tl-bar, .tl-label")) {
      el.classList.toggle("on", Number(el.dataset.id) === id);
    }
    const panel = $("tlDetail");
    panel.hidden = false;

    let parts = kids(id);
    const head = node("div", "tld-head");
    const txt = node("div");
    const pillRow = node("div", "tld-pills");
    pillRow.append(window.statusPill ? window.statusPill(bar.id === nextId() ? "next" : bar.status) : node("span", "", STATUS[bar.status]));
    if (bar.id !== row.id) pillRow.append(node("span", "tld-stage", row.title));
    txt.append(pillRow, node("h2", "", bar.title));
    head.append(txt, button("Close", closeDetail, "tld-close"));

    const when = node("p", "tld-when", bar.status === "done"
      ? `${bar.real ? "Worked on" : "Done"} ${day(bar.start)} – ${day(bar.end)}`
      : bar.status === "doing"
        ? `Started ${day(bar.start)} · planned to finish around ${day(bar.end)}`
        : `Planned ${day(bar.start)} – ${day(bar.end)}`);

    const actions = node("div", "tld-actions");
    if (bar.status === "open") actions.append(button("Start this step", () => setStatus(id, "doing"), "primary"));
    if (bar.status !== "done") actions.append(button(bar.status === "open" ? "I know this" : "Mark done", () => setStatus(id, "done")));
    if (bar.status === "done") actions.append(button("Not done yet", () => setStatus(id, "doing")));

    const howHead = node("div", "tld-sub");
    const guideBox = node("div", "tld-guide");
    howHead.append(node("h3", "", "How to do it"), button("Rewrite", () => loadGuide(id, guideBox, true), "link"));

    const ask = node("form", "tld-ask");
    const q = node("textarea");
    q.rows = 2;
    q.maxLength = 1000;
    q.placeholder = "Ask the coach about this step";
    q.setAttribute("aria-label", "Ask the coach about this step");
    const askAbout = question => send(`About my roadmap step "${bar.title}" (part of "${row.title}"): ${question}`);
    ask.append(q, button("Ask", () => ask.requestSubmit(), "primary"));
    ask.addEventListener("submit", e => { e.preventDefault(); const v = q.value.trim(); if (v) { q.value = ""; askAbout(v); } });
    q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask.requestSubmit(); } });
    const quick = node("div", "tld-quick");
    quick.append(
      button("Help me start", () => askAbout("Help me start. What is the very first thing to do, and why?"), "chip"),
      button("Show me an example", () => askAbout("Show me one concrete example of doing this well."), "chip"),
      button("I'm stuck", () => askAbout("I'm stuck on this. Ask me where I am and get me unstuck."), "chip"),
      button("Teach me this", () => teach({ title: bar.title }), "chip"),
      ...(window.startQuiz ? [button("Quiz me", () => window.startQuiz(bar.title), "chip")] : [])
    );

    panel.replaceChildren(head, when, actions, howHead, guideBox, node("h3", "tld-h", "Ask the coach"), ask, quick);
    if (scroll && window.matchMedia("(max-width: 64rem)").matches) panel.scrollIntoView({ behavior: "smooth", block: "start" });
    loadGuide(id, guideBox);

    if (!parts.length && bar.kind !== "atomic") {
      // A step without parts yet: opening it plans them (the curriculum zoom call).
      try {
        const z = await fetch(`/api/curriculum/nodes/${id}`).then(r => r.json());
        parts = z.children || [];
        tree = await fetch("/api/curriculum").then(r => r.json());
      } catch (e) { parts = []; }
    }
    if (selected !== id) return;
    if (parts.length) {
      const list = node("ol", "tld-parts");
      for (const p of parts) {
        const li = node("li", p.status);
        const label = node("div", "tld-part");
        label.append(node("strong", "", p.title));
        if (window.statusPill) label.append(window.statusPill(p.status));
        else label.append(node("small", "", STATUS[p.status] || p.status));
        const acts = node("span", "tld-part-acts");
        const how = node("div", "tld-part-guide");
        how.hidden = true;
        acts.append(
          button("How?", e => {
            how.hidden = !how.hidden;
            e.currentTarget.textContent = how.hidden ? "How?" : "Hide";
            if (!how.hidden && !how.childElementCount) loadGuide(p.id, how);
          }),
          p.status !== "done" ? button("Done", () => setStatus(p.id, "done")) : button("Undo", () => setStatus(p.id, "doing"))
        );
        li.append(label, acts, how);
        list.append(li);
      }
      panel.append(node("h3", "tld-h", `Parts · ${parts.filter(p => p.status === "done").length} of ${parts.length} done`), list);
    }

    const lengthRow = node("form", "tld-length");
    const input = node("input");
    input.type = "number"; input.min = "0.5"; input.max = "365"; input.step = "0.5";
    input.value = String(bar.days);
    input.setAttribute("aria-label", "Length in days");
    lengthRow.append(node("span", "", "Length"), input, node("span", "", "days"), button("Save", () => lengthRow.requestSubmit()));
    const SOURCE = { you: "Set by you.", coach: "Estimated by the coach from how hard this step is.", pace: "From your pace in Settings." };
    lengthRow.append(node("small", "tld-source", SOURCE[bar.source] || ""));
    if (!bar.estimated) lengthRow.append(button("Use the estimate", async () => { await post(`/api/curriculum/nodes/${id}/days`, { days: null }); await load(); }, "link"));
    lengthRow.addEventListener("submit", async e => {
      e.preventDefault();
      const value = Number(input.value);
      if (!(value >= 0.5 && value <= 365)) return;
      await post(`/api/curriculum/nodes/${id}/days`, { days: value });
      await load();
    });
    panel.append(lengthRow);
  }

  $("tlStarForm").addEventListener("submit", async e => {
    e.preventDefault();
    const f = e.target, btn = f.querySelector("button");
    btn.disabled = true;
    $("tlStarStatus").textContent = "Building your roadmap…";
    try {
      const res = await post("/api/curriculum/star", { title: f.elements.title.value.trim(), why: f.elements.why.value.trim() });
      if (!res.ok) throw new Error("star");
      $("tlStarStatus").textContent = "";
      selected = null;
      await load();
    } catch (err) {
      $("tlStarStatus").textContent = "Could not build the roadmap. Try again.";
    } finally {
      btn.disabled = false;
    }
  });

  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && document.body.dataset.view === "roadmap" && !$("tlDetail").hidden) closeDetail();
  });
  let resizeTimer = 0;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (data && data.star && document.body.dataset.view === "roadmap") draw(); }, 150);
  });
  window.addEventListener("coach:view", e => { if (e.detail === "roadmap") load(); });
  if (document.body.dataset.view === "roadmap") load();
})();
