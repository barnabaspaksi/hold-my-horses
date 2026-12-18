// Small strength ring (SVG): the arc shows a topic's level 0..1. Always shown next to its status word.
"use strict";
function strengthRing(level, size = 34) {
  const NS = "http://www.w3.org/2000/svg", stroke = 3.5, r = (size - stroke) / 2, c = 2 * Math.PI * r;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "ring-meter");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("aria-hidden", "true");
  const circle = (cls) => {
    const e = document.createElementNS(NS, "circle");
    e.setAttribute("class", cls);
    e.setAttribute("cx", size / 2);
    e.setAttribute("cy", size / 2);
    e.setAttribute("r", r);
    e.setAttribute("stroke-width", stroke);
    return e;
  };
  const arc = circle("arc");
  const lv = Math.max(0, Math.min(1, level || 0));
  arc.setAttribute("stroke-dasharray", `${(c * lv).toFixed(2)} ${c.toFixed(2)}`);
  arc.setAttribute("transform", `rotate(-90 ${size / 2} ${size / 2})`);
  if (lv === 0) arc.style.display = "none";
  svg.append(circle("track"), arc);
  return svg;
}
