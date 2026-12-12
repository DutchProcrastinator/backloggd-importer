// SPDX-License-Identifier: GPL-3.0-or-later
import { type FormEvent, useState } from "react";
import { importSteam, previewSteam, type PlayStatus, type SteamGame, type SteamSource } from "./api";
import { FIELD } from "./styles";

interface Props {
  status: PlayStatus | "";
  listName: string;
  onImported: () => void;
}

/** Fetch a Steam library or wishlist, choose games, then queue them. */
export function SteamImport({ status, listName, onImported }: Props) {
  const [profile, setProfile] = useState("");
  const [source, setSource] = useState<SteamSource>("library");
  const [games, setGames] = useState<SteamGame[]>([]);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await action();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Request failed");
    }
    setBusy(false);
  }

  function fetchGames(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      setGames([]);
      const found = (await previewSteam(profile.trim(), source)).games;
      setGames(found);
      setSelected(new Set());
      setMessage(`${found.length} games found. Select the ones to queue.`);
    });
  }

  function queueSelected() {
    void run(async () => {
      const chosen = games.filter((g) => selected.has(g.appid));
      const { added, skipped } = await importSteam(chosen, status, listName);
      setGames([]);
      setMessage(`Queued ${added} games` + (skipped ? `, ${skipped} were already queued.` : "."));
      onImported();
    });
  }

  function select(wanted: (game: SteamGame) => boolean) {
    setSelected(new Set(games.filter(wanted).map((g) => g.appid)));
  }

  function toggle(appid: number) {
    const next = new Set(selected);
    if (!next.delete(appid)) next.add(appid);
    setSelected(next);
  }

  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold">Import from Steam</h2>
      <form onSubmit={fetchGames} className="flex flex-wrap gap-2">
        <input
          aria-label="Steam profile"
          placeholder="Steam profile URL or SteamID"
          maxLength={200}
          className={`min-w-0 flex-1 ${FIELD}`}
          value={profile}
          onChange={(e) => setProfile(e.target.value)}
        />
        <select
          aria-label="Steam source"
          className={FIELD}
          value={source}
          onChange={(e) => {
            setSource(e.target.value as SteamSource);
            setGames([]);
          }}
        >
          <option value="library" className="dark:bg-slate-900">
            Library
          </option>
          <option value="wishlist" className="dark:bg-slate-900">
            Wishlist
          </option>
        </select>
        <button type="submit" disabled={busy || !profile.trim()} className="underline">
          {busy ? "Working…" : "Fetch"}
        </button>
      </form>

      {message && <p role="status">{message}</p>}

      {games.length > 0 && (
        <>
          <div className="flex flex-wrap gap-3">
            <button type="button" className="underline" onClick={() => select(() => true)}>
              All
            </button>
            {games.some((g) => g.playtime_minutes !== null) && (
              <>
                <button
                  type="button"
                  className="underline"
                  onClick={() => select((g) => (g.playtime_minutes ?? 0) > 0)}
                >
                  Played
                </button>
                <button
                  type="button"
                  className="underline"
                  onClick={() => select((g) => g.playtime_minutes === 0)}
                >
                  Never played
                </button>
              </>
            )}
            <button type="button" className="underline" onClick={() => select(() => false)}>
              None
            </button>
          </div>
          <ul className={`max-h-72 overflow-y-auto ${FIELD}`}>
            {games.map((g) => (
              <li key={g.appid}>
                <label className="flex gap-2">
                  <input
                    type="checkbox"
                    checked={selected.has(g.appid)}
                    onChange={() => toggle(g.appid)}
                  />
                  <span className="min-w-0 flex-1 break-words">
                    {g.name ?? `Steam app ${g.appid}`}
                  </span>
                  {g.playtime_minutes !== null && (
                    <span className="text-sm text-slate-500">
                      {(g.playtime_minutes / 60).toFixed(1)} h
                    </span>
                  )}
                </label>
              </li>
            ))}
          </ul>
          <button
            type="button"
            disabled={busy || selected.size === 0 || (!status && !listName)}
            onClick={queueSelected}
            className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
          >
            Queue {selected.size} as {[status, listName && `list: ${listName}`].filter(Boolean).join(" · ") || "…"}
          </button>
        </>
      )}
    </section>
  );
}
