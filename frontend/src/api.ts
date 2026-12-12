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
  play_status: PlayStatus | "";
  list_name: string | null;
  status: "pending" | "running" | "needs_input" | "ready" | "done" | "failed";
  error: string | null;
  candidates: Candidate[];
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return (await response.json()) as T;
}

export const listJobs = (): Promise<Job[]> => request<Job[]>("/api/jobs");

export const addJob = (
  title: string,
  status: PlayStatus | "",
  listName: string,
): Promise<unknown> =>
  request("/api/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, status: status || null, list_name: listName || null }),
  });

export const retryJob = (id: number): Promise<unknown> =>
  request(`/api/jobs/${id}/retry`, { method: "POST" });

export const resolveJob = (id: number, answer: { slug: string } | { title: string }): Promise<unknown> =>
  request(`/api/jobs/${id}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(answer),
  });
