"""Realism kit for Blender 4.2 and later: every technique in SKILL.md as one call. Works headless.

    import sys; sys.path.insert(0, "<skill>/scripts"); import realism as R
    R.stage(hdri="sky.hdr")                         # light, fog, camera effects, colour grade
    wall = R.surface("wall", "tex/brick", metres=2) # photo scan (or None for a procedural stone)
    R.dress(obj, wall)                              # bevels, subdivision, displacement
    R.audit()                                       # says which techniques the scene really uses

Self-check: blender -b --python realism.py -- demo out.png     Units are metres, Z is up."""
import glob, math, os, random, sys
import bpy
import numpy as np
from mathutils import Vector, noise as mnoise


def _nodes(owner):
    if hasattr(owner, "use_nodes") and not owner.node_tree:
        owner.use_nodes = True
    return owner.node_tree


def _sock(sockets, key):
    return sockets[key] if isinstance(key, int) else next(s for s in sockets if key in (s.identifier, s.name) and s.enabled)


def _add(nt, kind, props=None, **inputs):
    """New node. Inputs by identifier or name ('_' for space); a value sets it, a socket links it."""
    n = nt.nodes.new(kind)
    for k, v in (props or {}).items():
        setattr(n, k, v)
    for k, v in inputs.items():
        s = _sock(n.inputs, int(k[1:]) if k[0] == "i" and k[1:].isdigit() else k if any(k == x.identifier for x in n.inputs) else k.replace("_", " "))
        if isinstance(v, bpy.types.NodeSocket):
            nt.links.new(v, s)
        elif s.type == "RGBA" and isinstance(v, (int, float)):
            s.default_value = (v, v, v, 1)
        else:
            s.default_value = v
    return n


def _mix(nt, fac, a, b, blend="MIX"):
    a, b = ((*x[:3], 1) if isinstance(x, (tuple, list)) else x for x in (a, b))
    return _sock(_add(nt, "ShaderNodeMix", dict(data_type="RGBA", blend_type=blend), Factor_Float=fac, A_Color=a, B_Color=b).outputs, "Result_Color")


def _math(nt, op, a, b=0.0, c=None, clamp=False):
    n = _add(nt, "ShaderNodeMath", dict(operation=op, use_clamp=clamp), i0=a, i1=b)
    if c is not None:
        nt.links.new(c, n.inputs[2]) if isinstance(c, bpy.types.NodeSocket) else setattr(n.inputs[2], "default_value", c)
    return n.outputs[0]


def _new_material(name):
    m = bpy.data.materials.new(name)
    nt = _nodes(m)
    return m, nt, next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")


def _link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


