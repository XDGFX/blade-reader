# Renders the board for the README: the parts face as a city at night, lit from behind through
# haze. Reads what render/export.ts writes; `bun run render` runs both. Needs Blender 4.2 or
# later on the PATH. Run in board/:
#   blender -b -P render/render.py -- [--shot hero|top] [--preview] [--samples 384] [--out path]
# The camera flags take x,y,z in metres; pass a negative one as --target=-0.02,0,0.

import argparse
import json
import math
import random
import sys

import bpy
from mathutils import Vector

args = argparse.ArgumentParser()
args.add_argument("--shot", default="hero")
args.add_argument("--samples", type=int, default=384)
args.add_argument("--width", type=int, default=2560)
args.add_argument("--out", default="../docs/assets/render.jpg")
args.add_argument("--preview", action="store_true", help="no haze, few samples")
# Overrides for framing the hero shot, as x,y,z in metres.
vec = lambda s: tuple(float(v) for v in s.split(","))
args.add_argument("--cam", type=vec, default=(0.19, 0.10, 0.05))
args.add_argument("--target", type=vec, default=(-0.02, -0.005, 0.0))
args.add_argument("--focus", type=vec, default=(0.052, 0.0, 0.006))
args.add_argument("--lens", type=float, default=60)
args.add_argument("--fstop", type=float, default=11.0)
args.add_argument("--light", type=float, default=1.0, help="scales every light")
args.add_argument("--haze", type=float, default=0.4, help="haze density, per metre")
args.add_argument("--glow", type=float, default=0.03, help="the traces under the mask")
args.add_argument("--exposure", type=float, default=0.0)
args.add_argument("--city", type=int, default=500, help="lights beyond the board")
args, _ = args.parse_known_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])

MM = 0.001  # the GLB is in mm; the scene is in metres, so depth of field and haze are physical
TOP = 0.8  # the parts face, in the GLB's mm

# Amber behind, teal at the side: the two lights of the city.
AMBER = (1.0, 0.42, 0.12)
TEAL = (0.12, 0.75, 1.0)
GLOW = (0.1, 0.55, 1.0)  # the traces under the mask
TIN = (0.80, 0.80, 0.82)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, colour, metallic=0.0, roughness=0.5, coat=0.0, emission=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Coat Weight"].default_value = coat
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


# --- The board -------------------------------------------------------------------------------

bpy.ops.import_scene.gltf(filepath="render/out/board.glb")
imported = [o for o in scene.objects]
root = bpy.data.objects.new("board", None)
scene.collection.objects.link(root)
for o in imported:
    if o.parent is None:
        o.parent = root


def board_material(old):
    """The board's faces: the ID texture's channels pick mask, tin, masked copper or silk."""
    tex = next(n for n in old.node_tree.nodes if n.type == "TEX_IMAGE")
    m = bpy.data.materials.new(old.name + "_lit")
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    out = nodes["Material Output"]
    nodes.remove(nodes["Principled BSDF"])

    t = nodes.new("ShaderNodeTexImage")
    t.image = tex.image
    t.interpolation = "Cubic"
    t.image.colorspace_settings.name = "Non-Color"
    uv = next((n for n in old.node_tree.nodes if n.type == "UVMAP"), None)
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(t.outputs["Color"], sep.inputs["Color"])

    mask = nodes.new("ShaderNodeBsdfPrincipled")
    mask.inputs["Base Color"].default_value = (0.008, 0.009, 0.011, 1)
    mask.inputs["Roughness"].default_value = 0.32
    mask.inputs["Coat Weight"].default_value = 0.6
    mask.inputs["Coat Roughness"].default_value = 0.08

    under = nodes.new("ShaderNodeBsdfPrincipled")  # copper under black mask: a darker sheen
    under.inputs["Base Color"].default_value = (0.02, 0.022, 0.026, 1)
    under.inputs["Roughness"].default_value = 0.22
    under.inputs["Coat Weight"].default_value = 0.6
    under.inputs["Coat Roughness"].default_value = 0.05
    under.inputs["Emission Color"].default_value = (*GLOW, 1)
    under.inputs["Emission Strength"].default_value = args.glow

    tin = nodes.new("ShaderNodeBsdfPrincipled")
    tin.inputs["Base Color"].default_value = (*TIN, 1)
    tin.inputs["Metallic"].default_value = 1.0
    tin.inputs["Roughness"].default_value = 0.28

    silk = nodes.new("ShaderNodeBsdfPrincipled")
    silk.inputs["Base Color"].default_value = (0.85, 0.86, 0.88, 1)
    silk.inputs["Roughness"].default_value = 0.7

    def mix(a, b, fac):
        n = nodes.new("ShaderNodeMixShader")
        links.new(fac, n.inputs[0])
        links.new(a.outputs[0], n.inputs[1])
        links.new(b.outputs[0], n.inputs[2])
        return n

    s1 = mix(mask, under, sep.outputs["Blue"])
    s2 = mix(s1, tin, sep.outputs["Red"])
    s3 = mix(s2, silk, sep.outputs["Green"])
    links.new(s3.outputs[0], out.inputs["Surface"])
    return m


