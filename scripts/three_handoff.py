"""Assemble a Three.js workprint, stage a GLB in a separate background Blender file, or verify a finishing file."""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepreview_audit import file_sha256, need, read_json  # noqa: E402
from repair_cut import write_record  # noqa: E402
from three_workprint import assemble_review, check_binding, inputs, need_triangles  # noqa: E402

# Match the importer's exact (x, -z, y) mapping. A rounded cos(pi/2)
# can change the quaternion branch on a nonuniformly scaled hierarchy.
AXES = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
BACK = AXES.transposed()
ZERO = 1e-6
HIDE = ("hide_render", "hide_viewport")
EVENT_FIELDS = {"switch": {"node": str, "visible": bool}, "sound": {"text": str},
                "face": {"layer": str, "actor": str, "id": str, "emotion": str, "mouth": int, "open": bool}}


def header(stream, take, hashes):
    data = json.loads(stream.readline())
    check_binding(data, hashes)
    names = list(dict.fromkeys(take["controls"] + [s["camera"] for s in take["shots"]]))
    need(take["controls"] and data["format"] == "three-world-v1" and data["names"] == names,
         "Missing or different motion witnesses")
    return names


def node(scene, name):
    if name not in scene.objects:
        bones = {b.name for o in scene.objects if o.type == "ARMATURE" for b in o.data.bones}
        need(name not in bones, f"{name!r} is a bone. List a named object marker that follows it")
        need(False, f"Missing imported node {name!r}")
    return scene.objects[name]


def is_zero(matrix):
    return max(abs(v) for row in matrix.to_3x3() for v in row) < ZERO


def fcurves(action):
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                yield from bag.fcurves


def compare(path, reference, scene):
    """Compare source-world matrices to actual evaluated import, including scale and camera."""
    take, _, hashes = inputs(path)
    need((scene.frame_start, scene.frame_end, scene.render.fps / scene.render.fps_base,
          scene.render.resolution_x, scene.render.resolution_y)
         == tuple(take[k] for k in ("start", "end", "fps", "width", "height")), "Different scene settings")
    worst = {"position_mm": 0., "angle_deg": 0., "basis_error": 0., "yfov_deg": 0.}
    with reference.open(encoding="utf-8") as stream:
        names = header(stream, take, hashes)
        objects = [node(scene, name) for name in names]
        for shot in take["shots"]:
            for frame in range(shot["start"], shot["end"] + 1):
                row = json.loads(stream.readline())
                need(row["f"] == frame and row["camera"] == shot["camera"]
                     and len(row["matrices"]) == len(names), f"Missing route or samples at frame {frame}")
                scene.frame_set(frame)
                graph = bpy.context.evaluated_depsgraph_get()
                need(scene.camera and scene.camera.name == shot["camera"], f"Wrong camera at frame {frame}")
                camera = scene.camera.evaluated_get(graph)
                lens = camera.data
                yfov = math.degrees(lens.angle_y)
                if "delivery" in take:
                    # The stored angle_y alone misses film shifts and square-camera sensor-fit changes.
                    render = scene.render
                    need(render.pixel_aspect_x == render.pixel_aspect_y and not render.use_border,
                         f"Delivery requires square pixels and the whole camera gate at frame {frame}")
                    matrix = camera.calc_matrix_camera(graph, x=take["width"], y=take["height"])
                    need(abs(matrix[0][2]) < 1e-5 and abs(matrix[1][2]) < 1e-5 and
                         abs(matrix[1][1] / matrix[0][0] - take["width"] / take["height"]) < 1e-5,
                         f"Camera projection shifted or stretched at frame {frame}")
                    yfov = math.degrees(2 * math.atan(1 / matrix[1][1]))
                delta = abs(yfov - zoomed(row["yfov"], row["matrices"][names.index(shot["camera"])]))
                need(lens.type == "PERSP" and delta <= .01, f"Camera lens mismatch at frame {frame}")
                worst["yfov_deg"] = max(worst["yfov_deg"], delta)
                for obj, values in zip(objects, row["matrices"]):
                    need(len(values) == 16 and all(map(math.isfinite, values)), "Invalid source matrix")
                    source = Matrix([values[i:i+4] for i in range(0, 16, 4)]).transposed()
                    expected = AXES @ source
                    # glTF import corrects the forward axis of cameras and lights only.
                    if obj.type not in ("CAMERA", "LIGHT"):
                        expected = expected @ BACK
                    if obj.hide_viewport:
                        # Disabled objects leave the graph. Stage disables only nodes the source scales to zero.
                        need(is_zero(expected) and obj.hide_render, f"{obj.name} is hidden at frame {frame}")
                        continue
                    evaluated = obj.evaluated_get(graph)
                    matrix = evaluated.matrix_world
                    need(all(math.isfinite(v) for r in matrix for v in r), f"Invalid {obj.name} at frame {frame}")
                    position = (matrix.translation - expected.translation).length * 1000
                    # Chord length is stable for nearly identical rotations, including q vs -q.
                    a, b = matrix.to_quaternion(), expected.to_quaternion()
                    chord = min(math.dist(a, b), math.dist(a, -b))
                    angle = 0. if is_zero(expected) else math.degrees(4 * math.asin(min(1, chord / 2)))
                    basis = max(abs(matrix[i][j] - expected[i][j]) for i in range(3) for j in range(3))
                    need(position <= .1 and angle <= .01 and basis <= .0002,
                         f"{obj.name} at frame {frame}: {position:g} mm, {angle:g} deg, basis {basis:g}")
                    need(not is_zero(matrix) or evaluated.hide_render,
                         f"{obj.name} is scaled to zero but still renders at frame {frame}")
                    for field, value in (("position_mm", position), ("angle_deg", angle), ("basis_error", basis)):
                        worst[field] = max(worst[field], value)
        need(not stream.read().strip(), "Extra motion samples")
    return {**hashes, "reference_sha256": file_sha256(reference), "max_error": worst,
            "nodes": names, "frames": take["end"] - take["start"] + 1, "scope": "GLB motion transfer only"}


