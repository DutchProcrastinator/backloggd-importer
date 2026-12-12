// SPDX-License-Identifier: GPL-3.0-or-later
import { useEffect, useState } from "react";
import { checkService } from "./api";

const RECHECK_MS = 30000;
const SERVICES = [
  ["steam", "Steam"],
  ["igdb", "IGDB"],
  ["backloggd", "Backloggd"],
] as const;
type State = "connecting" | "online" | "offline";
const DOT: Record<State, string> = {
  connecting: "animate-pulse bg-orange-500",
  online: "bg-green-500",
  offline: "bg-red-500",
};

function Service({ id, label }: { id: string; label: string }) {
  const [state, setState] = useState<State>("connecting");
  const [ms, setMs] = useState<number | null>(null);

  useEffect(() => {
    async function check() {
      // A service that is up stays green while it is rechecked.
      setState((now) => (now === "online" ? now : "connecting"));
      try {
        const result = await checkService(id);
        setState(result.online ? "online" : "offline");
        setMs(result.online ? result.ms : null);
      } catch {
        setState("offline");
        setMs(null);
      }
    }
    void check();
    const timer = setInterval(() => void check(), RECHECK_MS);
    return () => clearInterval(timer);
  }, [id]);

  return (
    <li className="flex items-center gap-1.5" title={`${label}: ${state}`}>
      <span aria-hidden="true" className={`size-2.5 rounded-full ${DOT[state]}`} />
      {label}
      {ms !== null && <span className="tabular-nums text-slate-400">{ms} ms</span>}
      <span className="sr-only">: {state}</span>
    </li>
  );
}

export function ServiceStatus() {
  return (
    <ul aria-label="Service status" className="flex gap-3 text-sm text-slate-500">
      {SERVICES.map(([id, label]) => (
        <Service key={id} id={id} label={label} />
      ))}
    </ul>
  );
}
