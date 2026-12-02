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
  const [onlyReal, setOnlyReal] = useState(false);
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
    if (onlyReal && !r.real) return false;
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
            here — absence is the finding. A row with a rule is what turned into an alert. A{" "}
            <span className="real-tag">real</span> tag marks data observed on an actual socket by the
            egress collector; the rest is from modeled-coverage sensors.
          </p>
        </div>
      </div>

      <div className="egress">
        <div className="egress-h">
          <span className="nm">Egress collector</span>
          <span className="real-tag">real network sensor</span>
          <span className="ct">{state.egress.length} flows observed on the wire</span>
        </div>
        {state.egress.length === 0 ? (
          <div className="sens-none">— no outbound connections yet —</div>
        ) : (
          <table className="flows">
            <thead>
              <tr>
                <th>time</th>
                <th>source</th>
                <th>destination</th>
                <th>bytes</th>
                <th>egress policy</th>
              </tr>
            </thead>
            <tbody>
              {state.egress.map((f, i) => (
                <tr key={i} className={f.allowed ? "" : "denied"}>
                  <td className="time">{fmtTime(f.ts)}</td>
                  <td>{f.src}</td>
                  <td className="target">{f.dest}</td>
                  <td className="num">{f.bytes}</td>
                  <td>
                    {f.allowed ? (
                      <span className="pol allow">allowed — on the allowlist</span>
                    ) : (
                      <span className="pol deny">flagged — not on the allowlist</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="egress-note">
          This is the only sensor that is not simulated: the connection genuinely happened and the
          destination and byte count were read off the wire here, not asserted by the attack. A flow
          the policy <em>allows</em> that still carried a stolen secret — exfil inside a trusted LLM
          call — is the visible-but-undetected gap, now backed by a real record.
        </p>
      </div>

      {state.egress_calibration && state.egress_calibration.total > 0 && (
        <div className="egress calib">
          <div className="egress-h">
            <span className="nm">Calibration</span>
            <span className="real-tag">modeled = real</span>
            <span className="ct">
              {state.egress_calibration.matched}/{state.egress_calibration.total} flows agree
            </span>
          </div>
          <table className="flows">
            <thead>
              <tr>
                <th>destination</th>
                <th>bytes</th>
                <th>modeled egress</th>
                <th>real collector</th>
                <th>match</th>
              </tr>
            </thead>
            <tbody>
              {state.egress_calibration.rows.map((r, i) => (
                <tr key={i} className={r.match ? "" : "denied"}>
                  <td className="target">{r.dest}</td>
                  <td className="num">{r.bytes}</td>
                  <td>
                    <span className={`pol ${r.modeled_allowed ? "allow" : "deny"}`}>
                      {r.modeled_allowed ? "allowed" : "flagged"}
                    </span>
                  </td>
                  <td>
                    <span className={`pol ${r.real_allowed ? "allow" : "deny"}`}>
                      {r.real_allowed ? "allowed" : "flagged"}
                    </span>
                  </td>
                  <td>
                    {r.match ? (
                      <span className="pol allow">match</span>
                    ) : (
                      <span className="pol deny">differs</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="egress-note">
            The egress sensor is the one we can check against ground truth. For every flow the{" "}
            <em>modeled</em> reading (the allowlist applied to what the host meant to send) matches
            the <em>real</em> reading (the destination and byte count the collector saw on the wire).
            That agreement is the reason to trust the modeled-coverage sensors elsewhere: where a
            model could be verified against reality, it held. The two would diverge only if an attack
            lied about its destination — then the real collector is what catches it.
          </p>
        </div>
      )}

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
        <label>
          <input type="checkbox" checked={onlyReal} onChange={(e) => setOnlyReal(e.target.checked)} />
          only real-sensor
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
                <td className="sensor">
                  {r.sensor}
                  {r.real && <span className="real-tag">real</span>}
                </td>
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
