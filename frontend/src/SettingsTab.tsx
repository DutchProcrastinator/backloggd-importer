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
  const [score, setScore] = useState(3);
  const [rating, setRating] = useState("2");
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void getSettings().then(
      (settings) => {
        setScore(settings.max_steam_score);
        setRating(String(settings.min_backloggd_rating));
        setLoaded(true);
      },
      () => setMessage("Could not load the settings; reload the page."),
    );
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await saveSettings({ max_steam_score: score, min_backloggd_rating: Number(rating) });
      setMessage("Saved.");
    } catch {
      setMessage("Could not save the settings.");
    }
  }

  return (
    <form onSubmit={save} className="space-y-3">
      <p>Low-rated games wait under Needs attention until you choose “Add anyway”.</p>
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
      <label className="flex flex-wrap items-center gap-2">
        Warn when the Backloggd rating is below
        <input
          type="number"
          min={0}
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
        <span className="text-sm text-slate-500">out of 5; 0 turns this off</span>
      </label>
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
