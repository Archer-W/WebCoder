"""Agent registry — key -> CodingAgent. Mirrors RCALibrary's ``SolutionRegistry``.

The API/JobManager look agents up here and call the interface; they never branch on
which agent is active. Selecting an unregistered key degrades to ``simulated`` in
``deps.get_agent`` (never crashes).
"""

from __future__ import annotations

from .base import CodingAgent


class AgentRegistry:
    def __init__(self):
        self._by_key: dict[str, CodingAgent] = {}

    def register(self, agent: CodingAgent) -> None:
        self._by_key[agent.key] = agent

    def get(self, key: str) -> CodingAgent | None:
        return self._by_key.get(key)

    def all(self) -> list[CodingAgent]:
        return [self._by_key[k] for k in sorted(self._by_key)]

    def keys(self) -> list[str]:
        return sorted(self._by_key)
