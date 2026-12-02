# Demo runbook (~4 minutes)

The point to land: **a trace in the logs is not an alert.** EDA measures that gap.

## 0. Setup (once, before class)

```bash
pip install -e ".[dev]"      # puts `eda` on PATH;  `python -m eda.cli` also works
```

## 1. The tool is a CLI (90s) — "no browser needed"

```bash
eda run
```

Point at the output: each step is `●` detected / `◐` visible-only / `○` blind; the
`VERDICT` line and the non-zero exit code. Then:

```bash
eda run --scenario ai-agent-hijack
```

Show the egress collector line: the stolen secret leaves to the **allowlisted**
`llm-gw:443` — `ALLOWED`, no alert. That is the visible-but-undetected gap, proven
by the one real sensor.

```bash
eda run --json | jq .tally      # same run, machine-readable → this is the CI gate
```

Say it: "run this in CI; it fails the build when a technique stops being detected."

## 2. The console is an optional lens (90s)

```bash
eda serve        # → http://localhost:8000   (or: docker compose up --build)
```

- It opens as a **terminal UI**. In the command line at the bottom, type `run`,
  then `telemetry`, then toggle **only real-sensor** — two real `edr` rows,
  `source=egress-collector`.
- **H2 live:** go to *Attack chain*, fire the database beacon (`DETECTED`), fire
  the log-tamper step, fire the beacon again → now `BLIND`. Same action, detection
  disappeared.
- Click **ui:terminal** in the top bar → the earlier **dashboard** skin. Say:
  "same tool, two front-ends, one API — the UI is a lens, the CLI is the tool."

## 3. Close (30s)

"We measured, not assumed. Three steps were blind for three different reasons;
one exfil was visible but never alerted. Most sensors here are simulated — but
the network one is real, which is the proof the architecture takes real sensors
next."

## If something fails

- No `eda` command → `python -m eda.cli run` (same thing).
- Port busy → `eda serve --port 8001`.
- Docker engine not running → use the local `eda serve` path instead.
