# SPDX-License-Identifier: GPL-3.0-only
# Extracted from ALAS Headless d6210e3, see webui/UPSTREAM.md.
"""Validate ALAS task records independently from the game runtime."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .files import ConsoleError as SemanticGateClosed

SCHEDULER_FIELDS = (
    "Enable",
    "NextRun",
    "Command",
    "SuccessInterval",
    "FailureInterval",
    "ServerUpdate",
)
_CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


@dataclass(frozen=True)
class AlasSchedulerTaskSnapshot:
    panel: str
    enable: bool
    next_run: datetime
    command: str
    success_interval: Any
    failure_interval: Any
    server_updates: tuple[str, ...]


def _validate_interval(value: Any, *, field: str) -> None:
    # APAS offers fixed whole minutes only. Do not accept ranges, zero or coercions.
    if type(value) is int and 1 <= value <= 1440:
        return
    if type(value) is str and re.fullmatch(r"[1-9][0-9]{0,3}", value) and int(value) <= 1440:
        return
    raise SemanticGateClosed(field + " must be a fixed interval of 1–1440 minutes")


def _validate_server_updates(value: Any, *, field: str) -> tuple[str, ...]:
    if isinstance(value, str):
        values = tuple(part.strip() for part in value.split(","))
    elif isinstance(value, (tuple, list)):
        values = tuple(value)
    else:
        values = ()
    if not values or any(not isinstance(item, str) or _CLOCK.fullmatch(item) is None for item in values):
        raise SemanticGateClosed(field + " server update schedule is malformed")
    if len(values) != len(set(values)):
        raise SemanticGateClosed(field + " server update schedule is ambiguous")
    return values


def validate_alas_scheduler_config(
    data: Mapping[str, Any],
) -> tuple[AlasSchedulerTaskSnapshot, ...]:
    """Validate the same six fields as the pinned Headless baseline."""

    if not isinstance(data, Mapping):
        raise SemanticGateClosed("ALAS scheduler configuration root is malformed")
    snapshots = []
    commands = set()
    for panel, panel_data in data.items():
        if not isinstance(panel_data, Mapping) or "Scheduler" not in panel_data:
            continue
        scheduler = panel_data["Scheduler"]
        prefix = str(panel) + ".Scheduler"
        if not isinstance(scheduler, Mapping) or set(scheduler) != set(SCHEDULER_FIELDS):
            raise SemanticGateClosed(prefix + " six-field contract is incomplete")
        enable = scheduler["Enable"]
        next_run = scheduler["NextRun"]
        command = scheduler["Command"]
        if not isinstance(enable, bool):
            raise SemanticGateClosed(prefix + ".Enable must be boolean")
        if not isinstance(next_run, datetime):
            raise SemanticGateClosed(prefix + ".NextRun must be a datetime")
        if not isinstance(command, str) or not command or command != panel:
            raise SemanticGateClosed(prefix + ".Command does not identify its panel")
        if command in commands:
            raise SemanticGateClosed("ALAS scheduler command is duplicated: " + command)
        commands.add(command)
        _validate_interval(scheduler["SuccessInterval"], field=prefix + ".SuccessInterval")
        _validate_interval(scheduler["FailureInterval"], field=prefix + ".FailureInterval")
        server_updates = _validate_server_updates(
            scheduler["ServerUpdate"], field=prefix + ".ServerUpdate"
        )
        snapshots.append(
            AlasSchedulerTaskSnapshot(
                panel=str(panel),
                enable=enable,
                next_run=next_run,
                command=command,
                success_interval=scheduler["SuccessInterval"],
                failure_interval=scheduler["FailureInterval"],
                server_updates=server_updates,
            )
        )
    if not snapshots:
        raise SemanticGateClosed("ALAS scheduler has no task surfaces")
    return tuple(snapshots)
