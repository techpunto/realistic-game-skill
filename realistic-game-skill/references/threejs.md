# three.js and the web

`assets/threejs/realism.js` is one module for `WebGLRenderer`, run and looked at on r188. Copy it into the project. `demo.html` beside it shows everything together; serve the folder over http and add `?hdri=sky.hdr&scan=tex/mud` for real photo assets.

```js
import * as R from './realism.js';
const S = await R.stage({ hdri: 'sky.hdr' });            // quality: 0 phone, 1 laptop, 2 desktop; picked for you
const wall = new THREE.Mesh(R.boxUv(new RoundedBoxGeometry(4, 3, .4, 4, .04), 2), R.surface({ map, normalMap, arm, height, depth: .04 }));
wall.castShadow = wall.receiveShadow = true;
S.scene.add(wall);
S.start(dt => { /* move things */ });
```

| Call | Gives |
|---|---|
| `stage(options)` | Renderer, HDR light with a sun aimed from the photo, soft shadows, occlusion, fog, light shafts, motion blur, bloom, grade |
| `surface({ map, normalMap, arm, height, depth, wear, dirt })` | Standard material with displacement, worn edges, dirt, variation |
| `proceduralTextures({ color })` | The same four textures made in code, when there is no scan |
| `boxUv(geometry, metres)` | Texture coordinates in metres, so nothing is stretched |
| `terrain()`, `fractalTree()`, `leafMaterial()`, `scatter()` | Ridged mountains, trees, swaying cut-out leaves, instancing |
| `water({ flow })`, `flowMap()` | Planar reflection with ripples carried by a flow map |
| `smoke()`, `sparks()`, `tracks()`, `glow()` | Ray-marched smoke, GPU embers, decal ring, blooming emissive |

`smoke`, `sparks` and `water` need `x.userData.tick(dt)` each frame; `S.tick.push(x.userData.tick)` does it.

## Know the limits

- Motion blur follows the camera only. A fast car needs its own velocity, or a trail.
- Light shafts are drawn on screen, so they vanish when the sun is behind the camera.
- Corner shading darkens direct light a little as well as ambient. Keep `ao` at 1 or below.
- Worn edges are found from how fast the surface turns, so corners must be rounded.
- One shadow map follows no camera: it covers `shadowSize` metres round `sun.target`. Move the target with the player, or use the CSM addon for cascades over a wide landscape.
- For big views raise `aoRadius` to 1 to 1.5 and `reach` in `surface()` to 60 or more.
- `water()` is for ponds, streams and calm lakes. An open sea needs real wave movement; cliffs need triplanar mapping; grass is `scatter()` with your own blades. The kit has none of the three.
- One planar mirror per scene. Each draws everything again.
- Transparent things such as smoke are not in the depth picture and get no fog of their own.
- With React Three Fiber, use `surface`, `scatter`, `smoke` and the rest as they are, and move the numbers from `stage` into your own canvas and effects.

## Check it

Browsers without a graphics card, and some built-in preview panes, cannot open WebGL at all: a black page there proves nothing. Test in a real Chrome, read the console for shader errors, and measure frame time on an ordinary phone. Compress shipped textures (KTX2) and models (Meshopt); a 1K HDR sky is enough for light, and a 2K to 4K JPG is enough for the visible background.
