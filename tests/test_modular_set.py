"""Check scene construction and a native EEVEE render of the modular exterior."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_modular_set import build_modular_set  # noqa: E402


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
camera = bpy.data.objects.new("Street Wide", bpy.data.cameras.new("Street Wide"))
scene.collection.objects.link(camera)
scene.camera = camera
legacy = bpy.data.objects.new("Existing Key", bpy.data.lights.new("Existing Key", "POINT"))
scene.collection.objects.link(legacy)
camera.location = (3.2, -6, 3)
camera.rotation_euler = (Vector((2, 15, 4)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.clip_end = 80
camera.scale = (.1, .1, .1)
scene.render.resolution_x = 100
scene.render.resolution_y = 176
try:
    build_modular_set(scene, camera, name="Market Street")
except ValueError as error:
    assert legacy.name in str(error), error
else:
    raise AssertionError("Builder silently left an older shadow-casting light enabled")
collection, sun = build_modular_set(scene, camera, name="Market Street", disable_shadows=[legacy.name])
assert legacy.data.use_shadow is False
assert collection["kreelux_location"] == "Market Street"
assert [obj for obj in collection.objects if obj.type == "LIGHT" and obj.data.use_shadow] == [sun]
assert len([obj for obj in collection.objects if obj.name.startswith("Cloud ")]) == 6
assert len([obj for obj in collection.objects if obj.name.startswith("Steep Terrain ")]) == 2
assert len([obj for obj in collection.objects if obj.name.startswith("Sun Ray ")]) == 3
assert scene.render.compositor_device == "GPU"
assert scene.view_settings.view_transform == "AgX"
assert scene.eevee.taa_render_samples == 4 and not scene.eevee.use_raytracing
assert camera.data.dof.use_dof and camera.data.dof.focus_distance == 12
bpy.context.view_layer.update()
far_y = max(abs((camera.matrix_world.normalized() @ (corner * (camera.data.clip_end / abs(corner.z)))).y)
            for corner in camera.data.view_frame(scene=scene))
for name in ("Modular Road", "Modular Stairs"):
    run = collection.objects[name]
    assert min(vert.co.y for vert in run.data.vertices) < -far_y
    assert max(vert.co.y for vert in run.data.vertices) > far_y
assert len(collection.objects["Modular Stairs"].data.polygons) > 4
tree = scene.compositing_node_group
assert any(node.type == "GLARE" for node in tree.nodes)
# Native picture rendering also validates the glare stack and transparent surface shaders.
with TemporaryDirectory() as root:
    path = Path(root) / "street.png"
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(path)
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
    picture = bpy.data.images.load(str(path))
    try:
        assert tuple(picture.size) == (100, 176)
        # The central top strip has a visibly blue sky in the approved wide framing.
        assert any(picture.pixels[i + 2] > picture.pixels[i] + .05
                   for i in range(100 * 145 * 4, 100 * 175 * 4, 4))
    finally:
        bpy.data.images.remove(picture)
print("PASS: native Fast EEVEE exterior, world/FX stack, shadows and extended road/stairs")
