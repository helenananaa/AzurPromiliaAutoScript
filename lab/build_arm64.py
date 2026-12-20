"""Build the normal Unity sample, optionally enabling the Vulkan rendering trial."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess


HERE = Path(__file__).resolve().parent
ALAS = HERE.parents[1] / "AzurLaneAutoScript-Headless/unity/HeadlessContract"


def build(root, editor, *, render_trial=False, runtime=None, modules=None):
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
        shutil.copyfile(HERE / "arm64" / name, assets / name)
    extra = []
    if render_trial:
        trial = HERE / "render_trial"
        shutil.copyfile(trial / "RenderTrial.cs", assets / "RenderTrial.cs")
        build_script = assets / "Editor/BuildSample.cs"
        script = build_script.read_text("utf8")
        anchor = 'new GameObject("Object test").AddComponent<SampleWorld>();'
        if script.count(anchor) != 1:
            raise ValueError("Sample build script changed")
        build_script.write_text(script.replace(anchor, '''
        var plugin = (PluginImporter)AssetImporter.GetAtPath(
            "Assets/Plugins/Android/libs/arm64-v8a/libapas_sample.so");
        plugin.isPreloaded = true;
        plugin.SaveAndReimport();
        PlayerSettings.MTRendering = false;
        new GameObject("Object test", typeof(SampleWorld), typeof(RenderTrial));
        '''), "utf8")
        sample = assets / "SampleWorld.cs"
        source = sample.read_text("utf8")
        if any(source.count(key) != 1 for key in
               ("sealed class SampleWorld :", "sealed class Snapshot", "Button found = null;")):
            raise ValueError("Sample class changed")
        sample.write_text(source.replace("sealed class SampleWorld :", "sealed partial class SampleWorld :")
                          .replace("sealed class Snapshot", "sealed partial class Snapshot")
                          .replace("Button found = null;", "AddTrial(data); Button found = null;"), "utf8")
        extra = ["-I", editor.parent / "Data/PluginAPI", "-DAPAS_SAMPLE_OBSERVER",
                 "-fvisibility=hidden", trial / "trial.cpp", "-llog"]
    env = dict(os.environ, TEMP=str(root), TMP=str(root), TMPDIR=str(root),
               ANDROID_USER_HOME=str(root / ".android"),
               GRADLE_USER_HOME=str(root / "gradle"),
               JAVA_TOOL_OPTIONS=f"-Duser.home={root} -Djava.io.tmpdir={root}")
    env.pop("ANDROID_SDK_HOME", None)
    if modules:
        cache = root / "gradle/caches/modules-2"
        if modules.name != "modules-2" or not (modules / "files-2.1").is_dir():
            raise ValueError("Expected a populated Gradle caches/modules-2 directory")
        shutil.copytree(modules, cache, ignore=shutil.ignore_patterns("*.lock", "gc.properties"))
        (root / "gradle/init.gradle").write_text("gradle.startParameter.offline = true\n", "utf8")
    if runtime:
        env["PATH"] = str(runtime.resolve()) + os.pathsep + env["PATH"]
    player = editor.parent / "Data/PlaybackEngines/AndroidPlayer"
    env.update(JAVA_HOME=str(player / "OpenJDK"), ANDROID_HOME=str(player / "SDK"),
               ANDROID_SDK_ROOT=str(player / "SDK"))
    ndk = player / "NDK"
    clang = ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    subprocess.run([clang, "--target=aarch64-linux-android29", "-fPIC", "-shared", "-O2",
                    "-Wl,-z,max-page-size=16384", "-static-libstdc++",
                    "-o", plugin / "libapas_sample.so", HERE / "arm64/transport.cpp", *extra],
                   cwd=root, env=env, check=True)
    common = [editor, "-batchmode", "-nographics", "-quit", "-projectPath", app,
              "-buildTarget", "Android"]
    subprocess.run([*common, "-executeMethod", "BuildSample.Run", "-logFile", root / "build.log"],
                   cwd=root, env=env, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    apk = app / "Build/Contract.apk"
    if not apk.is_file():
        raise RuntimeError("Missing contract build")
    print(apk)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--render-trial", action="store_true")
    cli.add_argument("--runtime", type=Path, help="Directory containing the VC++ 2013 x64 runtime")
    cli.add_argument("--modules", type=Path, help="Copy an existing Gradle modules-2 cache and build offline")
    local = HERE / "unity-editor.local"
    editor = os.getenv("UNITY_EDITOR") or (local.read_text("utf8").strip() if local.exists() else None)
    cli.add_argument("--editor", type=Path, default=editor, required=not editor)
    args = cli.parse_args()
    build(args.root, args.editor.resolve(), render_trial=args.render_trial, runtime=args.runtime,
          modules=args.modules)
