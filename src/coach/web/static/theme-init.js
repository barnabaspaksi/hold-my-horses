// Applies the saved light/dark choice before the page paints, and wires the switch button.
"use strict";
(function () {
  const saved = localStorage.getItem("hmh-theme");
  document.documentElement.dataset.theme = saved === "light" ? "light" : "dark";
  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.getElementById("theme-toggle");
    if (!btn) return;
    const label = () => {
      const light = document.documentElement.dataset.theme === "light";
      btn.textContent = light ? "Dark mode" : "Light mode";
      btn.setAttribute("aria-pressed", String(light));
    };
    label();
    btn.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("hmh-theme", next);
      label();
      document.dispatchEvent(new CustomEvent("themechange"));
    });
  });
})();
