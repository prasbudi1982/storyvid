// Fetch wrapper terpusat. Satu-satunya tempat yang tahu API_BASE.

export const API_BASE =
  import.meta.env.VITE_API_BASE ||
  `${window.location.protocol}//${window.location.hostname}:5000`;

// Projek aktif: dikirim ke backend lewat header X-Project (fetch) atau ?project= (URL media).
const PROJECT_KEY = "storyvid_project";
let currentProject = "default";
try { currentProject = localStorage.getItem(PROJECT_KEY) || "default"; } catch (_) { /* storage tidak tersedia */ }

export const getProject = () => currentProject;

export function setProject(name) {
  currentProject = name || "default";
  try { localStorage.setItem(PROJECT_KEY, currentProject); } catch (_) { /* abaikan */ }
}

/** URL media/unduhan (img, video, a href) yang membawa projek. params.project menimpa projek aktif. */
export function mediaUrl(path, params = {}) {
  const q = new URLSearchParams({ project: currentProject, ...params });
  return `${API_BASE}${path}${path.includes("?") ? "&" : "?"}${q.toString()}`;
}

/**
 * Panggil endpoint backend.
 * @param {string} path      path relatif, mis. "/api/status"
 * @param {object} [opts]
 * @param {string} [opts.method="GET"]
 * @param {object} [opts.json]  body JSON (otomatis set Content-Type)
 * @param {FormData} [opts.form] body FormData (multipart)
 * @param {boolean} [opts.raw=false] kembalikan Response mentah (mis. blob audio)
 * @returns {Promise<any>} JSON body (atau Response jika raw=true)
 */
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
  try { data = await res.json(); } catch (_) { /* non-JSON */ }

  if (!res.ok || (data && data.ok === false)) {
    throw new Error((data && data.error) || `HTTP ${res.status}`);
  }
  return data;
}
