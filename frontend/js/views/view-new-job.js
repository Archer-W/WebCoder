// New-job form: prompt / upload / template / effort / interactive -> POST /api/jobs.
import { el, mount } from "../core/dom.js";
import { createJob } from "../api/endpoints.js";

export function renderNewJob(main, meta, onCreated) {
  const efforts = meta.effort_levels || [];
  const templates = meta.templates || [];
  const defaultEffort = meta.default_effort || "medium";

  const notice = el("div");
  const promptEl = el("textarea", {
    placeholder: "Describe the network-configuration scripts you need. e.g. “Generate scripts that cap PRB utilisation at 80% and alarm on RRC setup failure rate > 2%.”",
  });
  const fileEl = el("input", { type: "file", accept: ".docx,.pdf,.txt,.md" });

  const templateEl = el("select", {},
    el("option", { value: "" }, "— none (start from scratch) —"),
    ...templates.map((t) => el("option", { value: t.id }, t.name)));

  const effortEl = el("select", {},
    ...efforts.map((e) => el("option", { value: e.key, selected: e.key === defaultEffort }, e.name)));
  const effortHint = el("div", { class: "hint" });
  const syncEffortHint = () => {
    const e = efforts.find((x) => x.key === effortEl.value);
    effortHint.textContent = e ? e.description : "";
  };
  effortEl.addEventListener("change", syncEffortHint);
  syncEffortHint();

  const interactiveEl = el("input", { type: "checkbox" });

  const submitBtn = el("button", { class: "primary", type: "submit" }, "Generate repository");

  async function submit(ev) {
    ev.preventDefault();
    mount(notice, null);
    if (!promptEl.value.trim() && !(fileEl.files && fileEl.files.length)) {
      mount(notice, el("div", { class: "notice err" }, "Enter a prompt or upload a spec document."));
      return;
    }
    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting…";
    const fd = new FormData();
    fd.append("prompt", promptEl.value);
    fd.append("effort", effortEl.value);
    fd.append("interactive", interactiveEl.checked ? "true" : "false");
    if (templateEl.value) fd.append("template_id", templateEl.value);
    if (fileEl.files && fileEl.files[0]) fd.append("file", fileEl.files[0]);
    try {
      const { job_id } = await createJob(fd);
      onCreated(job_id);
    } catch (e) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Generate repository";
      mount(notice, el("div", { class: "notice err" }, e.message || "Submission failed."));
    }
  }

  const form = el("form", { class: "card", onsubmit: submit },
    el("h1", {}, "New generation job"),
    el("p", { class: "sub" }, "Describe what you need or upload a spec. The agent builds the code on a template; you download the finished repo."),
    notice,
    el("div", { class: "field" },
      el("label", {}, "Requirements prompt"),
      promptEl),
    el("div", { class: "field" },
      el("label", {}, "…or upload a spec (optional)"),
      fileEl,
      el("div", { class: "hint" }, "Word (.docx), PDF, or text. Merged with the prompt above.")),
    el("div", { class: "row" },
      el("div", { class: "field" },
        el("label", {}, "Template"),
        templateEl,
        el("div", { class: "hint" }, templates.length ? "Env-library template to build on." : "No templates uploaded yet.")),
      el("div", { class: "field" },
        el("label", {}, "Effort"),
        effortEl,
        effortHint)),
    el("div", { class: "field" },
      el("div", { class: "check" },
        interactiveEl,
        el("div", { class: "body" },
          el("label", {}, "Let the agent ask me clarifying questions"),
          el("div", { class: "hint" }, "Off = fully hands-free (documented assumptions). On = it asks only if genuinely needed.")))),
    el("div", { class: "actions" },
      el("div", { class: "spacer" }),
      submitBtn));

  mount(main, form);
  return () => {};
}
