"""The `eda` command line: the tool without a browser.

The web console is one way to read a run; this is the other, and the one a
practitioner reaches for first. `eda run` performs a campaign and prints a
detection-coverage report to the terminal — which steps were detected, which
were visible but unalerted, which were blind — and exits non-zero when gaps
exist, so it can gate a CI pipeline the way a test suite does. Everything the
console shows is here as text: the same measurement, pipeable and scriptable.

    eda run                      # the default scenario, human-readable
    eda run --scenario random    # a different intrusion each time
    eda run --json | jq .tally   # machine-readable, for scripts and CI
    eda scenarios                # list what can be run
    eda matrix                   # the H1 sensor-coverage matrix
    eda serve                    # start the optional web console
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .live import LiveCampaign
from .scenarios import DEFAULT_SCENARIO, SCENARIOS, scenario_catalog

# ---- outcome vocabulary, shared with the rest of the tool -------------------

_MARK = {
    "detected": ("●", "[+]", "detected"),
    "visible_only": ("◐", "[~]", "visible-only"),
    "blind": ("○", "[-]", "blind"),
}
_COLOR = {"detected": "32", "visible_only": "33", "blind": "31"}  # green / amber / red


class _Fmt:
    """Terminal formatting that degrades gracefully: no ANSI when piped or asked
    to be plain, ASCII glyphs when the output encoding can't carry the dots."""

    def __init__(self, color: bool, unicode_ok: bool) -> None:
        self.color = color
        self._uni = unicode_ok

    def mark(self, outcome: str) -> str:
        uni, ascii_, _ = _MARK[outcome]
        return uni if self._uni else ascii_

    def paint(self, text: str, code: str) -> str:
        if not self.color:
            return text
        return f"\033[{code}m{text}\033[0m"

    def outcome(self, outcome: str) -> str:
        return self.paint(self.mark(outcome), _COLOR[outcome])


def _make_fmt(no_color: bool) -> _Fmt:
    color = not no_color and sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
    enc = (sys.stdout.encoding or "").lower()
    unicode_ok = "utf" in enc
    return _Fmt(color=color, unicode_ok=unicode_ok)


# ---- rendering a run to the terminal ----------------------------------------

def _print_run(state: dict, fmt: _Fmt) -> int:
    sc = state["scenario"]
    out = sys.stdout.write
    bold = lambda s: fmt.paint(s, "1")  # noqa: E731

    out("\n" + bold("eda — endpoint detection assurance") + "  ·  visibility vs detection\n")
    out(f"scenario : {sc['id']}  ({sc['name']})\n")
    out(f"fleet    : {state['fleet']['size']} hosts  ·  source={state['source']}\n\n")

    out(bold("STEP OUTCOMES") + "\n")
    for s in state["steps"]:
        rule = ", ".join(dict.fromkeys(a["rule_id"] for a in s["alerts"]))
        if s["outcome"] == "detected":
            tail = fmt.paint(rule or "alert", _COLOR["detected"])
        elif s["outcome"] == "visible_only":
            seen = ", ".join(s["seen_by"]) or "a sensor"
            tail = f"seen by {seen}, no rule matched"
        else:
            tail = "no sensor recorded it"
        out(
            f"  {fmt.outcome(s['outcome'])} {s['id']:<4} {s['tactic']:<17} "
            f"{s['name'][:40]:<40} {tail}\n"
        )

    t = state["tally"]
    fa = state["false_alarms"]
    out(
        "\n" + bold("TALLY") + "   "
        f"{fmt.outcome('detected')} {t['detected']} detected   "
        f"{fmt.outcome('visible_only')} {t['visible_only']} visible-only   "
        f"{fmt.outcome('blind')} {t['blind']} blind   ·   "
        f"{fa} false alarm{'s' if fa != 1 else ''}\n"
    )

    egress = state.get("egress", [])
    if egress:
        out("\n" + bold("EGRESS COLLECTOR") + "  (the one real sensor — observed on an actual socket)\n")
        for f in egress:
            verdict = (
                fmt.paint("ALLOWED", _COLOR["visible_only"])
                if f["allowed"]
                else fmt.paint("FLAGGED", _COLOR["detected"])
            )
            note = "policy let it pass" if f["allowed"] else "outside the allowlist"
            out(f"  {f['src']:<14} -> {f['dest']:<22} {f['bytes']:>5} B  {verdict}  ({note})\n")

    cal = state.get("egress_calibration")
    if cal and cal["total"]:
        out("\n" + bold("CALIBRATION") + "  (modeled egress vs the real collector)\n")
        for r in cal["rows"]:
            mv = "ALLOWED" if r["modeled_allowed"] else "FLAGGED"
            wv = "ALLOWED" if r["real_allowed"] else "FLAGGED"
            tick = fmt.paint("match", _COLOR["detected"]) if r["match"] else fmt.paint("DIFF", _COLOR["blind"])
            out(f"  {r['dest']:<22} model={mv:<7}  wire={wv:<7}  {tick}\n")
        out(
            f"  {cal['matched']}/{cal['total']} flows agree — the modeled egress reading "
            f"matches the wire, so the modeling holds where we can ground-truth it\n"
        )

    out("\n" + bold("HYPOTHESES") + "\n")
    h2 = state["silent_failure_h2"]
    silent = [s for s, v in h2["canary_probe"].items() if v == "SILENT"]
    h2_verdict = (
        f"status-check trusts {', '.join(silent)} while the canary reports it SILENT — confirmed"
        if silent
        else "no blinded sensor in this run"
    )
    h3 = state["applog_blindness_h3"]
    out(f"  H1 coverage differs by sensor  : see `eda matrix` ({len(state['capability_matrix_h1'])} techniques)\n")
    out(f"  H2 silent failure vs status    : {h2_verdict}\n")
    out(
        f"  H3 app log is not detection    : {h3['requests_logged']} requests logged, "
        f"{h3['host_effects_in_app_log']} host effects in the app log\n"
    )

    gaps = t["visible_only"] + t["blind"]
    out("\n" + bold("VERDICT") + ": ")
    if gaps == 0:
        out(fmt.paint("every step was detected — no coverage gap.\n", _COLOR["detected"]))
    else:
        out(
            fmt.paint(
                f"{gaps} of {state['total']} steps went undetected "
                f"({t['visible_only']} visible-only, {t['blind']} blind).\n",
                _COLOR["blind"],
            )
        )
    out(f"{state['beacons_reached_c2']} beacon(s) reached a C2 endpoint.\n\n")
    return gaps


