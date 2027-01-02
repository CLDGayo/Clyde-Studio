"""Blender 5.2 factory scene, no episode files. -- --render adds a tiny EEVEE smoke render."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fast_eevee_scene import configure_scene, visible_triangles  # noqa: E402
from finish_fx import apply  # noqa: E402
from targets import judge  # noqa: E402


def check():
    check_case = TestCase()
    scene = bpy.context.scene
    original_world = scene.world
    paths = Path(bpy.utils.resource_path('LOCAL')) / 'datafiles/studiolights/world'
    key = bpy.data.objects.new("Approved key", bpy.data.lights.new("Sun", "SUN"))
    key.data.angle = 0
    key.data.energy = 4
    scene.collection.objects.link(key)
    hero = scene.objects["Cube"]
    if len(hero.material_slots) == 0:
        hero.data.materials.append(bpy.data.materials.new('Cast'))
    wax = hero.copy()
    wax.location.x = 1.7
    scene.collection.objects.link(wax)
    spark = hero.copy()
    spark["kreeluxParticle"] = True
    spark.scale *= .07
    spark.location.z = 1.7
    scene.collection.objects.link(spark)
    shaft = hero.copy()
    shaft.location.x = -1.9
    scene.collection.objects.link(shaft)
    bpy.ops.mesh.primitive_plane_add(location=(0, 0, -1))
    floor = bpy.context.object
    floor.data.materials.append(bpy.data.materials.new("Floor"))
    floor.scale *= 4
    bpy.context.view_layer.update()
    camera = scene.camera
    poses = [(o, o.matrix_world.copy()) for o in (hero, wax, spark, shaft, camera, key)]
    original_mat = hero.active_material
    original_weight = original_mat.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value
    args = dict(shadow_key=key.name, resolution=(256, 144))
    configure_scene(scene, **args)
    assert not key.data.use_shadow_jitter and not spark.visible_shadow
    assert hero.visible_shadow
    for invalid in [dict(hdri=paths / "missing.exr"), dict(volumes=[(floor, .02)]),
                    dict(planes=[((0, 0, -1), (0, 0, 0), 4)]),
                    dict(subsurface=[(wax, 0, 3, .01)]), dict(occlusion=[(wax, 0, .35)]),
                    dict(exposure=float("nan"))]:
        with check_case.assertRaises(ValueError):
            apply(scene, **invalid)
    assert scene.world == original_world and wax.active_material == original_mat
    # Model the glTF importer's parked occlusion channel and an existing albedo link.
    original = original_mat.node_tree
    settings = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    settings.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type='NodeSocketFloat')
    group = original.nodes.new("ShaderNodeGroup")
    group.node_tree = settings
    value = original.nodes.new("ShaderNodeValue")
    value.outputs[0].default_value = .72
    original.links.new(value.outputs[0], group.inputs["Occlusion"])
    color = original.nodes.new("ShaderNodeRGB")
    original.links.new(color.outputs[0], original.nodes["Principled BSDF"].inputs["Base Color"])
    report = apply(scene, hdri=paths / 'sunrise.exr', soft_key=key,
                   planes=[((0, 0, -1), (0, 0, 1), 4)], volumes=[(shaft, .04)],
                   subsurface=[(wax, 0, .24, .012)], occlusion=[(wax, 0, .35)], exposure=.13)
    assert report["magic"] == [] and scene.compositing_node_group is None  # a video without magic lights
    for _ in range(2):
        configure_scene(scene, **args)
        assert key.data.use_shadow_jitter and key.data.angle > 0 and key.data.use_shadow
        assert not scene.objects['Light'].data.use_shadow
        assert not spark.visible_shadow and hero.visible_shadow
        assert scene.render.use_motion_blur and scene.render.motion_blur_shutter == .5
        assert abs(scene.view_settings.exposure - .13) < 1e-5
        assert scene.view_settings.view_transform == 'AgX' and scene.eevee.use_volumetric_shadows
        assert shaft.active_material.node_tree.get_output_node("EEVEE").inputs["Volume"].is_linked
    bsdf = wax.active_material.node_tree.nodes["Principled BSDF"]
    assert abs(bsdf.inputs['Subsurface Weight'].default_value - .24) < 1e-6
    assert abs(bsdf.inputs['Subsurface Scale'].default_value - .012) < 1e-6
    mix = bsdf.inputs["Base Color"].links[0].from_node
    assert mix.blend_type == 'MULTIPLY' and abs(mix.inputs['Factor'].default_value - .35) < 1e-6
    assert mix.inputs[6].is_linked and mix.inputs[7].is_linked
    assert original.nodes['Principled BSDF'].inputs['Base Color'].links[0].from_node == color
    assert hero.active_material == original_mat
    assert original_mat.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value == original_weight
    assert scene.world != original_world and scene.world.sun_threshold == 0
    world = scene.world.node_tree
    assert world.get_output_node("EEVEE").inputs["Surface"].links[0].from_node.type == "MIX_SHADER"
    assert not world.get_output_node("EEVEE").inputs["Volume"].is_linked
    assert any(n.type == 'TEX_ENVIRONMENT' and n.image.packed_file for n in world.nodes)
    assert any(n.type == 'VECT_MATH' and n.operation == 'MINIMUM' and n.inputs[1].default_value[0] == 8 for n in world.nodes)
    assert len([o for o in scene.objects if o.type == 'LIGHT_PROBE' and o.data.type == 'PLANE']) == 1
    assert visible_triangles(scene, bpy.context.view_layer, shadow_key=key.name) > 0
    assert all(o.matrix_world == matrix for o, matrix in poses)
    if '--render' in sys.argv:
        with TemporaryDirectory() as folder:
            scene.render.filepath = str(Path(folder) / 'check.png')
            bpy.ops.render.render(write_still=True)
            assert Path(scene.render.filepath).stat().st_size > 800
    # A fresh import can have a World with no active EEVEE output.
    scene.world = bpy.data.worlds.new("Empty")
    scene.world.node_tree.nodes.clear()
    apply(scene, hdri=paths / 'night.exr', visible_sky=True)
    surface = scene.world.node_tree.get_output_node("EEVEE").inputs['Surface']
    assert surface.links[0].from_node.type == "BACKGROUND"
    print("PASS local volume, HDRI, soft key, SSS, reflection, particle, motion and grade", report)


def magic_scene(strength: float = 36, star: bool = True) -> tuple[bpy.types.Scene, bpy.types.Object]:
    """A red thing 0.1 m wide between a grey wall and white snow, with its lamp as the glTF importer leaves it."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Dusk")
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .2
    scene.render.resolution_x, scene.render.resolution_y = 270, 480
    for name, color, location, turn in (("Wall", .15, (0, .1, 1), 1.5708), ("Snow", .85, (0, 0, .7), 0)):
        bpy.ops.mesh.primitive_plane_add(size=6, location=location, rotation=(turn, 0, 0))
        material = bpy.data.materials.new(name)
        material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (color, color, color, 1)
        bpy.context.object.data.materials.append(material)
    # The low sun shines along the wall, so the snow is bright and the wall is in the shade.
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.05, location=(0, 0, 1))
    for name, kind, location, turn in (("Sun", "SUN", (0, 0, 3), (.1, .8, 0)),
                                       ("Knot_Lamp", "POINT", (0, 0, 1), (0, 0, 0))):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, kind))
        light.location, light.rotation_euler = location, turn
        scene.collection.objects.link(light)
    light.data.color = 1, .02, .04
    light["kreeluxMagic"] = dict(start=10, fps=24, up=.1, hold=.1, down=.4, power=strength * .01, size=.1, star=star)
    scene.camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(scene.camera)
    scene.camera.data.angle = .8  # of the height, the longer side
    scene.camera.location, scene.camera.rotation_euler = (0, -1.8, 1), (1.5708, 0, 0)
    bpy.context.view_layer.update()
    return scene, light


