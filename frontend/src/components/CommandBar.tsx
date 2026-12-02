import { useEffect, useRef, useState } from "react";
import type { ReactNode, KeyboardEvent as ReactKeyboardEvent } from "react";
import type { State, Step } from "../api";
import type { Skin, ViewKey } from "../App";
import { StatusBar } from "./StatusBar";

interface Props {
  state: State;
  onFire: (id: string) => Promise<State>;
  onRunAll: () => Promise<State>;
  onReset: () => Promise<State>;
  onScenario: (id: string) => Promise<State>;
  onView: (v: ViewKey) => void;
  onSkin: (s: Skin) => void;
}

type Level = "echo" | "ok" | "err" | "info" | "banner";
interface Line {
  n: number;
  level: Level;
  node: ReactNode;
}

const VIEWS: Record<string, ViewKey> = {
  fleet: "fleet",
  chain: "chain",
  attack: "chain",
  telemetry: "telemetry",
  tele: "telemetry",
  hypotheses: "hypotheses",
  hyp: "hypotheses",
  weaknesses: "weaknesses",
  weak: "weaknesses",
};

const GLYPH: Record<string, { ch: string; cls: string }> = {
  detected: { ch: "●", cls: "g-det" },
  visible_only: { ch: "◐", cls: "g-obs" },
  blind: { ch: "○", cls: "g-bli" },
  armed: { ch: "·", cls: "" },
};

const HELP: [string, string][] = [
  ["fire <id>", "perform one step (e.g. fire a3) and print its outcome"],
  ["run", "fire the whole kill chain"],
  ["reset", "rebuild the fleet, nothing fired"],
  ["scenario <id|random>", "switch scenario (see: scenarios)"],
  ["steps / scenarios", "list step ids / available scenarios"],
  ["status", "print the current tally"],
  ["fleet|chain|telemetry|hypotheses|weaknesses", "switch view"],
  ["ui <terminal|dashboard>", "switch the interface skin"],
  ["clear", "clear this transcript"],
];