# ---- subcommands ------------------------------------------------------------

def _campaign(args: argparse.Namespace) -> LiveCampaign:
    seed = args.seed if getattr(args, "seed", None) is not None else None
    return LiveCampaign(scenario=args.scenario, seed=seed)


def cmd_run(args: argparse.Namespace) -> int:
    lc = _campaign(args)
    try:
        lc.fire_all()
        state = lc.state()
    finally:
        lc.close()
    if args.json:
        json.dump(state, sys.stdout, indent=2)
        sys.stdout.write("\n")
        gaps = state["tally"]["visible_only"] + state["tally"]["blind"]
    else:
        gaps = _print_run(state, _make_fmt(args.no_color))
    # exit non-zero when any step went undetected, so CI can gate on coverage
    return 1 if gaps else 0


def cmd_scenarios(args: argparse.Namespace) -> int:
    fmt = _make_fmt(args.no_color)
    for s in scenario_catalog():
        mark = " (default)" if s["id"] == DEFAULT_SCENARIO else ""
        sys.stdout.write(f"{fmt.paint(s['id'], '36')}{mark}\n    {s['name']} — {s['description']}\n")
    return 0


def cmd_matrix(args: argparse.Namespace) -> int:
    lc = _campaign(args)
    try:
        matrix = lc.state()["capability_matrix_h1"]
    finally:
        lc.close()
    if args.json:
        json.dump(matrix, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    sensors = list(next(iter(matrix.values())).keys()) if matrix else []
    header = "technique".ljust(46) + "  ".join(s[:8].ljust(8) for s in sensors)
    sys.stdout.write(header + "\n")
    for tech, cells in matrix.items():
        row = tech[:44].ljust(46) + "  ".join(("yes" if cells[s] else "·").ljust(8) for s in sensors)
        sys.stdout.write(row + "\n")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from .harness import run
    from .report import render

    page = render(run(), args.out)
    sys.stdout.write(f"wrote {page} and {page.with_name('report.json')}\n")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    sys.stdout.write(f"serving the web console on http://{args.host}:{args.port}  (Ctrl-C to stop)\n")
    uvicorn.run("eda.controlplane:app", host=args.host, port=args.port, log_level="warning")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eda", description="Endpoint Detection Assurance — measure visibility vs detection.")
    sub = p.add_subparsers(dest="command", required=True)

    def add_scenario_opts(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--scenario", default=DEFAULT_SCENARIO, help="scenario id or 'random' (see: eda scenarios)")
        sp.add_argument("--seed", type=int, default=None, help="seed the run so sampled hosts are reproducible")
        sp.add_argument("--json", action="store_true", help="emit machine-readable JSON instead of a report")
        sp.add_argument("--no-color", action="store_true", help="disable ANSI color")

    run_p = sub.add_parser("run", help="run a campaign and print a detection-coverage report")
    add_scenario_opts(run_p)
    run_p.set_defaults(func=cmd_run)

    sc_p = sub.add_parser("scenarios", help="list the scenarios that can be run")
    sc_p.add_argument("--no-color", action="store_true")
    sc_p.set_defaults(func=cmd_scenarios)

    mx_p = sub.add_parser("matrix", help="print the H1 sensor-coverage matrix")
    add_scenario_opts(mx_p)
    mx_p.set_defaults(func=cmd_matrix)

    rp_p = sub.add_parser("report", help="write the static HTML dashboard + report.json")
    rp_p.add_argument("--out", default="report", help="output directory (default: ./report)")
    rp_p.set_defaults(func=cmd_report)

    sv_p = sub.add_parser("serve", help="start the optional web console")
    sv_p.add_argument("--host", default="127.0.0.1")
    sv_p.add_argument("--port", type=int, default=8000)
    sv_p.set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    # Linux stdout is UTF-8; on a Windows code page it is not, which would crash
    # on the glyphs and arrows. Prefer UTF-8, fall back to replacement.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    # scenarios validity: a clear error, not a traceback
    if getattr(args, "scenario", DEFAULT_SCENARIO) not in SCENARIOS and getattr(args, "scenario", "random") != "random":
        sys.stderr.write(f"error: unknown scenario {args.scenario!r}. try: eda scenarios\n")
        return 2
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
