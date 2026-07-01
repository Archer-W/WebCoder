"""Per-job EventBus — a ring buffer + fan-out to SSE subscribers.

The agent's ``stream_cb`` fires on a worker thread (``asyncio.to_thread``), so
``publish`` is thread-safe: it hops onto the app's event loop via
``call_soon_threadsafe``. Late subscribers replay the buffered history first, then
stream live events, with a monotonic ``seq`` used to de-duplicate the handoff. When
the job ends, ``close`` wakes every subscriber so the SSE response completes cleanly.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator


class EventBus:
    def __init__(self, loop: asyncio.AbstractEventLoop, buffer_size: int = 2000):
        self._loop = loop
        self._buffer_size = buffer_size
        self._buffer: list[dict[str, Any]] = []
        self._subs: set[asyncio.Queue] = set()
        self._seq = 0
        self._closed = False

    # -- producer side (callable from any thread) ------------------------------
    def publish(self, event: dict[str, Any]) -> None:
        self._loop.call_soon_threadsafe(self._publish_on_loop, event)

    def close(self) -> None:
        self._loop.call_soon_threadsafe(self._close_on_loop)

    # -- loop-thread internals -------------------------------------------------
    def _publish_on_loop(self, event: dict[str, Any]) -> None:
        if self._closed:
            return
        self._seq += 1
        event = {**event, "seq": self._seq}
        self._buffer.append(event)
        if len(self._buffer) > self._buffer_size:
            self._buffer.pop(0)
        for q in self._subs:
            q.put_nowait(event)

    def _close_on_loop(self) -> None:
        if self._closed:
            return
        self._closed = True
        for q in self._subs:
            q.put_nowait(None)  # sentinel -> subscribers finish

    # -- consumer side (async generator for SSE) -------------------------------
    async def subscribe(self) -> AsyncIterator[dict[str, Any]]:
        q: asyncio.Queue = asyncio.Queue()
        self._subs.add(q)
        try:
            # Snapshot + register happen with no await in between -> no lost/dup events.
            history = list(self._buffer)
            last_seq = history[-1]["seq"] if history else 0
            for event in history:
                yield event
            if self._closed:
                return
            while True:
                event = await q.get()
                if event is None:  # close sentinel
                    return
                if event["seq"] <= last_seq:  # already replayed
                    continue
                yield event
        finally:
            self._subs.discard(q)
