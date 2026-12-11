# Renders the board into render/out/: `hero`, the parts face as a city at night, and `chin`,
# fitted to its fuse panel, the source of the README's graded picture. Reads what
# render/export.ts writes; `bun run render` runs both. Needs Blender 4.2 or later on the PATH.
# Run in board/:
#   blender -b -P render/render.py -- [--shot hero|chin|top] [--preview] [--samples 384] [--out path]
# The camera flags take x,y,z in metres; pass a negative one as --target=-0.02,0,0.

import argparse
import json
import math
import random
import sys

import bpy
from mathutils import Vector

args = argparse.ArgumentParser()
args.add_argument("--shot", default="hero", help="hero, chin or top")
args.add_argument("--samples", type=int, default=384)
args.add_argument("--width", type=int, default=2560)
args.add_argument("--out")
args.add_argument("--preview", action="store_true", help="no haze, few samples")
# Overrides for each shot's framing, as x,y,z in metres.
vec = lambda s: tuple(float(v) for v in s.split(","))
args.add_argument("--cam", type=vec)
args.add_argument("--target", type=vec)
args.add_argument("--focus", type=vec)
args.add_argument("--lens", type=float)
args.add_argument("--fstop", type=float)
args.add_argument("--light", type=float, default=1.0, help="scales every light")
args.add_argument("--haze", type=float, default=0.4, help="haze density, per metre")
args.add_argument("--glow", type=float, default=0.03, help="the traces under the mask")
args.add_argument("--exposure", type=float, default=0.0)
args.add_argument("--city", type=int, default=500, help="lights beyond the board")
args.add_argument("--skyline", type=float, help="how high the city's lights reach, per metre out")
args, _ = args.parse_known_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])

SHOTS = {
    # Low across the gap between the arms, as a city: the parts face up, no panel.
    "hero": dict(out="render/out/render.jpg", cam=(0.19, 0.10, 0.05), target=(-0.02, -0.005, 0.0),
                 focus=(0.052, 0.0, 0.006), lens=60, fstop=11.0, skyline=0.07),
    # Fitted to the fuse panel, seen square on from past the chin: the ring face up.
    "chin": dict(out="render/out/render-chin.jpg", cam=(0.0, -0.258, 0.112), target=(0.0, -0.026, 0.0255),
                 focus=(0.0, -0.045, 0.018), lens=70, fstop=16.0, skyline=0.3),
    "top": dict(out="render/out/top.png", cam=None, target=None, focus=None, lens=50, fstop=64.0, skyline=0),
}
for key, value in SHOTS[args.shot].items():
    if getattr(args, key) is None:
        setattr(args, key, value)
FITTED = args.shot == "chin"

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


exported = json.load(open("render/out/parts.json"))
for part in exported["parts"]:
    draw(part)

root.scale = (MM, MM, MM)
if FITTED:
    # Turned over about its long axis, ring face up, its parts face on the way pads.
    root.rotation_euler.y = math.pi
    root.location.z = (14.33 + TOP) * MM
else:
    root.location.z = 0.004  # floating 4 mm over the floor
bpy.context.view_layer.update()

# --- The fuse panel --------------------------------------------------------------------------
# A Blue Sea ST Blade 12-way, built from docs/research/fuse-panel-dimensions.md: x across from
# the centreline, y along from the positive end, z up from the mounting face, all in mm. The
# fuse slots' positions aren't in that file and are placed by eye.

PANEL_HALF, PANEL_LENGTH = 42.1, 164.4
POCKET_IN = 27.6  # the fuse holder wall, in from the side
WAYS_A = exported["waysA"]
PITCH = 13.36
# The panel's frame on the board's: a along is y = a - A_MID in the GLB's, and turning the
# board over leaves y alone.
A_MID = exported["panelOrigin"]["y"]


def prism(name, x0, x1, a0, a1, z0, z_in, z_out, mat, parent, bevel=0.3):
    """A block from x0 to x1 (|x0| inboard), its top sloping from z_in at x0 to z_out at x1."""
    mesh = bpy.data.meshes.new(name)
    y0, y1 = a0 - A_MID, a1 - A_MID
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z_in), (x1, y0, z_out), (x1, y1, z_out), (x0, y1, z_in)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh.from_pydata(v, [], f)
    mesh.update()
    if (x1 - x0) < 0:
        mesh.flip_normals()
    o = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(o)
    o.data.materials.append(mat)
    o.parent = parent
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL")
        b.width = bevel
        b.segments = 2
        b.limit_method = "ANGLE"
    return o


