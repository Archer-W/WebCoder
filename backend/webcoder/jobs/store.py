"""In-memory TTL session store — structurally copied from RCALibrary's
``ai/engine.py`` ``_SessionStore``.

Used two ways: the job manager tracks live jobs here, and the simulated agent tracks
per-session clarify turns. ``begin`` prunes stale entries, gets-or-creates the entry,
stamps it, and bumps a turn counter — so callers get free TTL sweeping without a cron.
"""

from __future__ import annotations

import time
import uuid
from typing import Any


class SessionStore:
    def __init__(self, ttl_s: int, max_turns: int):
        self._ttl_s = ttl_s
        self.max_turns = max_turns
        self._sessions: dict[str, dict[str, Any]] = {}

    def begin(self, session_id: str | None, defaults: dict) -> tuple[str, dict[str, Any]]:
        """Prune stale sessions, get-or-create this one, stamp it, bump ``turns``.

        Returns ``(session_id, state)``.
        """
        cutoff = time.time() - self._ttl_s
        for s in [s for s, st in self._sessions.items() if st["updated"] < cutoff]:
            del self._sessions[s]
        sid = session_id or uuid.uuid4().hex
        st = self._sessions.get(sid)
        if st is None:
            st = {"updated": 0.0, "turns": 0, **defaults}
            self._sessions[sid] = st
        st["updated"] = time.time()
        st["turns"] += 1
        return sid, st

    def get(self, sid: str) -> dict[str, Any] | None:
        return self._sessions.get(sid)

    def all(self) -> list[dict[str, Any]]:
        return list(self._sessions.values())

    def drop(self, sid: str) -> None:
        self._sessions.pop(sid, None)
