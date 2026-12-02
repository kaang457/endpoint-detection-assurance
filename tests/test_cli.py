"""The CLI is the tool without a browser, so these pin its contract at the
process boundary: exit codes a CI job would gate on, and JSON a script can read."""

from __future__ import annotations

import json

from eda.cli import main


def test_run_exits_nonzero_when_coverage_has_gaps(capsys):
    # Every built-in scenario leaves at least one step undetected, so `run`
    # reports a gap and exits non-zero — the behaviour a CI gate relies on.
    code = main(["run", "--scenario", "uber-breach", "--no-color"])
    out = capsys.readouterr().out
    assert code == 1
    assert "VERDICT" in out and "undetected" in out


def test_run_json_is_machine_readable(capsys):
    code = main(["run", "--scenario", "ai-agent-hijack", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1  # a3 is visible-only, so there is a gap
    assert payload["tally"] == {"detected": 3, "visible_only": 2, "blind": 0}
    # the exfil over the allowlisted LLM channel did not reach C2
    assert payload["beacons_reached_c2"] == 1
    assert any(f["dest"] == "llm-gw:443" and f["allowed"] for f in payload["egress"])


def test_unknown_scenario_is_a_clean_error_not_a_traceback(capsys):
    code = main(["run", "--scenario", "does-not-exist"])
    assert code == 2
    assert "unknown scenario" in capsys.readouterr().err


def test_scenarios_lists_every_registered_scenario(capsys):
    assert main(["scenarios", "--no-color"]) == 0
    out = capsys.readouterr().out
    for sid in ("uber-breach", "ai-agent-hijack", "web-injection"):
        assert sid in out


def test_matrix_prints_a_row_per_technique(capsys):
    assert main(["matrix", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "T1041 Exfiltration Over C2 Channel" in out
    assert "edr" in out and "osquery" in out
