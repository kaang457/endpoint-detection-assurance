# Running EDA on another machine (presentation runbook)

Three ways, most robust first. For the live demo you only need **one**.

## Prerequisites
- **Python 3.11+** (`python --version`). This is the only hard requirement for the CLI.
- **git** (to clone), or just download the repo as a ZIP.
- Internet is needed **only** for the web console (`pip install`) or Docker — the
  CLI demo below needs no network and no install.

```bash
git clone https://github.com/kaang457/endpoint-detection-assurance.git
cd endpoint-detection-assurance
```

---

## 1. CLI demo — zero install, zero internet (most reliable)

Runs the whole measurement (the tables, the egress collector, the
modeled-vs-real calibration) with pure Python. Nothing to install.

**Git Bash / macOS / Linux:**
```bash
PYTHONPATH=src python -m eda.cli run
PYTHONPATH=src python -m eda.cli run --scenario ai-agent-hijack
PYTHONPATH=src python -m eda.cli matrix
```

**Windows PowerShell:**
```powershell
$env:PYTHONPATH="src"; python -m eda.cli run
$env:PYTHONPATH="src"; python -m eda.cli run --scenario ai-agent-hijack
```

**Windows cmd.exe:**
```cmd
set PYTHONPATH=src
python -m eda.cli run
```

`run` exits non-zero when there is a coverage gap (that is the CI-gate point).

## 2. Web console — needs a one-time install (internet once)

Installs FastAPI + Uvicorn and puts `eda` on PATH. The React UI is already
built into the repo, so **no Node/npm is needed**.

```bash
pip install -e ".[dev]"      # one time; downloads 2 packages
eda serve                    # → http://localhost:8000
```
In the browser, type `run` then `telemetry` in the bottom command line. Under the
egress panel you will see **Calibration — modeled = real**. Port busy? `eda serve --port 8001`.

If `pip install` fails (old pip / proxy), the CLI path (#1) still works with no install.

## 3. Docker — fully self-contained (internet once, Docker installed)

Builds the UI and serves it with the API in one container.
```bash
docker compose up --build    # → http://localhost:8000
```

---

## Pre-presentation checklist (do this the night before, with internet)
1. `git clone` the repo on the machine you will present from.
2. Run **#1** once (`PYTHONPATH=src python -m eda.cli run`) — confirm you see the
   STEP OUTCOMES table, EGRESS COLLECTOR, CALIBRATION, and VERDICT.
3. If you want the browser console, also run **#2** (`pip install -e ".[dev]"` then
   `eda serve`) and open `http://localhost:8000` once, so it is warm.
4. Keep the CLI path (#1) as your fallback — it needs nothing but Python.

## Where are the slides?
`sunum.pptx` (and `rapor.pdf`) are **not** in the repo (they carry your name and
student number). Carry them on cloud/USB and open `sunum.pptx` on the demo machine
directly; the tool above is what you run live next to the slides.
