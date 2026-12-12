// SPDX-License-Identifier: GPL-3.0-or-later

export const PLAY_STATUSES = ["Played", "Playing", "Backlog", "Wishlist"] as const;
export type PlayStatus = (typeof PLAY_STATUSES)[number];

export interface Candidate {
  name: string;
  slug: string;
  year: number | null;
}

export interface Job {
  id: number;
  title: string;
  /** Game name for jobs queued by Steam app ID, once known. */
  name: string | null;
  play_status: PlayStatus | "";
  list_name: string | null;
  status: "pending" | "running" | "needs_input" | "ready" | "done" | "failed";
  error: string | null;
  /** Set once done: added, already (nothing to change) or skipped (left alone on purpose). */
  outcome: "added" | "already" | "skipped" | null;
  candidates: Candidate[];
  /** Matched, but rated low: waiting for the user's approval. */
  held: boolean;
  /** Set when the job was queued by Steam app ID or URL. */
  appid: number | null;
  created_at: string;
}

export type SteamSource = "library" | "wishlist";

export interface SteamGame {
  appid: number;
  name: string | null;
  playtime_minutes: number | null;
  /** Whether IGDB links this app ID to a game. */
  known: boolean;
  dlc: boolean;
  /** Steam's review label, if it is at or below the warning threshold. */
  low_review: string | null;
  /** Shown as information only; Early Access never holds a game. */
  early_access: boolean;
}

export interface Summary {
  total: number;
  added: number;
  already: number;
  waiting: number;
  attention: number;
}

export interface Settings {
  max_steam_score: number;
  min_backloggd_rating: number;
  /** 1 to include Steam DLC in imports; off leaves it unticked and out. */
  import_dlc: number;
}

export interface BannedApp {
  appid: number;
  name: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(
      typeof body?.detail === "string" ? body.detail : `${path} returned ${response.status}`,
    );
  }
  return (await response.json()) as T;
}

const post = <T>(path: string, body: unknown): Promise<T> =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const previewSteam = (
  profile: string,
  source: SteamSource,
): Promise<{ games: SteamGame[]; banned: number }> =>
  post("/api/steam/preview", { profile, source });

export const readSteamLinks = (
  text: string,
): Promise<{ games: SteamGame[]; packages: number; banned: number }> =>
  post("/api/steam/links", { text });

export const importSteam = (
  games: SteamGame[],
  status: PlayStatus | "",
  listName: string,
  onlyNew: boolean,
  batch: string,
): Promise<{ added: number; skipped: number }> =>
  post("/api/steam/import", {
    games: games.map(({ appid, name, dlc }) => ({ appid, name, dlc })),
    status: status || null,
    list_name: listName || null,
    only_new: onlyNew,
    batch,
  });

export const listJobs = (): Promise<Job[]> => request<Job[]>("/api/jobs");

export const addJob = (
  title: string,
  status: PlayStatus | "",
  listName: string,
  batch: string,
): Promise<unknown> =>
  request("/api/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, status: status || null, list_name: listName || null, batch }),
  });

export const retryJob = (id: number): Promise<unknown> =>
  request(`/api/jobs/${id}/retry`, { method: "POST" });

export const resolveJob = (id: number, answer: { slug: string } | { title: string }): Promise<unknown> =>
  request(`/api/jobs/${id}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(answer),
  });

export const removeJob = (id: number): Promise<unknown> =>
  request(`/api/jobs/${id}`, { method: "DELETE" });

export const cancelWaiting = (): Promise<{ removed: number }> =>
  request("/api/jobs/cancel-waiting", { method: "POST" });

export const clearQueue = (): Promise<{ removed: number }> =>
  request("/api/jobs/clear", { method: "POST" });

export const getLists = (): Promise<{ names: string[]; fetched_at: string | null }> =>
  request("/api/lists");

export const requestListRefresh = (): Promise<unknown> =>
  request("/api/lists/refresh", { method: "POST" });

export const listBanned = (): Promise<BannedApp[]> => request<BannedApp[]>("/api/banned");

export const banApp = (appid: number, name: string | null): Promise<unknown> =>
  post("/api/banned", { appid, name });

export const unbanApp = (appid: number): Promise<unknown> =>
  request(`/api/banned/${appid}`, { method: "DELETE" });

export const approveJob = (id: number): Promise<unknown> =>
  request(`/api/jobs/${id}/approve`, { method: "POST" });

export const getSummary = (): Promise<Summary> => request<Summary>("/api/summary");

export const getSettings = (): Promise<Settings> => request<Settings>("/api/settings");

export const saveSettings = (settings: Settings): Promise<Settings> =>
  request("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });

export const checkService = (service: string): Promise<{ online: boolean; ms: number | null }> =>
  request<{ online: boolean; ms: number | null }>(`/api/health/${service}`);