def zoomed(yfov, values):
    """Effective vertical FOV in degrees. Three.js carries a lens zoom as camera XY scale (glTF has a static gate),
    which Blender's projection ignores: Our Beds Drive Us lost every zoom while the static FOV still matched."""
    scale = math.hypot(*values[4:7])   # length of the camera's world Y axis
    return math.degrees(2 * math.atan(math.tan(math.radians(yfov) / 2) * scale))


def key_zoom(scene, take):
    """Turn each shot camera's XY scale into linear lens keys, one per frame of its shot."""
    for shot in take["shots"]:
        cam = node(scene, shot["camera"])
        need(cam.data.users == 1, f"{cam.name} shares camera data")
        base = cam.data.angle_y
        for frame in range(shot["start"], shot["end"] + 1):
            scene.frame_set(frame)
            scale = cam.matrix_world.col[1].to_3d().length
            cam.data.angle_y = 2 * math.atan(math.tan(base / 2) * scale)
            cam.data.keyframe_insert("lens", frame=frame)
        for curve in fcurves(cam.data.animation_data.action):
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"


def key_focus(scene, take):
    """Key each shot's focus rows, [frame, metres, lens opening in metres], on its camera. Run it after key_zoom:
    the f-stop follows the real lens, so the blur matches the plan."""
    for shot in take["shots"]:
        rows = shot.get("focus")
        if not rows:
            continue
        data = node(scene, shot["camera"]).data
        data.dof.use_dof, data.dof.focus_object = True, None
        # Hold to both ends of the shot, so a camera used again later cannot drift toward that shot's focus.
        for frame, distance, opening in ([shot["start"], *rows[0][1:]], *rows, [shot["end"], *rows[-1][1:]]):
            scene.frame_set(frame)
            data.dof.focus_distance = distance
            data.dof.aperture_fstop = data.lens / 1000 / opening
            for path in ("dof.focus_distance", "dof.aperture_fstop"):
                data.keyframe_insert(path, frame=frame)
        for curve in fcurves(data.animation_data.action):
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"


def snap_keys():
    """glTF seconds become float frames. Put every imported key on its whole frame so switches are not late."""
    for action in bpy.data.actions:
        for curve in fcurves(action):
            frames = []
            for key in curve.keyframe_points:
                shift = round(key.co.x) - key.co.x
                key.co.x += shift
                key.handle_left.x += shift
                key.handle_right.x += shift
                frames.append(key.co.x)
            need(len(set(frames)) == len(frames), f"Sub-frame keys on {action.name} {curve.data_path}")
            curve.update()


