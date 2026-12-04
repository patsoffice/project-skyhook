"""Render saucer flat plus banked sprite frames.

Run from Blender with the saucer scene open:
    blender models/saucer.blend --background --python render_saucer_banks.py

Output goes to //../renders (repo-root renders/).
Leaves camera, lighting, materials, and model unchanged.
Only render settings and Saucer rotation change.
"""

import math
import os

import bpy
from mathutils import Quaternion

LEVELS = [
    ("l1", 3.0),
    ("l2", 6.0),
    ("l3", 9.0),
    ("l4", 12.0),
    ("l5", 15.0),
]
HEADINGS = range(0, 360, 20)


def configure() -> str:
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
    outdir = bpy.path.abspath("//../renders")
    os.makedirs(outdir, exist_ok=True)
    return outdir


def set_bank(saucer: bpy.types.Object, heading_deg: float, bank_deg: float) -> None:
    q_yaw = Quaternion((0.0, 0.0, 1.0), math.radians(float(heading_deg)))
    q_bank = Quaternion((0.0, 1.0, 0.0), math.radians(float(bank_deg)))
    saucer.rotation_quaternion = q_yaw @ q_bank
    bpy.context.view_layer.update()


def main() -> None:
    scene = bpy.context.scene
    outdir = configure()
    saucer = bpy.data.objects["Saucer"]
    saucer.rotation_mode = "QUATERNION"

    saucer.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    scene.render.filepath = os.path.join(outdir, "saucer_flat.png")
    bpy.ops.render.render(write_still=True)

    for name, bank_deg in LEVELS:
        for heading in HEADINGS:
            set_bank(saucer, heading, bank_deg)
            scene.render.filepath = os.path.join(
                outdir, "saucer_bank_%s_%03d.png" % (name, heading)
            )
            bpy.ops.render.render(write_still=True)

    saucer.rotation_mode = "AXIS_ANGLE"
    saucer.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)


if __name__ == "__main__":
    main()
