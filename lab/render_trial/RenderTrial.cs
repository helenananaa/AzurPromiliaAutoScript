using System.Collections;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

// This component and the extra snapshot fields exist only in the trial APK.
public sealed partial class SampleWorld
{
    sealed partial class Snapshot
    {
        public int mode, fixedTicks, ends, mask, draws, skipped, presents, failures;
        public int presentTid, mainTid, pulseFrame, pixel, reads, transitions, clicks;
        public float elapsed;
    }
    void AddTrial(Snapshot s)
    {
        var trial = GetComponent<RenderTrial>();
        s.mode = trial.mode;
        s.fixedTicks = trial.fixedTicks;
        s.ends = trial.ends;
        s.elapsed = Time.realtimeSinceStartup;
        s.mask = RenderTrial.trial_stat(0);
        s.draws = RenderTrial.trial_stat(1);
        s.skipped = RenderTrial.trial_stat(2);
        s.presents = RenderTrial.trial_stat(3);
        s.failures = RenderTrial.trial_stat(4);
        s.presentTid = RenderTrial.trial_stat(5);
        s.pulseFrame = RenderTrial.trial_stat(6);
        s.mainTid = RenderTrial.trial_stat(7);
        s.pixel = trial.pixel;
        s.reads = trial.reads;
        s.transitions = trial.transitions;
        s.clicks = trial.clicks;
    }
}

public sealed class RenderTrial : MonoBehaviour
{
    [DllImport("apas_sample")] public static extern int trial_stat(int i);
    [DllImport("apas_sample")] static extern void trial_tick(int mode, int frame);
    public int mode, fixedTicks, ends, pixel = -1, reads, transitions, clicks;
    void FixedUpdate() { fixedTicks++; }
    void Update() { trial_tick(mode, Time.frameCount); }

    IEnumerator Start()
    {
        StartCoroutine(CheckPixel());
        yield return new WaitForSecondsRealtime(5);
        mode = 1;
        yield return new WaitForSecondsRealtime(2);
        var events = EventSystem.current;
        var pointer = new PointerEventData(events) {
            position = new Vector2(Screen.width / 2, Screen.height / 2 - 170)
        };
        var hits = new System.Collections.Generic.List<RaycastResult>();
        events.RaycastAll(pointer, hits);
        if (hits.Count > 0 && hits[0].gameObject.name == "SampleButton" &&
            ExecuteEvents.Execute(hits[0].gameObject, pointer, ExecuteEvents.pointerClickHandler))
            clicks++;
        yield return new WaitForSecondsRealtime(1);
        var original = SceneManager.GetActiveScene();
        var extra = SceneManager.CreateScene("TrialAux");
        if (SceneManager.SetActiveScene(extra) && SceneManager.GetActiveScene() == extra) transitions++;
        yield return null;
        if (SceneManager.SetActiveScene(original) && SceneManager.GetActiveScene() == original) transitions++;
        yield return SceneManager.UnloadSceneAsync(extra);
        if (!extra.isLoaded) transitions++;
        yield return new WaitForSecondsRealtime(9);
        mode = 2;
        yield return new WaitForSecondsRealtime(5);
        mode = 3;
    }

    IEnumerator CheckPixel()
    {
        var tex = new Texture2D(1, 1, TextureFormat.RGB24, false);
        var end = new WaitForEndOfFrame();
        while (mode != 3)
        {
            yield return end;
            if (++ends % 10 != 0) continue;
            // Solid left part of the sample button, away from its text and the cube.
            tex.ReadPixels(new Rect(Screen.width / 2 - 155, Screen.height / 2 - 170, 1, 1), 0, 0, false);
            Color32 c = tex.GetPixel(0, 0);
            pixel = (c.r << 16) | (c.g << 8) | c.b;
            reads++;
        }
        Destroy(tex);
    }
}
