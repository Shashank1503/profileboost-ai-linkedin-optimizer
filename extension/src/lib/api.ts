// Typed client for the local backend. All requests target localhost; nothing
// is sent anywhere else.

import type {
  HealthResponse,
  IntakeAnswerResponse,
  IntakeStartResponse,
  ProfileImport,
  ProfileResponse,
  Recommendation,
  RecommendationReport,
  RefineResponse,
  RefineThread,
} from "./types";

export const BACKEND_URL = "http://localhost:8000";

export class BackendError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${BACKEND_URL}${path}`, init);
  } catch {
    throw new BackendError(
      "Cannot reach the local engine. Start the backend on http://localhost:8000."
    );
  }
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const body = await resp.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* ignore non-JSON error bodies */
    }
    throw new BackendError(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  importProfile: (profile: ProfileImport) =>
    request<ProfileResponse>("/profile/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    }),

  importProfileText: (
    text: string,
    sections: Record<string, string>,
    sectionsFound: string[]
  ) =>
    request<ProfileResponse>("/profile/import_text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, sections, sections_found: sectionsFound }),
    }),

  getProfile: () => request<ProfileResponse>("/profile"),

  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ProfileResponse>("/ingest/resume", {
      method: "POST",
      body: form,
    });
  },

  startIntake: () =>
    request<IntakeStartResponse>("/intake/start", { method: "POST" }),

  answerIntake: (sessionId: number, answer: string) =>
    request<IntakeAnswerResponse>("/intake/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, answer }),
    }),

  generateRecommendations: () =>
    request<RecommendationReport>("/recommendations/generate", {
      method: "POST",
    }),

  getRecommendations: () =>
    request<RecommendationReport>("/recommendations"),

  refineRecommendation: (recId: string, instruction: string) =>
    request<RefineResponse>(`/recommendations/${recId}/refine`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction }),
    }),

  getRefineThread: (recId: string) =>
    request<RefineThread>(`/recommendations/${recId}/thread`),

  revertRecommendation: (recId: string) =>
    request<Recommendation>(`/recommendations/${recId}/revert`, {
      method: "POST",
    }),

  deleteData: () => request<{ status: string }>("/data", { method: "DELETE" }),
};
