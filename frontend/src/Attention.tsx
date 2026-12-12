// SPDX-License-Identifier: GPL-3.0-or-later
import { type FormEvent, useState } from "react";
import {
  approveJob,
  banApp,
  type BannedApp,
  type Job,
  removeJob,
  resolveJob,
  retryJob,
  unbanApp,
} from "./api";
import { FIELD } from "./styles";

type Act = (request: Promise<unknown>, failure: string) => void;

/** Pick the right game, type a better title, or get rid of one stuck job. */
function StuckJob({ job, act }: { job: Job; act: Act }) {
  const name = job.name ?? job.title;
  const [title, setTitle] = useState(name);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (title.trim()) {
      act(resolveJob(job.id, { title: title.trim() }), "Could not update that job.");
    }
  }

  return (
    <li className="space-y-2 py-3">
      <div className="break-words">
        <span className="font-semibold">{name}</span>
        <span className="ml-2 text-sm text-slate-500">
          {[job.play_status, job.list_name && `list: ${job.list_name}`].filter(Boolean).join(" · ")}
        </span>
        {job.appid !== null && (
          <a
            className="ml-2 text-sm underline"
            href={`https://store.steampowered.com/app/${job.appid}/`}
            target="_blank"
            rel="noreferrer"
          >
            Steam page
          </a>
        )}
        {job.error && (
          <p className="text-sm text-amber-700 dark:text-amber-400">
            {job.status === "failed" && "Failed: "}
            {job.error}
          </p>
        )}
      </div>
      {job.candidates.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm">Did you mean:</span>
          {job.candidates.map((c) => (
            <button
              key={c.slug}
              type="button"
              className={FIELD}
              onClick={() =>
                act(resolveJob(job.id, { slug: c.slug }), "Could not update that job.")
              }
            >
              {c.name}
              {c.year !== null && ` (${c.year})`}
            </button>
          ))}
        </div>
      )}
      {job.held && (
        <button
          type="button"
          className={FIELD}
          onClick={() => act(approveJob(job.id), "Could not approve that job.")}
        >
          Add anyway
        </button>
      )}
      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label={`Corrected title or Steam URL for ${name}`}
          className={`min-w-0 flex-1 ${FIELD}`}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <button type="submit" className="underline">
          Search again
        </button>
      </form>
      <div className="flex gap-3">
        {job.status === "failed" && (
          <button
            type="button"
            className="underline"
            onClick={() => act(retryJob(job.id), "Could not retry that job.")}
          >
            Retry
          </button>
        )}
        <button
          type="button"
          className="underline"
          onClick={() => act(removeJob(job.id), "Could not remove that job.")}
        >
          Remove
        </button>
        {job.appid !== null && (
          <button
            type="button"
            className="underline"
            onClick={() => act(banApp(job.appid ?? 0, job.name), "Could not ban that game.")}
          >
            Ban from Steam imports
          </button>
        )}
      </div>
    </li>
  );
}

interface Props {
  jobs: Job[];
  banned: BannedApp[];
  act: Act;
}

export function Attention({ jobs, banned, act }: Props) {
  return (
    <section className="space-y-4">
      {jobs.length === 0 ? (
        <p className="text-slate-500">Nothing needs your attention.</p>
      ) : (
        <ul className="divide-y divide-slate-200 dark:divide-slate-700">
          {jobs.map((job) => (
            <StuckJob key={job.id} job={job} act={act} />
          ))}
        </ul>
      )}
      {banned.length > 0 && (
        <details>
          <summary>Banned Steam apps ({banned.length})</summary>
          <ul>
            {banned.map((app) => (
              <li key={app.appid} className="flex gap-3">
                <span className="min-w-0 flex-1 break-words">
                  {app.name ?? `Steam app ${app.appid}`}
                </span>
                <button
                  type="button"
                  className="underline"
                  onClick={() => act(unbanApp(app.appid), "Could not unban that game.")}
                >
                  Unban
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
