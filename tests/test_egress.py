"""The egress collector is the one real sensor: it observes an actual socket,
not a coverage model. These tests pin that the record comes from the wire — the
destination it was told to reach and the bytes it actually received — and that
the Observation a step produces carries the collector's echo, not the caller's
own variables. They talk to a real collector over a real loopback socket."""

from __future__ import annotations

import socket

from eda import host
from eda.egress import EgressCollector, NetFlow, calibration_row


def _send(collector: EgressCollector, frame: bytes) -> bytes:
    with socket.create_connection((collector.host, collector.port), timeout=5) as sock:
        sock.sendall(frame)
        sock.shutdown(socket.SHUT_WR)
        return sock.recv(4096)


def test_destination_comes_from_the_wire_not_a_byte_count_claim():
    # The preamble names the destination; the payload is five bytes. The collector
    # must log that destination and must count the bytes itself (no length is sent
    # for it to trust), so an honest record is five bytes to evil:443.
    with EgressCollector() as collector:
        _send(collector, b"EGRESS1 nginx evil:443\n12345")
    flow = collector.flows[-1]
    assert flow.dest == "evil:443"
    assert flow.bytes_ == 5
    assert flow.src == "nginx"


def test_policy_allows_the_allowlist_and_denies_the_rest():
    assert NetFlow(ts=0.0, src="x", dest="llm-gw:443", bytes_=1).allowed is True
    assert NetFlow(ts=0.0, src="x", dest="db:5432", bytes_=1).allowed is True
    assert NetFlow(ts=0.0, src="x", dest="c2.attacker:443", bytes_=1).allowed is False


def test_connect_records_what_the_collector_echoed_back():
    payload = b"model-call:" + b"CANARY-SECRET"
    with EgressCollector() as collector:
        obs = host.connect(
            collector.host, collector.port, payload, actor="rag-gateway", label="llm-gw:443"
        )
    # The Observation's destination is the collector's echo of the wire, tagged as
    # coming from the real sensor rather than a modeled one.
    assert obs.target == "llm-gw:443"
    assert obs.detail["source"] == "egress-collector"
    assert obs.detail["bytes_sent"] == str(len(payload))
    assert collector.flows[-1].dest == "llm-gw:443"
    assert collector.flows[-1].allowed is True


def test_an_unlabeled_beacon_is_an_unlisted_destination():
    with EgressCollector() as collector:
        obs = host.connect(collector.host, collector.port, b"exfil:data", actor="payroll-api")
        flow = collector.flows[-1]
    assert obs.target == f"{collector.host}:{collector.port}"
    assert flow.allowed is False  # a raw beacon to a loopback port is not allowlisted


def test_calibration_matches_when_the_wire_confirms_the_declared_flow():
    # Honest flow: what the host declared it sent is what the collector observed,
    # so the modeled reading and the real one agree on destination, bytes, verdict.
    flow = NetFlow(ts=0.0, src="rag", dest="llm-gw:443", bytes_=56)
    row = calibration_row(declared_dest="llm-gw:443", declared_bytes=56, flow=flow)
    assert row["match"] is True
    assert row["modeled_allowed"] == row["real_allowed"] is True


def test_calibration_flags_a_lie_about_the_destination():
    # If the attack *declared* an allowlisted destination but the wire shows an
    # unlisted one, the modeled reading (trusting the claim) and the real one
    # diverge — the case where only the ground-truth collector catches it.
    flow = NetFlow(ts=0.0, src="rag", dest="c2.attacker:443", bytes_=56)
    row = calibration_row(declared_dest="llm-gw:443", declared_bytes=56, flow=flow)
    assert row["modeled_allowed"] is True
    assert row["real_allowed"] is False
    assert row["match"] is False


def test_run_calibration_agrees_on_every_flow():
    from eda.harness import run

    cal = run()["egress_calibration"]
    assert cal["total"] > 0
    assert cal["matched"] == cal["total"]
