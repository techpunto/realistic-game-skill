// Realism functions for URP and HDRP shaders (Unity 2022.3 and later). Include after the pipeline's Core.hlsl / ShaderVariables.hlsl.
#ifndef REALISM_INCLUDED
#define REALISM_INCLUDED
float4 _RealismDetail; // x = height-map steps (0 switches displacement off), y = distance in metres where it has faded out. Set from Realism.cs.

// Displacement mapping without extra triangles: march the view ray into a height map (white = high).
// Needs no tangents and works on any UVs: the slope of the UVs gives the direction.
// V = towards the camera, n = geometric normal, p = world position, metres = depth of the relief (0.05 to 0.15 for masonry and ground).
// HDRP: p must be the camera-relative position, so pass cameraPos = 0. URP: pass _WorldSpaceCameraPos.
float2 RealismDisplace(TEXTURE2D_PARAM(heightMap, smp), float2 uv, float3 V, float3 n, float3 p, float3 cameraPos, float metres)
{
    float fade = saturate(2 - 2 * distance(p, cameraPos) / max(_RealismDetail.y, 1));
    if (_RealismDetail.x < 1 || fade <= 0) return uv;
    float3 dp1 = ddx(p), dp2 = ddy(p); float2 dx = ddx(uv), dy = ddy(uv);
    float3 a = cross(dp2, n), b = cross(n, dp1); float det = dot(dp1, a);
    if (abs(det) < 1e-12) return uv;
    float3 gu = (a * dx.x + b * dy.x) / det, gv = (a * dx.y + b * dy.y) / det;
    float2 slide = -float2(dot(V, gu), dot(V, gv)) / max(dot(V, n), 0.35) * metres * fade; // below 0.35 grazing views smear
    int steps = (int)_RealismDetail.x; float st = 1.0 / steps, z = 0, gap = 0, last = 0;
    [loop] for (int i = 0; i <= steps; i++)
    {
        gap = 1 - SAMPLE_TEXTURE2D_GRAD(heightMap, smp, uv + slide * z, dx, dy).r - z;
        if (gap <= 0) break;
        last = gap; z += st;
    }
    z -= st * saturate(-gap / max(last - gap, 1e-4)); // the exact crossing between the last two steps
    return uv + slide * saturate(z);
}

// Edge wear. mask = green channel of the texture baked by realism.py bake_masks(); noise = any 0..1 noise at about 2 m scale.
void RealismWear(float mask, float noise, float amount, inout float3 albedo, float metallic, inout float smoothness)
{
    float bare = saturate(mask * 1.25 - noise * 0.75) * amount; // noise breaks the line into chips
    albedo = lerp(albedo, metallic > 0.5 ? albedo * 1.35 + 0.05 : albedo * 1.30 + 0.07, bare * 0.8); // stone turns pale, metal turns bright
    smoothness = lerp(smoothness, metallic > 0.5 ? 0.85 : 0.22, bare * 0.7);
}

// Flow map: two copies of the ripple normals, half a cycle apart; each is hidden while it jumps back.
// flow = RG direction (0..1), A speed. cycle in seconds.
float3 RealismFlowNormal(TEXTURE2D_PARAM(nor, smp), float2 p, float4 flow, float speed, float cycle, float t)
{
    float2 v = (flow.xy * 2 - 1) * flow.a * speed; float a = frac(t / cycle), b = frac(a + 0.5);
    float4 x = SAMPLE_TEXTURE2D(nor, smp, p - v * a * cycle), y = SAMPLE_TEXTURE2D(nor, smp, p - v * b * cycle + 0.37);
    return UnpackNormal(lerp(x, y, abs(a * 2 - 1)));
}
#endif
