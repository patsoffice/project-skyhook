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
# Screen-space headings: file saucer_bank_l?_AAA banks toward screen
# direction AAA degrees clockwise from screen-up, in 20-degree steps.
HEADINGS = range(0, 360, 20)
# The IsoCam looks from world (1, -1), so a screen direction is not a
# world azimuth. set_bank yaws then banks, which banks toward the
# world azimuth of its heading argument, so each screen heading is
# rendered at the world heading below (solved off the IsoCam matrix:
# A=B=0.707107, C=-0.316228, D=+0.316228; filenames keep the screen
# angle so the rest of the pipeline is unchanged).
WORLD_FOR_SCREEN = {
    0: 135.000,
    20: 125.755,
    40: 114.431,
    60: 97.239,
    80: 66.518,
    100: 23.482,
    120: 352.761,
    140: 335.569,
    160: 324.245,
    180: 315.000,
    200: 305.755,
    220: 294.431,
    240: 277.239,
    260: 246.518,
    280: 203.482,
    300: 172.761,
    320: 155.569,
    340: 144.245,
}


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
            set_bank(saucer, WORLD_FOR_SCREEN[heading], bank_deg)
            scene.render.filepath = os.path.join(
                outdir, "saucer_bank_%s_%03d.png" % (name, heading)
            )
            bpy.ops.render.render(write_still=True)

    saucer.rotation_mode = "AXIS_ANGLE"
    saucer.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)


if __name__ == "__main__":
    main()