def picture(scene: bpy.types.Scene, frame: int, folder: str) -> np.ndarray:
    """The finished frame, 0 to 255, rows from the top."""
    scene.frame_set(frame)
    scene.render.filepath = str(Path(folder) / "magic.png")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath)
    values = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(values)
    values = values.reshape(image.size[1], image.size[0], 4)[::-1, :, :3] * 255
    bpy.data.images.remove(image)
    return values


def linear(patch: np.ndarray) -> float:
    c = patch.reshape(-1, 3).mean(0) / 255
    return float(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4) @ (.2126, .7152, .0722))


def measured(strength: float, star: bool, folder: str) -> tuple[dict[str, float], np.ndarray]:
    """Numbers of one moment by the names in targets.LIMITS, and its brightest frame."""
    scene, light = magic_scene(strength, star)
    report = apply(scene)["magic"]
    assert [row["lamp"] for row in report] == ["Knot_Lamp"] and report[0]["behind"] is None
    configure_scene(scene, shadow_key="Sun", resolution=(270, 480))
    assert not light.data.use_shadow
    before, peak = picture(scene, 10, folder), picture(scene, 13, folder)
    rise = peak - before
    row = rise[240]  # through the middle of the thing
    red = row[:, 0] - (row[:, 1] + row[:, 2]) / 2
    thing = .05 / (1.8 * np.tan(.4)) * 480
    # Arms: brighter than the picture 4 lines above and below. Glow: redder than before by more than 10.
    arm = rise.mean(2)[240] - (rise.mean(2)[236] + rise.mean(2)[244]) / 2
    return {"magic-light": linear(peak[195:210, 125:145]) / linear(before[195:210, 125:145]),
            "glow": (red > 10).sum() / thing, "star": (arm > 6)[abs(np.arange(270) - 135) > thing].sum() / 480}, peak


