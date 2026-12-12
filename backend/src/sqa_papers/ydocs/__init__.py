"""Live documents: one Yjs document per text file, stored as an append-only update log.

- ``store``: Postgres persistence (append + NOTIFY, load, compaction into snapshots).
- ``service``: server-side reads and writes (minimal diffs so anchors survive).
- ``positions``: Yjs RelativePosition bytes <-> code point offsets.
- ``rooms``: live y-websocket rooms (one per file per process), fed by ``LISTEN ydoc``.
"""

from .model import SYSTEM, Actor

__all__ = ["SYSTEM", "Actor"]
