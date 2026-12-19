// Status pills: an icon and a word on a tinted background (Done, In progress, Up next,
// Not started). The word always shows, so the state never depends on colour alone.
(() => {
  const ICONS = {
    done: '<circle cx="12" cy="12" r="8.5"/><path d="m8.5 12.2 2.4 2.4 4.8-5"/>',
    doing: '<path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3M6 6l2.1 2.1M15.9 15.9 18 18M6 18l2.1-2.1M15.9 8.1 18 6"/>',
    next: '<rect x="3.5" y="5.5" width="13" height="11" rx="2"/><path d="m4 7 6.2 4.4L16.4 7M14 17.5h6.5M17.8 14.8l2.7 2.7-2.7 2.7"/>',
    open: '<circle cx="12" cy="12" r="8.5" stroke-dasharray="2.2 2.6"/>',
    due: '<path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3M6 6l2.1 2.1M15.9 15.9 18 18M6 18l2.1-2.1M15.9 8.1 18 6"/>'
  };
  const WORDS = { done: "Done", doing: "In progress", next: "Up next", open: "Not started", due: "Check-in due" };
  window.statusPill = (kind, label) => {
    const k = ICONS[kind] ? kind : "open";
    const pill = document.createElement("span");
    pill.className = "status-pill sp-" + k;
    const svg = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k]}</svg>`; // fixed markup only
    pill.innerHTML = svg;
    pill.append(document.createTextNode(label || WORDS[k]));
    return pill;
  };
})();
