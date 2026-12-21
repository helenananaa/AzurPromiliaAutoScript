"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.agent.node import (
        LocalAgent as LocalAgent,
    )
else:
    from autoscript_core.agent.node import (
        LocalAgent as LocalAgent,
    )
