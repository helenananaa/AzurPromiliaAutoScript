"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.runtime_command import (
        RuntimeCommandError as RuntimeCommandError,
        RuntimeCommandExecutor as RuntimeCommandExecutor,
        RuntimeCommandResult as RuntimeCommandResult,
        RuntimeCommandSpec as RuntimeCommandSpec,
        RuntimeExecutionPolicy as RuntimeExecutionPolicy,
        RuntimeMutationRefused as RuntimeMutationRefused,
        RuntimeOwnedProcess as RuntimeOwnedProcess,
    )
else:
    from autoscript_core.runtime_command import (
        RuntimeCommandError as RuntimeCommandError,
        RuntimeCommandExecutor as RuntimeCommandExecutor,
        RuntimeCommandResult as RuntimeCommandResult,
        RuntimeCommandSpec as RuntimeCommandSpec,
        RuntimeExecutionPolicy as RuntimeExecutionPolicy,
        RuntimeMutationRefused as RuntimeMutationRefused,
        RuntimeOwnedProcess as RuntimeOwnedProcess,
    )
