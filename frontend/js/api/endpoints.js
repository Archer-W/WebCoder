// The only module that knows backend URLs/shapes. If the API changes, edit here.
import { API_BASE } from "../config.js";
import { getJSON, postForm, postJSON } from "./client.js";

export const getMeta = () => getJSON("/meta");

// body is a FormData: prompt, effort, interactive, template_id, file
export const createJob = (formData) => postForm("/jobs", formData);

export const getJob = (id) => getJSON(`/jobs/${encodeURIComponent(id)}`);

export const answerJob = (id, answers) =>
  postJSON(`/jobs/${encodeURIComponent(id)}/answers`, { answers });

export const cancelJob = (id) => postJSON(`/jobs/${encodeURIComponent(id)}/cancel`, {});

// EventSource URL for live progress (SSE).
export const eventsUrl = (id) => `${API_BASE}/jobs/${encodeURIComponent(id)}/events`;

// Direct download link (the browser navigates to it).
export const downloadUrl = (id) => `${API_BASE}/jobs/${encodeURIComponent(id)}/download`;