def _mesh(name, verts, faces, mats=(), smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    me.update()
    return _link(bpy.data.objects.new(name, me))


# ---------------------------------------------------------------- light, air, camera
def stage(hdri=None, sun_elevation=28, sun_azimuth=140, sun=3.5, fog=0.0025, samples=128, motion_blur=True, bloom=0.35, exposure=0.0, size=(1920, 1080), engine="CYCLES"):
    """HDR sky light, a soft-edged sun that agrees with it, thin fog for light shafts, motion blur, bloom and grade."""
    sc = bpy.context.scene
    try:
        sc.render.engine = engine
    except TypeError as e:
        print("engine kept as", sc.render.engine, e)
    if sc.render.engine == "CYCLES":
        sc.cycles.samples, sc.cycles.use_adaptive_sampling, sc.cycles.use_denoising = samples, True, True
        try:  # use the graphics card when there is one
            p = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
                try:
                    p.compute_device_type = kind
                except TypeError:
                    continue
                p.get_devices()
                if any(d.type == kind for d in p.devices):
                    for d in p.devices:
                        d.use = True
                    sc.cycles.device = "GPU"
                    break
        except Exception as e:
            print("rendering on the processor:", e)
    sc.render.resolution_x, sc.render.resolution_y = size
    w = sc.world or bpy.data.worlds.new("Sky")
    sc.world = w
    nt = _nodes(w)
    nt.nodes.clear()
    if hdri:
        img = bpy.data.images.load(os.path.abspath(hdri), check_existing=True)
        W, H = img.size
        px = np.empty(W * H * 4, np.float32)
        img.pixels.foreach_get(px)
        lum = px.reshape(H, W, 4)[H // 2:, :, :3].sum(2)
        y, x = np.unravel_index(int(np.argmax(lum)), lum.shape)  # the brightest spot is the sun, so the lamp and the photo agree
        sun_elevation, phi = max(4, math.degrees((y + .5) / H * math.pi)), ((x + .5) / W - .5) * 2 * math.pi
        to_sun = Vector((-math.cos(phi), math.sin(phi), 0))
        level = .38 / max(1e-3, float(np.minimum(lum / 3, 4).mean()))  # skies differ tenfold in brightness; this puts them all at the same shade, a quarter of the sun
        tex = _add(nt, "ShaderNodeTexEnvironment", dict(image=img))
    else:
        a = math.radians(sun_azimuth)
        to_sun = Vector((math.sin(a), math.cos(a), 0))
        tex = _add(nt, "ShaderNodeTexSky")
        for t in ("MULTIPLE_SCATTERING", "NISHITA"):
            try:
                tex.sky_type = t
                break
            except TypeError:
                pass
        tex.sun_elevation, tex.sun_rotation, tex.sun_disc = math.radians(sun_elevation), a, False
    bg = _add(nt, "ShaderNodeBackground", Color=tex.outputs[0], Strength=level if hdri else .22)
    nt.links.new(bg.outputs[0], _add(nt, "ShaderNodeOutputWorld").inputs["Surface"])
    e = math.radians(sun_elevation)
    d = to_sun * math.cos(e) + Vector((0, 0, math.sin(e)))
    lamp = bpy.data.lights.new("Sun", "SUN")
    lamp.energy, lamp.angle = sun, math.radians(.9)  # a disc, not a point: shadows soften with distance
    lamp.color = (1, .93 - .25 * (1 - min(1, sun_elevation / 35)), .84 - .45 * (1 - min(1, sun_elevation / 35)))
    o = _link(bpy.data.objects.new("Sun", lamp))
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    if fog > 0:
        box = _mesh("Air", [(x * 150, y * 150, z) for z in (-2, 60) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        m, nt, b, out = _new_material("Air")
        nt.nodes.remove(b)
        z = _add(nt, "ShaderNodeSeparateXYZ", Vector=_add(nt, "ShaderNodeNewGeometry").outputs["Position"]).outputs["Z"]
        thin = _math(nt, "EXPONENT", _math(nt, "MULTIPLY", z, -.09))
        nt.links.new(_add(nt, "ShaderNodeVolumePrincipled", Density=_math(nt, "MULTIPLY", thin, fog), Anisotropy=.6).outputs[0], out.inputs["Volume"])
        box.data.materials.append(m)
        box.hide_select, box.display_type = True, "WIRE"
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = motion_blur, .5  # a 180 degree film shutter
    grade(bloom)
    sc.view_settings.exposure = exposure
    if not sc.camera:
        c = bpy.data.cameras.new("Camera")
        c.lens = 35
        sc.camera = _link(bpy.data.objects.new("Camera", c))
    return sc


def aim(eye, target, lens=35, fstop=4.0):
    """Points the camera and focuses it on the target, with a real lens blur."""
    c = bpy.context.scene.camera
    c.location = eye
    c.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    c.data.lens, c.data.dof.use_dof, c.data.dof.focus_distance, c.data.dof.aperture_fstop = lens, True, (Vector(target) - Vector(eye)).length, fstop


def grade(bloom=0.35, look="AgX - Medium High Contrast"):
    """Bloom on bright and emissive things, a touch of warm light and cool shadow, filmic tone curve."""
    sc = bpy.context.scene
    sc.view_settings.view_transform = "AgX"
    for l in (look, look.split(" - ")[-1]):
        try:
            sc.view_settings.look = l
            break
        except TypeError:
            pass
    if hasattr(sc, "compositing_node_group"):  # Blender 5
        nt = bpy.data.node_groups.new("Grade", "CompositorNodeTree")
        nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        sc.compositing_node_group = nt
        out = nt.nodes.new("NodeGroupOutput")
    else:
        sc.use_nodes = True
        nt = sc.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("CompositorNodeComposite")
    glare = nt.nodes.new("CompositorNodeGlare")
    if "Type" in glare.inputs:
        glare.inputs["Type"].default_value, glare.inputs["Threshold"].default_value, glare.inputs["Strength"].default_value, glare.inputs["Size"].default_value = "Bloom", 1.2, bloom, .6
    else:
        glare.glare_type, glare.threshold = ("BLOOM" if "BLOOM" in glare.bl_rna.properties["glare_type"].enum_items else "FOG_GLOW"), 1.2
    nt.links.new(nt.nodes.new("CompositorNodeRLayers").outputs[0], glare.inputs["Image"])
    bal = nt.nodes.new("CompositorNodeColorBalance")
    colours = {s.name: s for s in bal.inputs if s.type == "RGBA"}
    if "Lift" in colours:
        colours["Lift"].default_value, colours["Gain"].default_value = (.985, .995, 1.02, 1), (1.03, 1.0, .965, 1)
    else:
        bal.lift, bal.gain = (.985, .995, 1.02), (1.03, 1.0, .965)
    nt.links.new(glare.outputs[0], colours["Image"])
    nt.links.new(bal.outputs[0], out.inputs[0])


# ---------------------------------------------------------------- surfaces
def surface(name, scan=None, metres=2.0, depth=None, colour=(.42, .38, .33), wear=0.7, dirt=0.6, wear_colour=None, metal=0.0, rough=0.75, cracks=1.0):
    """Opaque material with displacement, worn edges and dirty crevices.
    scan: path prefix from polyhaven.py ('tex/brick' finds tex/brick_diff.jpg ...). None builds a procedural stone.
    metres: how much of the world one copy of the scan covers. depth: height of the relief in metres.
    cracks: 0 for earth, bark and mountains, where a crack network looks drawn on."""
    m, nt, b, out = _new_material(name)
    depth = metres * .02 if depth is None else depth
    pos = _add(nt, "ShaderNodeTexCoord").outputs["Object"]
    pos = _add(nt, "ShaderNodeVectorMath", dict(operation="ADD"), i0=pos, i1=_add(nt, "ShaderNodeObjectInfo").outputs["Location"]).outputs[0]  # so neighbours never show the same stain
    if scan:
        co = _add(nt, "ShaderNodeMapping", Vector=pos, Scale=(1 / metres,) * 3).outputs[0]

        def img(kind, data=True):
            f = sorted(glob.glob(f"{scan}_{kind}.*"))
            if not f:
                return None
            i = bpy.data.images.load(os.path.abspath(f[0]), check_existing=True)
            if data:
                i.colorspace_settings.name = "Non-Color"
            return _add(nt, "ShaderNodeTexImage", dict(image=i, projection="BOX", projection_blend=.25), Vector=co).outputs[0]
        base = img("diff", False)
        if base is None:
            raise FileNotFoundError(f"no {scan}_diff.* found")
        arm, height = img("arm"), img("disp")
        if arm:
            c = _add(nt, "ShaderNodeSeparateColor", Color=arm)
            roughness = c.outputs[1]
            base = _mix(nt, .7, base, _mix(nt, 1.0, base, c.outputs[0], "MULTIPLY"))
        else:
            roughness = rough
    else:  # procedural texture: big stains, fine grain, cracks
        big = _add(nt, "ShaderNodeTexNoise", Vector=pos, Scale=1.3 / metres, Detail=8.0, Roughness=.6)
        fine = _add(nt, "ShaderNodeTexNoise", Vector=pos, Scale=22 / metres, Detail=6.0, Roughness=.7)
        crack = _add(nt, "ShaderNodeTexVoronoi", dict(feature="DISTANCE_TO_EDGE"), Vector=_add(nt, "ShaderNodeVectorMath", dict(operation="ADD"), i0=pos, i1=big.outputs[1]).outputs[0], Scale=2.2 / metres).outputs[0]
        broken = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", big.outputs[0], .5, clamp=True), 5.0 * cracks, clamp=True)  # hairlines that fade out, not a net
        line = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, _add(nt, "ShaderNodeMapRange", Value=crack, From_Max=.02).outputs[0]), broken))
        base = _mix(nt, big.outputs[0], tuple(c * .55 for c in colour), tuple(min(1, c * 1.35) for c in colour))
        base = _mix(nt, .35, base, _mix(nt, 1.0, base, fine.outputs[0], "OVERLAY"))
        base = _mix(nt, _math(nt, "SUBTRACT", 1.0, line), base, tuple(c * .25 for c in colour))
        height = _math(nt, "ADD", _math(nt, "MULTIPLY", big.outputs[0], .45), _math(nt, "ADD", _math(nt, "MULTIPLY", fine.outputs[0], .2), _math(nt, "MULTIPLY", line, .35)))
        roughness = _math(nt, "ADD", rough - .15, _math(nt, "MULTIPLY", fine.outputs[0], .3), clamp=True)
    # large soft variation: the eye spots a repeating texture long before it spots a blurry one
    macro = _add(nt, "ShaderNodeTexNoise", Vector=pos, Scale=.16, Detail=3.0).outputs[0]
    base = _mix(nt, 1.0, base, _add(nt, "ShaderNodeMapRange", Value=macro, From_Min=.3, From_Max=.7, To_Min=.78, To_Max=1.18).outputs[0], "MULTIPLY")
    ao = _add(nt, "ShaderNodeAmbientOcclusion", dict(samples=8), Distance=.6).outputs["AO"]
    chips = _add(nt, "ShaderNodeTexNoise", Vector=pos, Scale=7.0, Detail=5.0).outputs[0]
    if dirt > 0:
        grime = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, ao, clamp=True), dirt * 1.3, clamp=True)
        base = _mix(nt, grime, base, (.035, .028, .02))
    if wear > 0:  # edge wear: where the rounded normal leaves the true one there is an edge, and noise breaks it into chips
        bev = _add(nt, "ShaderNodeBevel", dict(samples=8), Radius=.035).outputs[0]
        dot = _add(nt, "ShaderNodeVectorMath", dict(operation="DOT_PRODUCT"), i0=bev, i1=_add(nt, "ShaderNodeNewGeometry").outputs["True Normal"]).outputs["Value"]
        edge = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, dot), 7.0)
        edge = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", edge, _math(nt, "POWER", ao, 2.0)), _math(nt, "MULTIPLY", chips, .7), clamp=True), wear * 1.6, clamp=True)
        base = _mix(nt, edge, base, wear_colour or tuple(min(1, c * 1.7 + .08) for c in colour))
        roughness = _sock(_add(nt, "ShaderNodeMix", Factor_Float=edge, A_Float=roughness, B_Float=.3 if metal > .5 else .85).outputs, "Result_Float")
    nt.links.new(base, b.inputs["Base Color"])
    nt.links.new(roughness, b.inputs["Roughness"]) if isinstance(roughness, bpy.types.NodeSocket) else setattr(b.inputs["Roughness"], "default_value", roughness)
    b.inputs["Metallic"].default_value = metal
    if height:
        m.displacement_method = "BOTH"  # moves the surface where there are triangles, bump-maps what is finer
        nt.links.new(_add(nt, "ShaderNodeDisplacement", Height=height, Midlevel=.5, Scale=depth).outputs[0], out.inputs["Displacement"])
    return m


