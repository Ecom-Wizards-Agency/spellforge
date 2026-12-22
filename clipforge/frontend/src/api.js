const API_BASE = '/api';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let errMsg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data.error) errMsg = data.error;
    } catch {
      const txt = await res.text();
      if (txt) errMsg = txt;
    }
    throw new Error(errMsg);
  }
  return res.json();
}

export const api = {
  health: () => request('/health'),
  getPresets: () => request('/presets'),
  getSettings: () => request('/settings'),
  updateSettings: (payload) =>
    request('/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getLibrary: () => request('/library'),
  rescanLibrary: () => request('/library/rescan', { method: 'POST' }),
  listProjects: () => request('/projects'),
  createProject: (payload) =>
    request('/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    }),
  createDemoProject: () => request('/projects/demo', { method: 'POST' }),
  getProject: (id) => request(`/projects/${id}`),
  updateProject: (id, payload) =>
    request(`/projects/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteProject: (id) => request(`/projects/${id}`, { method: 'DELETE' }),
  uploadMedia: async (projectId, role, files) => {
    const fd = new FormData();
    for (const f of files) {
      fd.append('file', f);
    }
    return request(`/projects/${projectId}/upload?role=${encodeURIComponent(role)}`, {
      method: 'POST',
      body: fd,
    });
  },
  analyzeSilence: (projectId, silenceSettings) =>
    request(`/projects/${projectId}/analyze-silence`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(silenceSettings || {}),
    }),
  transcribe: (projectId) =>
    request(`/projects/${projectId}/transcribe`, { method: 'POST' }),
  autoEdit: (projectId, payload) =>
    request(`/projects/${projectId}/auto-edit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    }),
  startRender: (projectId) =>
    request(`/projects/${projectId}/render`, { method: 'POST' }),
  getRenderStatus: (projectId) => request(`/projects/${projectId}/render-status`),
  mediaUrl: (absPath) =>
    absPath ? `${API_BASE}/media?path=${encodeURIComponent(absPath)}` : '',
  downloadRenderUrl: (projectId) => `${API_BASE}/projects/${projectId}/download-render`,
  exportSubtitlesUrl: (projectId, fmt = 'srt') =>
    `${API_BASE}/projects/${projectId}/export-subtitles?format=${encodeURIComponent(fmt)}`,
};
