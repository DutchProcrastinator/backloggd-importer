// SPDX-License-Identifier: GPL-3.0-or-later
import { type ClipboardEvent, type FormEvent, useCallback, useEffect, useState } from "react";
import {
  addJob,
  type Job,
  listJobs,
  PLAY_STATUSES,
  type PlayStatus,
  resolveJob,
  retryJob,
} from "./api";
import { pastedPage } from "./pastedPage";
import { SteamImport } from "./SteamImport";
import { FIELD } from "./styles";

const POLL_MS = 3000;
const TABS = [
  ["titles", "Titles and URLs"],
  ["steam", "Steam import"],
] as const;
type Tab = (typeof TABS)[number][0];
const STATE_COLOR: Record<Job["status"], string> = {
  pending: "text-slate-500",
  running: "text-blue-600 dark:text-blue-400",
  needs_input: "text-amber-700 dark:text-amber-400",
  ready: "text-slate-500",
  done: "text-green-700 dark:text-green-400",
  failed: "text-red-700 dark:text-red-400",
};

interface ReviewProps {
  job: Job;
  onAnswer: (answer: { slug: string } | { title: string }) => void;
}

/** Lets the user pick the right game, or type a better title, for an unmatched job. */
function Review({ job, onAnswer }: ReviewProps) {
  const [title, setTitle] = useState(job.name ?? job.title);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (title.trim()) onAnswer({ title: title.trim() });
  }

  return (
    <div className="mt-2 space-y-2">
      {job.candidates.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {job.candidates.map((c) => (
            <button
              key={c.slug}
              type="button"
              className={FIELD}
              onClick={() => onAnswer({ slug: c.slug })}
            >
              {c.name}
              {c.year !== null && ` (${c.year})`}
            </button>
          ))}
        </div>
      )}
      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label={`Corrected title or Steam URL for ${job.name ?? job.title}`}
          className={`min-w-0 flex-1 ${FIELD}`}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <button type="submit" className="underline">
          Search again
        </button>
      </form>
    </div>
  );
}

export function App() {
  const [tab, setTab] = useState<Tab>("titles");
  const [text, setText] = useState("");
  const [playStatus, setPlayStatus] = useState<PlayStatus | "">("Played");
  const [listName, setListName] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  // A web page pasted into the titles box, handed to the Steam import.
  const [page, setPage] = useState("");

  function pasteTitles(event: ClipboardEvent) {
    const found = pastedPage(event.clipboardData);
    if (found === null) return;
    event.preventDefault();
    setPage(found);
    setTab("steam");
  }

  const refresh = useCallback(async () => {
    try {
      setJobs(await listJobs());
      setLoadError("");
    } catch {
      setLoadError("Cannot reach the API. Is `python -m backend.app` running?");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  const lines = text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setActionError("");
    let added = 0;
    try {
      for (const line of lines) {
        await addJob(line, playStatus, listName.trim());
        added += 1;
      }
      setText("");
    } catch {
      // Keep only the lines that were not queued, so a resubmit adds no duplicates.
      setText(lines.slice(added).join("\n"));
      setActionError(`Could not add "${lines[added]}" (too long, or the API is down).`);
    }
    setSubmitting(false);
    await refresh();
  }

  async function act(request: Promise<unknown>, failure: string) {
    setActionError("");
    try {
      await request;
    } catch {
      setActionError(failure);
    }
    await refresh();
  }

  return (
    <main className="mx-auto max-w-3xl space-y-6 p-4">
      <h1 className="text-2xl font-semibold">Backloggd Importer</h1>

      <nav className="flex gap-2 border-b border-slate-200 dark:border-slate-700">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={tab === id}
            className={`-mb-px border-b-2 px-3 py-2 ${
              tab === id ? "border-blue-600 font-semibold" : "border-transparent text-slate-500"
            }`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </nav>

      {/* Both tabs stay mounted, so switching keeps what was typed or fetched. */}
      <form onSubmit={submit} hidden={tab !== "titles"} className="space-y-2">
        <label htmlFor="titles" className="block">
          One game title or Steam URL per line
        </label>
        <textarea
          id="titles"
          rows={6}
          className={`w-full ${FIELD}`}
          placeholder={"Celeste\nhttps://store.steampowered.com/app/1145360/"}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onPaste={pasteTitles}
        />
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Status"
            className={FIELD}
            value={playStatus}
            onChange={(e) => setPlayStatus(e.target.value as PlayStatus | "")}
          >
            {PLAY_STATUSES.map((s) => (
              <option key={s} className="dark:bg-slate-900">
                {s}
              </option>
            ))}
            <option value="" className="dark:bg-slate-900">
              No status
            </option>
          </select>
          <input
            aria-label="List name"
            placeholder="Add to list (optional)"
            maxLength={200}
            className={FIELD}
            value={listName}
            onChange={(e) => setListName(e.target.value)}
          />
          <button
            type="submit"
            disabled={submitting || lines.length === 0 || (!playStatus && !listName.trim())}
            className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
          >
            Add {lines.length || ""} to queue
          </button>
        </div>
      </form>

      <div hidden={tab !== "steam"}>
        <SteamImport
          page={page}
          onPageRead={() => setPage("")}
          onImported={() => void refresh()}
        />
      </div>

      {[loadError, actionError].filter(Boolean).map((message) => (
        <p key={message} role="alert" className="text-red-700 dark:text-red-400">
          {message}
        </p>
      ))}

      <h2 className="text-lg font-semibold">Queue</h2>

      {jobs.length === 0 ? (
        <p className="text-slate-500">The queue is empty.</p>
      ) : (
        <ul className="divide-y divide-slate-200 dark:divide-slate-700">
          {jobs.map((job) => (
            <li key={job.id} className="flex items-start gap-3 py-2">
              <div className="min-w-0 flex-1 break-words">
                {job.name ?? job.title}
                <span className="ml-2 text-sm text-slate-500">
                  {[job.play_status, job.list_name && `list: ${job.list_name}`]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
                {job.error && <p className="text-sm text-slate-500">{job.error}</p>}
                {job.status === "needs_input" && (
                  <Review
                    job={job}
                    onAnswer={(answer) =>
                      void act(resolveJob(job.id, answer), "Could not update that job.")
                    }
                  />
                )}
              </div>
              <span className={STATE_COLOR[job.status]}>{job.status.replace("_", " ")}</span>
              {job.status === "failed" && (
                <button type="button" className="underline" onClick={() => void act(retryJob(job.id), "Could not retry that job.")}>
                  Retry
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
