// SPDX-License-Identifier: GPL-3.0-or-later
import { type FormEvent, useEffect, useState } from "react";
import { getLists, getSettings, requestListRefresh, saveSettings } from "./api";
import { FIELD } from "./styles";

const STEAM_LEVELS = [
  [0, "Never warn"],
  [1, "Overwhelmingly Negative"],
  [2, "Very Negative or worse"],
  [3, "Negative or worse"],
  [4, "Mostly Negative or worse"],
  [5, "Mixed or worse"],
] as const;

/** The cached names of your Backloggd lists, used as suggestions. Only names are stored. */
function ListNames() {
  const [count, setCount] = useState<number | null>(null);
  const [fetchedAt, setFetchedAt] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  function load() {
    void getLists().then(
      (lists) => {
        setCount(lists.names.length);
        setFetchedAt(lists.fetched_at);
      },
      () => setMessage("Could not load the list names."),
    );
  }

  useEffect(load, []);

  async function refresh() {
    try {
      await requestListRefresh();
      setMessage("Asked the worker to re-read them. Keep the worker running; this can take a minute.");
    } catch {
      setMessage("Could not ask for a refresh.");
    }
  }

  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold">Backloggd lists</h2>
      <p>
        {count === null
          ? "Loading…"
          : count === 0
            ? "No list names cached yet. Run the worker to read them."
            : `${count} list names cached${fetchedAt ? `, read ${fetchedAt} UTC` : ""}.`}{" "}
        They are suggested when you type a list name.
      </p>
      <button type="button" className="underline" onClick={() => void refresh()}>
        Refresh list names
      </button>
      {message && <p role="status">{message}</p>}
    </section>
  );
}

/** When to hold a game back and ask before adding it. */
export function SettingsTab() {
  const [score, setScore] = useState(4);
  const [importDlc, setImportDlc] = useState(false);
  const [useRating, setUseRating] = useState(false);
  const [rating, setRating] = useState("2");
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void getSettings().then(
      (settings) => {
        setScore(settings.max_steam_score);
        setImportDlc(settings.import_dlc > 0);
        setUseRating(settings.min_backloggd_rating > 0);
        if (settings.min_backloggd_rating > 0) setRating(String(settings.min_backloggd_rating));
        setLoaded(true);
      },
      () => setMessage("Could not load the settings; reload the page."),
    );
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await saveSettings({
        max_steam_score: score,
        min_backloggd_rating: useRating ? Number(rating) : 0,
        import_dlc: importDlc ? 1 : 0,
      });
      setMessage("Saved.");
    } catch {
      setMessage("Could not save the settings.");
    }
  }

  return (
    <form onSubmit={save} className="space-y-3">
      <p>
        Games with low Steam reviews wait under Needs attention until you choose “Add anyway”.
      </p>
      <label className="flex flex-wrap items-center gap-2">
        Warn when Steam reviews are
        <select
          className={FIELD}
          value={score}
          onChange={(e) => {
            setScore(Number(e.target.value));
            setMessage("");
          }}
        >
          {STEAM_LEVELS.map(([value, label]) => (
            <option key={value} value={value} className="dark:bg-slate-900">
              {label}
            </option>
          ))}
        </select>
      </label>
      <p>Early Access games are marked in the import list but never held back.</p>
      <label className="flex gap-2">
        <input
          type="checkbox"
          checked={importDlc}
          onChange={(e) => {
            setImportDlc(e.target.checked);
            setMessage("");
          }}
        />
        Import DLC from Steam (off: DLC is left unticked and not imported)
      </label>
      <label className="flex gap-2">
        <input
          type="checkbox"
          checked={useRating}
          onChange={(e) => {
            setUseRating(e.target.checked);
            setMessage("");
          }}
        />
        Also check the Backloggd rating (slower: one extra page load per game)
      </label>
      {useRating && (
        <label className="flex flex-wrap items-center gap-2">
          Warn when the rating is below
          <input
            type="number"
            min={0.5}
            max={5}
            step={0.1}
            required
            className={`w-24 ${FIELD}`}
            value={rating}
            onChange={(e) => {
              setRating(e.target.value);
              setMessage("");
            }}
          />
          <span className="text-sm text-slate-500">out of 5</span>
        </label>
      )}
      <button
        type="submit"
        disabled={!loaded}
        className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
      >
        Save
      </button>
      {message && <p role="status">{message}</p>}
      <ListNames />
    </form>
  );
}
