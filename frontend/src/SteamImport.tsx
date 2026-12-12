// SPDX-License-Identifier: GPL-3.0-or-later
import {
  type ChangeEvent,
  type ClipboardEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  banApp,
  getSettings,
  importSteam,
  PLAY_STATUSES,
  previewSteam,
  type PlayStatus,
  readSteamLinks,
  type SteamGame,
  type SteamSource,
} from "./api";
import { FIELD } from "./styles";

interface Props {
  /** "page" reads a pasted or saved web page; "steam" lists a Steam library or wishlist. */
  kind: "page" | "steam";
  /** A web page pasted elsewhere, to read now. Empty when there is none. */
  page: string;
  onPageRead: () => void;
  onChanged: () => void;
}

type Source = "page" | SteamSource;

/** Read games from a web page or a Steam library or wishlist, choose some, then queue them. */
export function SteamImport({ kind, page, onPageRead, onChanged }: Props) {
  const [profile, setProfile] = useState("");
  const [source, setSource] = useState<Source>(kind === "page" ? "page" : "library");
  const [status, setStatus] = useState<PlayStatus | "">("Backlog");
  const [list, setList] = useState("");
  const [onlyNew, setOnlyNew] = useState(true);
  const listName = list.trim();
  const skipsPlayed = status === "Backlog" && onlyNew;
  const section = useRef<HTMLElement>(null);
  const [games, setGames] = useState<SteamGame[]>([]);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  // Steam DLC is left unticked and out of the import unless the setting turns it on.
  const [dlcOn, setDlcOn] = useState(false);

  useEffect(() => {
    void getSettings().then((s) => setDlcOn(s.import_dlc > 0)).catch(() => setDlcOn(false));
  }, []);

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

  function readPage(text: string) {
    void run(async () => {
      setGames([]);
      const { games: found, packages, banned } = await readSteamLinks(text);
      setGames(found);
      // IGDB rarely knows DLC, so unlinked entries start unticked. With none linked at all,
      // the lookup itself failed and everything else stays ticked. DLC only when enabled.
      const wanted = (g: SteamGame) => dlcOn || !g.dlc;
      const linked = found.filter((g) => g.known && wanted(g));
      const ticked = linked.length ? linked : found.filter(wanted);
      setSelected(new Set(ticked.map((g) => g.appid)));
      const unknown = found.length - ticked.length;
      setMessage(
        `${found.length} Steam games found.` +
          (unknown ? ` ${unknown} unknown to IGDB (often DLC) are unticked.` : "") +
          (banned ? ` Banned games hidden: ${banned}.` : "") +
          (packages
            ? ` ${packages} package or bundle links were left out; add those by title.`
            : ""),
      );
    });
  }

  useEffect(() => {
    if (!page) return;
    setStatus("Backlog");
    readPage(page);
    section.current?.scrollIntoView({ behavior: "smooth" });
    onPageRead();
    // Only a new page should trigger this, not the handlers being recreated.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  function paste(event: ClipboardEvent) {
    event.preventDefault();
    // A copied web page keeps its links in the HTML flavour; plain text loses them.
    readPage(
      event.clipboardData.getData("text/html") || event.clipboardData.getData("text/plain"),
    );
  }

  function openFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) void file.text().then(readPage);
  }

  function fetchGames(event: FormEvent) {
    event.preventDefault();
    if (source === "page") return;
    void run(async () => {
      setGames([]);
      const { games: found, banned } = await previewSteam(profile.trim(), source);
      setGames(found);
      setSelected(new Set());
      setMessage(
        `${found.length} games found. Select the ones to queue.` +
          (banned ? ` Banned games hidden: ${banned}.` : ""),
      );
    });
  }

  function queueSelected() {
    void run(async () => {
      const chosen = games.filter((g) => selected.has(g.appid));
      const { added, skipped } = await importSteam(
        chosen,
        status,
        listName,
        skipsPlayed,
        crypto.randomUUID(),
      );
      const held = chosen.filter((g) => g.low_review).length;
      setGames([]);
      setMessage(
        `Queued ${added} games` +
          (skipped ? `, ${skipped} were already queued` : "") +
          "." +
          (held
            ? ` ${held} with low Steam reviews may wait under Needs attention for your approval.`
            : ""),
      );
      onChanged();
    });
  }

  function ban(game: SteamGame) {
    void run(async () => {
      await banApp(game.appid, game.name);
      setGames((all) => all.filter((g) => g.appid !== game.appid));
      setSelected((all) => new Set([...all].filter((id) => id !== game.appid)));
      onChanged();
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
    <section ref={section} className="space-y-2">
      {kind === "page" ? (
        <>
          <p className="text-slate-600 dark:text-slate-400">
            Copy the whole page (Ctrl+A, Ctrl+C) and paste it here. Copying the rendered page keeps
            its links; a saved page's HTML source works too. Every Steam store link on it is found,
            and you choose which games to queue.
          </p>
          <form className="flex flex-wrap gap-2">
            <input
              aria-label="Paste a web page"
              className={`min-w-0 flex-1 ${FIELD}`}
              value=""
              onChange={() => undefined}
              onPaste={paste}
            />
            <label className="self-center underline">
              or open a saved page
              <input type="file" accept=".html,.htm,.txt" className="sr-only" onChange={openFile} />
            </label>
          </form>
        </>
      ) : (
        <form onSubmit={fetchGames} className="flex flex-wrap gap-2">
          <select
            aria-label="Source"
            className={FIELD}
            value={source}
            onChange={(e) => {
              const next = e.target.value as SteamSource;
              setSource(next);
              setStatus(next === "wishlist" ? "Wishlist" : "Backlog");
              setGames([]);
              setMessage("");
            }}
          >
            <option value="library" className="dark:bg-slate-900">
              Steam library
            </option>
            <option value="wishlist" className="dark:bg-slate-900">
              Steam wishlist
            </option>
          </select>
          <input
            aria-label="Steam profile"
            placeholder="Steam profile URL or SteamID"
            maxLength={200}
            className={`min-w-0 flex-1 ${FIELD}`}
            value={profile}
            onChange={(e) => setProfile(e.target.value)}
          />
          <button type="submit" disabled={busy || !profile.trim()} className="underline">
            {busy ? "Working…" : "Fetch"}
          </button>
        </form>
      )}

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
              <li key={g.appid} className="flex gap-2">
                <label className="flex min-w-0 flex-1 gap-2">
                  <input
                    type="checkbox"
                    checked={selected.has(g.appid)}
                    onChange={() => toggle(g.appid)}
                  />
                  <span className="min-w-0 flex-1 break-words">
                    <a
                      href={`https://store.steampowered.com/app/${g.appid}/`}
                      target="_blank"
                      rel="noreferrer"
                      className="underline"
                    >
                      {g.name ?? `Steam app ${g.appid}`}
                    </a>
                    {g.low_review && (
                      <span className="ml-2 text-sm text-red-700 dark:text-red-400">
                        Steam: {g.low_review}
                      </span>
                    )}
                    {g.early_access && (
                      <span className="ml-2 text-sm text-amber-700 dark:text-amber-400">
                        Early Access
                      </span>
                    )}
                    {(g.dlc || !g.known) && (
                      <span className="ml-2 text-sm text-amber-700 dark:text-amber-400">
                        {[g.dlc && "DLC", !g.known && "not on IGDB"].filter(Boolean).join(", ")}
                      </span>
                    )}
                  </span>
                  {g.playtime_minutes !== null && (
                    <span className="text-sm text-slate-500">
                      {(g.playtime_minutes / 60).toFixed(1)} h
                    </span>
                  )}
                </label>
                <button
                  type="button"
                  className="text-sm underline"
                  aria-label={`Ban ${g.name ?? `Steam app ${g.appid}`}`}
                  disabled={busy}
                  onClick={() => ban(g)}
                >
                  Ban
                </button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Status for these games"
              className={FIELD}
              value={status}
              onChange={(e) => setStatus(e.target.value as PlayStatus | "")}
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
              aria-label="List for these games"
              placeholder={status ? "Add to list (optional)" : "List name (required)"}
              maxLength={200}
              className={FIELD}
              value={list}
              list="list-names"
              onChange={(e) => setList(e.target.value)}
            />
            {status === "Backlog" && (
              <label className="flex gap-2">
                <input
                  type="checkbox"
                  checked={onlyNew}
                  onChange={(e) => setOnlyNew(e.target.checked)}
                />
                Skip games I've played or am playing
              </label>
            )}
          </div>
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
