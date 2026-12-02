import NumberFlow from "@number-flow/react";
import { Menu, Play, RotateCcw, SquareTerminal, LayoutDashboard } from "lucide-react";
import type { State } from "../api";
import type { Skin } from "../App";
import { ScenarioPicker } from "./ScenarioPicker";

interface Props {
  state: State;
  busy: boolean;
  skin: Skin;
  onRun: () => void;
  onReset: () => void;
  onMenu: () => void;
  onScenario: (id: string) => void;
  onToggleSkin: () => void;
}

function Stat({ sev, value, label }: { sev?: string; value: number; label: string }) {
  return (
    <span className="pstat" data-sev={sev}>
      {sev && <i />}
      <span className="v">
        <NumberFlow value={value} />
      </span>
      <span className="k">{label}</span>
    </span>
  );
}

export function Topbar({ state, busy, skin, onRun, onReset, onMenu, onScenario, onToggleSkin }: Props) {
  return (
    <div className="topbar">
      <button className="btn sm menu-btn" aria-label="Toggle navigation" onClick={onMenu}>
        <Menu size={16} />
      </button>
      <ScenarioPicker current={state.scenario} scenarios={state.scenarios} onPick={onScenario} />
      <div className="posture">
        <Stat sev="detected" value={state.tally.detected} label="detected" />
        <Stat sev="visible_only" value={state.tally.visible_only} label="observed" />
        <Stat sev="blind" value={state.tally.blind} label="blind" />
        <span className="pdiv" />
        <Stat value={state.false_alarms} label="false alarms" />
        <span className="pstat" data-sev="blind">
          <span className="v">
            <NumberFlow value={state.beacons_reached_c2} />
          </span>
          <span className="k">reached C2</span>
        </span>
      </div>
      <span className="grow" />
      <div className="acts">
        <button
          className="skin-btn"
          onClick={onToggleSkin}
          title={skin === "terminal" ? "Switch to the dashboard skin" : "Switch to the terminal skin"}
        >
          {skin === "terminal" ? <SquareTerminal size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} /> : <LayoutDashboard size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} />}
          ui:<b>{skin}</b>
        </button>
        <button className="btn primary sm" onClick={onRun} disabled={busy}>
          <Play size={14} style={{ marginRight: 6, verticalAlign: "-2px" }} />
          Run kill chain
        </button>
        <button className="btn sm" onClick={onReset} disabled={busy}>
          <RotateCcw size={14} style={{ marginRight: 6, verticalAlign: "-2px" }} />
          Reset
        </button>
      </div>
    </div>
  );
}
