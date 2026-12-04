"""Render iso tilemap panels with baked text, viewed with the same
2:1 dimetric camera as the saucer renders. Output panels carry a
9x9 text grid (2-unit glyphs) over a 20x20 plinth.

Run headless from the repo root (no .blend needed, the scene is built
procedurally so reruns are deterministic):

    blender --background --python tools/render_panels.py

Output: renders/panel_{0..3}.png, 320x320 RGBA. Each panel is a 20x20
cell plinth (real geometry, so the iso bevel shades for free) carrying
an 18x18 grid of baked capitals/digits, one panel per offset so the
four map squares differ the way the flat version did.

A monospace font is required. The script looks for DejaVu Sans Mono in
the usual places; override with SKYHOOK_FONT=/path/to/mono.ttf.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDERS = os.path.join(BASE, "renders")
RES = 320
PANEL_CELLS = 20
GRID_CELLS = 9
GLYPH_SIZE = 3.0  # starting guess; calibrate_size() adjusts to measured cap height
OFFSET = {0: 0, 1: 9, 2: 18, 3: 27}
CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

CANDIDATE_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/opt/homebrew/share/fonts/dejavu/DejaVuSansMono.ttf",
    os.path.expanduser("~/.fonts/DejaVuSansMono.ttf"),
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]

# Iso view direction shared with the saucer renders: (1, -1, 0.7071).
VIEW_DIR = Vector((1.0, -1.0, 0.7071)).normalized()


def find_mono_font():
    override = os.environ.get("SKYHOOK_FONT")
    if override:
        if not os.path.isfile(override):
            raise SystemExit(f"SKYHOOK_FONT not found: {override}")
        return override
    for path in CANDIDATE_FONTS:
        if os.path.isfile(path):
            return path
    raise SystemExit(
        "no monospace font found; install DejaVu Sans Mono or set SKYHOOK_FONT"
    )


def make_material(name, rgba):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = False
    mat.diffuse_color = rgba
    return mat


def build_scene(font_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = RES
    scene.render.resolution_y = RES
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

    distance = 40.0
    cam_pos = VIEW_DIR * distance
    cam_data = bpy.data.cameras.new("IsoCam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 28.0
    cam = bpy.data.objects.new("IsoCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = cam_pos
    track = cam.constraints.new(type="TRACK_TO")
    track.target = bpy.data.objects.new("IsoTarget", None)
    scene.collection.objects.link(track.target)
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = cam

    sun = bpy.data.objects.new("KeySun", bpy.data.lights.new("KeySun", "SUN"))
    sun.data.energy = 1.0
    sun.location = (5.0, -3.0, 8.0)
    scene.collection.objects.link(sun)

    mat_top = make_material("PanelTop", (0.69, 0.69, 0.69, 1.0))
    mat_side = make_material("PanelSide", (0.35, 0.35, 0.35, 1.0))
    mat_text = make_material("PanelText", (0.10, 0.10, 0.10, 1.0))

    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, -0.5))
    plinth = bpy.context.active_object
    plinth.name = "Plinth"
    plinth.scale = (PANEL_CELLS / 2.0, PANEL_CELLS / 2.0, 0.5)
    bpy.ops.object.transform_apply(scale=True)
    plinth.data.materials.append(mat_top)
    plinth.data.materials.append(mat_side)
    for poly in plinth.data.polygons:
        poly.material_index = 0 if poly.normal.z > 0.9 else 1

    font = bpy.data.fonts.load(font_path)
    return scene, font, mat_text


def clear_text(scene):
    for obj in [o for o in scene.objects if o.name.startswith("Glyph_")]:
        bpy.data.objects.remove(obj, do_unlink=True)


def draw_panel_text(scene, font, mat_text, offset, size):
    # 9x9 glyphs on 2-unit cells: legible after downsampling, centered
    # with a 1-unit margin around the 20-unit panel.
    for r in range(GRID_CELLS):
        for c in range(GRID_CELLS):
            ch = CHARS[(r * GRID_CELLS + c + offset) % len(CHARS)]
            curve = bpy.data.curves.new(f"Glyph_{r}_{c}", type="FONT")
            curve.body = ch
            curve.align_x = "CENTER"
            curve.align_y = "CENTER"
            curve.size = size
            obj = bpy.data.objects.new(f"Glyph_{r}_{c}", curve)
            scene.collection.objects.link(obj)
            obj.data.font = font
            obj.data.materials.append(mat_text)
            obj.location = (2.0 * c - GRID_CELLS + 1.0,
                            GRID_CELLS - 1.0 - 2.0 * r,
                            0.03)


def calibrate_size(scene, font):
    # Cap height should fill most of a 2-unit cell. Measure a real
    # glyph and scale instead of trusting nominal font metrics.
    curve = bpy.data.curves.new("Calib", type="FONT")
    curve.body = "H"
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new("Calib", curve)
    scene.collection.objects.link(obj)
    obj.data.font = font
    size = 3.0
    for _ in range(4):
        curve.size = size
        bpy.context.view_layer.update()
        h = obj.dimensions.y
        print(f"calibrate: size={size:.2f} height={h:.3f}")
        if h <= 0 or abs(h - 1.6) < 0.1:
            break
        size *= 1.6 / h
    bpy.data.objects.remove(obj, do_unlink=True)
    return size


def main():
    print(
        f"panel config: grid={GRID_CELLS}x{GRID_CELLS} panels={sorted(OFFSET)}"
    )
    font_path = find_mono_font()
    print(f"panel font: {font_path}")
    scene, font, mat_text = build_scene(font_path)
    os.makedirs(RENDERS, exist_ok=True)
    size = calibrate_size(scene, font)
    print(f"using glyph size {size:.2f}")
    for panel in range(4):
        clear_text(scene)
        draw_panel_text(scene, font, mat_text, OFFSET[panel], size)
        scene.render.filepath = os.path.join(RENDERS, f"panel_{panel}.png")
        bpy.ops.render.render(write_still=True)
        print(f"wrote {scene.render.filepath}")


if __name__ == "__main__":
    main()
