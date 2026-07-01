// Bootstrap + a tiny hash router. Two views: new-job form and job progress.
import { el } from "./core/dom.js";
import * as endpoints from "./api/endpoints.js";
import { renderNewJob } from "./views/view-new-job.js";
import { renderJob } from "./views/view-job.js";

let main = null;
let meta = null;
let cleanup = null;

function header() {
  return el("div", { class: "topbar" },
    el("div", { class: "brand", html: "Web<b>Coder</b>" }),
    el("div", { class: "tagline" }, "vibe-code network configuration scripts"),
    el("div", { class: "spacer" }),
    el("div", { class: "agent-badge" }, meta ? `agent: ${meta.agent}` : ""));
}

function parseHash() {
  const m = (location.hash || "#/").match(/^#\/job\/(.+)$/);
  return m ? { view: "job", id: decodeURIComponent(m[1]) } : { view: "new" };
}

function route() {
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  const { view, id } = parseHash();
  if (view === "job") cleanup = renderJob(main, id, meta);
  else cleanup = renderNewJob(main, meta, (jobId) => { location.hash = `#/job/${jobId}`; });
}

async function boot() {
  const app = document.getElementById("app");
  try {
    meta = await endpoints.getMeta();
  } catch {
    meta = { agent: "unavailable", effort_levels: [], templates: [], default_effort: "medium" };
  }
  app.appendChild(header());
  main = el("main");
  app.appendChild(main);
  window.addEventListener("hashchange", route);
  route();
}

document.addEventListener("DOMContentLoaded", boot);
