# STYLE

How this codebase is written. The first version was set by me (the assistant)
while you were away, so treat §"Decisions made without asking" as a checklist
you can correct in one pass — change any of it and I'll apply the change
everywhere.

## Language & layout
- Python 3.11, `src/` layout, package `eda`. One concept per module, small files.
- `from __future__ import annotations`; modern type hints (`X | None`, `list[...]`).

## Naming
- Domain names, not generic ones: `Observation`, `Event`, `Alert`, `Scoreboard`,
  `seeing_sensors` — never `data`, `result`, `handler`, `manager`.
- Functions are short verb phrases: `observe`, `record`, `blind`, `tally`.

## Structure
- Dataclasses for records (`Event`, `Alert`, `Role`, `AttackStep`); plain classes
  where there is behaviour and state (`Sensor`, `Node`, `Agent`, `Fleet`).
- Detection rules are plain functions `(Event) -> Alert | None`; the engine just
  runs them. Policy lives in the rules, so each is testable alone.
- Handlers stay thin: the FastAPI control plane delegates to `harness.run`.

## Control flow & errors
- Early return / guard clauses over nested `if`. No deep pyramids.
- No swallowed exceptions, no catch-and-rethrow with no context, no universal
  fallbacks. Let real failures surface.

## Comments
- Comment the *why* — a constraint, a hypothesis, a tradeoff — not the *what*.
  Module docstrings say what the file is for and which lecture/hypothesis it
  serves. No narration of what the next line obviously does.

## Tests
- Assert behaviour at the public boundary (the engine, the scoreboard), with
  values known independently — never by recomputing the code's own formula.
- One integration test runs the real campaign on a 3-host fleet.

## Decisions made without asking (please confirm or correct)
1. **Everything in English** (code, comments, docstrings), matching the proposal
   and course materials. Say the word if you want Turkish comments.
2. **Sensors modelled as a coverage+health filter over real observations**,
   rather than integrating real auditd/Falco now. The host *actions* are real;
   the sensor *differences* are modelled. This keeps iteration 1 cross-platform
   and testable; real adapters are roadmap item 1.
3. **Fleet simulated in one process** (not one container per agent yet). Docker
   scales the simulated fleet via `EDA_FLEET_SIZE`; per-agent containers are
   roadmap item 2.
4. **ATT&CK v19 numbering** for log/sensor tampering: `T1685.004` (per your
   feedback; old `T1562.001`/`.012`).
5. **No web framework in the hot path** beyond FastAPI for the control plane;
   the measurement runs as plain Python so tests need no server.
6. **The interactive console is one self-contained HTML string** (`console.py`)
   with vanilla `fetch` against `/live/*` — no bundler, no frontend framework.
   The point is the data, not the toolchain; say the word for a React build.
7. **The live campaign keeps server-side state** (`live.LiveCampaign`, one
   global instance) so firing steps out of order is meaningful (fire the beacon,
   then disable logging, then fire it again). A single global fits a one-user
   demo; per-session state is the move if it ever goes multi-user.
8. **The console's home is the fleet.** The default view renders every simulated
   VM as a tile grouped by subnet (trust boundary), expandable to its per-host
   telemetry; a host breached with no alarm is flagged `silent`. Per-agent state
   is computed in `live.LiveCampaign.fleet_agents` and carried in `/live/state`.
9. **Visual direction: a calm holographic operations surface** (deep field, a
   faint grid, thin cyan structure that frames live hosts, severity kept as
   green/amber/red). Motion only answers an action (a tile opening) or marks
   danger (a silent breach breathing); `prefers-reduced-motion` turns it off.
10. **The tool is separate from the target it measures.** Hosts come from a
    `FleetSource` (`source.py`), not from the tool: `SimulatedCitrixSource`
    presents a VM-management-style inventory (OS, IP, vHW, power, load), and
    `EDA_SOURCE` selects the backend. The tool (sensors/detection/scoring/
    console) only consumes it, so a different fleet is a drop-in. The seam is
    deliberate, not speculative — it is the whole "a reusable security tool"
    framing.
11. **Docker is the primary run path.** A multi-stage image builds the React UI
    (node stage) and serves it with the API (python stage), so `docker compose
    up --build` needs no host toolchain.
12. **Scenarios are a registry of campaign builders** (`scenarios.py`,
    `SCENARIOS`), each a function `(fleet, ctx, rng) -> Campaign`. An unseeded
    build is deterministic (first host of each role — for the harness and
    tests); a seeded one samples hosts and, for `random`, the scenario too, so
    runs vary. The control plane's first load is deterministic; every reset
    re-rolls the seed.
