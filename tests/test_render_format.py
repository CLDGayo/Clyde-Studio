"""Blender regression for the Fast EEVEE raster, look tiers, stock rig shading, render graph frame and layer,
plan format fields and encode.

blender -t 2 -b --factory-startup --python-exit-code 1 --python tests/test_render_format.py [-- --rig PATH]
Without --rig, the stock rig check extracts the rig from the user's Roblox Starter Rigs v1.2 archive.
"""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from zipfile import ZipFile

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import render_fast_eevee_shots as shots  # noqa: E402
from fast_eevee_scene import REFERENCE_TRACING, configure_scene, evaluate_render_graph, visible_triangles  # noqa: E402


def state(scene):
    render, eevee = scene.render, scene.eevee
    return dict(
        size=(render.resolution_x, render.resolution_y, render.resolution_percentage),
        fps=render.fps / render.fps_base, blur=render.use_motion_blur, raytracing=eevee.use_raytracing,
        shadow_scale=eevee.shadow_resolution_scale, view=scene.view_settings.view_transform,
        look=scene.view_settings.look,
    )


def check_configure(scene, key):
    configure_scene(scene, shadow_key=key)  # The series defaults: 9:16, 24 fps, 8 samples, photoreal, PNG.
    assert state(scene) == dict(size=(1080, 1920, 100), fps=24, blur=True, raytracing=True, shadow_scale=1.0,
                                view="AgX", look="AgX - Medium High Contrast"), state(scene)

    eevee, image = scene.eevee, scene.render.image_settings
    assert (eevee.taa_render_samples, eevee.use_fast_gi, eevee.shadow_ray_count, eevee.shadow_step_count,
            eevee.shadow_pool_size, scene.render.motion_blur_shutter) == (8, True, 2, 8, "1024", 0.5)
    assert (image.file_format, image.color_mode, image.color_depth) == ("PNG", "RGB", "8")
    for bad in (12, 8.0, 0):
        try:
            configure_scene(scene, shadow_key=key, samples=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"configure_scene accepted {bad!r} samples")

    options = scene.eevee.ray_tracing_options
    for raster in ((1080, 1920), (1080, 1440), [1080, 1440]):
        for look, raytracing, shadow_scale in (("fast", False, 0.5), ("reference", True, 1.0), ("photoreal", True, 1.0)):
            scene.render.use_motion_blur = True
            options.resolution_scale, options.trace_max_roughness = "8", 0.0  # A blend's own saved options.
            configure_scene(scene, fps=60, shadow_key=key, resolution=raster, look=look)
            got = state(scene)
            assert got == dict(size=(*raster, 100), fps=60, blur=look == "photoreal", raytracing=raytracing,
                               shadow_scale=shadow_scale, view="AgX", look="AgX - Medium High Contrast"), got
            assert scene.render.fps_base == 1
            if raytracing:
                assert scene.eevee.ray_tracing_method == "SCREEN"
                pinned = {name: getattr(options, name) for name in REFERENCE_TRACING}
                assert {name: round(v, 6) if isinstance(v, float) else v for name, v in pinned.items()} \
                    == REFERENCE_TRACING, pinned

    before = state(scene)
    for bad in (dict(resolution=(1080,)), dict(resolution=(1081, 1440)), dict(resolution="1080x1440"),
                dict(resolution=(1080.0, 1440)), dict(resolution=(0, 1440)), dict(resolution=(2, 1440)),
                dict(look="cinema"),
                dict(look=None)):
        try:
            configure_scene(scene, fps=60, shadow_key=key, **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"configure_scene accepted {bad}")
        assert state(scene) == before, bad


def check_plan_fields():
    assert shots.render_format({"fps": 30, "shots": []}) == {}
    assert shots.render_format({"resolution": [1080, 1440], "look": "reference"}) == {
        "resolution": [1080, 1440], "look": "reference"}
    assert shots.render_format({"look": "fast"}) == {"look": "fast"}
    for bad in ({"resolution": [1080, 1441]}, {"resolution": None}, {"look": "Reference"}):
        try:
            shots.render_format(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"render_format accepted {bad}")


