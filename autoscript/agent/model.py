"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.agent.model import (
        AgentError as AgentError,
        GameDriver as GameDriver,
        Observation as Observation,
        Policy as Policy,
        Profile as Profile,
        StartRefused as StartRefused,
        identifier as identifier,
        require as require,
        timestamp as timestamp,
    )
else:
    from autoscript_core.agent.model import (
        AgentError as AgentError,
        GameDriver as GameDriver,
        Observation as Observation,
        Policy as Policy,
        Profile as Profile,
        StartRefused as StartRefused,
        identifier as identifier,
        require as require,
        timestamp as timestamp,
    )
