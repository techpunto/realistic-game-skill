# Unreal, Godot and others

These are settings from the engines' own features. No ready code ships here, and nothing below was run for this skill, so check names against the version in use.

## Unreal Engine 5

| Technique | Use |
|---|---|
| HDRI lighting, soft shadows | HDRI Backdrop or Sky Atmosphere with a movable Sky Light; Directional Light source angle 0.5 to 1.2 |
| Shadow maps | Virtual Shadow Maps |
| Ambient occlusion, reflections | Lumen; Planar Reflection actor only for a true mirror |
| High-poly, displacement | Nanite, with Nanite displacement or tessellation where the version has it; Parallax Occlusion Mapping node elsewhere |
| Photogrammetry | Fab (Quixel Megascans); check the licence for use outside Unreal |
| Volumetric light, smoke | Exponential Height Fog with Volumetric Fog; Heterogeneous Volumes or Niagara Fluids |
| Particles, instancing | Niagara GPU sprites and meshes; Hierarchical Instanced Static Mesh, PCG for scattering |
| Water flow | Water plugin, or a flow-map material with two phases |
| Trees | PCG or imported trees with masked, two-sided foliage shading |
| Decals | Deferred decals in a pool, or Runtime Virtual Texture writes for tracks |
| Edge wear | Baked masks from `bake_masks` in a master material |
| Motion blur, bloom, grade | Post Process Volume; motion blur amount 0.3 to 0.5 |

Films: Movie Render Queue with the Path Tracer, or Lumen with temporal samples and warm-up frames.

## Godot 4

Forward+ renderer. WorldEnvironment with a panorama sky (HDR), AgX or ACES tone mapping, glow with HDR threshold 1, SSAO, SSIL, SSR and volumetric fog. FogVolume with a noise shader for smoke. DirectionalLight3D angular distance 0.5 to 1.2 for soft shadows. StandardMaterial3D height with deep parallax. GPUParticles3D, MultiMeshInstance3D for grass and trees, Decal nodes for tracks. Planar mirrors need a SubViewport with a mirrored camera. There is no built-in camera motion blur; add it as a compositor effect.

## Anything else

Port the short shaders: `assets/unity/Realism.hlsl` and `assets/threejs/realism.js` hold displacement, wear, two-phase flow, ray-marched smoke, height fog and camera motion blur, each in a few lines that translate to any shading language. Make the assets with `scripts/realism.py`.
