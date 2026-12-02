import type { State } from "../api";

// A vim/tmux-style status line: the one always-visible summary of the run.
export function StatusBar({ state }: { state: State }) {
  const t = state.tally;
  return (
    <div className="statusbar">
      <span className="mode">EDA</span>
      <span className="seg">
        scenario:<b>{state.scenario.id}</b>
      </span>
      <span className="seg">
        hosts:<b>{state.fleet.size}</b>
      </span>
      <span className="seg">
        fired:<b>{state.fired}/{state.total}</b>
      </span>
      <span className="seg det">
        <i className="gly det">●</i>
        <b>{t.detected}</b> det
      </span>
      <span className="seg obs">
        <i className="gly obs">◐</i>
        <b>{t.visible_only}</b> obs
      </span>
      <span className="seg bli">
        <i className="gly bli">○</i>
        <b>{t.blind}</b> blind
      </span>
      <span className="seg">
        false-alarms:<b>{state.false_alarms}</b>
      </span>
      <span className="spacer" />
      <span className="seg right">reached-c2:{state.beacons_reached_c2}</span>
      <span className="seg right">^K palette</span>
    </div>
  );
}