def dress(obj, material, bevel=0.015, detail=2):
    """High-poly finish: catches light on every edge and gives displacement triangles to move."""
    obj.data.materials.clear()
    obj.data.materials.append(material)
    if bevel:
        b = obj.modifiers.new("Bevel", "BEVEL")
        b.width, b.segments, b.limit_method, b.harden_normals = bevel, 3, "ANGLE", True
    if detail:
        s = obj.modifiers.new("Detail", "SUBSURF")
        s.subdivision_type, s.levels, s.render_levels = "SIMPLE", 0, detail
        if hasattr(s, "use_adaptive_subdivision"):  # Blender 5: triangles where the camera needs them
            s.use_adaptive_subdivision, s.adaptive_pixel_size = True, 2.0
    return obj


def glow(name, colour=(1, .45, .12), strength=12):
    """Emissive material; strength above about 2 blooms."""
    m, nt, b, _ = _new_material(name)
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*colour, 1), strength
    return m


def bake_masks(objs, path, size=1024, samples=48):
    """For real-time engines: one texture for all objs, in a new UV map "Bake". Red = ambient occlusion, green = exposed edges.
    One pass without any textures in memory, so 4K scans never fill the graphics card; keep the calls one after another."""
    sc = bpy.context.scene
    sc.render.engine, sc.cycles.samples, sc.render.bake.margin = "CYCLES", samples, max(4, size // 170)
    img = bpy.data.images.new("masks", size, size, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    m, nt, b, out = _new_material("Masks")
    nt.nodes.remove(b)
    dot = _add(nt, "ShaderNodeVectorMath", dict(operation="DOT_PRODUCT"), i0=_add(nt, "ShaderNodeBevel", dict(samples=8), Radius=.13).outputs[0], i1=_add(nt, "ShaderNodeNewGeometry").outputs["True Normal"]).outputs["Value"]
    edge = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, dot), 5.0, clamp=True)
    c = _add(nt, "ShaderNodeCombineColor", i0=_add(nt, "ShaderNodeAmbientOcclusion", dict(samples=8), Distance=5.0).outputs["AO"], i1=edge)
    nt.links.new(_add(nt, "ShaderNodeEmission", Color=c.outputs[0]).outputs[0], out.inputs["Surface"])
    target = _add(nt, "ShaderNodeTexImage", dict(image=img))
    nt.nodes.active = target
    bpy.ops.object.select_all(action="DESELECT")
    kept = []
    for o in objs:
        o.data.uv_layers.active = o.data.uv_layers.get("Bake") or o.data.uv_layers.new(name="Bake")
        o.select_set(True)
        kept.append([s.material for s in o.material_slots])
        if not o.material_slots:
            o.data.materials.append(m)
        for s in o.material_slots:
            s.material = m
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.bake(type="EMIT", use_clear=True)
    for o, old in zip(objs, kept):
        for s, x in zip(o.material_slots, old):
            s.material = x
    px = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(px)
    ao, ed = px[0::4], px[1::4]
    assert ao.max() > .5 and ed.max() > .3, f"empty bake: ao {ao.max():.2f}, edges {ed.max():.2f}"
    img.filepath_raw, img.file_format = os.path.abspath(path), "PNG"
    img.save()
    return img


