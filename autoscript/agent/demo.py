"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.agent.demo import (
        Clock as Clock,
        ExampleGame as ExampleGame,
        example as example,
        timeline as timeline,
    )
else:
    from autoscript_core.agent.demo import (
        Clock as Clock,
        ExampleGame as ExampleGame,
        example as example,
        timeline as timeline,
    )