def check_plan_threading(scene, key):
    """The plan format reaches configure_scene through load_plan and picture_scene on every render path."""
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(cam)
    scene.frame_start, scene.frame_end = 1, 4
    scene.render.fps, scene.render.fps_base = 60, 1
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1440
    ledger = SimpleNamespace(validate_culling=lambda *args: None)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        bpy.ops.wm.save_as_mainfile(filepath=str(root / "tiny.blend"))
        shot = dict(id="S01", start=1, end=4, scene=scene.name, view_layer=bpy.context.view_layer.name,
                    camera=cam.name, cull_collections=[], shadow_key=key)

        def configured(**fields):
            path = root / "plan.json"
            path.write_text(json.dumps(dict(source=dict(blend="tiny.blend"), range_start=1, range_end=4, fps=60,
                                            shots=[shot], **fields)), encoding="utf-8")
            plan = shots.load_plan(path)[0]
            with shots.picture_scene(plan["shots"][0], 4, 60, ledger) as (configured_scene, _layer):
                return state(configured_scene)

        got = configured(resolution=[1080, 1440], look="reference")
        assert (got["size"], got["raytracing"], got["shadow_scale"]) == ((1080, 1440, 100), True, 1.0), got
        got = configured()  # No format fields: the 9:16 photoreal default, whatever raster the blend was saved at.
        assert (got["size"], got["raytracing"], got["shadow_scale"]) == ((1080, 1920, 100), True, 1.0), got
        bpy.ops.wm.open_mainfile(filepath=str(root / "tiny.blend"))
        try:
            configured(resolution=[1080, 1920])
        except ValueError as error:
            assert "raster saved in" in str(error), error
        else:
            raise AssertionError("load_plan accepted a plan raster that differs from the audited scene raster")


def check_encode():
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    assert ffmpeg and ffprobe, "Install FFmpeg to run the encode check."
    commands = []
    real_run = subprocess.run

    def record(cmd, **kwargs):
        commands.append(cmd)
        return real_run(cmd, **kwargs)

    with TemporaryDirectory() as directory:
        root = Path(directory)
        frames = root / "frames"
        frames.mkdir()
        real_run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                  "testsrc2=size=64x48:rate=60,format=rgb24,setparams=color_primaries=bt709:color_trc=iec61966-2-1",
                  "-frames:v", "5", "-start_number", "7",  # labelled sRGB, as Blender's PNGs are
                  str(frames / f"%0{shots.FRAME_DIGITS}d.png")], check=True)
        audio = root / "short.wav"
        real_run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "anullsrc=d=0.02", str(audio)], check=True)
        shots.subprocess.run = record
        try:
            video = shots.encode(ffmpeg, frames, root, 7, 5, 60, audio)
        finally:
            shots.subprocess.run = real_run
        probe = json.loads(real_run([ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
                                     "-show_entries", "stream=r_frame_rate,avg_frame_rate,nb_read_frames,color_space,color_range,"
                                     "color_transfer,color_primaries",
                                     "-of", "json", str(video)], check=True, capture_output=True).stdout)
        truncated = root / "truncated"
        truncated.mkdir()
        # A missing tail can leave ffmpeg with a clean exit and a shorter MP4.
        with TestCase().assertRaisesRegex(RuntimeError, "5.*9 frames"):
            shots.encode(ffmpeg, frames, truncated, 7, 9, 60, None)
        assert not (truncated / "video.mp4").exists()
    stream = probe["streams"][0]
    assert stream == dict(r_frame_rate="60/1", avg_frame_rate="60/1", nb_read_frames="5", color_space="bt709",
                          color_range="tv", color_transfer="bt709", color_primaries="bt709"), stream
    (cmd,) = [cmd for cmd in commands if cmd[0] == ffmpeg]
    assert cmd[cmd.index("-vf") + 1] == shots.BT709 and not {"-filter:v", "-filter_complex", "-r"} & set(cmd), cmd
    assert not any(name in arg for arg in cmd for name in ("minterpolate", "tblend", "framerate=")), cmd
    assert cmd[cmd.index("-fps_mode") + 1] == "cfr", cmd


