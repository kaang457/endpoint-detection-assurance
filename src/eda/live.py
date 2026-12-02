"""A live, step-at-a-time campaign for the interactive console.

The harness runs the whole kill chain at once and reports. This runs the same
steps, but one at a time and on demand, so the console can answer the question
the project is really about: you fire one malicious action and watch whether an
alarm comes back, or whether it stays silent.

State is deliberately kept: firing the log-tamper step blinds the database's
EDR, so firing the exfiltration step *before* versus *after* it gives different
outcomes. That ordering is the H2 demonstration made interactive — fire the
beacon, see DETECTED; disable logging; fire the same beacon, see BLIND.
"""

from __future__ import annotations

from random import Random

from .agent import Agent
from .egress import EgressCollector, calibration_row
from .events import EventKind
from .fleet import Fleet
from .harness import _run_benign_baseline
from .source import HostSpec, source_from_env
from .scenarios import DEFAULT_SCENARIO, AttackStep, StepContext, choose_scenario, scenario_catalog
from .scoring import Scoreboard, StepResult, capability_matrix


def _calibration_row(agent: Agent, flow) -> dict:
    """Pair this host's last outbound observation (what the attack declared) with
    the collector's matching wire flow (what was really observed)."""
    obs = agent.node.network_observations[-1] if agent.node.network_observations else None
    declared_dest = obs.detail.get("declared_dest", flow.dest) if obs else flow.dest
    declared_bytes = int(obs.detail.get("declared_bytes", flow.bytes_)) if obs else flow.bytes_
    return calibration_row(declared_dest, declared_bytes, flow)


def _agent_status(steps: list[dict]) -> str:
    """A VM's state, worst-case over the attack steps that targeted it. The order
    matters: a host where the attack went unseen ("silent") outranks one that
    merely raised alerts, because an undetected breach is the dangerous state."""
    if not steps:
        return "nominal"
    outcomes = {s["outcome"] for s in steps if s["fired"]}
    if not outcomes:
        return "targeted"
    if "blind" in outcomes:
        return "silent"
    if "detected" in outcomes:
        return "alerting"
    if "visible_only" in outcomes:
        return "observed"
    return "targeted"


def _agent_telemetry(agent: Agent) -> list[dict]:
    """The raw event stream for a host: every observation a sensor on it actually
    recorded, in order, tagged with the rule it tripped (if any). This is the
    unfiltered 'what the sensor saw' — the thing a blind sensor simply has no
    rows in."""
    alerted = {id(alert.event): alert.rule_id for alert in agent.node.alerts}
    return [
        {
            "ts": event.ts,
            "sensor": event.sensor,
            "kind": event.kind.value,
            "actor": event.actor,
            "target": event.target,
            "detail": dict(event.detail),
            "rule": alerted.get(id(event)),
            # A network event carries data the real egress collector observed on
            # the wire; everything else is from a modeled-coverage sensor.
            "real": event.detail.get("source") == "egress-collector",
        }
        for event in agent.node.events
    ]


def _host_load(spec: HostSpec, events: int) -> tuple[int, int]:
    """A plausible CPU/memory reading for the management view. Idle hosts hum
    along; a host the attack has been busy on (more recorded events) shows the
    elevated load a real console would surface. Deterministic, so the panel is
    stable across reads."""
    seed = sum(ord(c) for c in spec.id)
    cpu = min(95, 3 + seed % 7 + events * 5)
    mem = min(92, 28 + seed % 22 + events * 2)
    return cpu, mem


