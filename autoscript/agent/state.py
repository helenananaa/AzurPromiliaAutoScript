"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.agent.state import (
        OCCUPIED as OCCUPIED,
        VERSION as VERSION,
        Journal as Journal,
        Record as Record,
        atomic_json as atomic_json,
        fingerprint as fingerprint,
        lease as lease,
    )
else:
    from autoscript_core.agent.state import (
        OCCUPIED as OCCUPIED,
        VERSION as VERSION,
        Journal as Journal,
        Record as Record,
        atomic_json as atomic_json,
        fingerprint as fingerprint,
        lease as lease,
    )
