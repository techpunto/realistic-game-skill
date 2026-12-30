using UnityEngine;
using UnityEngine.Rendering;
#if REALISM_HDRP
using UnityEngine.Rendering.HighDefinition;
#else
using UnityEngine.Rendering.Universal;
#endif

/// <summary>Planar reflection for flat water or polished floors. Put it on an object at the height of the surface.
/// It draws the scene twice, so switch it on only while the surface is in view and on the top quality tiers.
/// URP: the water shader reads _RealismMirror at screen UV + normal.xz * 0.06 when _RealismMirrorOn is 1; alpha is 0 where only sky is seen.
/// HDRP: works by itself with the built-in Lit and Water materials (define REALISM_HDRP).</summary>
[DefaultExecutionOrder(100)] // after the camera has moved
public class PlanarMirror : MonoBehaviour
{
    public Camera view;
    public Vector2 size = new(100, 100);
    public int lowestQualityLevel; // the mirror runs when QualitySettings.GetQualityLevel() is this or a lower number
    bool Wanted()
    {
        if (!view)
            view = Camera.main;
        return view && QualitySettings.GetQualityLevel() <= lowestQualityLevel
            && GeometryUtility.TestPlanesAABB(GeometryUtility.CalculateFrustumPlanes(view), new Bounds(transform.position, new Vector3(size.x, 1, size.y)));
    }
#if REALISM_HDRP
    PlanarReflectionProbe probe;
    void Start()
    {
        probe = gameObject.AddComponent<PlanarReflectionProbe>();
        probe.mode = ProbeSettings.Mode.Realtime;
        probe.realtimeMode = ProbeSettings.RealtimeMode.EveryFrame;
        probe.influenceVolume.shape = InfluenceShape.Box;
        probe.influenceVolume.boxSize = new Vector3(size.x, 3, size.y);
        probe.settingsRaw.cameraSettings.customRenderingSettings = true;
        foreach (var x in new[] { FrameSettingsField.SSR, FrameSettingsField.SSGI, FrameSettingsField.SSAO, FrameSettingsField.Water, FrameSettingsField.VolumetricClouds,
                                  FrameSettingsField.Volumetrics, FrameSettingsField.ContactShadows, FrameSettingsField.SubsurfaceScattering, FrameSettingsField.TransparentObjects })
        {
            probe.frameSettingsOverrideMask.mask[(uint)x] = true; // the reflected picture does not need them, and they are most of its cost
            probe.frameSettings.SetEnabled(x, false);
        }
    }
    void LateUpdate() => probe.enabled = Wanted();
#else
    static readonly int Tex = Shader.PropertyToID("_RealismMirror"), On = Shader.PropertyToID("_RealismMirrorOn");
    Camera cam;
    RenderTexture rt;
    void OnEnable()
    {
        cam = new GameObject("Mirror camera").AddComponent<Camera>();
        cam.transform.SetParent(transform, false);
        cam.enabled = false;
        var d = cam.gameObject.AddComponent<UniversalAdditionalCameraData>();
        d.renderShadows = d.renderPostProcessing = false;
        RenderPipelineManager.beginCameraRendering += Flip;
        RenderPipelineManager.endCameraRendering += Unflip;
    }
    void OnDisable()
    {
        RenderPipelineManager.beginCameraRendering -= Flip;
        RenderPipelineManager.endCameraRendering -= Unflip;
        Shader.SetGlobalFloat(On, 0);
        if (cam)
            Destroy(cam.gameObject);
        if (rt)
            rt.Release();
        rt = null;
    }
    void Flip(ScriptableRenderContext c, Camera x) => GL.invertCulling = x == cam;
    void Unflip(ScriptableRenderContext c, Camera x) => GL.invertCulling = false;
    void LateUpdate()
    {
        bool on = Wanted();
        cam.enabled = on;
        Shader.SetGlobalFloat(On, on ? 1 : 0);
        if (!on)
            return;
        int w = Screen.width / 2, h = Screen.height / 2;
        if (!rt || rt.width != w || rt.height != h)
        {
            if (rt)
                rt.Release();
            rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGBHalf) { name = "Mirror" };
        }
        float y = transform.position.y + .03f;
        var p = view.transform.position;
        cam.CopyFrom(view);
        cam.targetTexture = rt;
        cam.depth = view.depth - 1;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = Color.clear;
        cam.transform.position = new Vector3(p.x, 2 * y - p.y, p.z);
        cam.worldToCameraMatrix = view.worldToCameraMatrix * Matrix4x4.TRS(new Vector3(0, 2 * y, 0), Quaternion.identity, new Vector3(1, -1, 1));
        var v = cam.worldToCameraMatrix;
        var n = v.MultiplyVector(Vector3.up).normalized; // clip everything below the surface
        cam.projectionMatrix = view.CalculateObliqueMatrix(new Vector4(n.x, n.y, n.z, -Vector3.Dot(v.MultiplyPoint(new Vector3(0, y, 0)), n)));
        Shader.SetGlobalTexture(Tex, rt);
    }
#endif
}
