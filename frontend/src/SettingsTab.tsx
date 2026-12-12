// SPDX-License-Identifier: GPL-3.0-or-later
import { type FormEvent, useEffect, useState } from "react";
import { getSettings, saveSettings } from "./api";
import { FIELD } from "./styles";

const STEAM_LEVELS = [
  [0, "Never warn"],
  [1, "Overwhelmingly Negative"],
  [2, "Very Negative or worse"],
  [3, "Negative or worse"],
  [4, "Mostly Negative or worse"],
  [5, "Mixed or worse"],
] as const;

/** When to hold a game back and ask before adding it. */
export function SettingsTab() {
  const [score, setScore] = useState(4);
  const [earlyAccess, setEarlyAccess] = useState(true);
  const [useRating, setUseRating] = useState(false);
  const [rating, setRating] = useState("2");
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void getSettings().then(
      (settings) => {
        setScore(settings.max_steam_score);
        setEarlyAccess(settings.warn_early_access > 0);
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
        warn_early_access: earlyAccess ? 1 : 0,
        min_backloggd_rating: useRating ? Number(rating) : 0,
      });
      setMessage("Saved.");
    } catch {
      setMessage("Could not save the settings.");
    }
  }

  return (
    <form onSubmit={save} className="space-y-3">
      <p>Games you are warned about wait under Needs attention until you choose “Add anyway”.</p>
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
      <label className="flex gap-2">
        <input
          type="checkbox"
          checked={earlyAccess}
          onChange={(e) => {
            setEarlyAccess(e.target.checked);
            setMessage("");
          }}
        />
        Warn about Early Access games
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
    </form>
  );
}
