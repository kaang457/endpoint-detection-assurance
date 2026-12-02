"""The one sensor in the tool that is not modeled: a real egress collector.

Every other sensor decides *in process* whether it would have recorded an action
— a coverage model. This one does not. It binds a real loopback socket and runs
an accept loop, and every exfiltration step opens a genuine TCP connection to it.
It then logs the flow from what actually crossed the wire:

- the destination it was asked to reach — the CONNECT target, exactly how a
  forward proxy (Squid/Zscaler) or an NDR reading TLS SNI learns the host, and
- the number of bytes it *actually received*, counted here, not trusted from the
  client.

Nothing in a `NetFlow` is taken from the attacker's own variables, so the
allowlist decision is made on observed data rather than asserted data. That is
what makes the network half of the measurement ground truth: the connection
genuinely happened, a separate component genuinely observed it, and detection
runs on that observation.

The one field the client asserts is its source identity: a single loopback
process cannot present fifty distinct source IPs. That limitation is stated, not
hidden — on a real deployment the proxy reads the source from the connection.
"""

from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass

from .detection import EGRESS_ALLOWLIST

_TAG = "EGRESS1"


def modeled_allowed(dest: str) -> bool:
    """What a purely *modeled* egress sensor would conclude for a flow to `dest`:
    the same allowlist policy, but evaluated on its own, separate from the real
    collector's `NetFlow.allowed`. The calibration pairs the two so the audience
    can see the modeled reading and the wire-observed reading agree on every flow
    — the one sensor we can ground-truth, validating the modeling elsewhere."""
    return dest in EGRESS_ALLOWLIST


def calibration_row(declared_dest: str, declared_bytes: int, flow: "NetFlow") -> dict:
    """One comparison: what the attack *declared* it was sending (the modeled
    reading) against what the collector *observed on the wire* (the real one).
    `match` is true when destination, byte count and policy verdict all agree."""
    modeled = modeled_allowed(declared_dest)
    return {
        "src": flow.src,
        "dest": flow.dest,
        "bytes": flow.bytes_,
        "modeled_allowed": modeled,
        "real_allowed": flow.allowed,
        "match": (
            declared_dest == flow.dest
            and declared_bytes == flow.bytes_
            and modeled == flow.allowed
        ),
    }


@dataclass(frozen=True)
class NetFlow:
    """One outbound connection as the collector observed it on the wire."""

    ts: float
    src: str
    dest: str
    bytes_: int

    @property
    def allowed(self) -> bool:
        """Egress-proxy policy on the observed destination: the same allowlist
        the detection rule uses, enforced here at the network vantage. A flow the
        policy allows but that still carried stolen data is the gap this tool is
        built to surface."""
        return self.dest in EGRESS_ALLOWLIST


def _parse_frame(blob: bytes) -> tuple[str, str, bytes]:
    """Split a received connection into (src, dest, payload). The first line is
    the client's CONNECT-style preamble; everything after it is real payload."""
    head, _sep, payload = blob.partition(b"\n")
    parts = head.split(b" ", 2)
    if len(parts) == 3 and parts[0] == _TAG.encode():
        return parts[1].decode("ascii", "replace"), parts[2].decode("ascii", "replace"), payload
    # Raw bytes that don't speak the preamble: still a flow that happened, logged
    # against an unknown destination rather than dropped.
    return "?", "unknown", blob


class EgressCollector:
    """A loopback forward-proxy stand-in that logs every flow sent through it."""

    def __init__(self, host: str = "127.0.0.1") -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, 0))
        self._sock.listen(8)
        self.host, self.port = self._sock.getsockname()
        self.flows: list[NetFlow] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._running = True

    def __enter__(self) -> "EgressCollector":
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _serve(self) -> None:
        while self._running:
            try:
                conn, _addr = self._sock.accept()
            except OSError:
                return
            with conn:
                self._handle(conn)

    def _handle(self, conn: socket.socket) -> None:
        conn.settimeout(5)
        buffer = bytearray()
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:  # client shut its write side: the flow is complete
                    break
                buffer.extend(chunk)
        except OSError:
            pass
        src, dest, payload = _parse_frame(bytes(buffer))
        self.flows.append(NetFlow(ts=time.time(), src=src, dest=dest, bytes_=len(payload)))
        try:
            conn.sendall(f"LOGGED {dest} {len(payload)}\n".encode("ascii"))
        except OSError:
            pass

    def close(self) -> None:
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass
