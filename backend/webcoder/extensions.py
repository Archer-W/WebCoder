"""Public extension API for plugins.

The seam that lets a deployment add coding-agent adapters or replace the auth
provider WITHOUT editing framework files. A plugin module (listed in ``WC_PLUGINS``,
comma-separated import paths) is imported at startup; its import-time side effects
register everything via this API. Mirrors RCALibrary's ``extensions.py``.
"""

from __future__ import annotations

import importlib
from typing import Any, Callable

from .auth.base import AuthProvider

# agent key (e.g. "copilot") -> factory() -> CodingAgent. Built-ins are registered in
# deps.get_agent_registry; plugins add more here without editing framework files.
_agent_factories: dict[str, Callable[[], Any]] = {}
_auth_provider: AuthProvider | None = None


# -- coding agents ----------------------------------------------------------
def register_agent(key: str, factory: Callable[[], Any]) -> None:
    """Register a CodingAgent factory for a ``WC_AGENT`` value.

    ``factory() -> CodingAgent``. Selecting an unregistered key degrades to the
    built-in ``simulated`` agent (never crashes)."""
    _agent_factories[key] = factory


def registered_agents() -> dict[str, Callable[[], Any]]:
    return dict(_agent_factories)


def get_agent_factory(key: str) -> Callable[[], Any] | None:
    return _agent_factories.get(key)


# -- authentication ---------------------------------------------------------
def set_auth_provider(provider: AuthProvider) -> None:
    """Install the auth provider used by the API (replaces anonymous)."""
    global _auth_provider
    _auth_provider = provider


def get_auth_provider() -> AuthProvider | None:
    return _auth_provider


# -- plugin loading ---------------------------------------------------------
def load_plugins(module_paths: list[str]) -> list[str]:
    """Import each plugin module so its registrations take effect.

    Returns the list of successfully imported module paths.
    """
    loaded: list[str] = []
    for raw in module_paths:
        path = raw.strip()
        if not path:
            continue
        importlib.import_module(path)
        loaded.append(path)
    return loaded


# -- testing helper ---------------------------------------------------------
def _reset() -> None:
    """Clear registered extensions (used by tests for isolation)."""
    global _auth_provider
    _agent_factories.clear()
    _auth_provider = None


__all__ = [
    "register_agent",
    "registered_agents",
    "get_agent_factory",
    "set_auth_provider",
    "get_auth_provider",
    "load_plugins",
]
