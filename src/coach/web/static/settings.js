// Settings view: the person's own profile (name, role, about, avatar colour, how they
// learn), the team part (guiding star, sharing) and the theme. Saves to /api/profile and /api/me.
(() => {
  const $ = id => document.getElementById(id);
  const form = $("profileForm");
  let profile = null;

  const initials = name => {
    const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "?";
    return ((parts[0][0] || "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
  };
  function paintAvatar(name, color) {
    for (const id of ["meAvatar", "setAvatar"]) {
      const el = $(id);
      el.textContent = initials(name);
      el.dataset.color = color || "blue";
    }
    $("meBtn").title = (name ? name + ": " : "") + "your profile and settings";
  }
  function status(id, text, ok = true) {
    const el = $(id);
    el.textContent = text;
    el.classList.toggle("bad", !ok);
    if (ok && text) setTimeout(() => { if (el.textContent === text) el.textContent = ""; }, 2500);
  }

  function fill(p) {
    profile = p;
    for (const key of ["name", "role", "about"]) form.elements[key].value = p[key] || "";
    for (const key of ["color", "level", "style"]) {
      const pick = form.querySelector(`input[name="${key}"][value="${p[key]}"]`);
      if (pick) pick.checked = true;
    }
    $("setDisplay").textContent = p.display_name || "you";
    $("setStar").value = p.guiding_star || "";
    $("setShare").checked = !!p.share;
    $("setPace").value = String(p.concept_days || 2);
    $("setShare").disabled = !p.team;
    $("teamHint").hidden = !!p.team;
    paintAvatar(p.name || p.display_name, p.color);
    countAbout();
  }
  async function load() {
    try {
      const res = await fetch("/api/profile");
      if (res.ok) fill(await res.json());
    } catch (e) { /* the page still works without a profile */ }
  }

  function countAbout() {
    const n = form.elements.about.value.length;
    $("aboutCount").textContent = n
      ? `${n} of 400 characters. The coach uses this to pick examples.`
      : "The coach uses this to pick examples. Up to 400 characters.";
  }
  form.elements.about.addEventListener("input", countAbout);
  form.elements.name.addEventListener("input", () => paintAvatar(form.elements.name.value, form.elements.color.value));
  for (const r of form.querySelectorAll('input[name="color"]')) {
    r.addEventListener("change", () => paintAvatar(form.elements.name.value || (profile && profile.display_name), r.value));
  }

  form.addEventListener("submit", async e => {
    e.preventDefault();
    const body = {
      name: form.elements.name.value.trim(),
      role: form.elements.role.value.trim(),
      about: form.elements.about.value.trim(),
      color: form.elements.color.value || "blue",
      level: form.elements.level.value || "some",
      style: form.elements.style.value || "examples"
    };
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const res = await fetch("/api/profile", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
      });
      if (res.status === 404 || res.status === 405) {
        status("profileStatus", "The server runs older code. Restart uv run coach serve, then save again.", false);
        return;
      }
      if (!res.ok) throw new Error("save");
      const pace = Number($("setPace").value);
      if (pace >= 0.25 && pace <= 30 && profile && pace !== profile.concept_days) {
        await fetch("/api/roadmap/pace", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ concept_days: pace })
        });
      }
      const saved = await (await fetch("/api/profile")).json();
      fill(saved);
      status("profileStatus", "Saved. The coach uses it from the next message.");
    } catch (err) {
      status("profileStatus", "Could not save. Check the fields and try again.", false);
    } finally {
      button.disabled = false;
    }
  });

  $("saveStar").addEventListener("click", async e => {
    const button = e.currentTarget;
    const star = $("setStar").value.trim();
    if (!star) return status("starStatus", "Write a guiding star first.", false);
    button.disabled = true;
    try {
      const res = await fetch("/api/me", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ guiding_star: star })
      });
      if (!res.ok) throw new Error("star");
      status("starStatus", "Saved. Your roadmap follows the new star.");
    } catch (err) {
      status("starStatus", "Could not save the guiding star.", false);
    } finally {
      button.disabled = false;
    }
  });

  $("setShare").addEventListener("change", async e => {
    const on = e.target.checked;
    try {
      const res = await fetch("/api/me", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ share: on })
      });
      if (!res.ok) throw new Error("share");
    } catch (err) {
      e.target.checked = !on;
    }
  });

  // Theme: the same switch as the header button.
  const themeNow = () => document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const syncTheme = () => {
    const pick = document.querySelector(`input[name="theme"][value="${themeNow()}"]`);
    if (pick) pick.checked = true;
  };
  for (const r of document.querySelectorAll('input[name="theme"]')) {
    r.addEventListener("change", () => { if (typeof applyTheme === "function") applyTheme(r.value); });
  }
  $("theme")?.addEventListener("click", () => setTimeout(syncTheme));
  syncTheme();

  window.addEventListener("coach:view", e => { if (e.detail === "settings") load(); });
  load();
})();
