// SPDX-License-Identifier: GPL-3.0-or-later
import { type ClipboardEvent, type FormEvent, useCallback, useEffect, useState } from "react";
import {
  addJob,
  type BannedApp,
  cancelWaiting,
  getLists,
  clearQueue as clearQueueRequest,
  getSummary,
  type Job,
  listBanned,
  listJobs,
  PLAY_STATUSES,
  type PlayStatus,
  removeJob,
  type Summary,
} from "./api";
import { Attention } from "./Attention";
import { pastedPage } from "./pastedPage";
import { ServiceStatus } from "./ServiceStatus";
import { SettingsTab } from "./SettingsTab";
import { SteamImport } from "./SteamImport";
import { FIELD } from "./styles";

const POLL_MS = 3000;
// Tabs come in groups: the general game-list importer and the Steam importers.
const TAB_GROUPS = [
  { name: "General", tabs: [["titles", "Game list"]] },
  {
    name: "Steam",
    tabs: [
      ["steam", "Library and wishlist"],
      ["page", "Web page with Steam links"],
    ],
  },
] as const;
// Settings sits behind the cog in the header; Needs attention is a permanent side column.
type Tab = (typeof TAB_GROUPS)[number]["tabs"][number][0] | "settings";
const STATE_COLOR: Record<Job["status"], string> = {
  pending: "text-slate-500",
  running: "text-blue-600 dark:text-blue-400",
  needs_input: "text-amber-700 dark:text-amber-400",
  ready: "text-slate-500",
  done: "text-green-700 dark:text-green-400",
  failed: "text-red-700 dark:text-red-400",
};

/** What a job's status says. A game that was already there is named as such, not "done". */
function stateLabel(job: Job): string {
  if (job.status === "done" && job.outcome === "already") return "already there";
  if (job.status === "done" && job.outcome === "skipped") return "already there, skipped";
  return job.status.replace("_", " ");
}

