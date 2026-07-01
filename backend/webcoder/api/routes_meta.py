"""Meta + internal seam routes.

``/api/meta`` is the frontend's boot call: it advertises the effort ladder, the
available templates, and which agent is active — never any secret.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from .. import __version__
from ..auth.base import Principal
from ..catalog import list_templates
from ..config import get_settings
from ..deps import get_audit_logger, get_principal
from ..harness.models import EFFORT_DESCRIPTIONS, EffortLevel
from .schemas import EffortInfo, MetaResponse, TemplateInfo

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta", response_model=MetaResponse)
def meta():
    """Frontend boot config: effort ladder, templates, active agent, version."""
    settings = get_settings()
    efforts = [
        EffortInfo(key=lvl.value, name=lvl.value.capitalize(), description=EFFORT_DESCRIPTIONS[lvl])
        for lvl in EffortLevel
    ]
    templates = [
        TemplateInfo(id=t.id, name=t.name, description=t.description, tags=t.tags)
        for t in list_templates(settings.templates_dir)
    ]
    return MetaResponse(
        version=__version__,
        agent=settings.agent,
        default_effort=EffortLevel.coerce(settings.default_effort).value,
        effort_levels=efforts,
        templates=templates,
        interactive_supported=True,
    )


@router.get("/_internal/whoami", response_model=Principal)
def whoami(principal: Principal = Depends(get_principal)):
    """Auth seam — returns the current (guest) principal. Real auth fills this in."""
    return principal


@router.get("/_internal/health")
def health():
    """Liveness + the active audit mode (usage-logging seam)."""
    get_audit_logger()  # touch the singleton so a misconfigured sink surfaces early
    return {"status": "ok", "audit_mode": get_settings().audit_mode}
