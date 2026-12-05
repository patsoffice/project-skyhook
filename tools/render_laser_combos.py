#!/usr/bin/env python3
"""Bake laser combo renders: every ship pose x every laser direction.

Usage headless (needs a GPU-backed Blender; the sandbox here aborts
without a Metal device, so this normally runs in the live session):

    blender models/saucer.blend --background --python tools/render_laser_combos.py -- 0 90

with START END pose indices (0 = flat ship, 1-90 = bank levels L1-L5 x
18 headings). Filenames: renders/laser_cPPP_DDD.png.

Live-session use (import, then batch to keep calls short):

    import sys; sys.path.insert(0, "tools")
    import render_laser_combos as C
    C.setup_combo()
    C.render_combos([(pose, lvl, sdir, d), ...])   # lvl 0 = flat
    C.restore()

The ring angle keeps the mount on the requested screen direction: ring
rotZ = WORLD_FOR_SCREEN[d] - ship_yaw, same table the saucer bake uses.
hide_render is left exactly as found (laser hidden, everything else
shown); the saucer rotation is restored to identity.
"""

import math
import os
import sys

import bpy
from mathutils import Quaternion

OUTDIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "renders")
BANK_DEG = {1: 3.0, 2: 6.0, 3: 9.0, 4: 12.0, 5: 15.0}
HEADINGS = range(0, 360, 20)
WORLD_FOR_SCREEN = {
    0: 135.000, 20: 125.755, 40: 114.431, 60: 97.239,
    80: 66.518, 100: 23.482, 120: 352.761, 140: 335.569,
    160: 324.245, 180: 315.000, 200: 305.755, 220: 294.431,
    240: 277.239, 260: 246.518, 280: 203.482, 300: 172.761,
    320: 155.569, 340: 144.245,
}


def setup_combo():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 256
    scene.render.resolution_y = 256
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = False
    scene.display.shading.show_object_outline = False
    scene.display.shading.show_specular_highlight = False
    os.makedirs(OUTDIR, exist_ok=True)
    saucer = bpy.data.objects["Saucer"]
    ring = bpy.data.objects["SaucerRing"]
    for child in saucer.children_recursive:
        if child.type != "MESH":
            continue
        child.hide_render = False
    saucer.rotation_mode = "QUATERNION"
    ring.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    return "combo setup ok"


def render_combos(jobs):
    """jobs: iterable of (pose, lvl, sdir, dir). lvl 0 = flat, sdir None."""
    scene = bpy.context.scene
    saucer = bpy.data.objects["Saucer"]
    ring = bpy.data.objects["SaucerRing"]
    done = []
    for pose, lvl, sdir, d in jobs:
        if pose == 0:
            saucer.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            shipyaw = 0.0
        else:
            q_yaw = Quaternion((0.0, 0.0, 1.0),
                               math.radians(WORLD_FOR_SCREEN[sdir]))
            q_bank = Quaternion((0.0, 1.0, 0.0), math.radians(BANK_DEG[lvl]))
            saucer.rotation_quaternion = q_yaw @ q_bank
            shipyaw = WORLD_FOR_SCREEN[sdir]
        ring.rotation_euler = (0.0, 0.0,
                             math.radians(WORLD_FOR_SCREEN[d] - shipyaw))
        bpy.context.view_layer.update()
        fn = "laser_c%03d_%03d.png" % (pose, d)
        scene.render.filepath = os.path.join(OUTDIR, fn)
        bpy.ops.render.render(write_still=True)
        done.append(fn)
    return done


def restore():
    saucer = bpy.data.objects["Saucer"]
    ring = bpy.data.objects["SaucerRing"]
    for child in saucer.children_recursive:
        if child.type != "MESH":
            continue
        child.hide_render = child.name in ("Laser", "LaserTip")
    saucer.rotation_mode = "AXIS_ANGLE"
    saucer.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
    saucer.rotation_euler = (0.0, 0.0, 0.0)
    ring.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    return "restored"


def main():
    args = sys.argv
    if "--" in args:
        args = args[args.index("--") + 1:]
    else:
        args = []
    start = int(args[0]) if len(args) > 0 else 0
    end = int(args[1]) if len(args) > 1 else 90
    print(setup_combo())
    jobs = []
    for pose in range(start, end + 1):
        if pose == 0:
            lvl, sdir = 0, None
        else:
            lvl = (pose - 1) // 18 + 1
            sdir = ((pose - 1) % 18) * 20
        for d in HEADINGS:
            jobs.append((pose, lvl, sdir, d))
    done = render_combos(jobs)
    print("rendered", len(done), "files")
    print(restore())


if __name__ == "__main__":
    main()