def check_graph_frame():
    """A render graph of a scene that is not the context scene uses its own frame and the requested layer."""
    bpy.context.scene.frame_set(1)
    other = bpy.data.scenes.new("Other")
    mesh = bpy.data.meshes.new("Built Box")
    mesh.from_pydata([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)], [],
                     [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    box = bpy.data.objects.new("Built Box", mesh)
    box.modifiers.new("Build", "BUILD").frame_duration = 10  # No faces at frame 1, all six from frame 11.
    cam = bpy.data.objects.new("Other Cam", bpy.data.cameras.new("Other Cam"))
    for obj in (box, cam):
        other.collection.objects.link(obj)
    other.camera, other.frame_current = cam, 20
    assert visible_triangles(other, other.view_layers[0]) == 12  # Frame 1 would give 0.
    assert (bpy.context.scene.frame_current, other.frame_current) == (1, 20)
    try:  # The context scene's ViewLayer, named like Other's own: rendering Other with it can crash Blender.
        visible_triangles(other, bpy.context.view_layer)
        raise AssertionError("another scene's view layer was accepted")
    except ValueError:
        pass
    second = other.view_layers.new("Second")
    second.use = False  # Not marked for rendering, as a working layer often is.
    assert evaluate_render_graph(other, second, lambda graph: graph.view_layer.name) == "Second"
    assert [layer.use for layer in other.view_layers] == [True, False]
    try:  # The flags come back after a failing callback too.
        evaluate_render_graph(other, second, lambda graph: 1 / 0)
    except ZeroDivisionError:
        pass
    assert [layer.use for layer in other.view_layers] == [True, False]


def check_camera_guard(scene, shot, ledger):
    """A marker camera reselected mid-benchmark invalidates its timing and picture."""
    other = bpy.data.objects.new("Wrong Camera", bpy.data.cameras.new("Wrong Camera"))
    scene.collection.objects.link(other)
    marker = scene.timeline_markers.new("Another shot", frame=1)
    marker.camera = other
    scene.camera = other
    before = list(bpy.app.handlers.render_pre), list(bpy.app.handlers.render_write)

    def switch_camera(current, *_):
        current.camera = other if current.frame_current == 2 else bpy.data.objects[shot["camera"]]

    try:
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            bpy.app.handlers.render_pre.append(switch_camera)
            try:
                with TestCase().assertRaisesRegex(RuntimeError, "S01.*f2.*Wrong Camera"):
                    shots.benchmark((shot, 1, 11), 20, {}, folder, 4, 24, ledger)
            finally:
                bpy.app.handlers.render_pre.remove(switch_camera)
            assert scene.camera == other and marker.camera == other
            assert before == (list(bpy.app.handlers.render_pre), list(bpy.app.handlers.render_write))
            shots.render_span(shot, 1, 3, folder, 4, 24, ledger)
            assert scene.camera == other and marker.camera == other
            assert before == (list(bpy.app.handlers.render_pre), list(bpy.app.handlers.render_write))
    finally:
        scene.timeline_markers.remove(marker)
        bpy.data.objects.remove(other)


def check_stills():
    """A still run is drawn three times and copied; anything that moves, or draws differently, is drawn in full."""
    assert shots.still_runs(1, 20, {1, 12}) == [(2, 10)]  # 11's blur reaches towards 12; 13-19 is too short
    assert shots.still_runs(1, 20, set()) == [(2, 19)]  # the neighbours of the shot's ends are not known
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    for obj in (bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN")),
                bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")),
                bpy.data.objects.new("Text", bpy.data.curves.new("Text", "FONT"))):
        scene.collection.objects.link(obj)
    cam, text = bpy.data.objects["Cam"], bpy.data.objects["Text"]
    cam.location, text.data.body = (0.5, 0.3, 3), "A"
    scene.frame_end = 20
    shot = dict(id="S01", start=1, end=20, scene=scene.name, view_layer=bpy.context.view_layer.name, camera=cam.name,
                cull_collections=[], shadow_key="Key", render_format=dict(resolution=(64, 96)))
    ledger = SimpleNamespace(validate_culling=lambda *args: None)
    check_camera_guard(scene, shot, ledger)
    inspect, shots.inspect_picture_frame = shots.inspect_picture_frame, lambda scene, layer, *_: evaluate_render_graph(
        scene, layer, lambda graph: 0)  # a render between frame changes, as the real one is
    drawn = []
    bpy.app.handlers.render_write.append(lambda *_: drawn.append(1))

    def found():
        shots.inspect_geometry(dict(shots=[shot]), 4, 24, None, ledger)
        return shot["still"]

    def render(still):
        drawn.clear()
        with TemporaryDirectory() as directory:
            copied = shots.render_span(shot, 1, 20, Path(directory), 4, 24, ledger, still=still)
            files = sorted(path.name for path in Path(directory).iterdir())
            frames = [shots.pixels(Path(directory) / name) for name in files]
        assert files == [f"{frame:06d}.png" for frame in range(1, 21)], files
        return copied, len(drawn), frames

    try:
        assert found() == [(2, 19)], shot["still"]
        copied, count, frames = render(found())
        assert (copied, count) == (15, 5), (copied, count)  # 1, 2, 10, 19 and 20
        full = render(())
        assert full[:2] == (0, 20) and all((a == b).all() for a, b in zip(frames, full[2])), "a copy differs"
        for thing, path, values in ((cam, "location", ((0, 0, 3), (1, 0, 3))),
                                    (bpy.data.lights["Key"], "energy", (1.0, 3.0)),
                                    (text.data, "extrude", (0.0, 0.2)),
                                    (scene, "gravity", ((0, 0, 0), (0, 0, 1)))):
            for frame, value in zip((1, 20), values):
                setattr(thing, path, value)
                thing.keyframe_insert(path, frame=frame)
            assert found() == [], f"missed the moving {path}"
            thing.animation_data_clear()
        material = bpy.data.materials.new("Clock")
        text.data.materials.append(material)
        driver = material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].driver_add("default_value").driver
        driver.expression = "frame / 100"
        assert found() == [], "missed a material driven by time"
        material.animation_data_clear()
        material.node_tree.animation_data_clear()
        tree = bpy.data.node_groups.new("Clock", "GeometryNodeTree")
        tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        cube, out = tree.nodes.new("GeometryNodeMeshCube"), tree.nodes.new("NodeGroupOutput")
        tree.links.new(tree.nodes.new("GeometryNodeInputSceneTime").outputs["Frame"], cube.inputs["Size"])
        tree.links.new(cube.outputs[0], out.inputs[0])
        clock = text.modifiers.new("Clock", "NODES")
        clock.node_group = tree
        assert found() == [], "missed nodes that read the time"
        text.modifiers.remove(clock)
        assert found() == [(2, 19)], "a still shot is no longer one"
        spare = bpy.data.objects.new("Spare", bpy.data.cameras.new("Spare"))
        scene.collection.objects.link(spare)
        for frame in (1, 20):
            spare.location.x = spare.data.lens = 30 + frame
            spare.keyframe_insert("location", frame=frame)
            spare.data.keyframe_insert("lens", frame=frame)
        assert found() == [(2, 19)], "another shot's moving camera counted"
        text.parent = spare
        assert found() == [], "missed what rides on another camera"
        text.parent, cam.data = None, spare.data
        assert found() == [], "missed the camera's own lens, shared with another camera"
        spare.data = bpy.data.cameras.new("Spare again")
        cam.data.animation_data_clear()
        cam.data.dof.use_dof, cam.data.dof.focus_object = True, spare
        assert found() == [], "missed focus on another camera"
        cam.data.dof.use_dof, cam.data.dof.focus_object = False, None
        bpy.data.objects.remove(spare)
        cam.data.animation_data_clear()
        assert found() == [(2, 19)]
        runs, shots.STILLS = shots.STILLS, 0
        assert found() == [], "the switch did not turn the saver off"
        shots.STILLS = runs
        for frame, value in ((1, 0.5), (20, 2.0)):
            cam.location.x = value
            cam.keyframe_insert("location", frame=frame)
        assert render([(2, 19)])[:2] == (0, 20), "copied frames whose pictures differ"
        mesh = bpy.data.meshes.new("Away")
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        away, hidden = bpy.data.objects.new("Away", mesh), []
        away.location.x = 500
        scene.collection.objects.link(away)
        bpy.app.handlers.render_write.append(lambda *_: hidden.append(away.hide_render))
        shot["audit"] = {}
        found()
        render(())
        assert hidden == [True] * 20 and not away.hide_render, "the render did not leave out what never shows"
    finally:
        shots.inspect_picture_frame = inspect