EPOXY = material("epoxy", (0.012, 0.012, 0.014), roughness=0.38)
METAL = material("metal", TIN, metallic=1.0, roughness=0.22)
SHIELD = material("shield", (0.72, 0.73, 0.75), metallic=1.0, roughness=0.35)
FR4 = material("edge", (0.03, 0.03, 0.03), roughness=0.6)


def restyle(old):
    """A part model's material, by its colour: dark is epoxy, light is metal."""
    b = old.node_tree.nodes.get("Principled BSDF") if old.use_nodes else None
    if b is None:
        return EPOXY
    if b.inputs["Base Color"].is_linked:
        return board_material(old)
    r, g, bl, _ = b.inputs["Base Color"].default_value
    lum = 0.3 * r + 0.6 * g + 0.1 * bl
    if r > 0.7 and bl < 0.3:  # gold: plating, kept warm
        return material(old.name + "_gold", (r, g * 0.95, bl), metallic=1.0, roughness=0.25)
    if lum > 0.6:
        return METAL
    if lum > 0.35:
        return material(old.name + "_mid", (r * 0.6, g * 0.6, bl * 0.6), metallic=0.6, roughness=0.35)
    return EPOXY


seen = {}
for o in imported:
    if o.type != "MESH":
        continue
    for slot in o.material_slots:
        if slot.material is None:
            slot.material = EPOXY
            continue
        if slot.material.name not in seen:
            seen[slot.material.name] = restyle(slot.material)
        slot.material = seen[slot.material.name]
    if not any(s.material and s.material.name.endswith("_lit") for s in o.material_slots):
        if o.name.startswith("U1") and o.dimensions.x > 12:
            o.material_slots[0].material = SHIELD

# --- The parts the GLB has no model for ------------------------------------------------------

RESISTOR = material("resistor", (0.015, 0.015, 0.017), roughness=0.45)
CERAMIC = material("ceramic", (0.32, 0.22, 0.13), roughness=0.4)
LED = material("led", (1.0, 0.3, 0.1), roughness=0.1, emission=(1.0, 0.25, 0.06), strength=40.0)


def box(name, x0, x1, y0, y1, z0, z1, mat):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    o.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    bevel = o.modifiers.new("bevel", "BEVEL")
    bevel.width = min(x1 - x0, y1 - y0, z1 - z0) * 0.12
    bevel.segments = 2
    o.data.materials.append(mat)
    o.parent = root
    return o


