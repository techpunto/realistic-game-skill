---
name: realistic-game-skill
description: Default realism recipe for anything rendered in 3D. Use it whenever the user wants to build, improve or render a 3D game, 3D animation, 3D scene, product shot, fly-through, cinematic or browser 3D experience, in Unity, Blender, three.js, Unreal, Godot or anything else, even if they never say "realistic", "graphics" or "AAA". Applies 21 techniques by default (displacement mapping, fractal trees, alpha masking, procedural textures, soft shadows, ambient occlusion, planar reflection, flow maps, particles, volumetric lighting, emissive with bloom, photogrammetry, high-poly models, ridged noise, HDRI lighting, shadow maps, edge wear, volumetric smoke, skid decals, instanced particles, motion blur with colour grade) and ships ready code for Blender, three.js and Unity plus a way to prove each one works. Also use when a 3D scene looks flat, plastic, fake, cheap or "like a tech demo". Not for 2D games, flat motion graphics, or CAD parts for manufacture.
---

# Realistic Game Skill

People judge a 3D picture in the first second, and what gives it away is almost never one missing effect. It is light that disagrees with the sky, corners that do not darken, edges that are razor sharp, and surfaces that repeat. The 21 techniques below cover those faults together, so apply all of them by default and drop one only for a reason you can name.

## How to work

1. **Pick the engine guide** and read it before writing code:

   | Building with | Read | Ready code |
   |---|---|---|
   | Blender: films, renders, assets for any engine | [references/blender.md](references/blender.md) | `scripts/realism.py` |
   | three.js, React Three Fiber, any web page | [references/threejs.md](references/threejs.md) | `assets/threejs/realism.js` |
   | Unity, HDRP or URP | [references/unity.md](references/unity.md) | `assets/unity/` |
   | Unreal, Godot, others | [references/other-engines.md](references/other-engines.md) | settings only |

2. **Copy the ready code into the project** and call it. It has been run and looked at; rewriting it from memory costs time and brings back faults listed further down.
3. **Get real materials.** `python scripts/polyhaven.py find textures brick` then `get <folder> <name>` downloads free CC0 photo scans with height maps, scanned models and HDR skies. Ask before downloading if the user has not agreed to outside assets, and note what you used in a credits file.
4. **Build light first, then surfaces, then effects.** A grey scene with a good sky, one soft sun and ambient occlusion already looks real. A detailed scene without them never will.
5. **Prove it** (see "Prove every technique"). Look at actual pictures of the running thing.
6. **Report honestly**: which of the 21 are in, which are not and why, the frame time, and on what machine.

Realism serves the project. A stylised or cartoon game keeps the light, shadow, occlusion and grade rows and drops scans, wear and grain. The user's own direction always wins over this list.

## The 21 defaults

| # | Technique | Default | What goes wrong without care |
|---|---|---|---|
| 1 | **HDRI lighting** | A real HDR sky as the light source, 2K or larger. With a moving day and night, capture the live sky into the ambient and reflection probes instead. | Sun lamp and photo sun point different ways. Aim the lamp from the brightest pixel of the HDR. |
| 2 | **Shadow maps** | 2048 to 4096, four cascades outdoors, fitted to what the camera sees. | Covering the whole world makes every shadow blocky. |
| 3 | **Soft shadows** | Sun with a disc of 0.5 to 1.2 degrees, so shadows blur with distance. | Hard edges everywhere, or equal blur everywhere. |
| 4 | **Ambient occlusion** | Baked for static things plus screen-space for contact. Radius 0.5 to 1.5 m. | Dark halos around objects against the sky. Lower the strength, keep the radius. |
| 5 | **Volumetric lighting** | Height fog, thicker near the ground, forward scattering 0.6, visible shafts. | Too much. If the far hills turn white, halve it. |
| 6 | **Photogrammetry** | Photo scans for ground, stone, bark, rock and hero props. | Scans from different sources with different brightness. Match them to one grey level. |
| 7 | **Displacement mapping** | The scan's own height map: true triangles in films, ray-marched in games, 5 to 15 cm on masonry and ground. | Smearing at grazing angles. Limit the view slope to 0.35 and fade with distance. |
| 8 | **Procedural textures** | Large slow noise over every tiled surface, 0.8 to 1.2 brightness at 5 to 20 m scale. | Visible repeats: the eye finds those before it finds low resolution. |
| 9 | **Edge wear** | Pale chips on stone, bright rubbed metal on corners, broken up by noise. | An even outline round everything looks like a cartoon. Noise has to remove most of it. |
| 10 | **High-poly models** | Bevel every hard edge with 2 to 3 segments; spend triangles on outlines. LODs in games. | Sharp edges catch no light, and wear needs a bevel to appear on. |
| 11 | **Ridged noise** | Mountains from ridged multifractal noise with domain warping, flattened where people walk. | Plain noise gives soft dunes, not rock. |
| 12 | **Fractal trees** | Recursive branches; children share the parent's cross-section. | Collars and jagged stubs at forks. A child must leave with the parent's full width and narrow as it bends. |
| 13 | **Alpha masking** | Leaves, grass, fences as cut-out cards; crown normals point outwards from the middle. | Shadows without holes, and leaf cards lit one by one so the tree looks like paper. |
| 14 | **Planar reflection** | A mirrored second view for calm water and polished floors. | It draws the scene twice. Run it only while the surface is in view, at half size, on the best tier. |
| 15 | **Flow map** | Water ripples carried by a direction map: along the bends, slow at the banks. | A visible jump each cycle. Blend two copies half a cycle apart. |
| 16 | **Particles** | Dust, embers, spray, pollen; always a little of something in the air. | Billboards cut by the ground in a hard line. Fade them near surfaces. |
| 17 | **Instanced particles** | One draw call for grass, arrows, debris, embers. | Thousands of objects, one draw each. |
| 18 | **Volumetric smoke** | Ray-marched or fog-volume smoke, lit by the sun, self-shadowed. | Starting inside a roof or wall, where nobody can see it. |
| 19 | **Skid decals** | Tracks, skids, footprints, scorch marks where things moved. A ring buffer replaces the oldest. | Decals buried in displaced ground. Lift them clear of half the relief depth. |
| 20 | **Emissive and bloom** | Fire, lamps, magic and hot metal brighter than 1; bloom threshold 1. | Bloom on white walls. Fix the exposure, not the threshold. |
| 21 | **Motion blur and grade** | 180 degree shutter in films, 0.3 to 0.5 in games; filmic curve, cool shadows, warm light, slight vignette. | Blur on interface or on a still camera. Grade last, after exposure is right. |

