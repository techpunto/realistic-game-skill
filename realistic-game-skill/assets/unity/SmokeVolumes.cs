#if REALISM_HDRP
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

/// <summary>Volumetric smoke for HDRP: soft boxes of real fog that sunlight and shadows pass through. Emit() one puff every 0.2 to 0.5 s for a plume, several at once for a blast.
/// Needs Volumetric Fog on in the volume profile. In URP use lit sprite particles instead; it has no local fog volumes.</summary>
public class SmokeVolumes : MonoBehaviour
{
    public int most = 24;
    public Vector3 wind = new(.8f, 0, .5f);
    class Puff { public LocalVolumetricFog fog; public Vector3 p; public float t, life, r0, r1, rise, thick; public Color c; }
    readonly List<Puff> live = new();
    readonly Stack<LocalVolumetricFog> spare = new();
    static Texture3D billow;
    static Texture3D Billow() // tileable 3D noise that breaks the boxes up into billows
    {
        if (billow)
            return billow;
        const int n = 32;
        var px = new Color32[n * n * n];
        var r = new System.Random(7);
        var pts = new Vector3[48];
        for (int i = 0; i < pts.Length; i++)
            pts[i] = new Vector3((float)r.NextDouble(), (float)r.NextDouble(), (float)r.NextDouble());
        for (int z = 0, k = 0; z < n; z++)
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++, k++)
                {
                    float d = 9;
                    foreach (var q in pts)
                    {
                        float a = Mathf.Abs(q.x - (float)x / n), b = Mathf.Abs(q.y - (float)y / n), c = Mathf.Abs(q.z - (float)z / n);
                        a = Mathf.Min(a, 1 - a); b = Mathf.Min(b, 1 - b); c = Mathf.Min(c, 1 - c);
                        d = Mathf.Min(d, a * a + b * b + c * c);
                    }
                    byte v = (byte)(255 * Mathf.Clamp01(1.25f - Mathf.Sqrt(d) * 5));
                    px[k] = new Color32(v, v, v, v);
                }
        billow = new Texture3D(n, n, n, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Repeat };
        billow.SetPixels32(px);
        billow.Apply(false, true);
        return billow;
    }
    /// <summary>Start it above the roof of a burning building, not inside: fog inside geometry is never seen.</summary>
    public void Emit(Vector3 p, float startRadius, float endRadius, float life, Color colour, float thickness = 1, float rise = 1.5f)
    {
        if (live.Count >= most)
            return;
        if (!spare.TryPop(out var f))
        {
            f = new GameObject("Smoke volume").AddComponent<LocalVolumetricFog>();
            f.transform.SetParent(transform);
        }
        f.transform.rotation = Quaternion.Euler(0, Random.value * 360, 0);
        f.gameObject.SetActive(true);
        live.Add(new Puff { fog = f, p = p, r0 = startRadius, r1 = endRadius, life = life, c = colour, thick = thickness, rise = rise });
        Drift(live[^1]);
    }
    void Drift(Puff v)
    {
        float k = v.t / v.life, r = Mathf.Lerp(v.r0, v.r1, 1 - (1 - k) * (1 - k)), a = Mathf.Clamp01(k * 8) * Mathf.Pow(1 - k, 1.4f);
        v.fog.transform.position = v.p + (wind + Vector3.up * v.rise) * v.t;
        ref var q = ref v.fog.parameters;
        q.albedo = v.c;
        q.meanFreePath = Mathf.Clamp(r * .30f / Mathf.Max(.02f, a * v.thick), .4f, 400);
        q.size = new Vector3(r, r * .8f, r) * 2;
        q.positiveFade = q.negativeFade = Vector3.one * .48f;
        q.falloffMode = LocalVolumetricFogFalloffMode.Exponential;
        q.volumeMask = Billow();
        q.maskMode = LocalVolumetricFogMaskMode.Texture;
        q.textureTiling = Vector3.one;
        q.textureScrollingSpeed = new Vector3(.02f, -.09f, .01f);
        q.distanceFadeStart = 110;
        q.distanceFadeEnd = 130;
    }
    void Update()
    {
        for (int i = live.Count - 1; i >= 0; i--)
        {
            var v = live[i];
            v.t += Time.deltaTime;
            if (v.t < v.life)
            {
                Drift(v);
                continue;
            }
            v.fog.gameObject.SetActive(false);
            spare.Push(v.fog);
            live.RemoveAt(i);
        }
    }
}
#endif