def draw(part):
    # Circuit coordinates to the GLB's: turned half round about the board's centre.
    b = part["box"]
    x0, x1, y0, y1 = -b["x1"], -b["x0"], -b["y1"], -b["y0"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    along_x = (x1 - x0) >= (y1 - y0)
    span = max(x1 - x0, y1 - y0)
    kind = part["kind"]

    if kind == "simple_transistor":  # SOT-23: the leads run across the long side
        pad = part["pads"][0]
        rows_x = pad["w"] > pad["h"]
        l, w, h = 2.9, 1.3, 1.0
        bx, by = (w, l) if rows_x else (l, w)
        box(part["name"], cx - bx / 2, cx + bx / 2, cy - by / 2, cy + by / 2, TOP + 0.08, TOP + h, EPOXY)
        for p in part["pads"]:
            px, py = -p["x"], -p["y"]
            if rows_x:
                box(part["name"] + "_lead", min(px, cx), max(px, cx), py - 0.2, py + 0.2, TOP, TOP + 0.12, METAL)
            else:
                box(part["name"] + "_lead", px - 0.2, px + 0.2, min(py, cy), max(py, cy), TOP, TOP + 0.12, METAL)
        return

    # Two-terminal chips, sized by their land pattern.
    if span < 2.0:
        l, w, h = 1.0, 0.5, 0.35  # 0402
    elif kind == "simple_capacitor":
        l, w, h = 1.6, 0.8, 0.8  # 0603
    else:
        l, w, h = 2.0, 1.25, 0.5  # 0805
    body = {"simple_capacitor": CERAMIC, "simple_led": LED}.get(kind, RESISTOR)
    cap = 0.22 * l
    if along_x:
        box(part["name"], cx - l / 2 + cap, cx + l / 2 - cap, cy - w / 2, cy + w / 2, TOP, TOP + h, body)
        for s in (-1, 1):
            e = cx + s * l / 2
            box(part["name"] + "_end", min(e, e - s * cap), max(e, e - s * cap), cy - w / 2, cy + w / 2, TOP, TOP + h, METAL)
    else:
        box(part["name"], cx - w / 2, cx + w / 2, cy - l / 2 + cap, cy + l / 2 - cap, TOP, TOP + h, body)
        for s in (-1, 1):
            e = cy + s * l / 2
            box(part["name"] + "_end", cx - w / 2, cx + w / 2, min(e, e - s * cap), max(e, e - s * cap), TOP, TOP + h, METAL)


for part in json.load(open("render/out/parts.json"))["parts"]:
    draw(part)

root.scale = (MM, MM, MM)
root.location.z = 0.004  # floating 4 mm over the floor
bpy.context.view_layer.update()

# The status LED, lit.
for name in ("LED1",):
    o = bpy.data.objects.get(name)
    if o:
        for slot in o.material_slots:
            slot.material = LED

# --- The street ------------------------------------------------------------------------------

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object
fm = bpy.data.materials.new("wet")
fm.use_nodes = True
nt = fm.node_tree
fb = nt.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value = (0.004, 0.004, 0.005, 1)
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 18
noise.inputs["Detail"].default_value = 6
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.45
ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1)  # puddle: a mirror
ramp.color_ramp.elements[1].position = 0.6
ramp.color_ramp.elements[1].color = (0.35, 0.35, 0.35, 1)  # wet tarmac
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], fb.inputs["Roughness"])
floor.data.materials.append(fm)

# --- Light -----------------------------------------------------------------------------------

world = bpy.data.worlds.new("night")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.002, 0.003, 0.005, 1)


def area(name, colour, power, loc, size, target=(0, 0, 0), spread=None):
    l = bpy.data.lights.new(name, "AREA")
    l.color = colour
    l.energy = power
    l.size = size
    if spread:
        l.spread = math.radians(spread)
    o = bpy.data.objects.new(name, l)
    o.visible_camera = False  # seen only in what it lights and in reflections
    scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


# --- Shots -----------------------------------------------------------------------------------

cam = bpy.data.cameras.new("cam")
camo = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(camo)
scene.camera = camo
cam.clip_start = 0.005


def aim(loc, target, lens, focus, fstop):
    camo.location = loc
    camo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.lens = lens
    cam.dof.use_dof = True
    cam.dof.focus_distance = (Vector(focus) - Vector(loc)).length
    cam.dof.aperture_fstop = fstop
    cam.dof.aperture_ratio = 1.4  # anamorphic: the bokeh stands in tall ovals


