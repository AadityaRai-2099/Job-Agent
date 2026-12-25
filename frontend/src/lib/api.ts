import type {
  JobList,
  JobStats,
  SearchProfile,
  SearchProfileInput,
  SearchRun,
  MatchBatch,
  Site,
  Track,
  User,
  ResumeVersion,
  ResumeProfile,
  PIIIn,
  PIIOut,
} from "@/lib/api-contract";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      ...(init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? body.detail
        : null;
    const message =
      typeof detail === "string"
        ? detail
        : typeof detail === "object" && detail !== null
          ? JSON.stringify(detail)
          : `Request failed (${response.status})`;
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  me: () => request<User>("/auth/me"),
  login: (body: { username: string; password: string; date_of_birth?: string }) =>
    request<User>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
  register: (body: { username: string; password: string; date_of_birth: string }) =>
    request<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  jobs: (filters: { status?: string; sort?: "newest" | "trust" | "salary" | "match"; limit?: number } = {}) => {
    const params = new URLSearchParams({ limit: String(filters.limit ?? 100), sort: filters.sort ?? "newest" });
    if (filters.status) params.set("status", filters.status);
    return request<JobList>(`/jobs?${params.toString()}`);
  },
  stats: () => request<JobStats[]>("/jobs/stats"),
  tracks: () => request<Track[]>("/tracks"),
  uploadResume: (file: File, trackTag: string, profileId?: number) => {
    const body = new FormData();
    body.append("file", file);
    body.append("track_tag", trackTag);
    body.append("label", file.name.replace(/\.[^.]+$/, "") || "Uploaded résumé");
    if (profileId !== undefined) body.append("profile_id", String(profileId));
    return request<ResumeVersion>("/resume-profiles/upload", {
      method: "POST",
      body,
    });
  },
  activateResumeVersion: (profileId: number, versionNo: number) =>
    request<ResumeVersion>(`/resume-profiles/${profileId}/versions/${versionNo}/activate`, { method: "POST" }),
  resumeProfiles: () => request<ResumeProfile[]>("/resume-profiles"),
  profilePii: () => request<PIIOut>("/profile/pii"),
  saveProfilePii: (body: PIIIn) =>
    request<PIIOut>("/profile/pii", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  searchProfiles: () => request<SearchProfile[]>("/search/profiles"),
  runs: () => request<SearchRun[]>("/search/runs"),
  sites: () => request<Site[]>("/search/sites"),
  createSearchProfile: (body: SearchProfileInput) =>
    request<SearchProfile>("/search/profiles", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateSearchProfile: (profileId: number, body: SearchProfileInput) =>
    request<SearchProfile>(`/search/profiles/${profileId}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  startSearch: (profileId: number) =>
    request<SearchRun>(`/search/profiles/${profileId}/runs`, { method: "POST" }),
  matchNextBatch: (runId: number) =>
    request<MatchBatch>(`/search/runs/${runId}/match-next`, { method: "POST" }),
};
