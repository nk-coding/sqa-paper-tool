"""The probe pod of the network self-test (ADR 4 "The fence"; the relay side is ``netcheck.py``).

Runs in the jobs namespace with a build pod's labels, so the same NetworkPolicies apply to it. It
tries a TCP connection to each target it is given (addresses a build pod must never reach: the
relay's port 8060, the Kubernetes API), prints the results as one JSON line and exits with
``OPEN_EXIT`` if any connection succeeded, 0 if none did. A refused or timed-out connection both
count as blocked: only a completed handshake proves the policy is not enforced.
"""

from __future__ import annotations

import json
import os
import socket
import sys

ENV_TARGETS = "COMPILER_NETPROBE_TARGETS"   # JSON [[label, host, port], ...]
OPEN_EXIT = 3
CONNECT_TIMEOUT = 5.0


def reachable(host: str, port: int, timeout: float = CONNECT_TIMEOUT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def main() -> int:
    targets = json.loads(os.environ.get(ENV_TARGETS) or "[]")
    results = {label: reachable(host, int(port)) for label, host, port in targets}
    print(json.dumps({"reached": results}), flush=True)
    return OPEN_EXIT if any(results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
