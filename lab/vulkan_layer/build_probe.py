"""Build the owned ARM64 Vulkan sample with an app-local probe Vulkan layer.

Derived from lab/build_arm64.py; the sample app keeps its built-in snapshot code
for now so both channels can be compared in the same run.
"""
import argparse
import os
import re
import secrets
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
ALAS = LAB.parents[1] / "AzurLaneAutoScript-Headless/unity/HeadlessContract"


def build(root, editor):
    root = root.resolve()
    if root.parent != Path("D:/CodexTemp") or not re.fullmatch(r"apas-[a-f0-9]+", root.name):
        raise ValueError("Use a new D:/CodexTemp/apas-<hex> directory")
    root.mkdir(exist_ok=False)
    app = root / "app"
    assets = app / "Assets"
    plugin = assets / "Plugins/Android/libs/arm64-v8a"
    for path in (plugin, assets / "Editor", app / "Packages", app / "ProjectSettings",
                 app / "Build", root / ".android"):
        path.mkdir(parents=True, exist_ok=True)
    for name in ("Packages/manifest.json", "ProjectSettings/ProjectVersion.txt"):
        shutil.copyfile(ALAS / name, app / name)
    for name in ("SampleWorld.cs", "Editor/BuildSample.cs"):
        shutil.copyfile(LAB / "arm64" / name, assets / name)
    # Add the OS thread id of LateUpdate to this temporary build's snapshot only.
    sample = assets / "SampleWorld.cs"
    text = sample.read_text("utf8")
    patch = [
        ("public string source, scene, label, top;",
         "public string source, scene, label, top;\n        public int tid;"),
        ('[DllImport("libc")] static extern int getpid();',
         '[DllImport("libc")] static extern int getpid();\n'
         '    [DllImport("libc")] static extern int gettid();'),
        ("source = Application.identifier, scene = scene.name, pid = getpid(), frame = Time.frameCount,",
         "source = Application.identifier, scene = scene.name, pid = getpid(), tid = gettid(), frame = Time.frameCount,"),
    ]
    for old, new in patch:
        if text.count(old) != 1:
            raise ValueError("sample patch anchor changed")
        text = text.replace(old, new)
    sample.write_text(text, "utf8")
    runtime = editor.parent / "Data/Tools/FSBTool/x64"
    env = dict(os.environ, TEMP=str(root), TMP=str(root), TMPDIR=str(root),
               ANDROID_USER_HOME=str(root / ".android"),
               GRADLE_USER_HOME=str(root / "gradle"),
               PATH=str(runtime) + os.pathsep + os.environ.get("PATH", ""),
               JAVA_TOOL_OPTIONS=f"-Duser.home={root} -Djava.io.tmpdir={root}")
    env.pop("ANDROID_SDK_HOME", None)
    player = editor.parent / "Data/PlaybackEngines/AndroidPlayer"
    env.update(JAVA_HOME=str(player / "OpenJDK"), ANDROID_HOME=str(player / "SDK"),
               ANDROID_SDK_ROOT=str(player / "SDK"))
    ndk = player / "NDK"
    clang = ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    common = ["--target=aarch64-linux-android29", "-fPIC", "-shared", "-O2",
              "-Wl,-z,max-page-size=16384", "-static-libstdc++"]
    subprocess.run([clang, *common, "-o", plugin / "libapas_sample.so",
                    LAB / "arm64/transport.cpp"], cwd=root, env=env, check=True)
    subprocess.run([clang, *common, "-llog", "-o", plugin / "libVkLayer_apas_probe.so",
                    HERE / "vk_layer_probe.cpp"], cwd=root, env=env, check=True)
    unity = [editor, "-batchmode", "-nographics", "-quit", "-projectPath", app,
             "-buildTarget", "Android"]
    subprocess.run([*unity, "-executeMethod", "BuildSample.Run", "-logFile", root / "build.log"],
                   cwd=root, env=env, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    apk = app / "Build/Contract.apk"
    if not apk.is_file():
        raise RuntimeError("Missing contract build")
    print(apk)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, nargs="?",
                     default=Path("D:/CodexTemp") / ("apas-" + secrets.token_hex(4)))
    local = LAB / "unity-editor.local"
    editor = os.getenv("UNITY_EDITOR") or (local.read_text("utf8").strip() if local.exists() else None)
    cli.add_argument("--editor", type=Path, default=editor, required=not editor)
    args = cli.parse_args()
    build(args.root, args.editor.resolve())
