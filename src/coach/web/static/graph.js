/* Small force-directed graph. Nodes glow when recent; a teal ring marks potential. */
(function () {
  const canvas = document.getElementById("graph");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const picked = document.getElementById("picked");
  let nodes = [];
  let edges = [];
  let selected = null;
  let hover = null;
  let drag = null;
  let view = { x: 0, y: 0, k: 1 };
  let userView = false;

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(rect.width * ratio));
    canvas.height = Math.max(1, Math.floor(rect.height * ratio));
    canvas.style.width = rect.width + "px";
    canvas.style.height = rect.height + "px";
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  function radius(node) {
    if (node.kind === "project") return 16;
    if (node.kind === "goal") return 13;
    if (node.kind === "area") return 11;
    if (node.kind === "task") return 7;
    return 8;
  }

  function seed(list) {
    const rect = canvas.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    list.forEach((node, index) => {
      if (node.x != null && node.y != null) return;
      const angle = (index / Math.max(list.length, 1)) * Math.PI * 2;
      const ring = 40 + (index % 7) * 18;
      node.x = cx + Math.cos(angle) * ring;
      node.y = cy + Math.sin(angle) * ring;
      node.vx = 0;
      node.vy = 0;
    });
  }

  function settle(steps) {
    for (let i = 0; i < steps; i++) step();
  }

  function fit() {
    if (!nodes.length) return;
    const rect = canvas.getBoundingClientRect();
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const node of nodes) {
      minX = Math.min(minX, node.x);
      minY = Math.min(minY, node.y);
      maxX = Math.max(maxX, node.x);
      maxY = Math.max(maxY, node.y);
    }
    const pad = 42;
    const width = Math.max(maxX - minX, 1);
    const height = Math.max(maxY - minY, 1);
    view.k = Math.min((rect.width - pad * 2) / width, (rect.height - pad * 2) / height, 1.35);
    view.x = rect.width / 2 - ((minX + maxX) / 2) * view.k;
    view.y = rect.height / 2 - ((minY + maxY) / 2) * view.k;
    userView = false;
  }

  function step() {
    const rect = canvas.getBoundingClientRect();
    const byId = Object.fromEntries(nodes.map((node) => [node.id, node]));
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i];
        const b = nodes[j];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dist = Math.hypot(dx, dy) || 0.01;
        const force = 420 / (dist * dist);
        dx = (dx / dist) * force;
        dy = (dy / dist) * force;
        a.vx += dx;
        a.vy += dy;
        b.vx -= dx;
        b.vy -= dy;
      }
    }
    for (const edge of edges) {
      const a = byId[edge.source];
      const b = byId[edge.target];
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.hypot(dx, dy) || 0.01;
      const pull = (dist - 78) * 0.01;
      a.vx += (dx / dist) * pull;
      a.vy += (dy / dist) * pull;
      b.vx -= (dx / dist) * pull;
      b.vy -= (dy / dist) * pull;
    }
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    for (const node of nodes) {
      if (drag && drag.id === node.id) continue;
      node.vx += (cx - node.x) * 0.002;
      node.vy += (cy - node.y) * 0.002;
      node.vx *= 0.82;
      node.vy *= 0.82;
      node.x += node.vx;
      node.y += node.vy;
    }
  }

  function draw() {
    const rect = canvas.getBoundingClientRect();
    ctx.clearRect(0, 0, rect.width, rect.height);
    ctx.save();
    ctx.translate(view.x, view.y);
    ctx.scale(view.k, view.k);
    const byId = Object.fromEntries(nodes.map((node) => [node.id, node]));
    ctx.lineWidth = 1;
    for (const edge of edges) {
      const a = byId[edge.source];
      const b = byId[edge.target];
      if (!a || !b) continue;
      ctx.strokeStyle = edge.kind === "link" ? "rgba(122,162,214,0.55)" : "rgba(154,163,181,0.28)";
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
    for (const node of nodes) {
      const r = radius(node);
      if (node.recent) {
        ctx.beginPath();
        ctx.fillStyle = "rgba(224,161,90,0.22)";
        ctx.arc(node.x, node.y, r + 8, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.beginPath();
      ctx.fillStyle = node.kind === "goal" ? "#d7c27a" : node.recent ? "#e0a15a" : "#8ea0bb";
      if (node.kind === "task") ctx.fillStyle = node.recent ? "#e0a15a" : "#c5c0b4";
      ctx.arc(node.x, node.y, r, 0, Math.PI * 2);
      ctx.fill();
      if (node.potential) {
        ctx.beginPath();
        ctx.strokeStyle = "#3ecfbf";
        ctx.lineWidth = 2.4;
        ctx.arc(node.x, node.y, r + 4, 0, Math.PI * 2);
        ctx.stroke();
        ctx.lineWidth = 1;
      }
      if (selected && selected.id === node.id) {
        ctx.beginPath();
        ctx.strokeStyle = "#ffffff";
        ctx.arc(node.x, node.y, r + 7, 0, Math.PI * 2);
        ctx.stroke();
      }
      const labeled = node.kind === "project" || node.kind === "goal"
        || (node.kind === "area" && node.label !== "(root)")
        || (selected && selected.id === node.id) || (hover && hover.id === node.id);
      if (labeled) {
        ctx.fillStyle = "#e7e4dc";
        ctx.font = "11px Segoe UI, sans-serif";
        ctx.fillText(shortLabel(node.label), node.x + r + 4, node.y + 3);
      }
    }
    ctx.restore();
  }

  function shortLabel(label) {
    return label.length > 28 ? label.slice(0, 27) + "…" : label;
  }

  function loop() {
    if (nodes.length) draw();
    requestAnimationFrame(loop);
  }

  function world(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (event.clientX - rect.left - view.x) / view.k,
      y: (event.clientY - rect.top - view.y) / view.k,
    };
  }

  function hit(point) {
    let best = null;
    let bestDist = 16;
    for (const node of nodes) {
      const dist = Math.hypot(node.x - point.x, node.y - point.y);
      if (dist < bestDist + radius(node)) {
        best = node;
        bestDist = dist;
      }
    }
    return best;
  }

  function show(node) {
    selected = node;
    if (!node) {
      picked.innerHTML = "<span class='muted'>Click a node to see why it is lit, then ask the coach about it.</span>";
      return;
    }
    const flags = [node.recent ? "recent change" : "", node.potential ? "high potential" : ""].filter(Boolean).join(" · ");
    picked.innerHTML = "";
    const title = document.createElement("strong");
    title.textContent = node.label;
    const detail = document.createElement("div");
    detail.className = "muted";
    detail.textContent = [node.kind, flags, node.detail].filter(Boolean).join(" · ");
    const button = document.createElement("button");
    button.textContent = "Ask the coach about this";
    button.onclick = () => window.coachAsk(`Look at ${node.label}. ${node.detail || ""} What should I do next there?`);
    picked.append(title, detail, button);
  }

  canvas.addEventListener("pointerdown", (event) => {
    const node = hit(world(event));
    if (node) {
      drag = node;
      canvas.setPointerCapture(event.pointerId);
      show(node);
    }
  });
  canvas.addEventListener("pointermove", (event) => {
    const point = world(event);
    if (!drag) {
      hover = hit(point);
      canvas.style.cursor = hover ? "pointer" : "grab";
      return;
    }
    drag.x = point.x;
    drag.y = point.y;
    drag.vx = 0;
    drag.vy = 0;
  });
  canvas.addEventListener("pointerup", () => { drag = null; });
  canvas.addEventListener("pointerleave", () => { hover = null; drag = null; });
  canvas.addEventListener("wheel", (event) => {
    event.preventDefault();
    const next = Math.min(2.4, Math.max(0.45, view.k * (event.deltaY < 0 ? 1.08 : 0.92)));
    const rect = canvas.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    view.x = cx - ((cx - view.x) / view.k) * next;
    view.y = cy - ((cy - view.y) / view.k) * next;
    view.k = next;
    userView = true;
  }, { passive: false });

  window.coachGraph = {
    setData(payload) {
      const previous = Object.fromEntries(nodes.map((node) => [node.id, node]));
      const nextNodes = payload.nodes || [];
      const sameShape = nextNodes.length === nodes.length && nextNodes.every((node) => previous[node.id]);
      nodes = nextNodes.map((node) => Object.assign({}, previous[node.id] || {}, node));
      edges = payload.edges || [];
      seed(nodes);
      if (!sameShape) settle(160);
      if (!userView && !sameShape) fit();
      if (selected) selected = nodes.find((node) => node.id === selected.id) || null;
      show(selected);
      draw();
    },
  };

  window.addEventListener("resize", () => {
    resize();
    if (!userView) fit();
    draw();
  });
  resize();
  show(null);
  loop();
})();
