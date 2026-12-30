# Realistic Game Skill

A skill for Claude that makes 3D games and animations look real by default. Ask for a 3D game, scene or film, and Claude applies 21 realism techniques without being told, using code that has already been run and checked.

![Browser scene made with the three.js kit, running at 60 frames a second](pictures/threejs.jpg)
*Real-time in a browser, from `assets/threejs/demo.html`.*

![Courtyard rendered in Blender with the kit](pictures/blender.jpg)
*Rendered in Blender, from `scripts/realism.py`.*

## The 21 techniques

Displacement mapping, fractal trees, alpha masking, procedural textures, soft shadows, ambient occlusion, planar reflection, flow maps, particle systems, volumetric lighting, emissive with bloom, photogrammetry, high-poly models, ridged noise, HDRI lighting, shadow maps, edge wear, volumetric smoke, skid decals, instanced particles, motion blur with colour grade.

## Install

**Claude Code**

```bash
git clone https://github.com/techpunto/realistic-game-skill.git && mkdir -p ~/.claude/skills && cp -R realistic-game-skill/realistic-game-skill ~/.claude/skills/
```

Start a new session, then ask for anything in 3D.

**Claude app**: download `realistic-game-skill.skill` from this page and add it where you manage your skills.

## What is inside

| Folder | For | Checked with |
|---|---|---|
| `realistic-game-skill/SKILL.md` | The method: defaults, quality tiers, how to prove each effect works | |
| `scripts/realism.py` | Blender kit: light, surfaces, trees, mountains, water, smoke, tracks, baking | Blender 5.3 |
| `scripts/polyhaven.py` | Downloads free CC0 photo scans, models and skies from Poly Haven | |
| `assets/threejs/` | Browser kit and demo page | three.js r188, Chrome on a Mac |
| `assets/unity/` | Shader functions, planar mirror, volumetric smoke, ground marks, picture setup | Compiled in Unity 6000.7, HDRP and URP |
| `references/` | Guides for Blender, three.js, Unity, Unreal and Godot | Unreal and Godot are guidance only, not tested |

## Good to know

- The kits need a graphics card. No phone has been measured.
- In the browser, motion blur follows the camera and not single objects.
- The photo assets in the pictures (ground and sky) are from [Poly Haven](https://polyhaven.com), CC0. No assets are included here.