def limit_targets(scene, take):
    targets = []
    for root, roles in take.get("limits", {}).items():
        node(scene, root)
        for role, spec in roles.items():
            owner = node(scene, spec["owner"])
            bone = spec.get("bone")
            need(bone is None or (owner.pose and bone in owner.pose.bones), f"{role} has no pose bone {bone!r}")
            need(spec["axis"] in ("x", "y", "z") and -179 <= spec["min_deg"] < spec["max_deg"] <= 179
                 and isinstance(spec["constraint"], str), f"Invalid {role} limit on {root}")
            targets.append((owner, bone, spec))
    return targets


def world(scene, graph, owner, bone):
    obj = owner.evaluated_get(graph)
    return obj.matrix_world.copy() if bone is None else obj.matrix_world @ obj.pose.bones[bone].matrix


def scan(scene, take, targets):
    """Per frame: names scaled to about zero, and limit-target world matrices."""
    zero, poses = {}, {}
    for frame in range(take["start"], take["end"] + 1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        zero[frame] = {o.name for o in scene.objects
                       if o.hide_viewport or is_zero(o.evaluated_get(graph).matrix_world)}
        poses[frame] = [world(scene, graph, owner, bone) for owner, bone, _ in targets]
    return zero, poses


def check_witnesses(scene, take, zero):
    """Every skinned bone and every visibility switch must have a listed witness."""
    listed = set(take["controls"])
    rigs = {m.object for o in scene.objects if o.type == "MESH"
            for m in o.modifiers if m.type == "ARMATURE" and m.object}
    for rig in rigs:
        need(rig.name in listed, f"List the skinned rig {rig.name} in controls")
        marked = {o.parent_bone for o in rig.children if o.parent_type == "BONE" and o.name in listed}
        missing = sorted(b.name for b in rig.data.bones if b.name not in marked)
        need(not missing, f"List object markers for bones {', '.join(missing)}")
    frames = sorted(zero)
    switches = set()
    for obj in scene.objects:
        own = [obj.name in zero[f] and not (obj.parent and obj.parent.name in zero[f]) for f in frames]
        if any(own) and not all(own):
            switches.add(obj.name)
    for layers in take.get("faces", []):
        need(isinstance(layers, list) and len(set(layers)) == len(layers) > 0, "List each face layer group once")
        switches.update(layers)
    missing = sorted(switches - listed)
    need(not missing, f"List switch layers {', '.join(missing)} in controls")
    return switches


def check_events(path, take, zero, switches):
    """Validate the frame-indexed sidecar against the import. Every switch must be declared on its frame."""
    if "events" not in take:
        need(not switches, "Declare visibility switches and face swaps in an events sidecar")
        return None
    events_path = (path.parent / take["events"]).resolve()
    events = read_json(events_path)["events"]
    shown = lambda name, frame: name not in zero[frame]  # noqa: E731
    changes = {(n, f) for n in switches for f in range(take["start"] + 1, take["end"] + 1)
               if shown(n, f) != shown(n, f - 1)}
    groups = {name: layers for layers in take.get("faces", []) for name in layers}
    covered = set()
    for event in events:
        kind, frame = event.get("type"), event.get("frame")
        need(kind in EVENT_FIELDS and type(frame) is int and take["start"] <= frame <= take["end"]
             and all(type(event.get(k)) is t for k, t in EVENT_FIELDS[kind].items()), f"Invalid event {event}")
        if kind == "switch":
            name = event["node"]
            need(name in switches and shown(name, frame) == event["visible"]
                 and (frame == take["start"] or (name, frame) in changes), f"{name} does not switch at frame {frame}")
            covered.add((name, frame))
        elif kind == "face":
            layers = groups.get(event["layer"])
            need(layers and all(shown(n, frame) == (n == event["layer"]) for n in layers),
                 f"{event['layer']} is not the only face shown at frame {frame}")
            covered.update((n, frame) for n in layers)
    missing = sorted(changes - covered, key=lambda c: (c[1], c[0]))
    need(not missing, "Undeclared switches: " + ", ".join(f"{n}@{f}" for n, f in missing))
    return file_sha256(events_path)


def key_hidden(scene, take, zero):
    """Objects scaled to about zero must also be hidden, on exactly those frames.
    Face layers stay enabled in viewports: a disabled object keeps a stale matrix that motion_audit reads as a pop."""
    faces = {name for layers in take.get("faces", []) for name in layers}
    for obj in scene.objects:
        states = [(f, obj.name in zero[f]) for f in range(take["start"], take["end"] + 1)]
        if not any(hidden for _, hidden in states):
            continue
        previous = None
        for frame, hidden in states:
            if hidden != previous:
                for prop in HIDE[:1] if obj.name in faces else HIDE:
                    setattr(obj, prop, hidden)
                    obj.keyframe_insert(prop, frame=frame)
                previous = hidden
        for curve in fcurves(obj.animation_data.action):
            if curve.data_path in HIDE:
                for key in curve.keyframe_points:
                    key.interpolation = "CONSTANT"


def face_material(layers):
    """One material holding every layer's artwork, chosen by a Value node driven by the selector."""
    sources = []
    for obj in layers:
        need(obj.type == "MESH" and len(obj.material_slots) == 1 and obj.material_slots[0].material,
             f"{obj.name} needs one face material")
        tree = obj.material_slots[0].material.node_tree
        images = [n for n in tree.nodes if n.type == "TEX_IMAGE" and n.image and n.outputs["Color"].is_linked]
        need(len(images) == 1, f"{obj.name} needs one linked face image")
        sources.append(images[0])
    material = layers[0].material_slots[0].material.copy()
    material.name = f"{layers[0].name} faces"
    tree, links = material.node_tree, material.node_tree.links
    first = tree.nodes[sources[0].name]
    first.name = first.label = "Face 0"
    vector = first.inputs["Vector"].links[0].from_socket if first.inputs["Vector"].is_linked else None
    color_targets = [link.to_socket for link in first.outputs["Color"].links]
    alpha_targets = [link.to_socket for link in first.outputs["Alpha"].links]
    if not alpha_targets:
        # Unused alpha is only safe to wire in when the artwork is opaque.
        for source in sources:
            pixels = numpy.empty(len(source.image.pixels), numpy.float32)
            source.image.pixels.foreach_get(pixels)
            need(pixels[3::4].min() >= .999, f"{source.image.name} has transparency the import ignores")
        surface = color_targets[0].node
        need("Alpha" in surface.inputs and not surface.inputs["Alpha"].is_linked, "Face shader has no free Alpha")
        alpha_targets = [surface.inputs["Alpha"]]
    selector = tree.nodes.new("ShaderNodeValue")
    selector.name = selector.label = "Face Selector"
    color, alpha = first.outputs["Color"], first.outputs["Alpha"]
    for index, source in enumerate(sources[1:], 1):
        image = tree.nodes.new("ShaderNodeTexImage")
        image.name = image.label = f"Face {index}"
        image.image, image.interpolation, image.extension = source.image, source.interpolation, source.extension
        if vector:
            links.new(vector, image.inputs["Vector"])
        test = tree.nodes.new("ShaderNodeMath")
        test.operation = "COMPARE"
        links.new(selector.outputs[0], test.inputs[0])
        test.inputs[1].default_value, test.inputs[2].default_value = index, .5
        mixed = []
        for kind, a, b in (("RGBA", color, image.outputs["Color"]), ("FLOAT", alpha, image.outputs["Alpha"])):
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type = kind
            sockets = {s.identifier: s for s in mix.inputs}
            suffix = "Color" if kind == "RGBA" else "Float"
            links.new(test.outputs[0], sockets["Factor_Float"])
            links.new(a, sockets[f"A_{suffix}"])
            links.new(b, sockets[f"B_{suffix}"])
            mixed.append(next(s for s in mix.outputs if s.identifier == f"Result_{suffix}"))
        color, alpha = mixed
    for output, targets in ((color, color_targets), (alpha, alpha_targets)):
        for target in targets:
            links.new(output, target)
    return material, selector


def bind_faces(scene, take, zero):
    """Turn baked face layers into the native selector form. Each layer keeps its own scale keys."""
    bindings = []
    frames = range(take["start"], take["end"] + 1)
    for names in take.get("faces", []):
        layers = [node(scene, name) for name in names]
        owner = layers[0].parent
        need(owner and all(o.parent == owner for o in layers), f"Face layers {names} need one shared parent")
        prop = f"{names[0]} selector"
        values = []
        for frame in frames:
            shown = [i for i, name in enumerate(names) if name not in zero[frame]]
            need(len(shown) <= 1, f"Several faces of {names[0]} show at frame {frame}")
            values.append(shown[0] if shown else values[-1] if values else 0)
        material, selector = face_material(layers)
        for obj in layers:
            obj.material_slots[0].material = material
        owner[prop] = values[0]
        keys = []
        for frame, value in zip(frames, values):
            if not keys or keys[-1]["value"] != value:
                owner[prop] = value
                owner.keyframe_insert(f'["{prop}"]', frame=frame)
                keys.append({"frame": frame, "value": value})
        for curve in fcurves(owner.animation_data.action):
            if curve.data_path == f'["{prop}"]':
                for key in curve.keyframe_points:
                    key.interpolation = "CONSTANT"
        driver = selector.outputs[0].driver_add("default_value").driver
        driver.type = "SCRIPTED"
        variable = driver.variables.new()
        variable.name = "face"
        variable.targets[0].id = owner
        variable.targets[0].data_path = f'["{prop}"]'
        driver.expression = "face"
        bindings.append({"owner": owner.name, "property": prop, "mesh": names[0], "material_slot": 0,
                         "selector_node": selector.name,
                         "decal_nodes": {name: f"Face {i}" for i, name in enumerate(names)}, "keys": keys})
    return bindings


def add_limits(scene, take, targets, poses):
    """Add declared rotation limits, then prove they never act on the performance."""
    for owner, bone, spec in targets:
        target = owner.pose.bones[bone] if bone else owner
        limit = target.constraints.new("LIMIT_ROTATION")
        limit.name = spec["constraint"]
        need(limit.name == spec["constraint"], f"Duplicate constraint {spec['constraint']}")
        limit.owner_space = "LOCAL"
        limit.use_transform_limit = True
        axis = spec["axis"]
        setattr(limit, f"use_limit_{axis}", True)
        setattr(limit, f"min_{axis}", math.radians(spec["min_deg"]))
        setattr(limit, f"max_{axis}", math.radians(spec["max_deg"]))
    for frame, before in poses.items():
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        for (owner, bone, spec), matrix in zip(targets, before):
            after = world(scene, graph, owner, bone)
            need(max(abs(after[i][j] - matrix[i][j]) for i in range(4) for j in range(4)) <= 1e-5,
                 f"{spec['constraint']} clamps the performance at frame {frame}. Repair the pose in Three.js")
    return [spec["constraint"] for _, _, spec in targets]


def stage_motion(path, reference, output, *, workprint):
    """Create an isolated motion source. Keep the approved production file intact."""
    need(bpy.app.background, "Use a separate background Blender process")
    need(workprint is not None, "Stage needs --workprint")
    if output.exists():
        raise FileExistsError(output)
    take, glb, hashes = inputs(path)
    need_triangles(glb)
    record = read_json(workprint)
    check_binding(record, hashes)
    movie = workprint.with_name("rough-cut.mp4")
    need(movie.is_file() and file_sha256(movie) == record["movie_sha256"], "Missing or changed reviewed movie")
    with reference.open(encoding="utf-8") as stream:
        header(stream, take, hashes)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = take["start"], take["end"]
    scene.render.fps, scene.render.fps_base = take["fps"], 1
    scene.render.resolution_x, scene.render.resolution_y = take["width"], take["height"]
    scene.render.resolution_percentage = 100
    need("FINISHED" in bpy.ops.import_scene.gltf(filepath=str(glb)), "GLB import failed")
    snap_keys()
    # Importer creates an active action at time zero and a stashed NLA strip.
    # Use only the strip, aligned once to the original absolute frame numbers.
    for obj in scene.objects:
        keys = getattr(obj.data, "shape_keys", None)
        for owner in (obj, keys):
            anim = getattr(owner, "animation_data", None)
            if not anim or not anim.action:
                continue
            need(len(anim.nla_tracks) == 1 and len(anim.nla_tracks[0].strips) == 1, "Expected one clip")
            track = anim.nla_tracks[0]
            anim.action = None
            track.lock = track.mute = False
            strip = track.strips[0]
            strip.action_frame_end = round(strip.action_frame_end)
            strip.action_frame_start = round(strip.action_frame_start)
            strip.frame_start = take["start"] + strip.action_frame_start
    for shot in take["shots"]:
        cam = node(scene, shot["camera"])
        need(cam.type == "CAMERA", "Missing shot camera")
        scene.timeline_markers.new(shot["id"], frame=shot["start"]).camera = cam
    scene.camera = scene.objects[take["shots"][0]["camera"]]
    for mark in take.get("marks", []):
        scene.timeline_markers.new(mark["label"], frame=mark["frame"])
    for name in take["controls"]:
        node(scene, name)
    targets = limit_targets(scene, take)
    zero, poses = scan(scene, take, targets)
    switches = check_witnesses(scene, take, zero)
    events = check_events(path, take, zero, switches)
    limits = add_limits(scene, take, targets, poses)
    key_hidden(scene, take, zero)
    faces = bind_faces(scene, take, zero)
    key_zoom(scene, take)
    key_focus(scene, take)
    output.mkdir(parents=True)
    dest = output / "transfer.blend"
    scene.frame_set(take["start"])
    bpy.ops.file.pack_all()
    need("FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True), "Save failed")
    opened = bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
    need("FINISHED" in opened and Path(bpy.data.filepath).resolve() == dest.resolve(),
         "Failed to reopen saved transfer")
    result = compare(path, reference, bpy.context.scene)
    check_binding(result, hashes)
    result.update(movie_sha256=record["movie_sha256"], events_sha256=events, faces=faces, limits=limits,
                  blend_sha256=file_sha256(dest))
    return write_record(output / "transfer.json", result)


def animated(obj):
    """Channels that move or switch the object, other than the hide keys stage adds."""
    data = obj.animation_data
    actions = [data.action] if data and data.action else []
    actions += [s.action for t in (data.nla_tracks if data else ()) for s in t.strips if s.action]
    paths = {c.data_path for a in actions for c in fcurves(a)} - set(HIDE)
    return bool(paths or (data and data.drivers) or obj.constraints
                or (obj.pose and any(b.constraints for b in obj.pose.bones)))


def verify_binding(path, reference, transfer, output):
    """Run on the saved finishing file: bind it to the staged transfer and re-prove the motion there."""
    if output.exists():
        raise FileExistsError(output)
    need(bpy.data.filepath and not bpy.data.is_dirty, "Open the saved finishing file")
    take, _, hashes = inputs(path)
    record = read_json(transfer)
    check_binding(record, hashes)
    need(record["reference_sha256"] == file_sha256(reference), "Stale world reference")
    if "events" in take:
        need(record["events_sha256"] == file_sha256((path.parent / take["events"]).resolve()), "Stale events")
    scene = bpy.context.scene
    result = compare(path, reference, scene)
    listed = set(result["nodes"])
    unmapped = [o.name for o in scene.objects if o.name not in listed and animated(o)]
    for rig in (o for o in scene.objects if o.type == "ARMATURE"):
        marked = {o.parent_bone for o in rig.children if o.parent_type == "BONE" and o.name in listed}
        unmapped += [f"{rig.name}:{b.name}" for b in rig.data.bones if b.name not in marked]
    blend = Path(bpy.data.filepath)
    result.update(type="Blender binding evidence", blend=str(blend), blend_sha256=file_sha256(blend),
                  transfer_sha256=file_sha256(transfer), events_sha256=record["events_sha256"],
                  faces=record["faces"], limits=record["limits"], unmapped_controls=sorted(unmapped))
    return write_record(output, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, func, keys in (("stage", stage_motion, ("path", "reference", "output")),
                             ("verify", verify_binding, ("path", "reference", "transfer", "output")),
                             ("assemble", assemble_review, ("path", "manifest_path", "frames", "output"))):
        action = commands.add_parser(name)
        action.set_defaults(run=func)
        for key in keys:
            action.add_argument(key, type=Path)
        if name == "stage":
            action.add_argument("--workprint", type=Path, required=True)
        elif name == "assemble":
            action.add_argument("--sfx", type=Path)
    args = vars(parser.parse_args(sys.argv[sys.argv.index("--") + 1:]))
    print(args.pop("run")(**args))


if __name__ == "__main__":
    main()
