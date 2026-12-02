# Endpoint Detection Assurance (EDA)

**Do your sensors actually see the attacks that hit your hosts?** This project
measures that instead of assuming it, and it keeps two questions strictly apart:

- **Visibility** — did any sensor record a trace of what happened?
- **Detection** — did a rule fire an alert about it?

An attack can be visible and still undetected. That gap is the whole subject.
It is the point of OWASP:2025 **A09 — "great logging with no alerting has
minimal value"** (Day 8) and of the prevention/visibility/detection split in
Day 15.

## What this is, concretely

A small, self-contained **detection-coverage harness**. It runs attack techniques
as real (benign) actions and reports, per technique and per host, whether a sensor
saw it and whether a rule fired — the same job a breach-and-attack-simulation tool
or a detection engineer's validation suite does (Atomic Red Team, MITRE ATT&CK
Navigator coverage maps, Caldera), at a size you can read on one screen. `eda run`
prints that report to the terminal and **exits non-zero when a gap exists**, so it
gates a CI pipeline the way a test suite does.

## Who would use it, and when

- A **detection engineer** asking "if I ship this rule, does the technique
  actually alert, or just leave a log?" — the visible-vs-detected split is the
  answer, per host.
- A **purple team** validating coverage before an assessment, wanting the gaps
  enumerated rather than assumed.
- **CI**: run `eda run` on every change to the ruleset and fail the build when a
  technique that used to alert regresses to visible-only or blind.
- A **class or onboarding**: it makes one thing unmissable — "we have logs" is
  not "we have detection."

**Honest scope.** Today the fleet and most sensors are *simulated*: the host
actions are real, but *which sensor saw them* is a documented coverage model. So
this is a teaching-grade harness and a worked architecture, not a drop-in
production scanner — a practitioner would run it to understand the method, or as
the skeleton to wire their real sensors into. One sensor (the network egress
collector) is already real, which is the proof that the same interface takes real
adapters (auditd / osquery / Falco) next. See
[What is real, and what is modeled](#what-is-real-and-what-is-modeled) before
trusting any single number.

## What it does

It stands up a **simulated company fleet of ~50 hosts** — each a lightweight
agent, no real VMs — with **heterogeneous roles** (edge-web, app, db,
workstation, jump, domain-controller) on **subnets that act as trust
boundaries**. Each role runs a different mix of sensors (**EDR / auditd /
osquery / app-log**), so coverage genuinely differs across the fleet.

A **multi-stage kill chain** then walks from a web foothold through a phished
laptop to the database and out to a C2 endpoint. Every step performs a **real
but benign** host action (a real child process, a real read of a planted dummy
secret, a real socket, a real log truncation), so the sensors are measured
against things that actually happened. Each step is scored:

| Outcome | Meaning |
|---|---|
| `DETECTED` | a rule fired |
| `VISIBLE_ONLY` | a sensor saw it, no rule matched — the gap |
| `BLIND` | no sensor saw it |

A current run: **50 agents · 12 steps · 8 detected · 1 visible-only · 3 blind ·
0 false alarms**, and all **3 beacons still reached C2**. The three blind steps
are blind for *different* reasons — an osquery-only laptop can't see a file read
(H1), an app host has no network sensor (H1), and the database's EDR was just
disabled (H2). Full figures in [`BENCHMARKS.md`](BENCHMARKS.md).

### Watch it live

The control plane's home page is an **operator console** (React) built as a
**terminal UI** — one monospace grid, a command line pinned at the bottom and a
vim-style status bar. You can drive the whole thing by typing (`fire a3`, `run`,
`scenario random`, `telemetry`, `steps`, `help`); every command echoes its result
as a transcript line. A `ui:<skin>` toggle (or the `ui dashboard` command) flips
between this terminal skin and an earlier **dashboard** skin — two front-ends over
the one API, so either can be shown. Its home is the **fleet** — every simulated VM as a tile
grouped by the trust boundary it sits behind, expandable to what the sensors on
it saw. The kill chain lights a
path from the edge inward, and a host breached with no alarm is flagged
`silent`. An *Attack chain* view fires steps one at a time; because state is
kept, you can fire the database beacon, see it **DETECTED**, disable logging,
and fire it again to watch the same action go **BLIND** — H2 by hand. A
*Telemetry* view is the raw event stream — every event a sensor actually
recorded, filterable by host/sensor/kind; a blind sensor simply has no rows, and
each host's drawer shows the same per sensor (`— no events recorded —` is the
coverage gap, made literal). At the top of it, an **Egress collector** panel
shows the one real sensor's own log: every outbound connection that genuinely
crossed the wire, the destination it observed and whether the egress policy
allowed it — the exfil that leaves inside an allowlisted channel is right there,
allowed and unalerted. `Ctrl/Cmd+K` opens a command palette. The UI is
built for a practitioner: dense, monospace where it's data, no decoration.