export function CommandBar({ state, onFire, onRunAll, onReset, onScenario, onView, onSkin }: Props) {
  const [lines, setLines] = useState<Line[]>([]);
  const [value, setValue] = useState("");
  const [hist, setHist] = useState<string[]>([]);
  const [hIdx, setHIdx] = useState<number>(-1);
  const seq = useRef(0);
  const booted = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const outRef = useRef<HTMLDivElement>(null);

  // a short boot banner, the way a real CLI tool greets you
  useEffect(() => {
    if (booted.current) return;
    booted.current = true;
    const banner = (s: string) => setLines((p) => [...p, { n: seq.current++, level: "banner", node: s }]);
    banner("eda — endpoint detection assurance · visibility vs detection");
    banner(`control plane: connected · source=${state.source} · hosts=${state.fleet.size} · scenario=${state.scenario.id}`);
    banner("type 'help' for commands · 'run' to execute the kill chain · 'ui dashboard' to switch skin");
    inputRef.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const push = (level: Level, node: ReactNode) => {
    setLines((prev) => [...prev.slice(-80), { n: seq.current++, level, node }]);
    queueMicrotask(() => outRef.current?.scrollTo(0, outRef.current.scrollHeight));
  };
  const ok = (s: ReactNode) => push("ok", s);
  const err = (s: ReactNode) => push("err", s);
  const info = (s: ReactNode) => push("info", s);

  const outcomeLine = (step: Step): ReactNode => {
    const g = GLYPH[step.outcome] ?? GLYPH.armed;
    const seen = step.seen_by.length ? step.seen_by.join(",") : "nothing";
    const rule = step.alerts.length ? step.alerts.map((a) => a.rule_id).join(",") : "—";
    return (
      <span>
        <span className={g.cls}>{g.ch}</span> {step.id} {step.name} → {step.outcome.toUpperCase().replace("_", " ")}
        {"   "}seen-by:{seen} rule:{rule}
      </span>
    );
  };

  async function run(raw: string) {
    const line = raw.trim();
    if (!line) return;
    push("echo", (
      <span>
        <span className="pr">eda&gt;</span> {line}
      </span>
    ));
    setHist((h) => [...h, line]);
    setHIdx(-1);

    const [cmd, ...rest] = line.split(/\s+/);
    const c = cmd.toLowerCase();

    if (c === "help" || c === "?") {
      HELP.forEach(([k, v]) => info(`${k.padEnd(28)} ${v}`));
      return;
    }
    if (c === "clear" || c === "cls") {
      setLines([]);
      return;
    }
    if (c === "skin" || c === "ui" || c === "theme") {
      const t = (rest[0] ?? "").toLowerCase();
      if (t === "dashboard" || t === "dash") {
        onSkin("dashboard");
        return info("skin → dashboard (use the ui button in the top bar to come back)");
      }
      if (t === "terminal" || t === "") return info("skin: terminal (try: ui dashboard)");
      return err("usage: ui <terminal|dashboard>");
    }
    if (c === "status") {
      const t = state.tally;
      info(`detected:${t.detected}  observed:${t.visible_only}  blind:${t.blind}  false-alarms:${state.false_alarms}  reached-c2:${state.beacons_reached_c2}`);
      return;
    }
    if (c === "steps") {
      state.steps.forEach((s) => {
        const g = GLYPH[s.outcome] ?? GLYPH.armed;
        info(
          <span>
            <span className={g.cls}>{g.ch}</span> {s.id.padEnd(4)} {s.tactic} — {s.name}
          </span>,
        );
      });
      return;
    }
    if (c === "scenarios") {
      state.scenarios.forEach((s) =>
        info(`${s.id === state.scenario.id ? "*" : " "} ${s.id.padEnd(18)} ${s.name}`),
      );
      return;
    }
    if (c === "go") {
      const v = VIEWS[(rest[0] ?? "").toLowerCase()];
      if (!v) return err(`unknown view '${rest[0] ?? ""}'`);
      onView(v);
      return info(`view → ${v}`);
    }
    if (VIEWS[c]) {
      onView(VIEWS[c]);
      return info(`view → ${VIEWS[c]}`);
    }
    if (c === "fire") {
      const id = rest[0];
      if (!id) return err("usage: fire <step-id>  (try: steps)");
      if (!state.steps.some((s) => s.id === id)) return err(`no step '${id}'. try: steps`);
      try {
        const next = await onFire(id);
        const step = next.steps.find((s) => s.id === id);
        if (step) push(step.outcome === "detected" ? "ok" : step.outcome === "blind" ? "err" : "info", outcomeLine(step));
      } catch (e) {
        err(`fire failed: ${String(e)}`);
      }
      return;
    }
    if (c === "run" || c === "run-all") {
      const next = await onRunAll();
      const t = next.tally;
      ok(
        <span>
          kill chain complete — <span className="g-det">●</span>
          {t.detected} detected · <span className="g-obs">◐</span>
          {t.visible_only} observed · <span className="g-bli">○</span>
          {t.blind} blind · {next.beacons_reached_c2} reached C2
        </span>,
      );
      return;
    }
    if (c === "reset") {
      const next = await onReset();
      info(`fleet reset · scenario ${next.scenario.id} · nothing fired`);
      return;
    }
    if (c === "scenario" || c === "scn") {
      const id = rest[0];
      if (!id) return err("usage: scenario <id|random>  (try: scenarios)");
      try {
        const next = await onScenario(id);
        info(`scenario → ${next.scenario.name} (${next.scenario.id})`);
      } catch {
        err(`no scenario '${id}'. try: scenarios`);
      }
      return;
    }
    err(`command not found: ${cmd} — type 'help'`);
  }

  const onKeyDown = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      const v = value;
      setValue("");
      void run(v);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!hist.length) return;
      const i = hIdx < 0 ? hist.length - 1 : Math.max(0, hIdx - 1);
      setHIdx(i);
      setValue(hist[i]);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (hIdx < 0) return;
      const i = hIdx + 1;
      if (i >= hist.length) {
        setHIdx(-1);
        setValue("");
      } else {
        setHIdx(i);
        setValue(hist[i]);
      }
    }
  };

  return (
    <div className="termfoot" onClick={() => inputRef.current?.focus()}>
      <div className="term-out" ref={outRef}>
        {lines.map((l) => (
          <div key={l.n} className={`term-line ${l.level}`}>
            {l.node}
          </div>
        ))}
      </div>
      <div className="term-in">
        <span className="prompt">eda&gt;</span>
        <input
          ref={inputRef}
          value={value}
          spellCheck={false}
          autoFocus
          autoComplete="off"
          placeholder="type a command — 'help' for the list, 'fire a3', 'run', 'scenario random'"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <span className="hintk">↑ history · ^K palette</span>
      </div>
      <StatusBar state={state} />
    </div>
  );
}
