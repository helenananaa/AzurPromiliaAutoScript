"""Inspect serialized Unity launch objects and official Player connection indicators.

No logcat, screenshots, memory dumps, app input or resource bundle access.
"""

import argparse
import json
import re
import subprocess
import sys
import zipfile
from collections import Counter

from probe import ACTIVITY, PACKAGE


DATA = "assets/bin/Data/"
CLASSES = ("PageBigMap", "PageBag", "PageHomeCropPet", "PageHomeCropBox",
           "HomeStore", "HomeStoreModule_Crop", "HomeBuildData", "HomePetData",
           "HomeSeedsCsv", "PlayerDataCenter")
UI = ("Image", "Text", "Button", "InputField", "Toggle", "EventSystem")
SCRIPTS = "globalgamemanagers.assets"


def script_parts(names):
    if SCRIPTS in names:
        return [SCRIPTS]
    indices = sorted(int(m[1]) for name in names
                     if (m := re.fullmatch(r"globalgamemanagers\.assets\.split(\d+)", name)))
    if not indices or indices != list(range(len(indices))):
        raise ValueError("incomplete script asset")
    return [f"{SCRIPTS}.split{i}" for i in indices]


def connection_keys(config):
    keys = {line.partition(b"=")[0].strip() for line in config.splitlines()}
    return sorted(k.decode() for k in keys if k in {
        b"player-connection-mode", b"player-connection-guid", b"player-connection-ip",
        b"player-connection-debug", b"player-connection-project-name",
    })


def validate_tree(transforms, objects):
    owners = [t["m_GameObject"]["m_PathID"] for t in transforms.values()]
    if len(owners) != len(objects) or set(owners) != set(objects):
        raise ValueError("object/transform mismatch")
    roots = []
    for key, t in transforms.items():
        if t["m_GameObject"]["m_FileID"] or t["m_Father"]["m_FileID"]:
            raise ValueError("external transform link")
        if t["m_Father"]["m_PathID"] == 0:
            roots.append(key)
    visited = set()
    pending = roots.copy()
    while pending:
        key = pending.pop()
        if key in visited:
            raise ValueError("repeated transform")
        visited.add(key)
        for child in transforms[key]["m_Children"]:
            target = child["m_PathID"]
            if child["m_FileID"] or transforms[target]["m_Father"]["m_PathID"] != key:
                raise ValueError("transform links disagree")
            pending.append(target)
    if len(visited) != len(transforms):
        raise ValueError("unreachable transform")
    return len(roots)


def inspect_build(names, read):
    import UnityPy

    settings, = [obj.read_typetree() for obj in UnityPy.load(read("globalgamemanagers")).objects
                 if obj.type.name == "BuildSettings"]
    scene = UnityPy.load(read("level0"))
    bank = UnityPy.load(b"".join(read(name) for name in script_parts(names)))
    scripts = {obj.path_id: obj.read() for obj in bank.objects if obj.type.name == "MonoScript"}
    classes = Counter(s.m_ClassName for s in scripts.values()
                      if s.m_AssemblyName == "Assembly-CSharp")
    objects, transforms, components = {}, {}, Counter()
    cameras = []
    types = Counter(obj.type.name for obj in scene.objects)
    for obj in scene.objects:
        kind = obj.type.name
        if kind == "GameObject":
            objects[obj.path_id] = obj.read_typetree()
        elif kind in ("Transform", "RectTransform"):
            transforms[obj.path_id] = obj.read_typetree()
        elif kind == "MonoBehaviour":
            # UnityPy reads only the common header; never interpret custom payloads.
            ref = obj.read(check_read=False).m_Script
            if (0 < ref.m_FileID <= len(obj.assets_file.externals)
                    and obj.assets_file.externals[ref.m_FileID - 1].path == SCRIPTS
                    and ref.m_PathID in scripts):
                components[scripts[ref.m_PathID].m_ClassName] += 1
        elif kind == "Camera":
            cameras.append(obj.read_typetree())
    defaults = []
    for cam in cameras:
        owner = objects[cam["m_GameObject"]["m_PathID"]]
        defaults.append(dict(name=owner["m_Name"], active_self=owner["m_IsActive"],
                             orthographic=cam["orthographic"],
                             fov_degrees=None if cam["orthographic"] else cam["field of view"]))
    return dict(source="serialized_apk_only", unity=settings["m_Version"],
                built_in_scenes=settings["scenes"], player_keys=connection_keys(read("boot.config")),
                level0_types=types, roots=validate_tree(transforms, objects),
                camera_defaults=defaults, script_records=len(scripts),
                resolved_behaviours=sum(components.values()),
                ui_components={k: components[k] for k in UI},
                game_script_records={k: classes[k] for k in CLASSES},
                level0_references={k: components[k] for k in CLASSES})


def check_device(adb, serial):
    def run(command):
        return subprocess.run([adb, "-s", serial, "exec-out", command], timeout=20,
                              capture_output=True, check=True).stdout

    def text(command):
        return run(command).decode("utf-8", "replace").strip()

    def foreground():
        pid = text("pidof " + PACKAGE)
        rows = text("dumpsys activity activities").splitlines()
        if not re.fullmatch(r"[1-9]\d*", pid) or not any(
                "topResumedActivity=" in row and ACTIVITY in row.split() for row in rows):
            raise ValueError("game is not foreground")
        return pid

    pid = foreground()
    path = text("pm path " + PACKAGE).removeprefix("package:")
    if not re.fullmatch(r"/data/app/[\w.~/+=-]+/base\.apk", path):
        raise ValueError("unexpected APK layout")
    names = re.findall(r"(?m)\sassets/bin/Data/([A-Za-z0-9._]+)\s*$", text(f"unzip -l '{path}'"))
    build = inspect_build(names, lambda name: run(f"unzip -p '{path}' {DATA}{name}"))
    flags = re.search(r"pkgFlags=\[([^\]]*)\]", text("dumpsys package " + PACKAGE))
    # Only test presence of Unity's documented per-package profiler name.
    channel = text("grep -cE '[[:space:]]@Unity-com[.]manjuu[.]promilia$' "
                   "/proc/net/unix 2>/dev/null; echo status=$?")
    match = re.fullmatch(r"(\d+)\s+status=[01]", channel)
    if foreground() != pid:
        raise ValueError("process changed")
    return dict(build=build, runtime=dict(
        debuggable="DEBUGGABLE" in flags[1].split() if flags else None,
        unity_adb_profiler_visible=bool(int(match[1])) if match else None,
        object_query="not_performed", live_objects=None, live_game_data=None))


def reference(path):
    with zipfile.ZipFile(path) as apk:
        names = [f[len(DATA):] for f in apk.namelist() if f.startswith(DATA)]
        return inspect_build(names, lambda name: apk.read(DATA + name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--serial", required=True)
    cli.add_argument("--reference", help="Optional local Unity test APK")
    args = cli.parse_args()
    try:
        result = check_device(args.adb, args.serial)
        if args.reference:
            result["reference"] = reference(args.reference)
        print(json.dumps(result, indent=2))
    except (ImportError, OSError, subprocess.SubprocessError, ValueError,
            KeyError, zipfile.BadZipFile) as exc:
        print(f"Inspection failed ({type(exc).__name__}). Check UnityPy, device, "
              "foreground game and APK layout.", file=sys.stderr)
        sys.exit(1)
