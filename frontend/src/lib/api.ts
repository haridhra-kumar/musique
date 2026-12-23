import axios from "axios";

const rawBaseUrl = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");
const baseURL = rawBaseUrl
  ? rawBaseUrl.endsWith("/api")
    ? rawBaseUrl
    : `${rawBaseUrl}/api`
  : "/api";

const api = axios.create({
  baseURL,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const stored = localStorage.getItem("auth-storage");
  if (stored) {
    try {
      const parsed = JSON.parse(stored);
      const token = parsed?.state?.token;
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    } catch {
      // ignore parse errors
    }
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const reqUrl: string = error.config?.url || "";
    const isAuthEndpoint =
      reqUrl.includes("/auth/login") ||
      reqUrl.includes("/auth/register") ||
      reqUrl.includes("/auth/forgot-password") ||
      reqUrl.includes("/auth/reset-password") ||
      reqUrl.includes("/auth/verify-email") ||
      reqUrl.includes("/auth/resend-verification") ||
      reqUrl.includes("/auth/change-password");
    if (error.response?.status === 401 && !isAuthEndpoint) {
      localStorage.removeItem("auth-storage");
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export async function fetchAuthenticatedMediaUrl(mediaPath: string): Promise<string> {
  // mediaPath is e.g. "/api/media/reference/123" — strip "/api" prefix since axios baseURL already ends with "/api"
  const relative = mediaPath.startsWith("/api/") ? mediaPath.slice(4) : mediaPath;
  const resp = await api.get(relative, { responseType: "blob" });
  return URL.createObjectURL(resp.data);
}

// Auth
export const authApi = {
  register: (data: {
    email: string;
    name: string;
    password: string;
    role?: "student" | "teacher" | "org_admin";
    organisation_name?: string;
    organisation_description?: string;
    invite_code?: string;
    teacher_code?: string;
    studio_name?: string;
  }) => api.post("/auth/register", data),
  checkCode: (code: string) => api.get("/auth/check-code", { params: { code } }),
  login: (data: { email: string; password: string }) =>
    api.post("/auth/login", data),
  me: () => api.get("/auth/me"),
  verifyEmail: (token: string) => api.post("/auth/verify-email", { token }),
  resendVerification: (email?: string) =>
    api.post("/auth/resend-verification", email ? { email } : {}),
  forgotPassword: (email: string) =>
    api.post("/auth/forgot-password", { email }),
  validateResetToken: (token: string) =>
    api.get("/auth/reset-password/validate", { params: { token } }),
  resetPassword: (data: { token: string; new_password: string }) =>
    api.post("/auth/reset-password", data),
  changePassword: (data: { current_password: string; new_password: string }) =>
    api.post("/auth/change-password", data),
};

// Analysis
export const analyzeApi = {
  upload: (
    file: File,
    options?: {
      referenceFile?: File | null;
      keyMode?: "exact_key" | "allow_octave" | "allow_transposition";
    }
  ) => {
    const formData = new FormData();
    formData.append("file", file);
    if (options?.referenceFile) {
      formData.append("reference_file", options.referenceFile);
    }
    if (options?.keyMode) {
      formData.append("key_mode", options.keyMode);
    }
    return api.post("/analyze/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  status: (jobId: string) => api.get(`/analyze/${jobId}/status`),
  result: (jobId: string) => api.get(`/analyze/${jobId}/result`),
  regenerateAi: (jobId: string, force = false) =>
    api.post(`/analyze/${jobId}/ai-assessment/regenerate`, null, { params: { force } }),
};

// User
export const userApi = {
  history: () => api.get("/user/history"),
  progress: () => api.get("/user/progress"),
};

// Credits
export const creditsApi = {
  packs: () => api.get("/credits/packs"),
  purchase: (packId: string) => api.post("/credits/purchase", { pack_id: packId }),
};

// Organisations
export const orgApi = {
  create: (data: { name: string; description?: string }) => api.post("/orgs", data),
  current: () => api.get("/orgs/current"),
  update: (data: { name?: string; description?: string }) => api.patch("/orgs/current", data),
  regenerateCode: () => api.post("/orgs/current/regenerate-code"),
  updateCode: (code: string) => api.patch("/orgs/current/join-code", { code }),
  stats: () => api.get("/orgs/current/stats"),
  members: (role?: string) => api.get("/orgs/current/members", { params: role ? { role } : {} }),
  updateMember: (userId: string, data: { role?: string; status?: string }) =>
    api.patch(`/orgs/current/members/${userId}`, data),
  createInvitation: (data: { email?: string; role: "teacher" | "student"; class_id?: string }) =>
    api.post("/orgs/current/invitations", data),
  invitations: () => api.get("/orgs/current/invitations"),
  revokeInvitation: (inviteId: string) => api.delete(`/orgs/current/invitations/${inviteId}`),
  join: (code: string) => api.post("/orgs/join", { code }),
  leave: () => api.post("/orgs/leave"),
};

// Classes
export const classesApi = {
  list: (includeArchived = false) =>
    api.get("/classes", { params: { include_archived: includeArchived } }),
  create: (data: { name: string; description?: string; instrument_focus?: string }) =>
    api.post("/classes", data),
  detail: (classId: string) => api.get(`/classes/${classId}`),
  update: (classId: string, data: { name?: string; description?: string; instrument_focus?: string; archived?: boolean }) =>
    api.patch(`/classes/${classId}`, data),
  regenerateCode: (classId: string) => api.post(`/classes/${classId}/regenerate-code`),
  assignTeacher: (classId: string, data: { teacher_id?: string; email?: string }) =>
    api.post(`/classes/${classId}/teachers`, data),
  removeTeacher: (classId: string, teacherId: string) =>
    api.delete(`/classes/${classId}/teachers/${teacherId}`),
  addStudent: (classId: string, data: { student_id?: string; email?: string }) =>
    api.post(`/classes/${classId}/students`, data),
  removeStudent: (classId: string, studentId: string) =>
    api.delete(`/classes/${classId}/students/${studentId}`),
  leave: (classId: string) => api.post(`/classes/${classId}/leave`),
  studentHistory: (classId: string, studentId: string) =>
    api.get(`/classes/${classId}/students/${studentId}/history`),
};

// Assignments & Reference Tracks
export const assignmentsApi = {
  uploadReferenceTrack: (file: File, title: string) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", title);
    return api.post("/assignments/reference-tracks", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  referenceTracks: () => api.get("/assignments/reference-tracks"),
  referenceTrack: (trackId: string) => api.get(`/assignments/reference-tracks/${trackId}`),
  teacherDashboard: () => api.get("/assignments/dashboard/teacher"),
  studentDashboard: () => api.get("/assignments/dashboard/student"),
  list: (params?: { class_id?: string; status_filter?: string }) =>
    api.get("/assignments", { params }),
  create: (data: {
    title: string;
    instructions?: string;
    class_id?: string;
    reference_track_id?: string;
    due_date?: string | null;
    target_mode: "class" | "selected_students";
    target_student_ids?: string[];
    status: "draft" | "published";
    allow_resubmission?: boolean;
    key_mode?: "exact_key" | "allow_octave" | "allow_transposition";
  }) => api.post("/assignments", data),
  detail: (assignmentId: string) => api.get(`/assignments/${assignmentId}`),
  update: (assignmentId: string, data: Record<string, unknown>) =>
    api.patch(`/assignments/${assignmentId}`, data),
  archiveOrDelete: (assignmentId: string) => api.delete(`/assignments/${assignmentId}`),
};

// Submissions & Feedback
export const submissionsApi = {
  submit: (assignmentId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return api.post(`/assignments/${assignmentId}/submit`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  listForAssignment: (assignmentId: string, filterBy?: string) =>
    api.get(`/assignments/${assignmentId}/submissions`, {
      params: filterBy ? { filter_by: filterBy } : {},
    }),
  reviewQueue: (filterBy?: string) =>
    api.get("/submissions/reviews/queue", {
      params: filterBy ? { filter_by: filterBy } : {},
    }),
  status: (submissionId: string) => api.get(`/submissions/${submissionId}/status`),
  detail: (submissionId: string) => api.get(`/submissions/${submissionId}`),
  saveReview: (submissionId: string, data: { teacher_overall_feedback?: string; mark_reviewed?: boolean }) =>
    api.put(`/submissions/${submissionId}/review`, data),
  addComment: (
    submissionId: string,
    data: { start_seconds: number; end_seconds: number; comment_text: string; category: string; voice_file?: File }
  ) => {
    const formData = new FormData();
    formData.append("start_seconds", String(data.start_seconds));
    formData.append("end_seconds", String(data.end_seconds));
    formData.append("comment_text", data.comment_text);
    formData.append("category", data.category);
    if (data.voice_file) {
      formData.append("voice_file", data.voice_file);
    }
    return api.post(`/submissions/${submissionId}/comments`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  updateComment: (
    submissionId: string,
    commentId: string,
    data: { start_seconds?: number; end_seconds?: number; comment_text?: string; category?: string }
  ) => api.patch(`/submissions/${submissionId}/comments/${commentId}`, data),
  deleteComment: (submissionId: string, commentId: string) =>
    api.delete(`/submissions/${submissionId}/comments/${commentId}`),
  regenerateAi: (submissionId: string, force = false) =>
    api.post(`/submissions/${submissionId}/ai-assessment/regenerate`, null, { params: { force } }),
};

export default api;