def cylinder(name, x, a, z0, z1, d, mat, parent, vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=d / 2, depth=z1 - z0,
                                        location=(x, a - A_MID, (z0 + z1) / 2))
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    o.parent = parent
    b = o.modifiers.new("bevel", "BEVEL")
    b.width = min(0.4, (z1 - z0) / 4)
    b.segments = 3
    bpy.ops.object.shade_smooth()
    return o


def threaded(name, x, a, z0, z1, d, pitch, mat, parent):
    """A threaded stud: a core at the minor diameter and a 60° thread swept up it."""
    minor = d - 1.08 * pitch
    cylinder(name, x, a, z0, z1, minor, mat, parent, vertices=32)
    mesh = bpy.data.meshes.new(name + "_thread")
    h = 0.42 * pitch  # the flank's half-height at the root
    mesh.from_pydata([(minor / 2 - 0.05, 0, -h), (d / 2, 0, -0.06 * pitch), (d / 2, 0, 0.06 * pitch), (minor / 2 - 0.05, 0, h)],
                     [(0, 1), (1, 2), (2, 3)], [])
    o = bpy.data.objects.new(name + "_thread", mesh)
    scene.collection.objects.link(o)
    o.location = (x, a - A_MID, z0 + pitch)
    o.data.materials.append(mat)
    o.parent = parent
    screw = o.modifiers.new("helix", "SCREW")
    screw.axis = "Z"
    screw.screw_offset = pitch
    screw.iterations = max(1, int((z1 - z0) / pitch) - 1)
    screw.steps = screw.render_steps = 48
    screw.use_smooth_shade = True
    screw.use_normal_calculate = True
    return o


def pan_screw(x, a, z, parent):
    """A #8 pan head over its lock washer, seated at z, with a Phillips recess."""
    cylinder("washer", x, a, z, z + 0.5, 8.13, ZINC, parent)
    head = z + 0.5
    cylinder("screw", x, a, head, head + 1.6, 8.18, ZINC, parent)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=4.0, segments=48, ring_count=24, location=(x, a - A_MID, head + 1.6))
    dome = bpy.context.active_object
    dome.name = "screw_dome"
    dome.scale.z = 1.3 / 4.0
    dome.data.materials.append(ZINC)
    dome.parent = parent
    bpy.ops.object.shade_smooth()
    for rot in (0, math.pi / 2):  # the cross, as a cutter the render doesn't see
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, a - A_MID, head + 2.9))
        cut = bpy.context.active_object
        cut.scale = (4.4, 0.9, 2.6)
        cut.rotation_euler.z = rot + math.radians(45)
        cut.parent = parent
        cut.hide_render = True
        cut.display_type = "WIRE"
        boolean = dome.modifiers.new("recess", "BOOLEAN")
        boolean.operation = "DIFFERENCE"
        boolean.object = cut


def cover(parent):
    """The panel's clear cover: a 2.5 mm shell, top at 38.57, its skirt clear of the yoke."""
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bottom = [f for f in bm.faces if f.normal.z < -0.5]
    bmesh.ops.delete(bm, geom=bottom, context="FACES_ONLY")
    x0, x1, a0, a1, z0, z1 = -PANEL_HALF + 0.2, PANEL_HALF - 0.2, 0.4, PANEL_LENGTH - 0.4, 20.5, 38.57
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1
        v.co.y = (a0 if v.co.y < 0 else a1) - A_MID
        v.co.z = z0 if v.co.z < 0 else z1
    mesh = bpy.data.meshes.new("cover")
    bm.to_mesh(mesh)
    o = bpy.data.objects.new("cover", mesh)
    scene.collection.objects.link(o)
    o.parent = parent
    o.data.materials.append(POLYCARBONATE)
    bevel = o.modifiers.new("round", "BEVEL")
    bevel.width = 6.0
    bevel.segments = 10
    bevel.limit_method = "ANGLE"
    shell = o.modifiers.new("shell", "SOLIDIFY")
    shell.thickness = 2.5
    shell.offset = -1
    # The notch in the positive end's skirt that the feed lug's cable comes in through.
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -6.0 - A_MID, 20.5))
    cut = bpy.context.active_object
    cut.name = "lug_notch"
    cut.scale = (16.0, 20.0, 2 * 8.0)  # 16 wide, 8 up from the skirt's edge
    bevel_cut = cut.modifiers.new("round", "BEVEL")
    bevel_cut.width = 3.0
    bevel_cut.segments = 8
    cut.parent = parent
    cut.hide_render = True
    cut.display_type = "WIRE"
    notch = o.modifiers.new("notch", "BOOLEAN")
    notch.operation = "DIFFERENCE"
    notch.object = cut
    o.modifiers.new("smooth", "WEIGHTED_NORMAL")
    for p in mesh.polygons:
        p.use_smooth = True
    return o


