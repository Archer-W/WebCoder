"""Deployment settings. WebCoder fills the placeholders from the requirements."""

from __future__ import annotations

# Target environment for the generated scripts (lab | staging | production).
TARGET_ENV = "<<WEBCODER: target environment from the spec>>"

# Connection defaults for the managed network elements.
DEFAULTS = {
    "timeout_s": 30,
    "retries": 3,
    # <<WEBCODER: additional connection/config defaults required by the spec>>
}
