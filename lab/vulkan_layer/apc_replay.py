"""Offline compatibility experiment for APC v0.3.93. No ADB, network, UI or execution of plans."""
import argparse
import ast
import hashlib
import json
import math
from functools import cache
from pathlib import Path
from types import SimpleNamespace

from .farm import inspect_model, require, total


# https://github.com/X-Zero-L/AzurPromiliaCopilot/tree/2b35dbd97ad7dbf6ed0e414bca22b062823317db
# Only the four reviewed, LF-normalized files from this release are accepted.
PIN = {
    "tasks/home/farm.py": "7e7ab13c4a95cc9db86246f4db335c3f483cd962de0d9f18e53718387b450c40",
    "tasks/home/keywords/seed.py": "05cb8138007477e3773f2f0fd3078344d94a3fecd620fc7cecf29fe103e02a6c",
    "tasks/home/keywords/price.py": "bc1861c9b4e963a792a0359f74eb2a05949ee192eff16e8e0451d0333af947c8",
    "tests/home/test_farm.py": "56c2dafce6ef9f0063e8f7eaedb76434d7983ae01fc58ea9234ca28ba115b7e6",
}


def source(root, path):
    data = (root / path).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == PIN[path], "unreviewed APC file: " + path)
    return data.decode("utf8")


def registry(text, name):
    # Generated keyword tables are data. Do not import APC's registry or device modules.
    class Row:
        pass

    rows = []
    for line in ast.parse(text).body:
        if not isinstance(line, ast.Assign):
            continue
        call = line.value
        require(isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == name and not call.args, "unexpected keyword table")
        row = Row()
        vars(row).update({kw.arg: ast.literal_eval(kw.value) for kw in call.keywords})
        rows.append(row)
    return SimpleNamespace(all=lambda: rows, find=lambda label: next(r for r in rows if r.cn == label))


def load_planner(root):
    files = {path: source(root, path) for path in PIN}
    seeds = registry(files["tasks/home/keywords/seed.py"], "HomeSeed")
    prices = registry(files["tasks/home/keywords/price.py"], "HomeSellPrice")
    scope = dict(HomeSeed=seeds, HomeSellPrice=prices, cache=cache, math=math)
    # These exact verified lines contain only planner constants/functions and TestPlan.
    # No import of the APC checkout and no execution of arbitrary user-provided modules.
    farm = files["tasks/home/farm.py"].splitlines()
    tests = files["tests/home/test_farm.py"].splitlines()
    require(__debug__, "assertions required for the upstream tests")
    exec("\n".join(farm[50:53] + farm[78:216]), scope)
    exec("\n".join(tests[6:78]), scope)
    suite = scope["TestPlan"]()
    checks = [key for key in dir(suite) if key.startswith("test_")]
    require(len(checks) == 7, "unexpected test count")
    for key in checks:
        getattr(suite, key)()
    lookup = {r.seed_item: r for r in seeds.all() if r.seed_item}
    require(len(lookup) == sum(bool(r.seed_item) for r in seeds.all()), "duplicate seed item")
    configs = {r.id: r for r in seeds.all()}
    require(len(configs) == len(seeds.all()), "duplicate seed config")
    return lookup, configs, scope["plan_seeds"], checks


def translate(snapshot, lookup, configs):
    _, hut = inspect_model(snapshot)
    counts = total(snapshot["bag"], seeds=True)
    omitted = {}
    for row in snapshot["bag"]:
        seed = lookup.get(row["item"])
        if seed is None:
            seed = configs.get(row.get("configId"))
            require(seed is not None and seed.seed_item == 0 and seed.regrow_seconds > 0,
                    f"unmapped seed item: {row['item']}")
            omitted[row["item"]] = counts[row["item"]]
        require(seed is not None and (seed.id, seed.star, seed.crop_id, seed.crop) ==
                (row.get("configId"), row.get("grade"), row.get("cropItem"), row.get("cropName")),
                f"seed mapping mismatch: {row['item']}")
        require(list(seed.size) == row.get("size") and list(seed.field_types) == row.get("allowed"),
                f"field mismatch: {row['item']}")
    total(hut["queue"])
    require(len(hut["queue"]) <= 12 and all(r["item"] in lookup and r["quantity"] > 0
            for r in hut["queue"]), "unverified queue")
    stock = {lookup[item]: qty for item, qty in counts.items() if item not in omitted}
    queue = [(lookup[r["item"]], r["quantity"]) for r in hut["queue"]]
    return stock, queue, omitted


def replay(root, snapshot, plots, hours, reserve):
    require(type(plots) is int and plots > 0 and 1 <= hours <= 24 and reserve >= 0, "invalid scenario")
    lookup, configs, plan, checks = load_planner(root)
    stock, queue, omitted = translate(snapshot, lookup, configs)
    rows = plan(stock, queue, plots, hours, {}, reserve, 12 - len(queue), filler="economy")
    wheat = lookup[310001]
    return dict(offline_only=True, upstream_tests=checks, matched_stacks=len(stock),
                matched_quantity=sum(stock.values()), excluded_trees=omitted, queue_slots=len(queue),
                assumptions=dict(plots=plots, hours=hours, reserve=reserve, demand={}, filler="economy"),
                theoretical_plan=[dict(item=s.seed_item, seed=s.cn, quantity=n) for s, n in rows],
                seed_count=sum(n for _, n in rows),
                wheat_base=dict(seconds=wheat.grow_seconds, yield_per_plot=wheat.harvest[1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apc", type=Path, help="local APC v0.3.93 source tree")
    parser.add_argument("snapshot", type=Path, help="local farm projection JSON")
    parser.add_argument("--plots", type=int, required=True, help="hypothetical capacity, never inferred")
    parser.add_argument("--hours", type=int, default=4)
    parser.add_argument("--reserve", type=int, default=10)
    args = parser.parse_args()
    model = json.loads(args.snapshot.read_text("utf8"))
    print(json.dumps(replay(args.apc, model, args.plots, args.hours, args.reserve),
                     ensure_ascii=False, indent=2))