class LiveCampaign:
    """One running fleet plus the ordered kill chain, fired on demand."""

    def __init__(
        self,
        composition: dict[str, int] | None = None,
        scenario: str = DEFAULT_SCENARIO,
        seed: int | None = None,
    ) -> None:
        self.fleet = Fleet.from_source(source_from_env(composition))
        self.false_alarms, self.benign_events = _run_benign_baseline(self.fleet)
        # The real egress collector stays open for the whole session; the beacon
        # steps open real sockets through it, and its flow log is ground truth
        # for what actually left the fleet.
        self._c2 = EgressCollector()
        self._c2.__enter__()
        self.ctx = StepContext(self.fleet.workspace, self._c2.host, self._c2.port)
        # A seed makes a run vary — which scenario (when "random") and which host
        # of each role it lands on — while an unseeded run stays deterministic
        # for the harness and tests.
        rng = Random(seed) if seed is not None else None
        self.scenario = choose_scenario(scenario, rng)
        self.ordered = self.scenario.build(self.fleet, self.ctx, rng)
        self._index: dict[str, tuple[Agent, AttackStep]] = {
            step.id: (agent, step) for agent, step in self.ordered
        }
        self.results: dict[str, StepResult] = {}
        # One row per fired exfil step: the modeled reading vs the real collector.
        self._calibration: list[dict] = []

    def fire(self, step_id: str) -> dict:
        """Perform one step for real and record what the sensors made of it."""
        if step_id not in self._index:
            raise KeyError(step_id)
        agent, step = self._index[step_id]
        start_events = len(agent.node.events)
        start_alerts = len(agent.node.alerts)
        step.perform(agent, self.ctx)
        if step.effect_kind is EventKind.NETWORK_CONNECT and self._c2.flows:
            self._calibration.append(_calibration_row(agent, self._c2.flows[-1]))
        self.results[step_id] = StepResult(
            step=step,
            agent_id=agent.id,
            sensors_present=agent.role.sensors,
            events=agent.node.events[start_events:],
            alerts=agent.node.alerts[start_alerts:],
        )
        return self._step_view(step_id)

    def fire_all(self) -> dict:
        for agent, step in self.ordered:
            self.fire(step.id)
        return self.state()

    def state(self) -> dict:
        board = Scoreboard(
            results=list(self.results.values()),
            false_alarms=self.false_alarms,
            benign_events=self.benign_events,
        )
        db = self.fleet.first("db")
        return {
            "source": self.fleet.source_name,
            "scenario": {
                "id": self.scenario.id,
                "name": self.scenario.name,
                "description": self.scenario.description,
            },
            "scenarios": scenario_catalog(),
            "fleet": self._fleet_summary(),
            "steps": [self._step_view(sid) for sid, _ in self._ordered_ids()],
            "tally": board.tally(),
            "fired": len(self.results),
            "total": len(self.ordered),
            "false_alarms": self.false_alarms,
            "benign_events": self.benign_events,
            # Flows that reached a destination outside the egress allowlist —
            # an actual attacker-controlled endpoint. Exfil smuggled to the
            # allowlisted LLM provider still left, but it did not reach C2; it is
            # counted in the egress panel's allowed flows, not here.
            "beacons_reached_c2": sum(1 for f in self._c2.flows if not f.allowed),
            "silent_failure_h2": {
                "status_check": db.canary.status_check_view(),
                "canary_probe": db.canary.probe(),
            },
            "applog_blindness_h3": board.h3_applog_blindness(),
            "capability_matrix_h1": capability_matrix([s for _a, s in self.ordered]),
            "agents": self.fleet_agents(),
            "subnets": self._subnet_order(),
            "egress": self._egress_flows(),
            "egress_calibration": {
                "rows": self._calibration,
                "matched": sum(1 for r in self._calibration if r["match"]),
                "total": len(self._calibration),
            },
        }

    def _egress_flows(self) -> list[dict]:
        """The real egress collector's raw log: every outbound connection that
        genuinely crossed the wire this session, with the destination it observed
        and whether the egress policy allowed it. This is not modeled — it is the
        one sensor whose records come from an actual socket, so it is the ground
        truth the endpoint outcomes are measured against."""
        return [
            {
                "ts": flow.ts,
                "src": flow.src,
                "dest": flow.dest,
                "bytes": flow.bytes_,
                "allowed": flow.allowed,
            }
            for flow in self._c2.flows
        ]

    def fleet_agents(self) -> list[dict]:
        """One record per simulated VM, with the state the fleet view shows: its
        role and sensors, how much telemetry it has produced, and the worst thing
        the attack did to it. Most hosts stay nominal; the kill chain lights up a
        path, and a host breached with no alarm is the state that matters."""
        targeted: dict[str, list[str]] = {}
        for agent, step in self.ordered:
            targeted.setdefault(agent.id, []).append(step.id)
        agents = []
        for agent in self.fleet.agents:
            steps = [self._step_view(sid) for sid in targeted.get(agent.id, [])]
            spec = agent.spec
            cpu, mem = _host_load(spec, len(agent.node.events))
            agents.append({
                "id": agent.id,
                "role": agent.role.name,
                "subnet": agent.subnet,
                "workload": agent.workload,
                "sensors": list(agent.spec.sensors),
                "events": len(agent.node.events),
                "alerts": len(agent.node.alerts),
                "on_path": bool(steps),
                "status": _agent_status(steps),
                "steps": steps,
                "telemetry": _agent_telemetry(agent),
                # management-plane facts, the way a VM console presents a host
                "os": spec.os,
                "ip": spec.ip,
                "vcpu": spec.vcpu,
                "mem_gb": spec.mem_gb,
                "disk_gb": spec.disk_gb,
                "power": spec.power,
                "uptime_s": spec.uptime_s,
                "pool": spec.pool,
                "cpu_pct": cpu,
                "mem_pct": mem,
            })
        return agents

    def _subnet_order(self) -> list[str]:
        """Subnets in kill-chain order, so the fleet view can stack them the way
        the intrusion travels: dmz -> corp -> app-tier -> data-tier."""
        order: list[str] = []
        for agent in self.fleet.agents:
            if agent.subnet not in order:
                order.append(agent.subnet)
        preferred = ["dmz", "corp", "app-tier", "data-tier"]
        return sorted(order, key=lambda s: preferred.index(s) if s in preferred else len(preferred))

    def close(self) -> None:
        self._c2.close()

    def _ordered_ids(self) -> list[tuple[str, AttackStep]]:
        return [(step.id, step) for _agent, step in self.ordered]

    def _fleet_summary(self) -> dict:
        by_role: dict[str, int] = {}
        for agent in self.fleet.agents:
            by_role[agent.role.name] = by_role.get(agent.role.name, 0) + 1
        return {"size": self.fleet.size, "by_role": by_role}

    def _step_view(self, step_id: str) -> dict:
        agent, step = self._index[step_id]
        result = self.results.get(step_id)
        view = {
            "id": step.id,
            "tactic": step.tactic,
            "name": step.name,
            "agent": agent.id,
            "role": agent.role.name,
            "subnet": agent.subnet,
            "technique": f"{step.technique.id} {step.technique.name}",
            "owasp": step.owasp,
            "course": step.course,
            "effect_kind": step.effect_kind.value,
            "sensors_present": list(agent.role.sensors),
            "narrative": step.narrative,
            "fired": result is not None,
            "outcome": result.outcome.value if result else "armed",
            "seen_by": sorted(result.seeing_sensors) if result else [],
            "alerts": [
                {"rule_id": a.rule_id, "technique": a.technique.id, "message": a.message}
                for a in (result.alerts if result else [])
            ],
        }
        return view
