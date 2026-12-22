"""Offline home data for the standalone scheduler and clients."""
import time

from apas.demo import sample_farm
from apas.observer import StaticInstance, project
from autoscript.hub import Snapshot


class Clock:
    def __init__(self, start=1_800_000_000):
        self.now = start

    def __call__(self):
        return self.now


def home(clock=time.time, variant=0):
    return StaticInstance(
        f"星原 · {variant + 1} 号",
        Snapshot("idle", "模拟家园快照", {"farm": project(sample_farm(int(clock()), variant))}),
        key=f"home-{variant}",
        source="demo",
    )