def check_stock_rig(path):
    """The stock rig renders its blocks unsubdivided with weighted normals, its own smooth low-poly mode."""
    bpy.ops.wm.open_mainfile(filepath=path)
    scene = bpy.context.scene
    for obj in (bpy.data.objects.new("Rig Key", bpy.data.lights.new("Rig Key", "SUN")),
                bpy.data.objects.new("Bare", bpy.data.armatures.new("Bare"))):  # An armature with no pose yet.
        scene.collection.objects.link(obj)
    rig = bpy.data.objects["Blocky Rig"]
    rig.keyframe_insert('pose.bones["Settings"]["Subdivs. Render"]', frame=1)  # At 2, as select-all and I key it.
    configure_scene(scene, fps=60, shadow_key="Rig Key", resolution=(1080, 1440))
    scene.frame_set(6)
    graph = bpy.context.evaluated_depsgraph_get()
    driven = {obj.name: (obj.modifiers["Subdivision"].render_levels, obj.modifiers["WeightedNormal"].show_render)
              for obj in graph.objects if obj.type == "MESH" and "WeightedNormal" in obj.modifiers}
    assert driven.keys() == {"Head", "Torso", "Left Arm", "Right Arm", "Left Leg", "Right Leg"}, driven
    assert set(driven.values()) == {(0, True)}, driven  # Level 0 alone leaves the body blocks (2, False).
    assert type(rig.pose.bones["Settings"]["Subdivs. Render"]) is float


def check_forecast():
    """Real timings: a slow bedroom opens a film that fits in 2 hours."""
    slow, rest = 456, 5164 - 456
    assert shots.project_cut(510, slow, rest) < shots.CAP_SECONDS < 510 / 200 * 4224  # the old forecast stopped it
    assert shots.project_cut(slow * 1.5, slow, rest) > shots.CAP_SECONDS  # everything really slower: still stops
    assert shots.project_cut(300, slow, rest) == 300 + rest  # one quick shot never shortens the forecast


def main():
    check_forecast()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    light = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    scene.collection.objects.link(light)
    check_configure(scene, light.name)
    check_plan_fields()
    check_plan_threading(scene, light.name)
    check_encode()
    check_graph_frame()
    check_stills()
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--rig" in args:
        check_stock_rig(args[args.index("--rig") + 1])
    else:
        with TemporaryDirectory() as directory, ZipFile(Path.home() / "Downloads/Content/Roblox Starter Rigs v1.2.zip") as zf:
            check_stock_rig(zf.extract("Roblox Starter Rigs/Rigs/Starter_Blocky_Rig.blend", directory))
    print("render format checks passed")


main()
