using System;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

public static class BuildSample
{
    public static void Run()
    {
        if (Application.unityVersion != "2022.3.62f3") throw new Exception("Wrong Unity version");
        PlayerSettings.companyName = "Local research";
        PlayerSettings.productName = "APAS Object Test";
        PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, "io.local.apas.contract");
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Android, ScriptingImplementation.IL2CPP);
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.Vulkan });
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel29;
        PlayerSettings.Android.targetSdkVersion = (AndroidSdkVersions)35;
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.LandscapeLeft;
        EditorUserBuildSettings.buildAppBundle = false;
        EditorUserBuildSettings.exportAsGoogleAndroidProject = false;
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        new GameObject("Object test").AddComponent<SampleWorld>();
        if (!EditorSceneManager.SaveScene(scene, "Assets/Sample.unity")) throw new Exception("Scene save");
        var result = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
            scenes = new[] { "Assets/Sample.unity" }, locationPathName = "Build/Contract.apk",
            target = BuildTarget.Android, options = BuildOptions.None
        });
        if (result.summary.result != BuildResult.Succeeded) throw new Exception("Build failed");
    }
}
