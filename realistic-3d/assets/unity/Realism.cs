using UnityEngine;
using UnityEngine.Rendering;
#if REALISM_HDRP
using UnityEngine.Rendering.HighDefinition;
#else
using UnityEngine.Rendering.Universal;
#endif

/// <summary>One call sets the picture up in code: Realism.Apply(sun, tier). tier 0 = desktop, 1 = laptop, 2 = strong phone, 3 = weak phone.
/// HDRP projects add the scripting define REALISM_HDRP. What code cannot switch on lives in the pipeline asset; references/unity.md lists it.</summary>
public static class Realism
{
    public static Volume Apply(Light sun, int tier)
    {
        Shader.SetGlobalVector("_RealismDetail", tier switch { 0 => new Vector4(20, 90), 1 => new Vector4(12, 65), _ => Vector4.zero });
        sun.shadows = LightShadows.Soft;
        var go = GameObject.Find("Realism volume");
        if (go)
            Object.DestroyImmediate(go);
        var v = new GameObject("Realism volume").AddComponent<Volume>();
        v.isGlobal = true;
        v.priority = 10;
        var p = v.profile = ScriptableObject.CreateInstance<VolumeProfile>();
#if REALISM_HDRP
        if (!sun.TryGetComponent<HDAdditionalLightData>(out var hd))
            hd = sun.gameObject.AddComponent<HDAdditionalLightData>();
        hd.angularDiameter = 1.2f; // a disc, not a point: penumbra and highlights
        var sh = p.Add<HDShadowSettings>(true);
        sh.maxShadowDistance.value = tier == 0 ? 160 : 110;
        var fog = p.Add<Fog>();
        fog.enabled.Override(true);
        fog.enableVolumetricFog.Override(tier < 2); // light shafts
        fog.meanFreePath.Override(260);
        fog.baseHeight.Override(0);
        fog.maximumHeight.Override(60);
        fog.anisotropy.Override(.6f);
        fog.albedo.Override(new Color(.80f, .87f, 1));
        var ao = p.Add<ScreenSpaceAmbientOcclusion>();
        ao.intensity.Override(1.1f);
        ao.radius.Override(1.4f);
        var contact = p.Add<ContactShadows>();
        contact.enable.Override(tier < 2);
        contact.length.Override(.12f);
        var ssr = p.Add<ScreenSpaceReflection>();
        ssr.enabled.Override(tier < 2);
        var bloom = p.Add<Bloom>();
        bloom.threshold.Override(1);
        bloom.intensity.Override(.18f);
        bloom.scatter.Override(.68f);
        var blur = p.Add<MotionBlur>();
        blur.intensity.Override(tier < 2 ? .45f : 0);
        blur.maximumVelocity.Override(60);
        p.Add<Tonemapping>().mode.Override(TonemappingMode.ACES);
#else
        sun.shadowStrength = 1;
        if (tier < 2)
        {
            var blur = p.Add<MotionBlur>(); // on phones it costs more than it gives
            blur.mode.Override(MotionBlurMode.CameraAndObjects);
            blur.intensity.Override(.35f);
        }
        var bloom = p.Add<Bloom>();
        bloom.threshold.Override(1);
        bloom.intensity.Override(tier < 3 ? .45f : .25f);
        bloom.scatter.Override(.65f);
        p.Add<Tonemapping>().mode.Override(TonemappingMode.ACES);
        RenderSettings.fog = true; // URP has no volumetric fog: height-free exponential fog, plus light-shaft cards where a shaft matters
        RenderSettings.fogMode = FogMode.ExponentialSquared;
        RenderSettings.fogDensity = .004f;
#endif
        var grade = p.Add<ColorAdjustments>();
        grade.contrast.Override(10);
        grade.saturation.Override(6);
        var balance = p.Add<WhiteBalance>();
        balance.temperature.Override(4);
        var split = p.Add<SplitToning>(); // cool shadows, warm light
        split.shadows.Override(new Color(.44f, .49f, .56f));
        split.highlights.Override(new Color(.56f, .51f, .45f));
        p.Add<Vignette>().intensity.Override(.2f);
        return v;
    }
}
