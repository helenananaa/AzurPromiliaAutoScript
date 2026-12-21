"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.agent.runtime import (
        background as background,
        drain as drain,
    )
else:
    from autoscript_core.agent.runtime import (
        background as background,
        drain as drain,
    )