POLYCARBONATE = bpy.data.materials.new("polycarbonate")
POLYCARBONATE.use_nodes = True
_pc = POLYCARBONATE.node_tree.nodes["Principled BSDF"]
_pc.inputs["Base Color"].default_value = (0.92, 0.95, 1.0, 1)
_pc.inputs["Transmission Weight"].default_value = 1.0
_pc.inputs["Roughness"].default_value = 0.03
_pc.inputs["IOR"].default_value = 1.58

NYLON = material("nylon", (0.012, 0.012, 0.013), roughness=0.55)
ZINC = material("zinc", (0.62, 0.64, 0.68), metallic=1.0, roughness=0.3)
SLOT = material("slot", (0.0, 0.0, 0.0), roughness=1.0)


# Black fuses, smoky enough to show their blades, with the rating printed white on top.
FUSE_BLACK = bpy.data.materials.new("fuse")
FUSE_BLACK.use_nodes = True
_fb = FUSE_BLACK.node_tree.nodes["Principled BSDF"]
_fb.inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1)
_fb.inputs["Transmission Weight"].default_value = 0.55
_fb.inputs["Roughness"].default_value = 0.22
_fb.inputs["IOR"].default_value = 1.5
PRINT = material("print", (0.9, 0.9, 0.9), roughness=0.6)

# Which slots hold a fuse, by (row from the chin, side), and its rating: as a panel is filled,
# not as a pattern.
FUSES = {(0, -1): "15", (0, 1): "10", (1, -1): "20", (2, -1): "5", (2, 1): "7.5", (3, 1): "10"}


def fuse(x, a, rating, parent):
    """An ATO blade fuse standing in its slot."""
    top = 26.21
    prism("fuse_body", x - 9.55, x + 9.55, a - 1.9, a + 1.9, top, top + 8.0, top + 8.0, FUSE_BLACK, parent, bevel=0.6)
    prism("fuse_grip", x - 9.55, x + 9.55, a - 2.55, a + 2.55, top + 8.0, top + 11.5, top + 11.5, FUSE_BLACK, parent, bevel=0.8)
    for s in (-1, 1):  # the blades, seen through the body, and their test windows
        prism("fuse_blade", x + s * 5.4 - 3.15, x + s * 5.4 + 3.15, a - 0.32, a + 0.32, top - 0.5, top + 9.0, top + 9.0, ZINC, parent, bevel=0)
        prism("fuse_window", x + s * 5.4 - 1.2, x + s * 5.4 + 1.2, a - 0.8, a + 0.8, top + 11.0, top + 11.6, top + 11.6, ZINC, parent, bevel=0.1)
    prism("fuse_link", x - 2.4, x + 2.4, a - 0.2, a + 0.2, top + 7.5, top + 8.5, top + 8.5, ZINC, parent, bevel=0)
    text = bpy.data.curves.new("rating", "FONT")
    text.body = rating
    text.size = 3.4
    text.align_x = "CENTER"
    text.align_y = "CENTER"
    o = bpy.data.objects.new("rating", text)
    scene.collection.objects.link(o)
    o.location = (x, a - A_MID, top + 11.52)
    o.data.materials.append(PRINT)
    o.parent = parent


WIRE_RED = material("wire_red", (0.5, 0.02, 0.015), roughness=0.35, coat=0.3)
WIRE_BLACK = material("wire_black", (0.01, 0.01, 0.01), roughness=0.35, coat=0.3)
SLEEVE = material("sleeve", (0.6, 0.03, 0.02), roughness=0.25)
SLEEVE.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.35
SLEEVE_BLACK = material("sleeve_black", (0.02, 0.02, 0.02), roughness=0.3)
COPPER_TIN = material("terminal", (0.78, 0.78, 0.8), metallic=1.0, roughness=0.25)


