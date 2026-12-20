using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

public sealed class SampleWorld : MonoBehaviour
{
    [DllImport("apas_sample")] static extern int accept_request();
    [DllImport("apas_sample")] static extern void reply(int fd, string text);
    [DllImport("libc")] static extern int getpid();

    [Serializable] sealed class Snapshot
    {
        public string source, scene, label, top;
        public int pid, frame, api, width, height, count, quantity, instance;
        public bool active, interactable, hit;
        public Vector2 center;
        public Vector3 position;
    }

    Canvas canvas;
    int quantity = 7;
    Transform target;
    Font font;
    readonly List<RaycastResult> results = new List<RaycastResult>();

    void Awake()
    {
        Application.targetFrameRate = 30;
        var camera = new GameObject("Camera").AddComponent<Camera>();
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color32(12, 25, 44, 255);
        camera.transform.position = new Vector3(0, 0, -10);
        target = GameObject.CreatePrimitive(PrimitiveType.Cube).transform;
        target.name = "Sample token";
        new GameObject("Events", typeof(EventSystem), typeof(StandaloneInputModule));
        canvas = new GameObject("Test panel", typeof(Canvas), typeof(GraphicRaycaster)).GetComponent<Canvas>();
        canvas.renderMode = RenderMode.ScreenSpaceOverlay;
        font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        MakeText(canvas.transform, "Heading", "APAS    /    LIVE OBJECT TEST", 23, 245);
        MakeButton();
    }

    Text MakeText(Transform parent, string title, string value, int size, int y)
    {
        var text = new GameObject(title, typeof(RectTransform), typeof(Text)).GetComponent<Text>();
        text.transform.SetParent(parent, false);
        text.rectTransform.sizeDelta = new Vector2(520, 70);
        text.rectTransform.anchoredPosition = new Vector2(0, y);
        text.font = font;
        text.alignment = TextAnchor.MiddleCenter;
        text.fontSize = size;
        text.color = Color.white;
        text.raycastTarget = false;
        text.text = value;
        return text;
    }

    Image Panel(string title, Color color)
    {
        var image = new GameObject(title, typeof(RectTransform), typeof(Image)).GetComponent<Image>();
        image.transform.SetParent(canvas.transform, false);
        image.rectTransform.sizeDelta = new Vector2(400, 86);
        image.rectTransform.anchoredPosition = new Vector2(0, -170);
        image.color = color;
        return image;
    }

    void MakeButton()
    {
        var image = Panel("SampleButton", new Color32(16, 119, 119, 255));
        var button = image.gameObject.AddComponent<Button>();
        var label = MakeText(button.transform, "Value", "Tokens: " + quantity, 30, 0);
        button.onClick.AddListener(() => StartCoroutine(Exercise(button, label)));
    }

    IEnumerator Exercise(Button button, Text label)
    {
        quantity++;
        label.text = "Tokens: " + quantity;
        var cover = Panel("Cover", new Color32(55, 64, 105, 255));
        MakeText(cover.transform, "Message", "Covered", 30, 0);
        yield return new WaitForSecondsRealtime(2.5f);
        Destroy(cover.gameObject);
        button.interactable = false;
        yield return new WaitForSecondsRealtime(2);
        Destroy(button.gameObject);
        yield return new WaitForSecondsRealtime(2);
        MakeButton();
    }

    void LateUpdate()
    {
        target.position = new Vector3(Mathf.Sin(Time.realtimeSinceStartup) * 2, 0, 0);
        target.Rotate(15 * Time.deltaTime, 32 * Time.deltaTime, 0);
        int peer = accept_request();
        if (peer < 0) return;
        string response = "{}\n";
        try { response = JsonUtility.ToJson(ReadScene()) + "\n"; }
        finally { reply(peer, response); }
    }

    Snapshot ReadScene()
    {
        var scene = SceneManager.GetActiveScene();
        var data = new Snapshot {
            source = Application.identifier, scene = scene.name, pid = getpid(), frame = Time.frameCount,
            api = (int)SystemInfo.graphicsDeviceType, width = Screen.width, height = Screen.height,
            quantity = quantity, position = target.position
        };
        Button found = null;
        foreach (var b in Resources.FindObjectsOfTypeAll<Button>())
        {
            if (!b || b.gameObject.scene != scene || b.name != "SampleButton") continue;
            data.count++;
            found = b;
        }
        if (data.count != 1) return data;
        data.instance = found.GetInstanceID();
        data.active = found.isActiveAndEnabled;
        data.interactable = found.IsInteractable();
        data.label = found.GetComponentInChildren<Text>().text;
        var rect = (RectTransform)found.transform;
        var center = RectTransformUtility.WorldToScreenPoint(null, rect.TransformPoint(rect.rect.center));
        data.center = new Vector2(center.x, Screen.height - center.y);
        var events = EventSystem.current;
        results.Clear();
        events.RaycastAll(new PointerEventData(events) { position = center }, results);
        if (results.Count > 0)
        {
            var top = results[0].gameObject;
            data.top = top.name;
            data.hit = top.GetComponentInParent<Button>() == found;
        }
        return data;
    }
}
