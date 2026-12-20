import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_URL || "/api";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("campussathi_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const path = window.location.pathname;
      if (path !== "/login" && path !== "/register") {
        localStorage.removeItem("campussathi_token");
        localStorage.removeItem("campussathi_user");
        window.dispatchEvent(new Event("campussathi:unauthorized"));
      }
    }
    return Promise.reject(error);
  }
);

export function getApiErrorMessage(err, fallback = "Something went wrong. Please try again.") {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join(", ");
  }
  return err?.message || fallback;
}

export const authApi = {
  login: (payload) => api.post("/auth/login", payload).then((r) => r.data),
  register: (payload) => api.post("/auth/register", payload).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data),
};

export const adminApi = {
  getDashboard: () => api.get("/admin/dashboard").then((r) => r.data),
  getAnalytics: () => api.get("/admin/analytics").then((r) => r.data),
  getActivityLogs: (limit = 60) =>
    api.get("/admin/activity-logs", { params: { limit } }).then((r) => r.data),
  listDocuments: (params = {}) =>
    api.get("/admin/documents", { params }).then((r) => r.data),
  uploadDocument: (formData, onUploadProgress) =>
    api
      .post("/admin/documents/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress,
      })
      .then((r) => r.data),
  updateDocument: (id, data) =>
    api.put(`/admin/documents/${id}`, data).then((r) => r.data),
  deleteDocument: (id) => api.delete(`/admin/documents/${id}`),
  listUsers: (params = {}) => api.get("/admin/users", { params }).then((r) => r.data),
  createUser: (payload) => api.post("/admin/users", payload).then((r) => r.data),
  updateUserStatus: (id, isActive) =>
    api.put(`/admin/users/${id}/status`, { is_active: isActive }).then((r) => r.data),
};

export const teacherApi = {
  getDashboard: () => api.get("/teacher/dashboard").then((r) => r.data),
  listDocuments: (params = {}) =>
    api.get("/teacher/documents", { params }).then((r) => r.data),
  uploadDocument: (formData, onUploadProgress) =>
    api
      .post("/teacher/documents/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress,
      })
      .then((r) => r.data),
  updateDocument: (id, data) =>
    api.put(`/teacher/documents/${id}`, data).then((r) => r.data),
  deleteDocument: (id) => api.delete(`/teacher/documents/${id}`),
};

export const studentApi = {
  getDashboard: () => api.get("/student/dashboard").then((r) => r.data),
  listDocuments: (params = {}) =>
    api.get("/student/documents", { params }).then((r) => r.data),
};

export const documentsApi = {
  getStatus: (id) => api.get(`/documents/${id}/status`).then((r) => r.data),
  reprocess: (id) => api.post(`/documents/${id}/reprocess`).then((r) => r.data),
  preview: (id) => api.get(`/documents/${id}/preview`).then((r) => r.data),
  downloadBlob: (id) =>
    api.get(`/documents/${id}/download`, { responseType: "blob" }).then((r) => r.data),
};

export const aiApi = {
  chat: (payload) => api.post("/ai/chat", payload).then((r) => r.data),
  listSessions: (search = "") =>
    api.get("/ai/chat/sessions", { params: search ? { search } : {} }).then((r) => r.data),
  getSession: (sessionId) => api.get(`/ai/chat/${sessionId}`).then((r) => r.data),
  deleteSession: (sessionId) => api.delete(`/ai/chat/${sessionId}`),

  async streamChat(payload, { onToken, onDone, onError }) {
    const token = localStorage.getItem("campussathi_token");
    const response = await fetch(`${API_BASE_URL}/ai/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      let detail = "Failed to connect to CampusSathi AI.";
      try {
        const errJson = await response.json();
        detail = errJson.detail || detail;
      } catch {
        // ignore JSON parse failure
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split("\n\n");
      buffer = events.pop() || "";

      for (const evt of events) {
        const line = evt.trim();
        if (!line.startsWith("data:")) continue;
        const rawJson = line.slice(5).trim();
        if (!rawJson) continue;
        const parsed = JSON.parse(rawJson);
        if (parsed.type === "token" && onToken) {
          onToken(parsed.content);
        } else if (parsed.type === "done" && onDone) {
          onDone(parsed);
        } else if (parsed.type === "error" && onError) {
          onError(parsed.detail || "AI generation error.");
        }
      }
    }
  },
};

export default api;