13. **The AI agent is a pseudo-LLM, not a model call.** `brain.py` is rule-based
    on purpose: we do not run a model, we simulate what an app that calls an
    external LLM (and stores a provider API key on the host) does on the box —
    real process/file/socket. The egress to the provider is labelled
    `llm-gw:443` and allowlisted, so exfil smuggled through it is seen but not
    detected. The `plan()` seam lets a real model-backed brain drop in later;
    the measurement must stay deterministic, so it does not now.
14. **The console is a practitioner's tool, not a pitch.** Dense over catchy:
    raw telemetry is surfaced (a `/live/state` per-host `telemetry` event list,
    a Telemetry view, and a per-sensor breakdown in each host drawer where a
    blind sensor shows `— no events recorded —`). The earlier holographic
    decoration (grid glow, corner brackets, the silent-breach pulse) was removed
    for a flat, information-first surface; monospace carries the data.
15. **One sensor is real, and the line is drawn in the open.** The network
    egress sensor (`egress.py`, `EgressCollector`) is not modeled: exfil opens a
    real socket to it, and it logs the flow from the wire — destination parsed
    from a CONNECT-style preamble (as a proxy / TLS SNI would), bytes counted as
    received — then applies the allowlist to that observed value. `host.connect`
    builds its Observation from the collector's echo, not its own label, so the
    network detection runs on ground truth. Everything still modeled (other
    sensors' coverage, health, source identity) is named as such in the README's
    "What is real, and what is modeled" table and tagged in the UI (`real` badge,
    `only real-sensor` filter). Honesty about the seam is part of the work.
16. **The console is a terminal UI (TUI), not a dashboard.** One cold near-black
    field, everything in one monospace grid, sharp 1px frames with a `▌` block
    cursor on pane headers, square status cells (not pills), severity glyphs
    `●`/`◐`/`○` for detected/observed/blind. Forced dark (`data-theme="dark"`;
    a terminal is not light). The driver is a real **command line** pinned at the
    bottom (`CommandBar`): `fire a3`, `run`, `reset`, `scenario random`, view
    names, `steps`, `status`, `help` — it echoes each result as a transcript line
    and keeps an `↑`/`↓` history, so the whole tool is operable by typing. Below
    it a vim/tmux **status bar** (`StatusBar`) is the always-visible summary
    (scenario · hosts · fired · ● ◐ ○ · false-alarms · reached-c2). Top-bar
    buttons are flat (no filled accent) because this is a console, not a pitch;
    clicking still works, the command line is just the faster path. No emoji.
    Two skins over one API: `data-skin="terminal"` (default, the main route) and
    `data-skin="dashboard"` (the earlier practitioner dashboard, kept so both can
    be shown/screenshotted). The base `:root` is the dashboard palette; the
    terminal skin is a scoped `:root[data-skin="terminal"]` + `[data-skin=
    "terminal"]` override, so the dashboard stays pristine. A top-bar `ui:<skin>`
    button toggles (persisted in localStorage); the command line prints a boot
    banner and takes `ui dashboard`. The structured views are shared — the skin
    is chrome, not a fork.
17. **The CLI is the tool; the UI is a lens.** `eda` (`cli.py`, a `console_scripts`
    entry point) is the primary interface: `eda run` performs a campaign and
    prints a detection-coverage report to the terminal (per-step DETECTED/
    VISIBLE_ONLY/BLIND with `●◐○`, the real egress flows, the three hypotheses)
    and **exits non-zero when any step is undetected**, so it gates CI like a test
    suite. `--json` is machine-readable; `scenarios`/`matrix`/`report`/`serve` are
    the rest. Output degrades gracefully (ANSI only on a tty, ASCII glyph fallback,
    stdout forced to UTF-8). The headless path is first-class because that is the
    surface a practitioner actually opens; the browser console is explicitly the
    optional lens, launched by `eda serve`. Positioning is honest everywhere: a
    teaching-grade detection-coverage harness with one real sensor, not a
    production scanner — the README's "Who would use it" + "What is real" say so.
18. **The modeling is calibrated against the one real sensor, in the open.** For
    every exfil flow the tool pairs the *modeled* egress reading (the allowlist
    applied to what the host declared it was sending) against the *real* egress
    collector's wire observation (destination + bytes read off the socket), and
    reports whether they agree (`egress_calibration` in state/report, a
    `CALIBRATION` block in `eda run`, a "Calibration — modeled = real" panel under
    the Telemetry view). `host.connect` stamps `declared_*` on the Observation,
    `Node` keeps every `network_observation`, and `egress.calibration_row` is the
    single shared comparison. The point is to answer "why trust the modeled
    sensors?" up front: on the one sensor we can ground-truth, the model matches
    reality on every flow; the two would only diverge if an attack lied about its
    destination, which is exactly where the real collector earns its place.