export function App() {
  const [tab, setTab] = useState<Tab>("titles");
  const [before, setBefore] = useState<Tab>("titles"); // the tab to return to from Settings
  const [text, setText] = useState("");
  const [playStatus, setPlayStatus] = useState<PlayStatus | "">("Played");
  const [listName, setListName] = useState("");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [banned, setBanned] = useState<BannedApp[]>([]);
  // Cached names of the account's Backloggd lists, offered as suggestions.
  const [listNames, setListNames] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  // A web page pasted into the titles box, handed to the Web page tab.
  const [page, setPage] = useState("");

  function pasteTitles(event: ClipboardEvent) {
    const found = pastedPage(event.clipboardData);
    if (found === null) return;
    event.preventDefault();
    setPage(found);
    setTab("page");
  }

  async function clearQueue() {
    if (window.confirm("Remove every game in the queue that is not running or needs attention?")) {
      await act(clearQueueRequest(), "Could not clear the queue.");
    }
  }

  const refresh = useCallback(async () => {
    try {
      const [nextJobs, nextBanned, nextSummary, nextLists] = await Promise.all([
        listJobs(),
        listBanned(),
        getSummary(),
        getLists(),
      ]);
      setSummary(nextSummary);
      setJobs(nextJobs);
      setBanned(nextBanned);
      setListNames(nextLists.names);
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
    const batch = crypto.randomUUID();
    try {
      for (const line of lines) {
        await addJob(line, playStatus, listName.trim(), batch);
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

  const stuck = jobs.filter((job) => job.status === "needs_input" || job.status === "failed");
  const queued = jobs.filter((job) => !stuck.includes(job));

  function cancelAll() {
    if (window.confirm("Remove every game that is still waiting to be imported?")) {
      void act(cancelWaiting(), "Could not cancel the waiting games.");
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Backloggd Importer</h1>
        <div className="flex items-center gap-3">
          <ServiceStatus />
          <button
            type="button"
            aria-label="Settings"
            title="Settings"
            aria-pressed={tab === "settings"}
            className={`rounded px-2 py-1 text-xl ${tab === "settings" ? "bg-slate-200 dark:bg-slate-700" : ""}`}
            onClick={() => {
              if (tab === "settings") setTab(before);
              else {
                setBefore(tab);
                setTab("settings");
              }
            }}
          >
            ⚙
          </button>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-6">

      <nav hidden={tab === "settings"} className="flex flex-wrap gap-x-6 border-b border-slate-200 dark:border-slate-700">
        {TAB_GROUPS.map((group) => (
          <div key={group.name || "other"} className="flex flex-col">
            <span className="px-3 text-xs uppercase tracking-wide text-slate-400">
              {group.name || "\u00a0"}
            </span>
            <div className="flex gap-2">
              {group.tabs.map(([id, label]) => (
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
            </div>
          </div>
        ))}
      </nav>

      <datalist id="list-names">
        {listNames.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>

      {/* Both tabs stay mounted, so switching keeps what was typed or fetched. */}
      <form onSubmit={submit} hidden={tab !== "titles"} className="space-y-2">
        <label htmlFor="titles" className="block">
          One game per line: a title, optionally with its year (Doom (1993)), or a Steam URL
        </label>
        <textarea
          id="titles"
          rows={6}
          className={`w-full ${FIELD}`}
          placeholder={"Celeste\nDune (1992)\nhttps://store.steampowered.com/app/1145360/"}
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
              No status (list only)
            </option>
          </select>
          <input
            aria-label="List name"
            placeholder={playStatus ? "Add to list (optional)" : "List name (required)"}
            maxLength={200}
            className={FIELD}
            value={listName}
            list="list-names"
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
        <SteamImport kind="steam" page="" onPageRead={() => undefined} onChanged={() => void refresh()} />
      </div>

      <div hidden={tab !== "page"}>
        <SteamImport
          kind="page"
          page={page}
          onPageRead={() => setPage("")}
          onChanged={() => void refresh()}
        />
      </div>

      {[loadError, actionError].filter(Boolean).map((message) => (
        <p key={message} role="alert" className="text-red-700 dark:text-red-400">
          {message}
        </p>
      ))}

      <div hidden={tab !== "settings"}>
        <SettingsTab />
      </div>

      <div hidden={tab === "settings"} className="space-y-2">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-lg font-semibold">Queue</h2>
          <div className="flex gap-3">
            {queued.some((job) => job.status === "pending" || job.status === "ready") && (
              <button type="button" className="underline" onClick={cancelAll}>
                Cancel all waiting
              </button>
            )}
            {queued.length > 0 && (
              <button type="button" className="underline" onClick={() => void clearQueue()}>
                Clear queue
              </button>
            )}
          </div>
        </div>

        {summary && summary.total > 0 && (
          <p role="status" className="font-semibold">
            {summary.waiting > 0
              ? `Importing: ${summary.total - summary.waiting} of ${summary.total} checked.`
              : `Added ${summary.added} new ${summary.added === 1 ? "game" : "games"} out of ${summary.total}.`}
            {summary.already > 0 && ` Already there: ${summary.already}.`}
            {summary.attention > 0 && ` Needs your attention: ${summary.attention}.`}
          </p>
        )}

        {queued.length === 0 ? (
          <p className="text-slate-500">The queue is empty.</p>
        ) : (
          <ul className="divide-y divide-slate-200 dark:divide-slate-700">
            {queued.map((job) => (
              <li key={job.id} className="flex items-start gap-3 py-2">
                <div className="min-w-0 flex-1 break-words">
                  {job.name ?? job.title}
                  <span className="ml-2 text-sm text-slate-500">
                    {[job.play_status, job.list_name && `list: ${job.list_name}`]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  {job.error && <p className="text-sm text-slate-500">{job.error}</p>}
                </div>
                <span className={STATE_COLOR[job.status]}>{stateLabel(job)}</span>
                {job.status !== "running" && (
                  <button
                    type="button"
                    className="underline"
                    onClick={() => void act(removeJob(job.id), "Could not remove that job.")}
                  >
                    Remove
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      </div>

      <aside className="space-y-2 lg:border-l lg:border-slate-200 lg:pl-6 dark:lg:border-slate-700">
        <h2 className="text-lg font-semibold">
          Needs attention{stuck.length > 0 && ` (${stuck.length})`}
        </h2>
        <Attention jobs={stuck} banned={banned} act={(request, failure) => void act(request, failure)} />
      </aside>
      </div>
    </main>
  );
}
