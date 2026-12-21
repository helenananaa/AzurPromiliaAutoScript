"""Synthetic views. No game files, device discovery or account data."""

import time

from autoscript.agent.demo import ExampleGame
from autoscript.agent.model import Policy, Profile
from autoscript.agent.node import LocalAgent
from autoscript.agent.state import Journal
from autoscript.hub import Snapshot

from .observer import StaticInstance, project
from .tasks import ScheduledDemo


def sample_farm(now, variant=0):
    names = ["金麦", "丰盈玉米", "水灵瓜", "金麦", "丰盈玉米", "水灵瓜"]
    stock = [
        {
            "item": (310001, 310006, 310031, 310002, 310007, 310032)[i],
            "type": 3,
            "seed": 1,
            "quantity": n,
            "cropName": names[i],
            "grade": i // 3 + 1,
        }
        for i, n in enumerate([48, 26, 15, 9, 7, 3])
    ]
    fields = []
    for i in range(24 if not variant else 12):
        stage = [3, 3, 4, 4, 2, 0, 2, 1, 3, 0, 2, 2, 0, 4, 4, 3, 1, 0, 3, 2, 0, 1, 3, 0][i]
        seed = (i // 2 + variant) % 6
        crop = {"seedId": 0, "effective": 0}
        if stage:
            elapsed = 275 - (i * 29 % 240)
            crop.update(
                seedId=seed + 1,
                configId=seed + 1,
                effective=stage,
                state=stage,
                cropName=names[seed],
                grade=stock[seed]["grade"],
                waterNum=int(stage > 1),
                waterMax=1,
                needsWater=int(stage == 1),
                preTime=440,
                stateStartTime=now - elapsed,
                finishTime={1: 0, 2: now + 740 - elapsed, 3: now + 440 - elapsed, 4: now - 5}[stage],
            )
        fields.append(
            {
                "slot": i + 1,
                "grid": i + 1,
                "block": 1,
                "field": 1,
                "kind": 15,
                "worker": int(stage == 1),
                "crop": crop,
            }
        )
    hut = {
        "house": 1,
        "kind": 16,
        "slot": 100,
        "planter": 1,
        "waterer": 1,
        "harvester": 1 - variant,
        "exp": 16,
        "pending": [{"item": 410001, "quantity": 5}],
        "queue": [{"item": 310001, "quantity": 3}, {"item": 310002, "quantity": 2}],
    }
    return {
        "schema": 1,
        "inHome": 1,
        "server": now,
        "hasStore": 1,
        "hasBag": 1,
        "kind16": 1,
        "kind15": len(fields),
        "kind19": 0,
        "kind54": 0,
        "sceneFields": len(fields),
        "buildings": fields + [hut],
        "bag": stock,
    }


def mixed(directory, slots=1, clock=time.time):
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
    return instances, node
