import type { components } from "@/lib/generated-api";

export type User = components["schemas"]["UserOut"];
export type Track = components["schemas"]["TrackOut"];
export type SearchProfileInput = components["schemas"]["SearchProfileIn"];
export type SearchProfile = components["schemas"]["SearchProfileOut"];
export type SearchRun = components["schemas"]["SearchRunOut"];
export type MatchBatch = components["schemas"]["MatchBatchOut"];
export type Job = components["schemas"]["JobSummary"];
export type JobList = components["schemas"]["JobList"];
export type JobStats = components["schemas"]["JobStatsOut"];
export type Site = components["schemas"]["SiteOut"];
export type ResumeVersion = components["schemas"]["VersionOut"];
export type ResumeProfile = components["schemas"]["ResumeProfileOut"];
export type PIIIn = components["schemas"]["PIIIn"];
export type PIIOut = components["schemas"]["PIIOut"];
