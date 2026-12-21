"""Offline fixtures for testing account isolation and the shared scheduler."""
import time

from autoscript.agent.demo import ExampleGame
from autoscript.agent.model import Policy, Profile
from autoscript.agent.node import LocalAgent
from autoscript.agent.state import Journal
from autoscript.hub import Snapshot

from apas.observer import StaticInstance, project
from apas.tasks import ScheduledDemo
from apas.demo import sample_farm


def mixed(directory, slots=1, clock=time.time, *, single=False):
    # Account identity and physical binding remain independent. V1 reservations are exclusive.
    profiles = [
        (
            Profile("A", "apas", "first", "queued", enabled=True),
            ScheduledDemo("mumu1", clock, duration=12, period=60),
        ),
        (
            Profile("B", "apas", "second", "queued", enabled=True),
            ScheduledDemo("mumu2", clock, duration=12, period=60),
        ),
        (
            Profile("C", "alas", "third", "elastic", enabled=True),
            ExampleGame("redroid1", clock, duration=12, period=60),
        ),
    ]
    if single:
        profiles = profiles[:1]
    policy = Policy(slots=slots, min_session=5, max_session=60, idle_release=30, prewarm=5)
    node = LocalAgent(Journal(directory, "demo"), policy, profiles, clock=clock)
    now = int(clock())
    instances = [
        StaticInstance(
            name,
            Snapshot("idle", "模拟家园快照", {"farm": project(sample_farm(now, i))}),
            key=key,
            source="demo",
        )
        for i, (key, name) in enumerate([("A", "星原 · 一号"), ("B", "星原 · 二号")])
    ]
    instances.append(
        StaticInstance("碧蓝航线", Snapshot("idle", "模拟调度"), key="C", game="alas", source="demo")
    )
    return (instances[:1] if single else instances), node