def check_cut(folder: str) -> None:
    """The glow and star stay with the camera of the brightest frame, and in front of it."""
    for turned in ("the camera of the next shot", "the same camera"):
        frames = []
        for star in (False, True):
            scene, light = magic_scene(star=star)
            camera = scene.camera
            if turned == "the same camera":
                camera.keyframe_insert("rotation_euler", frame=16)
            else:
                camera = camera.copy()
                scene.collection.objects.link(camera)
                for frame, bound in ((1, scene.camera), (17, camera)):
                    scene.timeline_markers.new("Shot", frame=frame).camera = bound
            camera.rotation_euler.z = np.pi  # the lamp is now behind it
            if turned == "the same camera":
                camera.keyframe_insert("rotation_euler", frame=17)
            apply(scene)
            configure_scene(scene, shadow_key="Sun", resolution=(270, 480))
            frames.append(picture(scene, 17, folder))
            assert scene.camera == camera and light.data.energy > 0, "The lamp keeps its own fade"
        off = np.abs(frames[1] - frames[0]).max()
        assert off < 2, f"The glow or star shows with the lamp behind {turned}: {off:.0f} of 255"


def check_magic() -> None:
    scene, light = magic_scene()
    lamp_only = light.data.energy
    light["kreeluxMagic"]["fps"] = 30
    with TestCase().assertRaisesRegex(ValueError, "Knot_Lamp was made for 30 fps"):
        apply(scene)
    light["kreeluxMagic"]["fps"] = 24
    light.location.x = 9
    with TestCase().assertRaisesRegex(ValueError, "Knot_Lamp is outside the picture of Camera at frame 13"):
        apply(scene)
    assert light.data.energy == lamp_only and scene.compositing_node_group is None
    light.location.x = 0
    scene.frame_set(4)
    apply(scene)
    assert scene.frame_current == 4
    energy = []
    for frame in (0, 10, 13, 14, 25, 40):
        scene.frame_set(frame)
        energy.append(round(light.data.energy, 4))
    assert energy[0] == energy[1] == energy[4] == energy[5] == 0 and energy[2] == energy[3] > 0
    with TemporaryDirectory() as folder:
        good, peak = measured(36, True, folder)
        weak, _ = measured(1, False, folder)
        _, plain = measured(36, False, folder)
        check_cut(folder)
    print("magic light", good, "weak lamp without a star", weak)
    for name in ("magic-light", "glow", "star"):
        assert judge(name, good[name])["status"] == "pass", (name, good)
        assert judge(name, weak[name])["status"] != "pass", (name, weak)
    snow = slice(400, None)
    assert plain[snow].mean() > 200 and np.abs(peak - plain)[snow].max() < 2, "The glow and star reached the white snow"


if __name__ == '__main__':
    check()
    check_magic()
