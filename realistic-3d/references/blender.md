# Blender

`scripts/realism.py` runs headless or inside Blender 4.2 and later. It was run and looked at on 5.3; on older versions check the first render, because node names moved between releases.

```bash
python scripts/polyhaven.py get tex --res 2k brown_mud_leaves_01 kloofendal_48d_partly_cloudy_puresky
blender -b --python scripts/realism.py -- demo out.png tex/kloofendal_48d_partly_cloudy_puresky.hdr tex/brown_mud_leaves_01
```

The demo renders a courtyard with every technique, in well under a minute on a recent graphics card. Without the last two arguments it uses only procedural sky and stone. Read `demo()` for how the parts fit together.

## Calls

| Call | Gives |
|---|---|
| `stage(hdri, sun_elevation, fog, bloom, exposure, samples)` | HDR sky, matching soft sun, height fog, motion blur, bloom, grade, camera |
| `aim(eye, target, lens, fstop)` | Camera with depth of field focused on the target |
| `surface(name, scan, metres, depth, wear, dirt, metal, cracks)` | Material with displacement, worn edges, dirt, large-scale variation. `scan=None` is procedural. Use `cracks=0` for earth, bark and mountains |
| `dress(obj, material, bevel, detail)` | Bevel and adaptive subdivision, so there are triangles to displace |
| `glow(name, colour, strength)` | Emissive that blooms |
| `terrain(size, height, flat, seed)` | Ridged-noise mountains round a clearing |
| `tree(seed, height, depth, leaves)`, `scatter(obj, places)` | Fractal tree; copies that share one mesh |
| `water(size, z, flow, speed)` | Reflecting water, `flow(x, y)` returns the current |
| `smoke(at, radius, height, density, fire)`, `sparks(at, count)` | Volumetric smoke or fire; instanced embers. Both animate by themselves |
| `tracks(points, ground)` | Two skid or wheel tracks along a path |
| `bake_masks(objs, path, size)` | Occlusion (red) and edge mask (green) for a game engine |
| `audit()` | Which of the 21 the scene uses |

## Settings that matter

- Cycles, 128 samples with denoising for stills, 64 to 96 for animation. If denoised frames shimmer, raise the samples instead of the denoiser strength.
- View transform AgX, medium high contrast. Set exposure on the scene, never by making lamps brighter.
- Apply scale before bevels: a bevel on a stretched object is stretched.
- Shutter 0.5. Fast cuts and hand-held shots can go to 0.3.
- Volumes are the slow part. Keep them in tight boxes, never the whole scene, and test the time at a quarter of the size first.
- Render animation to numbered PNG or EXR frames, then join them. A crash then costs one frame.

## Handing models to a game

1. Bevels and detail applied, scale in metres, origin on the ground.
2. `bake_masks` for each building or prop, 1024 is enough at normal camera distance.
3. Export FBX or glTF with tangents. Keep the "Bake" UV map as the second set.
4. Pack height into a free texture channel, such as blue of an occlusion/roughness texture when nothing is metal, so displacement costs no extra texture.
