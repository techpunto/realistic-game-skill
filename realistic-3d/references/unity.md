# Unity

Choose the pipeline before anything else, because moving later means redoing every material.

- **HDRP** for desktop and console: volumetric fog, water, planar probes, area lights and motion blur are built in.
- **URP** for phones, web and weak laptops. It has no volumetric fog, no water and no planar reflection; the files here fill the last two.
- **Both**: two projects sharing scripts, models and textures through links, each with its own shaders, settings and scene. A scripting define separates the few lines that differ.

## Files in `assets/unity/`

Compiled in Unity 6000.7 for both pipelines. Copy them into the project; for HDRP add the scripting define `REALISM_HDRP`.

| File | What it does |
|---|---|
| `Realism.cs` | `Realism.Apply(sun, tier)` builds the volume in code: fog, occlusion, contact shadows, bloom, motion blur, grade |
| `Realism.hlsl` | `RealismDisplace` (displacement), `RealismWear` (edge wear), `RealismFlowNormal` (flow map) for your own shaders |
| `PlanarMirror.cs` | Planar reflection, drawn only while the surface is in view |
| `SmokeVolumes.cs` | HDRP volumetric smoke from pooled fog volumes |
| `GroundMarks.cs` | Ring buffer of skids, tyre tracks and footprints in instanced draws |

## Switch on in the pipeline asset

A volume cannot enable what the asset leaves out, and nothing warns you.

- HDRP asset: volumetrics, screen-space reflection (and "transparent" for water), contact shadows, water, motion vectors, decals, shadow filtering High, local volumetric fog resolution 64 or more, HDR colour buffer.
- URP asset: HDR on, depth texture on, opaque texture if water refracts, soft shadows High, four cascades on desktop and two on phones, SSAO renderer feature with "after opaque" off, Forward+.
- Player: linear colour space.
- Ambient light: a reflection probe or the sky. For moving time of day, update the sky's ambient at intervals, not every frame.

## Hard-won details

- HDRP positions in shaders are relative to the camera. Pass `cameraPos = 0` to `RealismDisplace`, and convert to world space before sampling world noise.
- Shader variants reach builds only when a material in the build uses them. Compile every variant in a test before trusting a build.
- River water in HDRP: feed one flow texture to both `largeCurrentMap` and `ripplesCurrentMap`, then check it with `WaterSurface.debugMode = Current`, which draws arrows.
- A planar probe without stripped frame settings costs nearly a whole second frame. The list in `PlanarMirror.cs` is the useful one.
- Emissive in HDRP is in physical units: a flame needs thousands of nits by daylight.
- Hardware ray tracing in HDRP does not run on Apple graphics chips. Use screen-space effects and planar probes there.
- Test scenes: give the game a command-line switch that flies to set places, saves pictures, checks counts and prints frame times. Bring virtual input devices, so a person moving the mouse cannot fail the test.