def wire(name, x, y, z, out, mat, sleeve, parent):
    """A ring terminal on the nut at (x, y) on the ring face, its M4 bolt and split washer, and
    its wire leaving along out (a unit vector in the board's plane) and dropping to the floor."""
    ux, uy = out
    # The ring and its tongue: one flat tinned plate.
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=4.2, depth=0.8, location=(x, y, z + 0.4))
    plate = bpy.context.active_object
    plate.name = name + "_ring"
    plate.data.materials.append(COPPER_TIN)
    plate.parent = parent
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x + ux * 6.5, y + uy * 6.5, z + 0.4))
    tongue = bpy.context.active_object
    tongue.scale = (6.5, 5.2, 0.8)
    tongue.rotation_euler.z = math.atan2(uy, ux)
    tongue.data.materials.append(COPPER_TIN)
    tongue.parent = parent
    # The crimp barrel under its insulating sleeve, and the bolt through the ring.
    along = lambda d, h=0.0: (x + ux * d, y + uy * d, z + h)
    for (d0, d1, r, m) in ((8.5, 19.5, 3.0, sleeve), (6.5, 9.5, 2.3, COPPER_TIN)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=d1 - d0, location=along((d0 + d1) / 2, 3.0))
        o = bpy.context.active_object
        o.rotation_euler = (0, math.pi / 2, math.atan2(uy, ux))
        o.data.materials.append(m)
        o.parent = parent
        bpy.ops.object.shade_smooth()
    cylinder_at = lambda nm, z0, z1, d, v: _cyl(nm, x, y, z0, z1, d, v, parent)
    cylinder_at("split_washer", z + 0.8, z + 1.8, 7.6, 48)
    cylinder_at("bolt", z + 1.8, z + 4.6, 8.08, 6)  # M4 hex head, 7 across flats
    # The wire: straight out of the sleeve, then a slow fall to the floor and away.
    curve = bpy.data.curves.new(name + "_wire", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 1.9
    curve.bevel_resolution = 6
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(2)
    zf = -(14.33 + 1.6 - 1.9)  # the floor, relative to the ring face
    pts = [(19.0, 3.0), (40.0, zf * 0.55), (70.0, zf)]
    for p, (d, h) in zip(spline.bezier_points, pts):
        p.co = along(d, h)
        p.handle_left_type = p.handle_right_type = "AUTO"
    spline.bezier_points[0].handle_left_type = spline.bezier_points[0].handle_right_type = "VECTOR"
    o = bpy.data.objects.new(name + "_wire", curve)
    scene.collection.objects.link(o)
    o.data.materials.append(mat)
    o.parent = parent


def _cyl(name, x, y, z0, z1, d, vertices, parent):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=d / 2, depth=z1 - z0, location=(x, y, (z0 + z1) / 2))
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(ZINC)
    o.parent = parent
    b = o.modifiers.new("bevel", "BEVEL")
    b.width = 0.3
    b.segments = 2
    return o