ASPECT = 2.39  # cinemascope
if args.shot == "top":  # for checking placement
    cam.type = "ORTHO"
    cam.ortho_scale = 0.14
    camo.location = (0.003, 0, 0.5)
    camo.rotation_euler = (0, 0, 0)
    ASPECT = 1.0
    area("top", (1, 1, 1), 4, (0, 0, 0.6), 1.0)
else:
    # Low across the gap between the arms: the near arm in focus, the far one a skyline across
    # the water, and the city's haze and lights beyond.
    aim(loc=args.cam, target=args.target, lens=args.lens, focus=args.focus, fstop=args.fstop)
    k = args.light
    area("sun", AMBER, 3 * k, (-0.05, -0.6, 0.12), 0.3, target=(0.03, 0, 0), spread=50)  # behind, low: the haze
    area("rim", TEAL, 5 * k, (0.40, 0.05, 0.06), 0.15, target=(0.03, 0.02, 0))  # the city's side
    area("key", (0.9, 0.92, 1.0), 0.9 * k, (0.0, 0.25, 0.5), 0.8, target=(0.02, 0, 0))  # soft, from above
    area("glow", (1.0, 0.2, 0.6), 0.4 * k, (-0.3, 0.2, 0.05), 0.2, target=(0, 0, 0))  # a magenta sign, off frame

    # Beyond the board, the rest of the city: haze, and lights far enough out to be bokeh.
    view = Vector(args.target) - Vector(args.cam)
    view.z = 0
    view.normalize()
    beyond = Vector(args.target) + view * 0.6
    if not args.preview:
        haze = bpy.data.materials.new("haze")
        haze.use_nodes = True
        hn = haze.node_tree
        hn.nodes.remove(hn.nodes["Principled BSDF"])
        v = hn.nodes.new("ShaderNodeVolumePrincipled")
        v.inputs["Density"].default_value = args.haze
        v.inputs["Anisotropy"].default_value = 0.5
        hn.links.new(v.outputs[0], hn.nodes["Material Output"].inputs["Volume"])
        bpy.ops.mesh.primitive_cube_add(size=1, location=(beyond.x, beyond.y, 0.15))
        fog = bpy.context.active_object
        fog.rotation_euler.z = math.atan2(view.y, view.x)
        fog.scale = (0.9, 2.0, 0.3)  # starts about 0.15 past the target
        fog.data.materials.append(haze)

    rng = random.Random(2049)
    palette = [(AMBER, 6), (TEAL, 3), ((1.0, 0.2, 0.6), 1), ((1.0, 0.9, 0.8), 2)]
    lights = {}
    side = Vector((-view.y, view.x, 0))
    for i in range(args.city):
        colour = rng.choices([c for c, _ in palette], [w for _, w in palette])[0]
        if colour not in lights:
            lights[colour] = material(f"city{len(lights)}", (0, 0, 0), emission=colour, strength=60)
        d = rng.uniform(0.25, 1.4)
        p = Vector(args.target) + view * d + side * rng.uniform(-0.5, 0.5) * d * 1.6
        p.z = 0.002 + 0.07 * d * rng.random() ** 2.5  # most near street level, a few up towers
        bpy.ops.mesh.primitive_uv_sphere_add(radius=rng.uniform(0.0003, 0.0010) * (0.6 + d), location=p, segments=8, ring_count=6)
        bpy.context.active_object.data.materials.append(lights[colour])

# --- Render ----------------------------------------------------------------------------------

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = True
scene.cycles.device = "GPU"
scene.cycles.samples = 32 if args.preview else args.samples
scene.cycles.use_denoising = True
scene.cycles.volume_step_rate = 4
scene.cycles.max_bounces = 8
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.view_settings.exposure = args.exposure
scene.render.resolution_x = args.width
scene.render.resolution_y = int(args.width / ASPECT)
scene.render.film_transparent = False
if args.out.endswith(".jpg"):
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 90
else:
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
scene.render.filepath = args.out
bpy.ops.render.render(write_still=True)
