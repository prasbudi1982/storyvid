// VITE_API_BASE kosong ("") = alamat yang sama dengan halaman (lewat proxy /api di vite.config.js).
// Tidak diisi sama sekali = langsung ke port 5050 di host yang sama.
export const API_BASE =
  import.meta.env.VITE_API_BASE ??
  `${window.location.protocol}//${window.location.hostname}:5050`;

const PROJECT_KEY = "storyvid_project";
let currentProject = "default";
try { currentProject = localStorage.getItem(PROJECT_KEY) || "default"; } catch (_) { }

export const getProject = () => currentProject;

export function setProject(name) {
  currentProject = name || "default";
  try { localStorage.setItem(PROJECT_KEY, currentProject); } catch (_) { }
}

export function mediaUrl(path, params = {}) {
  const q = new URLSearchParams({ project: currentProject, ...params });
  return `${API_BASE}${path}${path.includes("?") ? "&" : "?"}${q.toString()}`;
}

export async function api(path, { method = "GET", json, form, raw = false } = {}) {
  const opts = { method, headers: { "X-Project": currentProject } };
  if (json) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(json);
  }
  if (form) opts.body = form;

  const res = await fetch(`${API_BASE}${path}`, opts);
  if (raw) return res;

  let data = null;
  try { data = await res.json(); } catch (_) { }

  if (!res.ok || (data && data.ok === false)) {
    throw new Error((data && data.error) || `HTTP ${res.status}`);
  }
  return data;
}
