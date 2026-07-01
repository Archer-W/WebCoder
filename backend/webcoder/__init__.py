"""WebCoder — agentic generation of network-configuration script repos.

A FastAPI backend + vanilla-JS SPA that drives a coding CLI (Claude Code / GitHub
Copilot) headless, inside a per-job Docker sandbox, to fill in a template repo from
a natural-language prompt (or an uploaded Word/PDF spec), guided by a quality harness
whose depth scales with a user-selected "effort" level. The finished repo is delivered
as a downloadable ZIP.

The architecture deliberately mirrors the sibling app RCALibrary: a pluggable engine
seam (here, ``agents``), an ``lru_cache`` dependency layer, a plugin ``extensions``
loader, and offline-first defaults (the ``simulated`` agent needs no secret, Docker,
or network).
"""

__version__ = "0.1.0"
