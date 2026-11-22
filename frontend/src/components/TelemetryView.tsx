import { useMemo, useState } from "react";
import type { State, TelemetryEvent } from "../api";

type Row = TelemetryEvent & { host: string };

function fmtTime(ts: number): string {
  const d = new Date(ts * 1000);
  const p = (n: number, l = 2) => String(n).padStart(l, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}.${p(d.getMilliseconds(), 3)}`;
}

function detailStr(detail: Record<string, string>): string {
  return Object.entries(detail)
    .map(([k, v]) => `${k}=${v}`)
    .join("  ");
}

export function TelemetryView({ state }: { state: State }) {
  const [query, setQuery] = useState("");
  const [onlyAlerts, setOnlyAlerts] = useState(false);
  const [off, setOff] = useState<Set<string>>(new Set());

  const all = useMemo<Row[]>(
    () =>
      state.agents
        .flatMap((a) => a.telemetry.map((e) => ({ ...e, host: a.id })))
        .sort((x, y) => x.ts - y.ts),
    [state],
  );
  const sensors = useMemo(() => Array.from(new Set(all.map((r) => r.sensor))).sort(), [all]);

  const q = query.trim().toLowerCase();
  const rows = all.filter((r) => {
    if (off.has(r.sensor)) return false;
    if (onlyAlerts && !r.rule) return false;
    if (!q) return true;
    return (
      r.host.includes(q) ||
      r.sensor.includes(q) ||
      r.kind.includes(q) ||
      r.actor.toLowerCase().includes(q) ||
      (r.target ?? "").toLowerCase().includes(q) ||
      (r.rule ?? "").toLowerCase().includes(q)
    );
  });

  const toggle = (s: string) =>
    setOff((prev) => {
      const next = new Set(prev);
      next.has(s) ? next.delete(s) : next.add(s);
      return next;
    });

  return (
    <div className="view">
      <div className="vhead">
        <div>
          <h2>Telemetry</h2>
          <p>
            Every event a sensor on the fleet actually recorded, in order. A blind sensor has no rows
            here — absence is the finding. A row with a rule is what turned into an alert.
          </p>
        </div>
      </div>

      <div className="filters">
        <input
          type="text"
          placeholder="filter: host, sensor, kind, actor, target, rule…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {sensors.map((s) => (
          <button key={s} className={`chip-toggle${off.has(s) ? "" : " on"}`} onClick={() => toggle(s)}>
            {s}
          </button>
        ))}
        <label>
          <input type="checkbox" checked={onlyAlerts} onChange={(e) => setOnlyAlerts(e.target.checked)} />
          only alerts
        </label>
        <span className="count">
          {rows.length} / {all.length} events
        </span>
      </div>

      <div className="evtwrap">
        <table className="evt">
          <thead>
            <tr>
              <th>#</th>
              <th>time</th>
              <th>host</th>
              <th>sensor</th>
              <th>kind</th>
              <th>actor</th>
              <th>target</th>
              <th>detail</th>
              <th>rule</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={9} className="evt-empty">
                  No events match. Fire a step, or widen the filter.
                </td>
              </tr>
            )}
            {rows.map((r, i) => (
              <tr key={i} className={r.rule ? "alerted" : ""}>
                <td className="seq">{i + 1}</td>
                <td className="time">{fmtTime(r.ts)}</td>
                <td className="host">{r.host}</td>
                <td className="sensor">{r.sensor}</td>
                <td className="kind">{r.kind}</td>
                <td>{r.actor}</td>
                <td className="target">{r.target ?? "—"}</td>
                <td className="detail">{detailStr(r.detail)}</td>
                <td>{r.rule ? <span className="rule">{r.rule}</span> : <span className="dash">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
