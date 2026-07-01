"""Dependency providers (singletons). FastAPI routes ``Depends`` on these.

Each is ``lru_cache``-d so registries/providers are built once. Swapping a provider
later (real auth, a DB audit sink, a new agent) means changing only the factory here —
route signatures are untouched. Mirrors RCALibrary's ``deps.py``.

Note: the agent registry and job manager are added in P1/P2; P0 only wires the auth
and audit seams so ``/api/meta`` boots.
"""

from __future__ import annotations

from functools import lru_cache

from . import extensions
from .agents.base import CodingAgent
from .agents.claude_code import ClaudeCodeAgent
from .agents.copilot import CopilotAgent
from .agents.registry import AgentRegistry
from .agents.simulated import SimulatedAgent
from .audit.file import FileAuditLogger
from .audit.noop import NoopAuditLogger
from .auth.anonymous import AnonymousAuthProvider
from .auth.base import Principal
from .config import get_settings

_auth_provider = AnonymousAuthProvider()


@lru_cache
def get_audit_logger():
    settings = get_settings()
    if settings.audit_mode == "file":
        return FileAuditLogger(settings.audit_file)
    return NoopAuditLogger()


@lru_cache
def get_agent_registry() -> AgentRegistry:
    """Built-in agents + any registered by plugins. Real CLI adapters (claude_code,
    copilot) register here in P5/P6; until then only the offline ``simulated`` agent
    is available, and an unknown ``WC_AGENT`` degrades to it."""
    settings = get_settings()
    registry = AgentRegistry()
    registry.register(SimulatedAgent())
    registry.register(ClaudeCodeAgent(settings))
    registry.register(CopilotAgent(settings))
    # plugins may add more agents here without editing framework files.
    for _key, factory in extensions.registered_agents().items():
        registry.register(factory())
    return registry


def get_agent() -> CodingAgent:
    """The active CodingAgent, selected by ``WC_AGENT``. Unknown key -> simulated."""
    settings = get_settings()
    registry = get_agent_registry()
    return registry.get(settings.agent) or registry.get("simulated")


def get_runner():
    """The JobRunner that executes real agent CLIs. ``DockerJobRunner`` in production
    (P5); ``LocalJobRunner`` otherwise. The offline simulated agent ignores it."""
    settings = get_settings()
    if settings.use_docker:
        try:
            from .runner.docker_runner import DockerJobRunner  # available from P5

            return DockerJobRunner(settings)
        except ImportError:
            pass  # Docker runner not built yet -> fall back to local
    from .runner.local_runner import LocalJobRunner

    return LocalJobRunner()


@lru_cache
def get_job_manager():
    """The singleton JobManager. Providers are passed in (not imported) to avoid a
    circular import and to let ``WC_AGENT`` swaps take effect per job."""
    from .jobs.manager import JobManager

    return JobManager(get_settings(), get_agent, get_runner, get_audit_logger())


def get_principal() -> Principal:
    # A plugin may install a real auth provider; otherwise anonymous.
    provider = extensions.get_auth_provider() or _auth_provider
    return provider.authenticate()