### Scenarios

The run is not one fixed story. A scenario picker (and `EDA_SCENARIO`) chooses
which intrusion plays out, and each lands on different hosts and produces a
different outcome mix:

| Scenario | Shape |
|---|---|
| **Uber-style breach** | web → phished laptop → database, ending in a silent exfil after the EDR is blinded (all three outcomes, both halves of H1) |
| **Phished laptop** | a workstation macro reaches the domain controller; osquery's blind spots and an app-tier exfil go unseen |
| **Web injection** | a well-watched edge host — almost everything caught, nothing blind |
| **DDoS smokescreen** | an alert storm hides one quiet exfil from an unmonitored app host |
| **AI agent hijack** | a prompt-injected AI agent smuggles a stolen secret out inside a trusted call to its LLM provider — seen, not detected |

"Random" picks one at random on a fresh fleet, and every reset re-rolls which
hosts are hit, so two runs rarely look the same. The default first load stays
deterministic (`uber-breach`, first hosts) so the canonical story shows.

## The tool and the target

The project is two layers with a seam between them. The **tool** is EDA itself —
the sensors, detection rules, scoring, canary and the operator console. The
**target** is the environment it measures: a `FleetSource` presenting a fleet of
hosts the way a VM-management system (Citrix/vSphere-class) would — inventory,
OS, addresses, virtual hardware, power and load. The simulated company fleet
(`simulated-citrix`) is one source; a different backend is a drop-in behind the
same interface, selected with `EDA_SOURCE`. The tool only *uses* the target, so
it stays reusable against a different fleet.

## What is real, and what is modeled

This matters for reading the results honestly, so it is stated plainly rather
than buried. **Every host action is real**: an attack step spawns a real child
process, reads a real (planted, dummy) file, opens a real socket, truncates a
real log. The sensors are measured against things that actually happened.

The question *"which sensor recorded that action"* is, for most sensors, a
**coverage model** — a deliberate, documented simplification. Standing up real
auditd / osquery / EDR agents on fifty hosts is not the contribution, and
modeling their known coverage (EDR sees the network, osquery does not, …) is
what lets the fleet be fifty hosts instead of one.

**One sensor is not modeled: the egress collector** (`egress.py`). It is a real
loopback forward-proxy / NDR stand-in. Every exfiltration opens a genuine TCP
connection *through* it; it parses the destination from the wire — the CONNECT
target, the way a proxy or an NDR reading TLS SNI learns the host — and counts
the bytes it actually receives, then applies the egress allowlist to that
*observed* destination. Nothing in a flow record is taken from the attacker's own
variables.

So the network half of the measurement is **ground truth**: the connection
genuinely happened, a separate component genuinely observed it, and the detection
ran on that observation. The headline gap — a stolen secret smuggled out inside
an allowlisted call to the LLM provider is *visible but not detected* — is backed
by a real flow (seen leaving, allowed by policy, no alert fired), not by an
assertion. The *Telemetry* view shows these flows in an "Egress collector (real)"
panel and tags the matching events `real`; a `only real-sensor` filter isolates
them.

| Layer | Real or modeled |
|---|---|
| Host actions (process / file / socket / log) | **real** OS operations |
| Network egress sensor (destination, bytes, egress policy) | **real** — observed on an actual socket |
| Endpoint sensor *coverage* (which kinds each sensor sees) | modeled, from each tool's documented capability |
| Sensor health / blinding (H2) | modeled |
| Source host identity on a flow | asserted by the client (one loopback process cannot present 50 source IPs) — stated, not hidden |

## Run it

### The tool: `eda` on the command line

The primary interface is a CLI — no browser, pipeable, scriptable, CI-ready.

```bash
pip install -e ".[dev]"          # puts `eda` on your PATH

eda run                          # run the default scenario, print a coverage report
eda run --scenario random        # a different intrusion each time
eda run --json | jq .tally       # machine-readable, for scripts and CI
eda scenarios                    # list what can be run
eda matrix                       # the H1 sensor-coverage matrix
python -m pytest                 # 40 passed
```

`eda run` prints per-step `DETECTED` / `VISIBLE_ONLY` / `BLIND`, the real egress
collector's flows, the three hypotheses, and **exits non-zero when any step went
undetected** — so it drops straight into CI as a coverage gate:

```yaml
# .github/workflows/detection.yml  (illustrative)
- run: eda run --scenario uber-breach    # fails the job if coverage regressed
```

### The web console (optional)

The same run, explorable in a browser — a **terminal-style** console (command
line + fleet + raw telemetry) with a classic **dashboard** skin toggle.

```bash
eda serve                        # -> http://localhost:8000  (or: docker compose up --build)
```

Containerized is the turnkey path — one hardened image (non-root, read-only
rootfs, caps dropped) builds the React UI and serves it with the API; `docker
compose run --rm eda eda run` runs the CLI inside it. `EDA_SOURCE` picks the
target, `EDA_FLEET_SIZE` scales it.

```bash
# dev with hot reload (optional): proxies the API to :8000
cd frontend && npm install && npm run dev       # http://localhost:5173
# the static one-page dashboard, no browser needed to generate:
eda report --out report                         # -> report/index.html + report.json
```

Key HTTP endpoints (what the console drives): `GET /live/state` ·
`POST /live/fire/{id}` · `POST /live/reset` · `POST /live/fire-all` ·
`GET /report.html` · `GET /catalog`.

## How the hypotheses show up

- **H1 — coverage differs by sensor.** Shown as scored steps: the same exfil is
  `DETECTED` on the EDR edge host (s3) but `BLIND` on the auditd-only app host
  (s8); the same credential read is `DETECTED` on EDR/auditd hosts but `BLIND`
  on the osquery-only workstation (s6). See the capability matrix in the
  dashboard / `capability_matrix_h1` in the JSON.
- **H2 — silent failure beats the status check.** After logging is disabled on
  the database, the status check still reports the EDR `healthy` while the
  canary reports it `SILENT` (`silent_failure_h2`).
- **H3 — the app log is not detection.** The application logs its requests and
  *none* of the host effects the attack caused (`applog_blindness_h3`).

## Layout

```
src/eda/
  events.py       Observation -> Event -> Alert: the shared vocabulary
  host.py         real, benign host actions (process / file / socket / log)
  sensors.py      modeled-coverage sensors (H1) and a canary health probe (H2)
  egress.py       the one real sensor: a collector that logs actual outbound sockets
  detection.py    detection rules + the engine that runs them (policy-as-code)
  node.py         one monitored host: sensors + rules + the event/alert record
  roles.py        roles, their sensor profiles, subnets and reachability
  source.py       the tool/target seam: a FleetSource and the simulated fleet
  agent.py        one monitored host = a node built from a host spec
  fleet.py        the fleet built from a source, and its sandbox
  scenarios.py    the kill chain: real steps tagged with ATT&CK / OWASP / lecture
  scoring.py      visibility-vs-detection scoring (the measurement)
  report.py       report.json + the static dashboard
  harness.py      run the campaign end to end (headless)
  cli.py          the `eda` command: run / scenarios / matrix / report / serve
  live.py         the step-at-a-time campaign + per-host fleet state
  controlplane.py FastAPI service: serves the web UI and the JSON API
  catalog.py      the planted vulnerabilities, indexed to the course
  webui/          the built React console (generated by `npm run build`)
frontend/         the React + Vite source for the console (Vaul, cmdk, sonner,
                  Radix, Base UI, NumberFlow)
docs/course-mapping.md   how each piece maps to a lecture
tests/                    unit + one integration test
```

## Roadmap (easy next iterations)

The code is structured so these are additive, not rewrites:

1. **More real sensors.** The network egress sensor is already real (`egress.py`
   observes an actual socket). `sensors.py` is the same interface for the rest;
   swap the coverage model for actual auditd / Falco / osquery adapters behind
   the same `record()`, the way the collector grounds the network path today.
2. **One container per agent.** Today the fleet is simulated in one process;
   each agent can become its own hardened container reporting to the control
   plane.
3. **More scenarios.** Add an `AttackStep` (IDOR/BOLA privilege escalation from
   Day 9, a supply-chain tampered image from Day 14, a weak-TLS beacon from
   Day 4). Each new step is one function + one catalog entry.
4. **LLM-agent host.** The proposal's extension: add a hijacked RAG agent as one
   more role whose host effects the endpoint sensor sees but the app log misses.
5. **Real telemetry stack.** Feed events into Prometheus/Loki/Grafana as
   instruments (they are not the contribution).

See `420_proposal.md` for the full proposal and `docs/course-mapping.md` for the
lecture-by-lecture mapping.