# ---------------------------------------------------------------- landscape
def ridged(x, y, seed=0, octaves=7, lacunarity=2.03, gain=2.0):
    """Ridged multifractal noise, 0 to about 1: sharp crests, smooth valleys, like eroded mountains."""
    p, v, amp, weight = Vector((x + seed * 17.3, y - seed * 9.1, seed * 3.7)), 0.0, .5, 1.0
    p += Vector((mnoise.noise(p * .7), mnoise.noise(p * .7 + Vector((5, 2, 8))), 0)) * .35  # warped so ridges wander
    for _ in range(octaves):
        s = (1 - abs(mnoise.noise(p))) ** 2 * weight
        weight = min(1, max(0, s * gain))  # each octave only roughens what the last one raised
        v += s * amp
        p, amp = p * lacunarity, amp * .5
    return v


def terrain(size=80, res=256, height=14, seed=0, flat=14, material=None):
    """Ridged-noise mountains around a level clearing of radius flat."""
    v = []
    for j in range(res):
        for i in range(res):
            x, y = (i / (res - 1) - .5) * size, (j / (res - 1) - .5) * size
            k = min(1, max(0, (math.hypot(x, y) - flat) / (size * .28)))
            v.append((x, y, ridged(x / size * 3.2, y / size * 3.2, seed) * height * k * k * (3 - 2 * k) + mnoise.noise(Vector((x, y, seed)) * .35) * .12))
    f = [(j * res + i, j * res + i + 1, (j + 1) * res + i + 1, (j + 1) * res + i) for j in range(res - 1) for i in range(res - 1)]
    o = _mesh("Terrain", v, f, [material] if material else [])
    return o