## Games: spend by tier

Set a frame budget first (16.6 ms for 60 frames a second) and measure on the real target. Switch things off in this order: planar reflection, volumetric smoke and shafts, displacement, motion blur, screen-space occlusion, shadow distance. Keep to the last: HDR ambient light, one soft shadow, baked occlusion, large-scale variation and the grade. They cost almost nothing and carry most of the look.

| | Desktop | Laptop | Strong phone | Weak phone |
|---|---|---|---|---|
| Displacement steps, distance (scaled to how far the camera stands) | 20, up to 90 m | 12, up to 65 m | off | off |
| Shadow map | 4096, 4 cascades | 2048, 4 | 2048, 2 | 1024, 1 |
| Planar reflection | in view only | off, screen-space instead | off, sky only | off |
| Volumetric fog, smoke | both | fog | analytic fog, sprites | analytic fog |
| Motion blur | yes | light | no | no |

Phones have a separate limit: heat. A game that runs well for one minute may not after ten.

## Films and animations

There is no frame budget, so use path tracing (Cycles): shadows, occlusion and reflections come from the light itself. Put the effort into real triangles for displacement, a camera with depth of field, motion blur, and something moving in every shot: leaves, smoke, water, dust. Render one small frame of each shot first, look at it, then render the lot.

## Prove every technique

An effect that is switched on and invisible is worse than a missing one, because everyone believes it is there. Several of these were broken on their first try in the project this skill came from, and every one of them looked fine in code.

- **On and off pictures.** For each technique make the same shot with and without it, at the distance people will see. If you cannot tell them apart, it is broken or pointless.
- **Turn off what hides it.** Planar reflections must be checked with screen-space reflections off, or you are looking at the wrong effect.
- **Look at the raw data.** Draw the flow map as arrows, the occlusion as grey, the wear mask as colour.
- **Count.** Assert that prints, puffs and instances are above zero after something moved.
- **Go close and go far.** Stand at a fork in a tree, under a roof edge, at a grazing wall; then look at the whole landscape.
- **Time it** on the target with everything on: average, slowest 5 percent, and worst frame.

In Blender, `realism.audit()` prints which of the 21 the scene really uses. It checks presence, not beauty; you still have to look.

## Faults that come back every time

- **Everything is grey and flat**: ambient light too strong against the sun. Outdoor sun to shade is about 5 to 1.
- **It looks like plastic**: roughness is one number. Use the scan's roughness map; real surfaces vary by 0.3 or more.
- **Objects float**: no contact shadow or occlusion where they touch the ground, or no dirt line at the base.
- **It looks like a toy**: texture scale is wrong. Put a 1.8 m person in the scene and measure bricks and leaves against them.
- **The same stain on every pillar**: textures in object space. Add the object's position to the coordinates.
- **Baking fills the graphics memory**: bake occlusion and edges in one pass with a texture-free material (`bake_masks`), one job after another.
- **Tubes twist**: build each ring's direction from the previous ring, never from a fixed up vector.
