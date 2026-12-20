"""Build only the existing ALAS HeadlessContract export, without editing the original."""

import hashlib
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1] / "AzurLaneAutoScript-Headless/unity/HeadlessContract"
BEE = PROJECT / "Library/Bee"
ANDROID = BEE / "artifacts/Android"
GRADLE = BEE / "Android/Prj/IL2CPP/Gradle/launcher/build/intermediates"
CPP = ANDROID / "il2cppOutput/cpp"


def verified(path, digest):
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError(f"Expected original ALAS sample export: {path.name}")
    return blob.decode("utf-8-sig").replace("\r\n", "\n")


def build(work):
    local = HERE / "unity-editor.local"
    editor = os.getenv("UNITY_EDITOR") or (local.read_text("utf8").strip() if local.exists() else None)
    if not editor:
        raise SystemExit("Set UNITY_EDITOR to the full path of Unity.exe")
    DATA = Path(editor).resolve().parent / "Data"
    PLAYER = DATA / "PlaybackEngines/AndroidPlayer"
    LLVM = PLAYER / "NDK/toolchains/llvm/prebuilt/windows-x86_64/bin"
    JDK = PLAYER / "OpenJDK/bin"
    TOOLS = PLAYER / "SDK/build-tools/34.0.0"
    work = work.resolve()
    if work.parent != Path("D:/CodexTemp") or not re.fullmatch("apas-[0-9a-f]+", work.name):
        raise ValueError("Use a new apas-<hex> subdirectory of D:/CodexTemp")
    os.environ.update(TMP=str(work), TMPDIR=str(work), TEMP=str(work))
    os.chdir(work)
    source = verified(CPP / "Assembly-CSharp.cpp",
                      "348741fb3f3e7b92e45325769daea56dceb7c6474f6002b091e8d11d4fe51d37")
    link = verified(BEE / "artifacts/rsp/4374766778020901207.rsp",
                    "61e47ee8fe608f8a0c4feec5043db973064d6e68153f5179c2c089bff397d1d0")
    # Only our own sample's two generated methods. No runtime patching or lookup.
    start = source.index("IL2CPP_EXTERN_C IL2CPP_METHOD_ATTR void HeadlessContractProbe_Update_")
    source = (source[:start] + (HERE / "contract_snapshot.inc").read_text("utf8")
              + "\n" + source[start:])
    source = source.replace("IL_02a0:\n\t{\n\t\treturn;\n\t}\n}\nIL2CPP_EXTERN_C IL2CPP_METHOD_ATTR void HeadlessContractProbe_FixedUpdate_",
                            "IL_02a0:\n\t{\n\t\tContractReadout::tick(__this);\n\t\treturn;\n\t}\n}\nIL2CPP_EXTERN_C IL2CPP_METHOD_ATTR void HeadlessContractProbe_FixedUpdate_")
    source = source.replace("L_83 = L_82->___button;", "L_83 = L_82->___button;\n\t\tContractReadout::sampleButton = L_83;")
    if source.count("ContractReadout::tick(") != 1 or source.count("ContractReadout::sampleButton =") != 1:
        raise ValueError("Sample source changed")
    Path("sample.cpp").write_text(source, encoding="utf8")
    flags = link.split(' -o "')[0].split()
    inc = DATA / "il2cpp"
    includes = [CPP, inc / "libil2cpp/pch", inc / "libil2cpp", inc / "external/baselib/Include",
                inc / "libil2cpp/os/ClassLibraryPAL/brotli/include",
                inc / "external/baselib/Platforms/Android/Include"]
    defines = ("BASELIB_INLINE_NAMESPACE=il2cpp_baselib IL2CPP_MONO_DEBUGGER_DISABLED "
               "RUNTIME_IL2CPP IL2CPP_ENABLE_WRITE_BARRIERS=1 IL2CPP_INCREMENTAL_TIME_SLICE=3 "
               "HAVE_BDWGC_GC NDEBUG").split()
    clang = LLVM / "clang++.exe"
    subprocess.run([clang, *flags, "-target", "x86_64-linux-android22",
                    *["-I" + str(p) for p in includes], *["-D" + d for d in defines],
                    "-c", "sample.cpp", "-o", "sample.o"], check=True)
    link = link.replace("Library/Bee/artifacts/Android/hu7xe/jmdwkpm6phqy.o", "sample.o")
    link = link.replace("Library/Bee/artifacts/Android/hu7xe/libil2cpp.so", "libil2cpp.so")
    link = link.replace("H:/Unity/Editor/Data/", DATA.as_posix() + "/")
    link = link.replace('"Library/Bee/', '"' + BEE.as_posix() + "/")
    if ' -o "libil2cpp.so"' not in link or '"sample.o"' not in link or "H:/" in link:
        raise ValueError("Unexpected output or input path")
    Path("sample.rsp").write_text(link, encoding="utf8")
    subprocess.run([clang, "@sample.rsp"], check=True)
    subprocess.run([LLVM / "llvm-strip.exe", "--strip-debug", "libil2cpp.so"], check=True)
    with ZipFile(GRADLE / "processed_res/debug/out/resources-debug.ap_") as res, \
            ZipFile("sample.zip", "w", compression=ZIP_DEFLATED) as out:
        for info in res.infolist():
            out.writestr(info, res.read(info))
        for i, dex in enumerate(sorted((GRADLE / "dex/debug").rglob("classes.dex")), 1):
            out.write(dex, "classes.dex" if i == 1 else f"classes{i}.dex")
        for asset in (GRADLE / "assets/debug").rglob("*"):
            if asset.is_file():
                out.write(asset, "assets/" + asset.relative_to(GRADLE / "assets/debug").as_posix())
        for name in ("libunity.so", "libmain.so", "libil2cpp.so"):
            item = Path(name) if name == "libil2cpp.so" else GRADLE / "merged_native_libs/debug/out/lib/x86_64" / name
            out.write(item, "lib/x86_64/" + name)
    subprocess.run([TOOLS / "zipalign.exe", "-f", "4", "sample.zip", "aligned.apk"], check=True)
    env = dict(os.environ, APAS_SIGN=secrets.token_hex(18))
    subprocess.run([JDK / "keytool.exe", "-genkeypair", "-alias", "sample", "-keyalg", "RSA",
                    "-keystore", "sample.jks", "-storepass:env", "APAS_SIGN", "-keypass:env",
                    "APAS_SIGN", "-dname", "CN=Local Unity Sample", "-validity", "2"], env=env, check=True)
    sign = [JDK / "java.exe", "-jar", TOOLS / "lib/apksigner.jar"]
    subprocess.run([*sign, "sign", "--ks", "sample.jks", "--ks-pass", "env:APAS_SIGN",
                    "--out", "sample.apk", "aligned.apk"], env=env, check=True)
    subprocess.run([*sign, "verify", "sample.apk"], check=True)
    print("Sample ready:", work / "sample.apk")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