def leaf_material(name="Leaves", colour=(.09, .2, .035)):
    """Alpha-masked leaf cluster: one card shows a dozen leaves. Light shines through."""
    m, nt, b, out = _new_material(name)
    uv = _add(nt, "ShaderNodeTexCoord").outputs["UV"]
    turned = _add(nt, "ShaderNodeMapping", Vector=uv, Rotation=(0, 0, .6), Scale=(1.0, .42, 1)).outputs[0]
    v = _add(nt, "ShaderNodeTexVoronoi", dict(distance="MINKOWSKI"), Vector=turned, Scale=7.0, Randomness=.9, Exponent=1.35)  # pointed ovals, not discs
    leaf = _math(nt, "LESS_THAN", v.outputs["Distance"], .42)
    d = _add(nt, "ShaderNodeVectorMath", dict(operation="DISTANCE"), i0=uv, i1=(.5, .5, 0)).outputs["Value"]
    mask = _math(nt, "MULTIPLY", leaf, _math(nt, "LESS_THAN", d, .47))
    tone = _add(nt, "ShaderNodeSeparateColor", Color=v.outputs["Color"]).outputs[0]
    col = _mix(nt, tone, tuple(c * .55 for c in colour), tuple(c * 1.6 for c in colour))
    nt.links.new(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .5
    through = _add(nt, "ShaderNodeBsdfTranslucent", Color=col)
    lit = _add(nt, "ShaderNodeMixShader", i0=.35, i1=b.outputs[0], i2=through.outputs[0])
    cut = _add(nt, "ShaderNodeMixShader", i0=mask, i1=_add(nt, "ShaderNodeBsdfTransparent").outputs[0], i2=lit.outputs[0])
    nt.links.new(cut.outputs[0], out.inputs["Surface"])
    m["alpha_masked"] = True
    return m


def tree(seed=0, height=7.0, depth=5, leaves=900, leaf_size=.55, bark=None, leaf=None):
    """Fractal tree: every branch is a smaller copy of its parent, and children together carry the parent's cross-section.
    Returns one object with bark in slot 0 and leaf cards in slot 1. Copy it with scatter()."""
    r = random.Random(seed)
    V, F, M, tips = [], [], [], []

    def tube(P, R, q):
        u = None
        base = len(V)
        for i, p in enumerate(P):
            d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            u = (u - d * u.dot(d) if u else d.orthogonal()).normalized()  # carried along, so the tube never twists
            w = d.cross(u)
            V.extend(p + (u * math.cos(2 * math.pi * j / q) + w * math.sin(2 * math.pi * j / q)) * R[i] for j in range(q))
        for i in range(len(P) - 1):
            for j in range(q):
                a, b = base + i * q + j, base + i * q + (j + 1) % q
                F.append((a, b, b + q, a + q))
                M.append(0)

    def grow(p, d, L, R, k, up=None):
        P, n = [p], 3
        for i in range(n):
            d = (d + Vector((r.gauss(0, .13), r.gauss(0, .13), r.gauss(0, .07) + .06))).normalized()
            P.append(P[-1] + d * L / n)
        path, radii = P[:], [R * (1 - .28 * i / n) for i in range(n + 1)]
        if up:  # leave with the parent's full cross-section and narrow while bending away, so a fork has no collar
            D, W = up
            c = (P[1] - P[0]).normalized()
            path[:1] = [p - D * W * .3, p, p + (D * .6 + c * .4).normalized() * min(W * .9, L / n * .45)]
            radii[:1] = [W * .9, W * 1.02, W * .4 + R * .6]
        if k == 0:
            path.append(P[-1] + d * R * 1.5)
            radii.append(R * .1)
        tube(path, radii, max(4, 3 + 2 * k))
        if k == 0:
            tips.append((P[-1], d))
            return
        c = 3 if r.random() < .7 else 2
        roll, u = r.uniform(0, 6.28), d.orthogonal().normalized()
        w = d.cross(u)
        for i in range(c):
            a, t = roll + 2 * math.pi * i / c + r.uniform(-.35, .35), r.uniform(.42, .85)
            grow(P[-1], (d * math.cos(t) + (u * math.cos(a) + w * math.sin(a)) * math.sin(t)).normalized(), L * r.uniform(.68, .86), R * .72 * c ** (-1 / 2.4), k - 1, (d, R * .72))
    grow(Vector((0, 0, -.2)), Vector((0, 0, 1)), height * .27, height * .036, depth)
    centre = sum((p for p, _ in tips), Vector()) / len(tips)
    quads = []
    for i in range(leaves):
        p, d = tips[i % len(tips)]
        p = p + Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, .7))) * leaf_size * .55
        n = ((p - centre).normalized() + Vector((r.uniform(-.8, .8), r.uniform(-.8, .8), r.uniform(-.2, .8)))).normalized()
        x = n.orthogonal().normalized()
        y, s, b = n.cross(x), leaf_size * r.uniform(.7, 1.2) / 2, len(V)
        V.extend((p - x * s - y * s, p + x * s - y * s, p + x * s + y * s, p - x * s + y * s))
        F.append((b, b + 1, b + 2, b + 3))
        M.append(1)
        quads.append(len(F) - 1)
    o = _mesh(f"Tree{seed}", V, F, [bark or surface("Bark", metres=.6, colour=(.13, .085, .055), wear=0, depth=.02, cracks=0), leaf or leaf_material()])
    o.data.polygons.foreach_set("material_index", M)
    uv = o.data.uv_layers.new(name="UVMap").data
    for f in quads:
        for l, c in zip(o.data.polygons[f].loop_indices, ((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[l].uv = c
    o["fractal_tree"] = True
    return o


def scatter(source, places, seed=0, scale=(.8, 1.25)):
    """Copies that share one mesh, so a forest costs the memory of one tree. places: (x, y, z) list."""
    r = random.Random(seed)
    made = []
    for p in places:
        o = _link(bpy.data.objects.new(source.name, source.data))
        o.location, o.rotation_euler = p, (r.uniform(-.04, .04), r.uniform(-.04, .04), r.uniform(0, 6.28))
        o.scale = (r.uniform(*scale),) * 3
        made.append(o)
    return made


def water(size=30, z=0.0, flow=lambda x, y: (1, 0), speed=0.5, ripple=0.12, colour=(.008, .03, .032), res=64):
    """Mirror-flat water whose ripples are carried by a flow map. flow(x, y) returns the current at a point.
    Two copies of the pattern, half a cycle apart, hide each other's restart. Path tracing gives the planar reflection."""
    v = [((i / res - .5) * size, (j / res - .5) * size, z) for j in range(res + 1) for i in range(res + 1)]
    f = [(j * (res + 1) + i, j * (res + 1) + i + 1, (j + 1) * (res + 1) + i + 1, (j + 1) * (res + 1) + i) for j in range(res) for i in range(res)]
    m, nt, b, out = _new_material("Water")
    o = _mesh("Water", v, f, [m])
    a = o.data.attributes.new("flow", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", [c for p in v for c in (*flow(p[0], p[1]), 0)])
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value, b.inputs["IOR"].default_value = (*colour, 1), .03, 1.33
    current = _add(nt, "ShaderNodeAttribute", dict(attribute_name="flow")).outputs["Vector"]
    pos = _add(nt, "ShaderNodeNewGeometry").outputs["Position"]
    fps = bpy.context.scene.render.fps
    heights, cycle = [], 3.0
    for k in (0, .5):
        t = nt.nodes.new("ShaderNodeValue")
        t.outputs[0].driver_add("default_value").driver.expression = f"(frame/{fps * cycle}+{k})%1"
        slide = _add(nt, "ShaderNodeVectorMath", dict(operation="SCALE"), Vector=current, Scale=_math(nt, "MULTIPLY", t.outputs[0], -speed * cycle)).outputs[0]
        at = _add(nt, "ShaderNodeVectorMath", dict(operation="ADD"), i0=pos, i1=slide).outputs[0]
        at = _add(nt, "ShaderNodeVectorMath", dict(operation="ADD"), i0=at, i1=(k * 34.6, 0, 0)).outputs[0]
        heights.append(_add(nt, "ShaderNodeTexNoise", Vector=at, Scale=1.6, Detail=5.0, Roughness=.55).outputs[0])
        last = t.outputs[0]
    fade = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", last, 2.0), 1.0))  # the second copy is hidden while it restarts
    h = _sock(_add(nt, "ShaderNodeMix", Factor_Float=fade, A_Float=heights[1], B_Float=heights[0]).outputs, "Result_Float")
    nt.links.new(_add(nt, "ShaderNodeBump", Strength=1.0, Distance=ripple, Height=h).outputs[0], b.inputs["Normal"])
    return o


# ---------------------------------------------------------------- effects
def smoke(at, radius=1.2, height=5, density=3.0, colour=.3, fire=0.0, rise=0.7):
    """A column of true volumetric smoke. fire above 0 makes the foot of it burn."""
    m, nt, b, out = _new_material("Smoke")
    nt.nodes.remove(b)
    bpy.ops.mesh.primitive_cube_add(size=1, location=Vector(at) + Vector((0, 0, height / 2)))
    o = bpy.context.object
    o.name, o.scale = "Smoke", (radius * 5, radius * 5, height)
    o.data.materials.append(m)
    p = _add(nt, "ShaderNodeVectorMath", dict(operation="SUBTRACT"), i0=_add(nt, "ShaderNodeNewGeometry").outputs["Position"], i1=tuple(at)).outputs[0]
    x = _add(nt, "ShaderNodeSeparateXYZ", Vector=p)
    up = _math(nt, "DIVIDE", x.outputs["Z"], height)
    t = nt.nodes.new("ShaderNodeValue")
    t.outputs[0].driver_add("default_value").driver.expression = f"-frame/{bpy.context.scene.render.fps}*{rise}"
    moved = _add(nt, "ShaderNodeVectorMath", dict(operation="ADD"), i0=p, i1=_add(nt, "ShaderNodeCombineXYZ", Z=t.outputs[0]).outputs[0]).outputs[0]
    n = _add(nt, "ShaderNodeTexNoise", Vector=moved, Scale=1.1 / radius, Detail=7.0, Roughness=.62, Distortion=.4)
    sway = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _add(nt, "ShaderNodeSeparateColor", Color=n.outputs[1]).outputs[0], .5), _math(nt, "MULTIPLY", up, radius * 2.4))
    r = _add(nt, "ShaderNodeVectorMath", dict(operation="LENGTH"), i0=_add(nt, "ShaderNodeCombineXYZ", X=_math(nt, "ADD", x.outputs["X"], sway), Y=x.outputs["Y"]).outputs[0]).outputs["Value"]
    width = _math(nt, "MULTIPLY_ADD", up, radius * 1.3, c=radius * .45)
    shape = _math(nt, "SUBTRACT", _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", r, width)), _math(nt, "MULTIPLY_ADD", n.outputs[0], -1.9, c=.95), clamp=True)
    fade = _math(nt, "SUBTRACT", 1.0, _math(nt, "POWER", _math(nt, "MAXIMUM", up, 0.0), 2.0), clamp=True)
    d = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", shape, fade), density * 3)
    vol = _add(nt, "ShaderNodeVolumePrincipled", Color=(colour, colour, colour, 1), Density=d, Anisotropy=.3)
    if fire > 0:
        tip = _math(nt, "MULTIPLY_ADD", _math(nt, "DIVIDE", r, width), .9, c=_math(nt, "MULTIPLY", up, 3.2))  # hottest in the middle, so the flame comes to a point
        heat = _math(nt, "MULTIPLY", shape, _math(nt, "SUBTRACT", 1.0, tip, clamp=True))
        nt.links.new(_math(nt, "MULTIPLY", heat, fire * 30), vol.inputs["Emission Strength"])
        nt.links.new(_mix(nt, _math(nt, "MULTIPLY", heat, 2.5, clamp=True), (1, .08, .01), (1, .55, .18)), vol.inputs["Emission Color"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return o


def sparks(at, count=120, spread=.6, rise=3.0, life=2.0, size=.012, material=None):
    """Instanced particles by geometry nodes: embers that climb, drift and shrink for ever. One mesh, any number of copies."""
    o = _mesh("Sparks", [(0, 0, 0)], [], [material or glow("Ember")])
    o.location = at
    g = bpy.data.node_groups.new("Sparks", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    rnd = lambda lo, hi, seed: _sock(_add(g, "FunctionNodeRandomValue", dict(data_type="FLOAT"), Min_001=lo, Max_001=hi, Seed=seed).outputs, "Value_001") if any(s.identifier == "Min_001" for s in g.nodes.new("FunctionNodeRandomValue").inputs) else _add(g, "FunctionNodeRandomValue", dict(data_type="FLOAT"), Min=lo, Max=hi, Seed=seed).outputs[0]
    sec = g.nodes.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    age = _math(g, "FRACT", _math(g, "ADD", _math(g, "DIVIDE", sec, life), rnd(0.0, 1.0, 1)))
    wander = lambda s: _math(g, "ADD", rnd(-spread, spread, s), _math(g, "MULTIPLY", _math(g, "SINE", _math(g, "MULTIPLY_ADD", age, 9.0, c=rnd(0.0, 6.28, s + 5))), .18))
    pos = _add(g, "ShaderNodeCombineXYZ", X=wander(2), Y=wander(3), Z=_math(g, "MULTIPLY", _math(g, "POWER", age, .8), rnd(rise * .4, rise, 4)))
    pts = _add(g, "GeometryNodePoints", Count=count, Position=pos.outputs[0])
    grain = _add(g, "GeometryNodeSetMaterial", Geometry=_add(g, "GeometryNodeMeshIcoSphere", Radius=size, Subdivisions=1).outputs[0], Material=o.data.materials[0])
    inst = _add(g, "GeometryNodeInstanceOnPoints", Points=pts.outputs[0], Instance=grain.outputs[0], Scale=_math(g, "SUBTRACT", 1.0, age))
    g.links.new(inst.outputs[0], g.nodes.new("NodeGroupOutput").inputs[0])
    for n in [n for n in g.nodes if n.bl_idname == "FunctionNodeRandomValue" and not any(s.is_linked for s in n.outputs)]:
        g.nodes.remove(n)
    o.modifiers.new("Sparks", "NODES").node_group = g
    return o


def tracks(points, ground, width=.28, gauge=1.5, colour=(.03, .022, .015), strength=.85, lift=.04):
    """Skid or wheel marks: two alpha-masked strips laid on the ground along points [(x, y), ...], broken up by tread and noise.
    lift must clear half the ground's displacement depth, or the marks sink into it."""
    m, nt, b, out = _new_material("Tracks")
    uv = _add(nt, "ShaderNodeTexCoord").outputs["UV"]
    x = _add(nt, "ShaderNodeSeparateXYZ", Vector=uv)
    tread = _add(nt, "ShaderNodeTexWave", dict(bands_direction="DIAGONAL"), Vector=_add(nt, "ShaderNodeMapping", Vector=uv, Scale=(1, 3, 1)).outputs[0], Scale=2.0, Distortion=1.0).outputs[1]
    rag = _add(nt, "ShaderNodeTexNoise", Vector=_add(nt, "ShaderNodeNewGeometry").outputs["Position"], Scale=5.0, Detail=6.0).outputs[0]
    side = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", .5, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", x.outputs["X"], .5))), 6.0, clamp=True)
    a = _math(nt, "MULTIPLY", side, _math(nt, "MULTIPLY", _math(nt, "MULTIPLY_ADD", tread, .5, c=.5), _add(nt, "ShaderNodeMapRange", Value=rag, From_Min=.35, From_Max=.6).outputs[0]))
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*colour, 1), .9
    nt.links.new(_math(nt, "MULTIPLY", a, strength), b.inputs["Alpha"])
    m["decal"] = True
    bpy.context.view_layer.update()
    dep = bpy.context.evaluated_depsgraph_get()
    g, inv = ground.evaluated_get(dep), ground.matrix_world.inverted()
    V, F, U = [], [], []
    for off in (-gauge / 2, gauge / 2):
        base, run = len(V), 0.0
        for i, p in enumerate(points):
            q0, q1 = Vector(points[max(i - 1, 0)]), Vector(points[min(i + 1, len(points) - 1)])
            n = Vector((-(q1 - q0).y, (q1 - q0).x)).normalized()
            run += (Vector(p) - Vector(points[i - 1])).length if i else 0
            for s in (-.5, .5):
                c = Vector(p) + n * (off + s * width)
                hit, at, *_ = g.ray_cast(inv @ Vector((c.x, c.y, 500)), inv.to_3x3() @ Vector((0, 0, -1)))
                V.append((c.x, c.y, (ground.matrix_world @ at).z + lift if hit else lift))
                U.append((s + .5, run))
        F += [(base + 2 * i, base + 2 * i + 1, base + 2 * i + 3, base + 2 * i + 2) for i in range(len(points) - 1)]
    o = _mesh("Tracks", V, F, [m])
    layer = o.data.uv_layers.new(name="UVMap").data
    for l in o.data.loops:
        layer[l.index].uv = U[l.vertex_index]
    return o


# ---------------------------------------------------------------- proof
def audit():
    """Prints which of the techniques the scene really uses. A missing one is a decision to explain, not a detail to skip."""
    sc = bpy.context.scene
    objs = [o for o in bpy.data.objects if o.name in sc.objects and not o.hide_render]
    mats = {s.material for o in objs for s in o.material_slots if s.material}
    kinds = {n.bl_idname for m in mats if m.node_tree for n in m.node_tree.nodes}
    comp = getattr(sc, "compositing_node_group", None) or getattr(sc, "node_tree", None)
    cn = {n.bl_idname for n in comp.nodes} if comp else set()
    wn = [n for n in sc.world.node_tree.nodes] if sc.world and sc.world.node_tree else []
    lamps = [o.data for o in objs if o.type == "LIGHT"]
    meshes = [o.data for o in objs if o.type == "MESH"]
    cyc = sc.render.engine == "CYCLES"
    volumes = [m for m in mats if m.node_tree and any(l.to_socket.name == "Volume" for l in m.node_tree.links)]
    scanned = [m for m in mats if m.node_tree and any(n.bl_idname == "ShaderNodeTexImage" and n.image for n in m.node_tree.nodes)]
    dep = bpy.context.evaluated_depsgraph_get()
    tris = sum(len(p.vertices) - 2 for o in objs if o.type == "MESH" for p in o.data.polygons)
    got = {
        "displacement mapping": any(any(l.to_socket.name == "Displacement" for l in m.node_tree.links) for m in mats if m.node_tree),
        "fractal trees": any(o.get("fractal_tree") or o.data.name.startswith("Tree") for o in objs if o.type == "MESH"),
        "alpha masking": any(m.get("alpha_masked") for m in mats) or "ShaderNodeBsdfTransparent" in kinds,
        "procedural textures": bool(kinds & {"ShaderNodeTexNoise", "ShaderNodeTexVoronoi"}),
        "soft shadows": any(getattr(l, "angle", 0) > .003 or getattr(l, "shadow_soft_size", 0) > .02 for l in lamps),
        "ambient occlusion": cyc or "ShaderNodeAmbientOcclusion" in kinds,
        "planar reflection": any(m.name.startswith("Water") for m in mats) or any(n.inputs["Roughness"].default_value < .1 and not n.inputs["Roughness"].is_linked for m in mats if m.node_tree for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"),
        "flow map": any("flow" in me.attributes for me in meshes),
        "particle system": any(o.particle_systems or any(x.type == "NODES" for x in o.modifiers) for o in objs),
        "volumetric lighting": any(m.name.startswith("Air") for m in volumes) or any(l.to_socket.name == "Volume" for l in (sc.world.node_tree.links if wn else [])),
        "emissive + bloom": "CompositorNodeGlare" in cn and any(n.inputs["Emission Strength"].default_value > 1 or n.inputs["Emission Strength"].is_linked for m in mats if m.node_tree for n in m.node_tree.nodes if n.bl_idname in ("ShaderNodeBsdfPrincipled", "ShaderNodeVolumePrincipled")),
        "photogrammetry": bool(scanned),
        "high-poly models": tris > 100000 or any(x.type in ("SUBSURF", "MULTIRES") for o in objs for x in o.modifiers),
        "ridged noise": any(o.name.startswith("Terrain") for o in objs),
        "HDRI lighting": any(n.bl_idname == "ShaderNodeTexEnvironment" and n.image for n in wn),
        "shadow maps": any(l.type in ("SUN", "SPOT", "AREA", "POINT") and l.use_shadow for l in lamps),
        "edge wear": "ShaderNodeBevel" in kinds,
        "volumetric smoke": any(m.name.startswith("Smoke") for m in volumes),
        "skid decals": any(m.get("decal") for m in mats),
        "instanced particles": sum(1 for i in dep.object_instances if i.is_instance) > 20,
        "motion blur + grade": sc.render.use_motion_blur and "CompositorNodeColorBalance" in cn,
    }
    for k, v in got.items():
        print(("USED     " if v else "MISSING  ") + k)
    print(f"{sum(got.values())} of {len(got)} techniques, {tris} triangles before subdivision, {len(objs)} objects")
    return got


def demo(out, hdri=None, scan=None, samples=48, size=(1280, 720)):
    """A small ruined courtyard by a stream that uses every technique."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    stage(hdri, samples=samples, size=size, fog=.005, exposure=.3)
    earth = surface("Earth", scan, metres=2.4, colour=(.2, .15, .1), wear=0, depth=.05, cracks=0)
    stone = surface("Stone", None, metres=1.6, colour=(.45, .4, .33), wear=.9)
    land = terrain(material=surface("Mountain", None, metres=7, colour=(.2, .165, .13), wear=0, depth=.35, cracks=0), flat=17, height=24)
    land.location.z = -1.2  # below the stream bed
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=60, size=40, location=(0, 0, .16))
    yard = bpy.context.object
    for v in yard.data.vertices:  # the stream bed
        v.co.z -= 1.1 * math.exp(-((v.co.x - 4.5 - math.sin(v.co.y * .35) * 1.2) / 1.3) ** 2)
    dress(yard, earth, bevel=0)
    water(60, -.12, flow=lambda x, y: Vector((math.cos(y * .35) * .42, 1)).normalized(), speed=.8, ripple=.05)
    r = random.Random(3)
    for i, h in enumerate((3.4, 3.4, 1.5, 3.4)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(-3.6 + i * 1.9, 4.2, h / 2 + .15))
        o = bpy.context.object
        o.scale, o.rotation_euler = (.62, .62, h), (0, 0, r.uniform(-.06, .06))
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        dress(o, stone, .03)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-2.65, 4.2, 3.75))
    o = bpy.context.object
    o.scale = (2.9, .8, .42)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    dress(o, stone, .03)
    t = tree(2, 6.5)
    t.location = (-7.5, 7, 0)
    scatter(t, [(7.4, 8.5, 0), (-10, 2.5, 0), (9.5, 4, 0), (-3, 12, 0), (2.5, 13, 0)], 4)
    tracks([(-2.6 + math.sin(k * .2) * 1.1, -9 + k * .5) for k in range(24)], yard)
    smoke((.2, 2.2, .1), .6, 6.5, fire=1.0)
    sparks((.2, 2.2, .4))
    aim((-1.2, -8.5, 2.1), (-.2, 3.2, 1.7), 30, 5.6)
    sc = bpy.context.scene
    sc.frame_set(30)
    bpy.context.view_layer.update()
    got = audit()
    sc.render.filepath = os.path.abspath(out)
    bpy.ops.render.render(write_still=True)
    return got


if __name__ == "__main__" and "--" in sys.argv:
    a = sys.argv[sys.argv.index("--") + 1:]
    if a[:1] == ["demo"]:
        g = demo(a[1], *(x if x != "-" else None for x in a[2:4]))
        missing = [k for k, v in g.items() if not v and k not in ("photogrammetry", "HDRI lighting")]
        assert not missing, missing
        print("DEMO OK")