if FITTED:
    panel = bpy.data.objects.new("panel", None)
    scene.collection.objects.link(panel)
    panel.scale = (MM, MM, MM)

    # The base below the pockets, and the fuse holder above it.
    prism("base", -PANEL_HALF, PANEL_HALF, 0, PANEL_LENGTH, 0, 12.6, 12.6, NYLON, panel, bevel=2.0)
    prism("holder", -POCKET_IN, POCKET_IN, 20.2, 144.5, 12.0, 26.21, 26.21, NYLON, panel, bevel=0.8)

    for s in (-1, 1):
        inner, outer = s * POCKET_IN, s * (PANEL_HALF - 0.3)
        # A barrier either side of every way, sloping down towards the side.
        for edge in [WAYS_A[0] - PITCH / 2] + [w + PITCH / 2 for w in WAYS_A]:
            prism("barrier", inner, outer, edge - 1.125, edge + 1.125, 12.0, 22.9, 18.7, NYLON, panel)
        # The walls round the negative bus pocket.
        prism("wall", inner, outer, 101.3, 108.2, 12.0, 21.0, 19.4, NYLON, panel)
        prism("wall", inner, outer, 141.2, 144.5, 12.0, 21.0, 19.4, NYLON, panel)
        for w in WAYS_A:
            prism("pad", inner, s * (PANEL_HALF - 3.2), w - 5.55, w + 5.55, 12.0, 14.33, 14.33, METAL, panel, bevel=0.2)
            x = s * (PANEL_HALF - 8.52)
            # The way screw, over its lock washer on the board's washer ring.
            pan_screw(x, w, 14.33 + 1.6, panel)
        for a in (113.54, 124.62, 135.69):
            x = s * (PANEL_HALF - 8.45)
            prism("bus", inner, s * (PANEL_HALF - 3.2), a - 4.5, a + 4.5, 12.0, 14.32, 14.32, METAL, panel, bevel=0.2)
            pan_screw(x, a, 14.32, panel)

        # Fuse slots down each side of the bus.
        for row, w in enumerate(WAYS_A):
            x = s * 14.0
            if (row, s) in FUSES:
                fuse(x, w, FUSES[(row, s)], panel)
            else:
                prism("slot", x - 9.8, x + 9.8, w - 2.8, w + 2.8, 25.9, 26.26, 26.26, SLOT, panel, bevel=0)

    # A circuit's ring on every output nut, and the ground wire off the chin's nut. Turning the
    # board over puts a nut at circuit (x, y) at (x, -y) here.
    ring_face = 14.33 + 1.6
    for n in exported["nuts"]:
        x, y = n["x"], -n["y"]
        if n["name"] == "N13":
            wire("ground", x, y, ring_face, (1.0, 0.0), WIRE_BLACK, SLEEVE_BLACK, panel)
        else:
            wire(n["name"], x, y, ring_face, (math.copysign(1.0, x), 0.0), WIRE_RED, SLEEVE, panel)

    # The studs: + past the chin's end of the fuse holder, − at the far end.
    for a, d in ((11.33, 4.83), (153.0, 4.8)):
        cylinder("boss", 0, a, 12.0, 14.33, 18.0, NYLON, panel)
        threaded("stud", 0, a, 14.33, 26.2, d, 25.4 / 32, ZINC, panel)  # #10-32
        cylinder("nut", 0, a, 14.33, 17.23, 9.14, ZINC, panel, vertices=6)  # seated: the feed lug is left out

    cover(panel)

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


def area(name, colour, power, loc, size, target=(0, 0, 0), spread=None, height=None):
    l = bpy.data.lights.new(name, "AREA")
    l.color = colour
    l.energy = power
    l.size = size
    if height:  # a strip: size wide, height tall
        l.shape = "RECTANGLE"
        l.size_y = height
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
elif FITTED:
    # Square on, lit symmetrically: amber behind the panel, teal down both sides.
    aim(loc=args.cam, target=args.target, lens=args.lens, focus=args.focus, fstop=args.fstop)
    k = args.light
    area("sun", AMBER, 3 * k, (0.0, 0.6, 0.006), 0.4, target=(0, 0, 0.006), spread=50, height=0.008)  # a strip below the board: it lights only what is behind the panel
    for s in (-1, 1):
        area("rim", TEAL, 3 * k, (s * 0.35, 0.05, 0.08), 0.15, target=(0, -0.02, 0.02))
    area("key", (0.9, 0.92, 1.0), 1.2 * k, (0.0, -0.25, 0.5), 0.8, target=(0, -0.03, 0.02))
else:
    # Low across the gap between the arms: the near arm in focus, the far one a skyline across
    # the water, and the city's haze and lights beyond.
    aim(loc=args.cam, target=args.target, lens=args.lens, focus=args.focus, fstop=args.fstop)
    k = args.light
    area("sun", AMBER, 3 * k, (-0.05, -0.6, 0.12), 0.3, target=(0.03, 0, 0), spread=50)  # behind, low: the haze
    area("rim", TEAL, 5 * k, (0.40, 0.05, 0.06), 0.15, target=(0.03, 0.02, 0))  # the city's side
    area("key", (0.9, 0.92, 1.0), 0.9 * k, (0.0, 0.25, 0.5), 0.8, target=(0.02, 0, 0))  # soft, from above
    area("glow", (1.0, 0.2, 0.6), 0.4 * k, (-0.3, 0.2, 0.05), 0.2, target=(0, 0, 0))  # a magenta sign, off frame
if args.shot != "top":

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
        p.z = 0.002 + args.skyline * d * rng.random() ** 2.5  # most near street level, a few up towers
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
