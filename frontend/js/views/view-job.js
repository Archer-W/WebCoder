// Job view: live progress (SSE), conditional clarify panel, download when done.
import { clear, el, mount } from "../core/dom.js";
import { answerJob, cancelJob, downloadUrl, eventsUrl, getJob } from "../api/endpoints.js";

const PHASES = ["ingest", "prepare", "clarify", "build", "review", "fix", "verify", "package", "done"];

export function renderJob(main, jobId, meta) {
  // -- static shell --
  const badge = el("span", { class: "badge queued" }, "queued");
  const bar = el("span", { style: "width:0%" });
  const phaseMsg = el("div", { class: "phase-msg" });
  const steps = el("div", { class: "steps" },
    ...PHASES.map((p) => el("div", { class: "step", dataset: { phase: p } }, p)));
  const logEl = el("div", { class: "log" });
  const clarifyHost = el("div");
  const actions = el("div", { class: "actions" });

  const view = el("div", {},
    el("div", { class: "card" },
      el("div", { class: "job-head" },
        el("h1", {}, "Generation job"),
        badge,
        el("span", { class: "muted", style: "margin-left:auto;font-family:var(--mono)" }, jobId.slice(0, 8))),
      el("div", { class: "progress" }, bar),
      phaseMsg,
      steps,
      clarifyHost,
      actions),
    el("div", { class: "card" },
      el("label", { style: "font-weight:600;display:block;margin-bottom:8px" }, "Activity"),
      logEl));
  mount(main, view);

  // -- helpers --
  function appendLog(kind, text) {
    if (!text) return;
    const cls = { tool: "l-tool", result: "l-result", question: "l-question",
                  phase: "l-phase", error: "l-error" }[kind] || "";
    logEl.appendChild(el("div", { class: cls }, text));
    logEl.scrollTop = logEl.scrollHeight;
  }

  function setSteps(current) {
    const idx = PHASES.indexOf(current);
    for (const s of steps.children) {
      const i = PHASES.indexOf(s.dataset.phase);
      s.className = "step" + (i === idx ? " active" : i >= 0 && i < idx ? " done" : "");
    }
  }

  function renderActions(v) {
    clear(actions);
    if (v.download_ready) {
      actions.appendChild(el("a", { class: "btn primary", href: downloadUrl(jobId) }, "⬇ Download repository (.zip)"));
    }
    if (v.status === "running" || v.status === "awaiting_input" || v.status === "queued") {
      actions.appendChild(el("button", { onclick: onCancel }, "Cancel"));
    }
    actions.appendChild(el("div", { class: "spacer" }));
    actions.appendChild(el("a", { class: "btn", href: "#/" }, "New job"));
  }

  function renderClarify(v) {
    clear(clarifyHost);
    if (v.status !== "awaiting_input" || !(v.questions && v.questions.length)) return;
    const selected = {};
    const card = el("div", { class: "card clarify" },
      el("h2", {}, "A few clarifications"),
      el("div", { class: "muted" }, "The agent needs these to proceed. Answer and continue."));
    for (const q of v.questions) {
      const input = el("input", { type: "text", placeholder: "Your answer…" });
      const opts = el("div", { class: "opts" },
        ...(q.options || []).map((o) =>
          el("button", { type: "button", onclick: () => { input.value = o; for (const b of opts.children) b.className = ""; } }, o)));
      selected[q.id] = input;
      card.appendChild(el("div", { class: "q" },
        el("div", { class: "qtext" }, q.question),
        opts.children.length ? opts : null,
        input));
    }
    const submit = el("button", { class: "primary", onclick: async () => {
      submit.disabled = true;
      const answers = v.questions.map((q) => ({ id: q.id, answer: selected[q.id].value || "" }));
      try { await answerJob(jobId, answers); clear(clarifyHost); appendLog("phase", "Answers submitted — continuing."); }
      catch (e) { submit.disabled = false; appendLog("error", "Failed to submit answers: " + (e.message || "")); }
    } }, "Submit answers & continue");
    card.appendChild(el("div", { class: "actions", style: "margin-top:12px" }, submit));
    clarifyHost.appendChild(card);
  }

  function applyView(v) {
    badge.className = "badge " + v.status;
    badge.textContent = v.status.replace("_", " ");
    bar.style.width = Math.round((v.progress || 0) * 100) + "%";
    phaseMsg.textContent = v.message || "";
    setSteps(v.phase);
    renderActions(v);
    renderClarify(v);
    if (v.error) {
      if (!view.querySelector(".notice.err"))
        view.firstChild.insertBefore(el("div", { class: "notice err" }, v.error), view.firstChild.children[1]);
    }
  }

  async function refresh() {
    try { applyView(await getJob(jobId)); } catch (e) { appendLog("error", e.message || "lookup failed"); }
  }

  async function onCancel() {
    try { await cancelJob(jobId); } catch (e) { appendLog("error", e.message || "cancel failed"); }
  }

  // -- initial state + live stream --
  refresh();
  let es = null;
  try {
    es = new EventSource(eventsUrl(jobId));
    es.onmessage = (msg) => {
      let ev;
      try { ev = JSON.parse(msg.data); } catch { return; }
      if (ev.type === "phase") {
        setSteps(ev.phase);
        if (typeof ev.progress === "number") bar.style.width = Math.round(ev.progress * 100) + "%";
        if (ev.message) { phaseMsg.textContent = ev.message; appendLog("phase", "▸ " + ev.message); }
      } else if (ev.type === "log") {
        appendLog(ev.event, (ev.tool ? `[${ev.tool}] ` : "") + (ev.text || ""));
      } else if (ev.type === "status") {
        refresh();
      } else if (ev.type === "final") {
        refresh();
        if (es) { es.close(); es = null; }
      }
    };
    es.onerror = () => { /* stream closed by server on completion; refresh once */ refresh(); };
  } catch { /* EventSource unsupported -> rely on refresh */ }

  return () => { if (es) es.close(); };
}
