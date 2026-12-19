// Multiple-choice quiz in the chat. "quiz me", "quiz me on X" or a Quiz button opens it.
// One call makes the questions (/api/quiz); answers are checked here; the result is saved
// into the session (/api/quiz/result) so the session note covers it.
(() => {
  const ASK = /^\s*(?:please\s+)?(?:quiz|test)\s+me(?:\s+(?:on|about)\s+([^.?!\n]{2,120}))?\s*[.?!]*\s*$/i;
  const LETTERS = "ABCDE";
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
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {})
  });
  const logEl = () => document.getElementById("log");
  const toBottom = () => { const l = logEl(); requestAnimationFrame(() => l.scrollTo({ top: l.scrollHeight, behavior: "smooth" })); };

  async function startQuiz(topic = "") {
    if (window.setView) window.setView("chat");
    const card = node("section", "quiz");
    card.setAttribute("aria-label", "Quiz");
    card.tabIndex = -1;
    const head = node("div", "quiz-head");
    const title = node("strong", "quiz-title", topic ? "Quiz: " + topic : "Quiz");
    const count = node("span", "quiz-count", "");
    head.append(title, count);
    const body = node("div", "quiz-body");
    body.append(node("p", "quiz-wait", "Writing your questions…"));
    card.append(head, body);
    logEl().append(card);
    toBottom();

    let quiz;
    try {
      const res = await post("/api/quiz", { topic });
      if (res.status === 404 || res.status === 405) throw new Error("The server runs older code. Restart uv run coach serve and try again.");
      if (!res.ok) throw new Error("Could not make a quiz this time.");
      quiz = await res.json();
    } catch (e) {
      body.replaceChildren(node("p", "quiz-wait", e.message), button("Try again", () => { card.remove(); startQuiz(topic); }));
      return;
    }
    title.textContent = "Quiz: " + quiz.topic;
    run(card, body, count, quiz);
  }

  function run(card, body, count, quiz) {
    const qs = quiz.questions;
    const answers = [];
    let i = 0, locked = false;

    const bar = node("div", "quiz-steps");
    bar.setAttribute("aria-hidden", "true");
    const steps = qs.map(() => bar.appendChild(node("span")));
    card.insertBefore(bar, body);

    function show() {
      locked = false;
      const q = qs[i];
      count.textContent = `Question ${i + 1} of ${qs.length}`;
      steps.forEach((s, n) => { s.className = n < i ? (answers[n].right ? "ok" : "no") : n === i ? "now" : ""; });
      const opts = node("div", "quiz-opts");
      opts.setAttribute("role", "group");
      opts.setAttribute("aria-label", "Answers");
      q.options.forEach((text, n) => {
        const b = button("", () => choose(n, opts), "quiz-opt");
        b.dataset.n = n;
        b.append(node("span", "qo-key", LETTERS[n]), node("span", "qo-txt", text), node("span", "qo-mark", ""));
        opts.append(b);
      });
      const feedback = node("div", "quiz-feedback");
      feedback.setAttribute("aria-live", "polite");
      body.replaceChildren(node("p", "quiz-q", q.question), opts, feedback);
      card.focus({ preventScroll: true });
      toBottom();
    }

    function choose(n, opts) {
      if (locked) return;
      locked = true;
      const q = qs[i], right = n === q.answer;
      answers.push({ question: q.question, chosen: q.options[n], correct: q.options[q.answer], right });
      for (const b of opts.children) {
        const k = Number(b.dataset.n);
        b.disabled = true;
        if (k === q.answer) { b.classList.add("right"); b.querySelector(".qo-mark").textContent = "Right answer"; }
        if (k === n && !right) { b.classList.add("wrong"); b.querySelector(".qo-mark").textContent = "Your answer"; }
        if (k === n && right) b.querySelector(".qo-mark").textContent = "Right";
      }
      const fb = opts.nextElementSibling;
      fb.replaceChildren(
        node("strong", right ? "fb-ok" : "fb-no", right ? "Right." : "Not quite."),
        document.createTextNode(" " + (q.why || "")),
        button(i + 1 < qs.length ? "Next question" : "See my score", next, "primary")
      );
      steps[i].className = right ? "ok" : "no";
      fb.querySelector("button").focus({ preventScroll: true });
      toBottom();
    }

    function next() {
      i += 1;
      if (i < qs.length) show();
      else finish();
    }

    async function finish() {
      const right = answers.filter(a => a.right).length;
      const missed = answers.filter(a => !a.right);
      count.textContent = "Done";
      const score = node("div", "quiz-score");
      score.append(node("strong", "", `${right} of ${qs.length} right`),
        node("span", "", right === qs.length ? "Every answer right." : right >= qs.length * 0.8 ? "Nearly all of it." : "Worth another look."));
      const list = node("ol", "quiz-missed");
      for (const m of missed) {
        const li = node("li");
        li.append(node("span", "", m.question), node("small", "", "Right answer: " + m.correct + " · You chose: " + m.chosen));
        list.append(li);
      }
      const actions = node("div", "quiz-actions");
      if (missed.length) {
        actions.append(button("Go over my mistakes", () => {
          const lines = missed.map(m => `- ${m.question} I chose "${m.chosen}", the answer is "${m.correct}".`).join("\n");
          send(`In the quiz on ${quiz.topic} I got these wrong:\n${lines}\nExplain why, one at a time, and check I get it.`);
        }, "primary"));
      }
      actions.append(button("New quiz", () => startQuiz(quiz.topic), missed.length ? "" : "primary"));
      if (right >= Math.ceil(qs.length * 0.8)) {
        const learned = button("Mark as learned", async () => {
          learned.disabled = true;
          await post("/api/concepts/feedback", { name: quiz.topic, status: "learned" }).catch(() => {});
          learned.textContent = "Marked as learned";
        });
        actions.append(learned);
      }
      body.replaceChildren(score, ...(missed.length ? [list] : []), actions);
      toBottom();
      try {
        await post("/api/quiz/result", { topic: quiz.topic, items: answers });
      } catch (e) { /* the score still shows; it just is not in the note */ }
      window.dispatchEvent(new Event("coach:turn"));
    }

    card.addEventListener("keydown", e => {
      const n = "1234".indexOf(e.key) >= 0 ? "1234".indexOf(e.key) : "abcd".indexOf(e.key.toLowerCase());
      if (n < 0 || e.target.closest("input, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
      const opt = card.querySelector(`.quiz-opt[data-n="${n}"]:not(:disabled)`);
      if (opt) { e.preventDefault(); opt.click(); }
    });
    show();
  }

  window.startQuiz = startQuiz;
  // Chat messages like "quiz me" or "quiz me on joins" open a quiz instead of a reply.
  window.quizAsk = text => {
    const m = text.match(ASK);
    if (!m) return false;
    startQuiz((m[1] || "").trim());
    return true;
  };
})();
