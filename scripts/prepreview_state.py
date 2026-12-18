"""Evaluated scene-state checks for the read-only Kreelux pre-preview audit."""

from math import acos, ceil, degrees, floor, isclose, isfinite, radians
from re import sub

from mathutils import Matrix, Vector

from prepreview_audience import INSTANCE_MODE, viewport_audience_parts


_LIMIT_ROLES = {
    "torso_bend",
    "hip_crouch",
    "shoulder_swing_l",
    "shoulder_swing_r",
    "leg_lift_l",
    "leg_lift_r",
}
_MAX_STEP_METERS = 0.25  # cap on a manifest's per-frame teleport value
_MAX_SPEED_MPS = 7.5  # 0.25 m/frame at 30 fps: 24 and 30 fps keep their old limits, 60 fps no longer loosens to 15 m/s
_MAGIC_SECONDS = (0.16, 0.25)  # anticipation to settle: 4-6 frames at 24 fps
_CUE_WINDOW_SECONDS = 0.1
_CUE_TURN_DEGREES = 2.0
_IDLE_WINDOW_SECONDS = 2.0
_IDLE_MIN_DEGREES = 1.0
_KEYED_LIMIT_SLACK_DEGREES = 1.0
_MIN_MOTION_DEGREES = 0.25
_COLLECTION_IDS = ("Audience", "StageProps", "BackgroundCharacters")
_EULER_ORDERS = {"XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"}
_EMOTIONS = {
    "neutral", "happy", "sad", "angry", "fearful", "surprised", "focused",
    "urgent", "panicked", "concerned", "excited", "determined",
}


def scene_fps(scene):
    return scene.render.fps / scene.render.fps_base


def magic_frames(fps):
    """Allowed anticipation-to-settle frame counts for 160-250 ms at this fps."""
    return ceil(_MAGIC_SECONDS[0] * fps - 1e-6), floor(_MAGIC_SECONDS[1] * fps + 1e-6)


def cue_window(event, fps):
    """Last frame of the 100 ms window in which a collective turn must reach 2 degrees."""
    return min(event["end"], event["cue"] + max(1, round(_CUE_WINDOW_SECONDS * fps)))


def _turn_degrees(a, b):
    return degrees(2 * acos(min(1.0, abs(a.dot(b)))))


def _rotation(matrix):
    return matrix.to_3x3().normalized().to_quaternion()


def _related(root, obj):
    while obj is not None:
        if obj == root:
            return True
        obj = obj.parent
    return False


def _pose_target(context, spec):
    obj = context.object(spec["owner"]).evaluated_get(context.depsgraph)
    bone_name = spec.get("bone")
    if bone_name is None:
        return obj, obj
    target = obj.pose.bones.get(bone_name) if obj.pose else None
    if target is None:
        raise ValueError(f"{obj.name!r} has no pose bone {bone_name!r}")
    return obj, target


def _world_matrix(obj, target):
    return obj.matrix_world if obj == target else obj.matrix_world @ target.matrix


def _local_rotation(obj, target):
    if obj == target:
        return obj.convert_space(matrix=obj.matrix_world, from_space="WORLD", to_space="LOCAL")
    return obj.convert_space(pose_bone=target, matrix=target.matrix, from_space="POSE", to_space="LOCAL")


def _action_phase(owner, expected, frame):
    data = owner.animation_data
    if data is None:
        return None
    if data.action and data.action.name == expected and (
        not data.action.slots or data.action_slot is not None
    ):
        return frame - data.action.frame_start
    tracks = [track for track in data.nla_tracks if not track.mute]
    solo = any(track.is_solo for track in tracks)
    if not data.use_nla:
        return None
    strips = (
        strip
        for track in tracks
        if track.is_solo or not solo
        for strip in track.strips
    )
    for strip in strips:
        if (
            strip.type == "CLIP" and not strip.mute and strip.frame_start <= frame <= strip.frame_end
            and strip.influence > 0.0 and strip.action is not None and strip.action.name == expected
            and (not strip.action.slots or strip.action_slot is not None)
        ):
            if strip.use_animated_time:
                return strip.strip_time - strip.action.frame_start
            direction = -1 if strip.use_reverse else 1
            return strip.action_frame_start - strip.action.frame_start + direction * (frame - strip.frame_start) / strip.scale
    return None


def _active_action(owner, expected, frame):
    return _action_phase(owner, expected, frame) is not None


def _check_blocky_limits(context, actor):
    limits = actor["limits"]
    root = context.object(actor["root"]).evaluated_get(context.depsgraph)
    if set(limits) != _LIMIT_ROLES:
        raise ValueError(f"{root.name!r} must bind all six Blocky limit roles")
    bindings = set()
    for role, spec in limits.items():
        obj, target = _pose_target(context, spec)
        binding = (obj.name, spec.get("bone"), spec["axis"])
        if binding in bindings or not _related(root, obj):
            raise ValueError(f"{root.name!r} has an invalid {role} control binding")
        bindings.add(binding)
        constraint = target.constraints.get(spec["constraint"])
        axis = spec["axis"]
        lower, upper = spec["min_deg"], spec["max_deg"]
        if axis not in ("x", "y", "z") or not -179.0 <= lower < upper <= 179.0:
            raise ValueError(f"{obj.name!r} has invalid {role} limit bounds")
        if not (
            constraint
            and constraint.type == "LIMIT_ROTATION"
            and constraint.owner_space == "LOCAL"
            and constraint.enabled
            and not constraint.mute
            and constraint.is_valid
            and constraint.use_transform_limit
            and constraint.influence >= 0.999
            and getattr(constraint, f"use_limit_{axis}")
            and isclose(getattr(constraint, f"min_{axis}"), radians(lower), abs_tol=1e-4)
            and isclose(getattr(constraint, f"max_{axis}"), radians(upper), abs_tol=1e-4)
        ):
            context.fail("RIG_LIMIT", f"{role} is missing its approved active local limit", (root.name, obj.name))
            continue
        local = _local_rotation(obj, target)
        order = constraint.euler_order
        if order not in _EULER_ORDERS:
            order = target.rotation_mode if target.rotation_mode in _EULER_ORDERS else "XYZ"
        angle = degrees(getattr(local.to_euler(order), axis))
        if not lower - 0.1 <= angle <= upper + 0.1:
            context.fail(
                "RIG_POSE", f"{role} is {angle:.2f}°, outside {lower}° to {upper}°", (root.name, obj.name)
            )
        # The constraint clamps by construction, so also measure the keyed, pre-constraint angle.
        basis = target.matrix_basis.to_3x3().normalized()
        keyed = basis.to_euler(order, target.rotation_euler) if target.rotation_mode in _EULER_ORDERS \
            else basis.to_euler(order)
        # Wrap so a key 360° away from an in-range angle, which the limit reads unclamped, passes.
        keyed = (degrees(getattr(keyed, axis)) + 180) % 360 - 180
        slack = _KEYED_LIMIT_SLACK_DEGREES
        if not lower - slack <= keyed <= upper + slack:
            context.fail("RIG_POSE", f"{role} is keyed beyond {lower}° to {upper}°, so its limit clamps it "
                         "into a freeze or snap", (root.name, obj.name))


def _property_path(prop):
    escaped = prop.replace("\\", "\\\\").replace('"', '\\"')
    return f'["{escaped}"]'


def _expression_curves(owner, prop):
    if owner.animation_data is None:
        return
    data = owner.animation_data
    path = _property_path(prop)
    bindings = [(data.action, data.action_slot)] if data.action else []
    if data.use_nla:
        tracks = [track for track in data.nla_tracks if not track.mute]
        solo = any(track.is_solo for track in tracks)
        bindings.extend(
            (strip.action, strip.action_slot)
            for track in tracks if not solo or track.is_solo
            for strip in track.strips
            if strip.type == "CLIP" and strip.action and not strip.mute
        )
    for action, slot in bindings:
        if slot is not None:
            for layer in action.layers:
                for strip in layer.strips:
                    if strip.type == "KEYFRAME":
                        for bag in strip.channelbags:
                            if bag.slot == slot:
                                yield from (curve for curve in bag.fcurves if curve.data_path == path)
        elif hasattr(action, "fcurves"):
            yield from (curve for curve in action.fcurves if curve.data_path == path)


def _feeds_surface(socket):
    outputs = [socket]
    visited = set()
    while outputs:
        current = outputs.pop()
        if current in visited:
            continue
        visited.add(current)
        for link in current.links:
            target = link.to_node
            if target.type == "OUTPUT_MATERIAL" and target.is_active_output:
                if link.to_socket.name == "Surface":
                    return True
            outputs.extend(target.outputs)
    return False


def _check_decal(context, actor, spec, selected, varying, shot_start):
    root = actor["root"]
    owner = context.object(spec["owner"])
    obj = owner.evaluated_get(context.depsgraph)
    if not _related(context.object(root).evaluated_get(context.depsgraph), obj):
        raise ValueError(f"{root!r} has an expression owner outside its actor hierarchy")
    actual = obj.get(spec["property"])
    if actual != selected["value"]:
        context.fail("EXPRESSION", f"selector was {actual!r}, expected {selected['value']!r} ({selected['emotion']})", (root,))
    mesh_name = spec["mesh"]
    if mesh_name not in actor["meshes"]:
        raise ValueError(f"{root!r} has an expression mesh outside its cast meshes")
    mesh = context.object(mesh_name)
    index = spec["material_slot"]
    if not 0 <= index < len(mesh.material_slots):
        raise ValueError(f"{root!r} has an invalid face material slot")
    material = mesh.material_slots[index].material
    tree = material.node_tree if material else None
    image_node = tree.nodes.get(selected["decal_node"]) if tree else None
    if (
        image_node is None or image_node.type != "TEX_IMAGE" or image_node.image is None
        or not all(_feeds_surface(image_node.outputs[name]) for name in ("Color", "Alpha"))
    ):
        context.fail("EXPRESSION_DECAL", "declared face artwork must feed color and alpha into the rendered surface", (root, mesh_name))
    if varying:
        node = tree.nodes.get(spec["selector_node"]) if tree else None
        path = node.outputs[0].path_from_id("default_value") if node and node.type == "VALUE" else None
        drivers = tree.animation_data.drivers if tree and tree.animation_data else ()
        track = next((curve for curve in drivers if curve.data_path == path), None)
        if (
            node is None or track is None or track.mute or not track.driver.is_valid
            or not _feeds_surface(node.outputs[0])
            or not any(
                target.id == owner and target.data_path == _property_path(spec["property"])
                for variable in track.driver.variables for target in variable.targets
            )
        ):
            context.fail("EXPRESSION_DRIVER", "face artwork switch is not driven by the actor's declared selector", (root, mesh_name))
        if shot_start:
            curves = tuple(_expression_curves(owner, spec["property"]))
            if not curves or any(
                curve.modifiers or any(key.interpolation != "CONSTANT" for key in curve.keyframe_points)
                for curve in curves
            ):
                context.fail("EXPRESSION_CURVE", "2D selector changes require clean CONSTANT keys", (root,))


def _check_pose_expression(context, actor, selected):
    root = context.object(actor["root"]).evaluated_get(context.depsgraph)
    if actor["kind"] != "creature" or not selected["controls"]:
        raise ValueError("modeled expression requires measured creature face, head or ear controls")
    for spec in selected["controls"]:
        obj, target = _pose_target(context, spec)
        lower, upper = spec["min_deg"], spec["max_deg"]
        if not _related(root, obj) or not -179 <= lower <= upper <= 179 or upper - lower > 30:
            raise ValueError("modeled expression requires bounded angles on its own actor controls")
        if spec["axis"] not in ("x", "y", "z"):
            raise ValueError("modeled expression requires an X, Y or Z axis")
        matrix = _local_rotation(obj, target)
        angle = degrees(getattr(matrix.to_euler('XYZ'), spec["axis"]))
        if not lower - 0.1 <= angle <= upper + 0.1:
            context.fail("EXPRESSION_POSE", f"{selected['emotion']} control is outside the approved pose interval", (root.name, obj.name))


def _check_expression(context, shot, actor, frame):
    root, spec = actor["root"], actor["expressions"]
    keys = spec["keys"]
    if len(keys) < 1 or keys[0]["frame"] != shot["start"] or keys[-1]["frame"] != shot["end"]:
        raise ValueError(f"{root!r} needs explicit starting and ending expression keys")
    previous_frame = shot["start"] - 1
    selected = keys[0]
    for key in keys:
        if not previous_frame < key["frame"] <= shot["end"]:
            raise ValueError(f"{root!r} has invalid expression key ordering")
        if key["emotion"] not in _EMOTIONS:
            raise ValueError(f"{root!r} has an unrecognized emotion label")
        if type(key["mouth_open"]) is not bool:
            raise ValueError(f"{root!r} has invalid expression selector data")
        previous_frame = key["frame"]
        if key["frame"] <= frame:
            selected = key
    mode = spec.get("mode", "decal")
    if mode == "decal":
        values = {key["value"] for key in keys if type(key["value"]) is int}
        if not values or any(type(key["value"]) is not int for key in keys):
            raise ValueError("decal keys require integer selector values")
        _check_decal(context, actor, spec, selected, len(values) > 1, frame == shot["start"])
    elif mode == "pose":
        _check_pose_expression(context, actor, selected)
    else:
        raise ValueError(f"unknown expression mode {mode!r}")
    for start, end in spec["shouts"]:
        if not shot["start"] <= start <= end <= shot["end"]:
            raise ValueError(f"{root!r} has an out-of-shot shout range")
        if start <= frame <= end and (mode != "decal" or not selected["mouth_open"]):
            context.fail("SHOUT_DECAL", "audible shouted line lacks a mouth-open decal", (root,))


def _check_persistence(context, shot, state, cast):
    declared = set()
    audience_roots = set()
    collections = {coll.name: coll for coll in context.scene.collection.children_recursive}
    declared_collections = set()
    native = getattr(context, "native_audience", None)
    viewport = viewport_audience_parts(context, native["roots"]) if native else {}
    for item in state["persistent"]:
        name = item["collection"]
        logical_id = item.get("id", name)
        collection = collections.get(name)
        members = item["members"]
        member_ids = item.get("member_ids", members)
        if (
            collection is None or not logical_id or not members or logical_id in declared
            or len(members) != len(set(members)) or len(members) != len(set(member_ids))
            or len(members) != len(member_ids)
        ):
            context.fail("PERSISTENT_COLLECTION", "missing, unpopulated or duplicate persistent collection", (name,))
            continue
        declared.add(logical_id)
        declared_collections.add(name)
        expected = set(members)
        audience = set(item["audience_roots"])
        mode = item.get("member_mode", "direct_meshes")
        if mode == INSTANCE_MODE:
            if native is None or not expected <= native["roots"]:
                raise ValueError(f"{name!r} has no native instance evidence")
            block_key = ("persistent", shot["block"], logical_id)
            signature = (tuple(sorted(member_ids)), tuple(sorted(member_ids)))
            if context.previous.setdefault(block_key, signature) != signature:
                context.fail("COLLECTION_PARITY", "persistent seat IDs changed within the time/location block", (name,))
            for root in sorted(expected):
                seat = native["seats"][root]
                required = [seat["seat_support"], *(set(names) for names in seat["variation"].values() if names)]
                render_parts = native["parts"].get(root, set())
                viewport_parts = viewport.get(root, set())
                if (root not in native["visible"] or not context.is_viewport_visible(context.object(root))
                        or any(not (names & render_parts and names & viewport_parts) for names in required)):
                    context.fail("PERSISTENT_HIDDEN", "exact native audience meshes must stay visible in viewport and render",
                                 (name, root))
            count = len(audience & native["visible"])
            if count != len(audience):
                context.fail("AUDIENCE_COUNT", f"render-visible audience count {count}, expected {len(audience)}", (name,))
            audience_roots.update(audience)
            continue
        if mode != "direct_meshes":
            raise ValueError(f"{name!r} uses an unknown persistent member mode {mode!r}")
        actual = {obj.name for obj in collection.all_objects if obj.type == "MESH"}
        if any(root not in cast for root in audience):
            raise ValueError(f"{name!r} includes an audience root outside the shot cast")
        audience_ids = {cast[root].get("id", root) for root in audience}
        if len(audience_ids) != len(audience):
            raise ValueError(f"{name!r} uses duplicate logical audience IDs")
        block_key = ("persistent", shot["block"], logical_id)
        signature = (tuple(sorted(member_ids)), tuple(sorted(audience_ids)))
        pinned = context.previous.setdefault(block_key, signature)
        if pinned != signature or not expected <= actual:
            context.fail("COLLECTION_PARITY", "persistent member set differs within the time/location block or scene", (name,))
        unexpected = tuple(sorted(obj.name for obj in collection.all_objects
                                  if obj.type == "MESH" and obj.name not in expected and context.is_visible(obj)))
        if unexpected:
            context.fail("COLLECTION_SCOPE", "visible persistent collection members lack declared identities", (name, *unexpected))
        for object_name in expected & actual:
            obj = context.object(object_name)
            if not (context.is_visible(obj) and context.is_viewport_visible(obj)):
                context.fail("PERSISTENT_HIDDEN", "persistent member must stay visible to the viewport and render", (name, object_name))
        if logical_id == "Audience" and not audience:
            context.fail("EMPTY_AUDIENCE", "occupied Audience requires a nonempty cast roster", (name,))
        count = sum(
            any(mesh in expected and context.is_visible(context.object(mesh)) for mesh in cast[root]["meshes"])
            for root in audience
        )
        if count != len(audience):
            context.fail("AUDIENCE_COUNT", f"render-visible audience count {count}, expected {len(audience)}", (name,))
        audience_roots.update(audience)
    existing = {name for name, collection in collections.items() if name in _COLLECTION_IDS and bool(collection.all_objects)}
    continuity_key = ("persistent-names", shot["block"])
    if existing - declared_collections or context.previous.setdefault(continuity_key, declared) != declared:
        context.fail("COLLECTION_PARITY", "persistent collection declarations changed within the time/location block")
    occupied = state.get("occupied_audience", False)
    if type(occupied) is not bool:
        raise ValueError("occupied_audience must be boolean")
    if occupied and not audience_roots:
        context.fail("EMPTY_AUDIENCE", "occupied room has no audience roster after visibility checks")
    return audience_roots


def _standing_coverage(context, state, audience, seated, cast):
    """Validate explicitly marked direct-mesh residents in the support's moving frame."""
    bindings = state.get("standing", [])
    covered, marks, feet = set(), set(), set()
    occupied = []
    dg = context.depsgraph
    scale = context.meters_per_unit
    for item in bindings:
        name = item["root"]
        actor = cast[name]
        mark_name = item["anchor"]
        soles = item["feet"]
        if (name in seated or name in covered or name not in audience
                or name in (getattr(context, "native_audience", None) or {}).get("roots", ())
                or mark_name in marks or mark_name in seated.values()
                or len(soles) != 2 or len(set(soles)) != 2 or feet.intersection(soles)
                or not set(soles).issubset(actor["meshes"])):
            raise ValueError(f"Invalid standing roster or duplicate support for {name!r}")
        root = context.object(name)
        mark = context.object(mark_name)
        floor_obj = context.object(item["support"])
        home = context.object(item["home"])
        if (mark.type != "EMPTY" or mark == root or mark.parent != home or root.parent != home
                or mark.constraints or mark.animation_data or floor_obj.parent != home
                or floor_obj.type != "MESH" or not context.is_visible(floor_obj)):
            raise ValueError(f"Independent fixed standing mark and visible home floor required for {name!r}")
        loc = root.evaluated_get(dg).matrix_world.translation
        target = mark.evaluated_get(dg).matrix_world.translation
        gap = (loc - target).length * scale
        if not isfinite(gap) or gap > 0.02:
            context.fail("STANDING_ANCHOR", f"Standing mark error {gap:.5f} m", (name, mark_name))
        for other, position in occupied:
            if (position - target).length * scale <= 0.04:
                context.fail("STANDING_SPACING", "Overlapping standing marks", (name, other))
        occupied.append((name, target.copy()))
        support = floor_obj.evaluated_get(dg)
        inverse = support.matrix_world.inverted()
        up = (home.evaluated_get(dg).matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
        for mesh_name in soles:
            obj = context.object(mesh_name)
            if obj.type != "MESH" or not context.is_visible(obj):
                raise ValueError(f"Missing visible foot {mesh_name!r}")
            mesh = obj.evaluated_get(dg)
            points = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
            low = min(p.dot(up) for p in points)
            patch = [p for p in points if (p.dot(up) - low) * scale <= .001]
            center = sum(patch, Vector()) / len(patch)
            start = inverse @ (center + up * (.05 / scale))
            ok, hit, normal, _ = support.ray_cast(start, inverse.to_3x3() @ -up)
            gap = (low - (support.matrix_world @ hit).dot(up)) * scale if ok else float("inf")
            if (not isfinite(gap) or gap < -.001 or gap > .01
                    or (inverse.to_3x3().transposed() @ normal).normalized().dot(up) < .5):
                context.fail("STANDING_CONTACT", f"Foot support error {gap:.5f} m", (name, mesh_name, floor_obj.name))
        covered.add(name)
        marks.add(mark_name)
        feet.update(soles)
    return covered


def _transfer_contact(context, actor, body, support, grip=False):
    """Sample the actual rendered palm/sole against a separate contact mesh."""
    from mathutils.bvhtree import BVHTree

    source, surface = context.object(body), context.object(support)
    if (body not in actor["meshes"] or support in actor["meshes"]
            or not all(o.type == "MESH" and context.is_visible(o) for o in (source, surface))):
        raise ValueError("Require independent visible support and actor geometry")
    dg = context.depsgraph
    obj, mesh = (o.evaluated_get(dg) for o in (source, surface))
    scale = context.meters_per_unit
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    verts = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    tree = BVHTree.FromPolygons(verts, [p.vertices[:] for p in mesh.data.polygons])
    if grip:
        gap = min(tree.find_nearest(pt)[3] for pt in pts) * scale
        limit = .02
    else:
        low = min(pt.z for pt in pts)
        gaps = []
        for pt in pts:
            if (pt.z - low) * scale > .001:
                continue
            hit, normal, _, _ = tree.ray_cast(pt + Vector((0, 0, .04/scale)), Vector((0, 0, -1)))
            if hit is not None and normal.z >= .5:
                gaps.append((pt.z - hit.z) * scale)
        gap = min(gaps, default=float("inf"))
        limit = .01
    if not isfinite(gap) or not -.001 <= gap <= limit:
        context.fail("TRANSFER_CONTACT", f"Measured {gap:.5f} m to support", (actor["root"], body, support))


def _seat_exit(context, transfer, actor, frame, bounds):
    """Enforce overlapping support from seat lift through two-foot landing."""
    a, b, c, d, e, f = (transfer[key] for key in (
        "lift", "reach", "step", "plant", "release", "land"))
    if (not all(type(x) is int for x in (a,b,c,d,e,f)) or
            not bounds[0] < a <= b <= c < d <= e < f <= bounds[1]):
        raise ValueError("Seat exit must be fully inside the shot in support order")
    left, right = transfer["soles"]
    if len({left, right, transfer["palm"]}) != 3 or len(set(
            transfer[k] for k in ("floor", "rail", "board", "landing"))) != 4:
        raise ValueError("Require independent limbs and supports")
    if frame < a:
        return False
    if frame < c:
        _transfer_contact(context, actor, right, transfer["floor"])
    if b <= frame <= e:
        _transfer_contact(context, actor, transfer["palm"], transfer["rail"], True)
    if c <= frame < d:
        _transfer_contact(context, actor, left, transfer["board"])
    if frame >= d:
        _transfer_contact(context, actor, right, transfer["landing"])
    if frame >= f:
        _transfer_contact(context, actor, left, transfer["landing"])
    return True


def _check_seating(context, state, audience_roots, cast=None, frame=None, bounds=None):
    seated = {}
    rows = {}
    for item in state["seating"]:
        name, max_gap = item["root"], item["max_gap_m"]
        root = context.object(name).evaluated_get(context.depsgraph)
        anchor = context.object(item["anchor"]).evaluated_get(context.depsgraph)
        native = name in (getattr(context, "native_audience", None) or {}).get("roots", ())
        chair = context.object(item["chair"])
        backrest = None if native else context.object(item["backrest"]).evaluated_get(context.depsgraph)
        if name in seated or not 0.0 < max_gap <= 0.02 or anchor.type != "EMPTY":
            raise ValueError(f"{name!r} has an invalid seat binding")
        seated[name] = anchor.name
        row, index = item["row"], item["seat"]
        if not isinstance(row, str) or not row or type(index) is not int or index < 1:
            raise ValueError(f"{name!r} has an invalid row or seat")
        rows.setdefault(row, []).append((index, name))
        if not native and (not context.is_visible(chair) or not backrest.rigid_body or not backrest.rigid_body.enabled):
            context.fail("SEAT_COLLIDER", "visible seat and enabled backrest collider required", (name, chair.name, backrest.name))
        gap = (root.matrix_world.translation - anchor.matrix_world.translation).length * context.meters_per_unit
        leaving = False
        if "transfer" in item:
            if native or name in audience_roots or frame is None or not bounds:
                raise ValueError("Seat departure requires a timed foreground actor")
            leaving = _seat_exit(context, item["transfer"], cast[name], frame, bounds)
        if not leaving and gap > max_gap:
            context.fail("SEAT_ANCHOR", f"root is {gap:.3f} m from the seat anchor", (name, anchor.name))
    standing = _standing_coverage(context, state, audience_roots, seated, cast) if state.get("standing") else set()
    if audience_roots - standing - seated.keys() or len(set(seated.values())) != len(seated):
        context.fail("SEAT_COVERAGE", "every audience actor needs a unique seat anchor")
    pairs = {frozenset(names) for names in state["crowd_pairs"]}
    for seats in rows.values():
        if len({index for index, _ in seats}) != len(seats):
            raise ValueError("repeated seat number in a crowd row")
        seats.sort()
        pairs.update(frozenset((a[1], b[1])) for a, b in zip(seats, seats[1:]))
    return pairs


def _mesh_variant(obj):
    dimensions = tuple(round(max(p[axis] for p in obj.bound_box) - min(p[axis] for p in obj.bound_box), 3) for axis in range(3))
    materials = []
    for slot in obj.material_slots:
        material = slot.material
        if material is None:
            continue
        colors, images = [], []
        if material.node_tree:
            for node in material.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    colors.append(tuple(round(v, 3) for v in node.inputs["Base Color"].default_value))
                if node.type == "TEX_IMAGE" and node.image:
                    images.append(sub(r"\.\d{3}$", "", node.image.name))
        materials.append((tuple(round(v, 3) for v in material.diffuse_color), tuple(colors), tuple(images)))
    return len(obj.data.vertices), len(obj.data.polygons), dimensions, tuple(materials)


def _native_crowd_frame(context, shot, frame, native):
    phases = {}
    variants = {}
    if not native:
        return phases, variants
    for root in native["visible"]:
        seat = native["seats"][root]
        obj = context.object(root)
        source = obj.instance_collection.all_objects
        idle = seat.get("idle")
        if idle:
            owner = obj if idle["owner"] == root else source[idle["owner"]]
            phase = _action_phase(owner.evaluated_get(context.depsgraph), idle["action"], frame)
        else:
            phase = None
        if phase is None:
            context.fail("CROWD_IDLE", "native spectator has no active declared idle/reaction Action", (root,))
        else:
            phases[root] = (sub(r"\.\d{3}$", "", idle["action"]), phase)
        pieces = tuple(
            tuple(sorted(_mesh_variant(source[name]) for name in seat["variation"][label]))
            for label in ("hair", "outfit", "accessory")
        )
        scale = tuple(round(v, 2) for v in obj.evaluated_get(context.depsgraph).matrix_world.to_scale())
        variants[root] = (pieces, scale)

        motion = native["motion"].get(root, {})
        key = ("native-idle", shot["id"], root)
        baseline, changed = context.previous.get(key, ({}, False))
        changed |= any(
            abs(a - b) > 0.001
            for part in baseline.keys() & motion.keys()
            if len(baseline[part]) == len(motion[part])
            for a, b in zip(baseline[part], motion[part])
        )
        for part, values in motion.items():
            baseline.setdefault(part, values)
        context.previous[key] = (baseline, changed)
        if (getattr(context, "complete_shot", True) and frame == shot["end"] and not changed
                and shot["end"] > shot["start"]):
            context.fail("CROWD_FROZEN", "no evaluated native spectator movement anywhere in the shot", (root,))

        # A change of LOD is not animation. Compare only like-for-like native parts.
        window_key = ("native-idle-window", shot["id"], root)
        if root not in native["in_crop"]:
            context.previous.pop(window_key, None)
            continue
        rotations = {name: _rotation(Matrix(tuple(values[i:i + 4] for i in range(0, 16, 4))))
                     for name, values in motion.items()}
        reference, since, last = context.previous.get(window_key, ({}, frame, frame - 1))
        if frame != last + 1 or any(
            _turn_degrees(reference[name], rotations[name]) >= _IDLE_MIN_DEGREES
            for name in reference.keys() & rotations.keys()
        ):
            reference, since = {}, frame
        for name, rotation in rotations.items():
            reference.setdefault(name, rotation)
        context.previous[window_key] = (reference, since, frame)
        if frame - since >= _IDLE_WINDOW_SECONDS * scene_fps(context.scene):
            context.fail("CROWD_FROZEN", "less than 1° of evaluated native motion over 2 s on screen", (root,))
    return phases, variants


def _check_crowd_actions(context, shot, frame, cast, pairs):
    visible_background = {
        root for root, actor in cast.items()
        if (actor["role"] == "background" or actor["kind"] == "creature")
        and any(context.is_visible(context.object(name)) for name in actor["meshes"])
    }
    native = getattr(context, "native_audience", None)
    native_roots = set(native["roots"]) if native else set()
    native_visible = set(native["visible"]) if native else set()
    phases, native_variants = _native_crowd_frame(context, shot, frame, native)
    for root in visible_background:
        actor = cast[root]
        idle = actor["idle"]
        owner = context.object(idle["owner"]).evaluated_get(context.depsgraph)
        if not _related(context.object(root).evaluated_get(context.depsgraph), owner):
            raise ValueError(f"idle for {root!r} targets a different actor")
        phase = _action_phase(owner, idle["action"], frame)
        if phase is None:
            context.fail("CROWD_IDLE", "declared idle/reaction Action is not active on its actor", (root, owner.name))
        else:
            phases[root] = (sub(r"\.\d{3}$", "", idle["action"]), phase)
        # Capture evaluated joint bases, including independent object controls on animal rigs.
        motion = [
            component for row in owner.matrix_world for component in row
        ]
        if owner.pose:
            motion.extend(component for bone in owner.pose.bones for row in bone.matrix for component in row)
        else:
            motion.extend(
                component
                for child in owner.children_recursive
                for row in child.evaluated_get(context.depsgraph).matrix_local
                for component in row
            )
        expression = actor["expressions"]
        if expression.get("mode", "decal") == "decal":
            evaluated = context.object(expression["owner"]).evaluated_get(context.depsgraph)
            motion.append(evaluated[expression["property"]])
        baseline, changed = context.previous.get(("idle", shot["id"], root), (motion, False))
        changed |= any(abs(a - b) > 0.001 for a, b in zip(baseline, motion))
        context.previous[("idle", shot["id"], root)] = (baseline, changed)
        if getattr(context, "complete_shot", True) and frame == shot["end"] and not changed and shot["end"] > shot["start"]:
            context.fail("CROWD_FROZEN", "no evaluated idle motion or blink anywhere in the shot", (root,))
        # Every 2 s of continuous on-screen time needs at least 1 degree of bone motion.
        if owner.pose:
            rotations = [_rotation(bone.matrix) for bone in owner.pose.bones]
        else:
            rotations = [_rotation(child.evaluated_get(context.depsgraph).matrix_local)
                         for child in owner.children_recursive]
        rotations.append(_rotation(owner.matrix_world))
        # The span is the longest run of recent poses that all lie within 1° of each other,
        # so the result does not depend on the idle's phase at the start of the span.
        window = _IDLE_WINDOW_SECONDS * scene_fps(context.scene)
        window_key = ("idle-window", shot["id"], root)
        span, reported, last = context.previous.get(window_key, ([], False, frame - 1))
        if frame != last + 1:
            span, reported = [], False
        for index in range(len(span) - 1, -1, -1):
            if any(_turn_degrees(a, b) >= _IDLE_MIN_DEGREES for a, b in zip(span[index], rotations)):
                span, reported = span[index + 1:], False
                break
        span = [*span, rotations][-(int(window) + 1):]
        if len(span) > window and not reported:
            context.fail("CROWD_FROZEN", "less than 1° of bone motion over 2 s on screen", (root,))
            reported = True
        context.previous[window_key] = (span, reported, frame)
    for pair in pairs:
        if len(pair) != 2 or not pair <= (cast.keys() | native_roots):
            raise ValueError("crowd pair must contain two different shot cast or native seated roots")
        if not pair <= (visible_background | native_visible):
            continue
        first, second = sorted(pair)
        if first in phases and second in phases:
            name_a, phase_a = phases[first]
            name_b, phase_b = phases[second]
            if name_a == name_b and abs(phase_a - phase_b) < 1.0:
                context.fail("CROWD_IDLE_PHASE", "adjacent actors share the same Action without a phase offset", (first, second))
        signatures = []
        for root in sorted(pair):
            if root in native_roots:
                signatures.append(native_variants[root])
                continue
            actor = cast[root]
            variation = actor["variation"]
            pieces = []
            for label in ("hair", "outfit", "accessory"):
                named_meshes = variation[label]
                if not set(named_meshes) <= set(actor["meshes"]):
                    raise ValueError(f"{root!r} lists non-cast variation meshes")
                pieces.append(tuple(sorted(_mesh_variant(context.object(name)) for name in named_meshes)))
            obj = context.object(root).evaluated_get(context.depsgraph)
            # World position and camera-facing yaw cannot make duplicate assets distinct.
            scale = tuple(round(v, 2) for v in obj.matrix_world.to_scale())
            signatures.append((tuple(pieces), scale))
        same_native_source = (
            pair <= native_roots and native["seats"][first]["source"] == native["seats"][second]["source"]
            and signatures[0][1] == signatures[1][1]
        )
        if signatures[0] == signatures[1] or same_native_source:
            context.fail("CROWD_CLONE", "adjacent actors repeat the same hair, outfit, accessory and scale", (first, second))


def _check_collective(context, shot, state, frame, cast):
    for number, event in enumerate(state["collective"]):
        roots, controls = event["roots"], event["controls"]
        if (
            len(roots) < 2 or len(roots) != len(set(roots)) or len(roots) != len(controls)
            or set(roots) - cast.keys()
            or not shot["start"] <= event["baseline"] == event["cue"] - 1 < event["cue"] <= event["end"] <= shot["end"]
            or not _MIN_MOTION_DEGREES <= event["min_turn_deg"] <= 180
            or not 0 < event["max_error_deg"] <= 30
        ):
            raise ValueError("collective reaction must bind in-shot actors, a preceding baseline and a cue")
        for root, spec in zip(roots, controls):
            obj, target = _pose_target(context, spec)
            if not _related(context.object(root).evaluated_get(context.depsgraph), obj):
                raise ValueError(f"{root!r} has a collective motion control on a different actor")
            window = cue_window(event, scene_fps(context.scene))
            if frame not in (event["baseline"], event["cue"], window, event["end"]):
                continue
            facing = _world_matrix(obj, target).to_quaternion() @ Vector(spec["forward"])
            focus = context.object(event["target"]).evaluated_get(context.depsgraph)
            direction = focus.matrix_world.translation - _world_matrix(obj, target).translation
            if min(facing.length, direction.length) < 1e-6:
                raise ValueError("collective reaction forward vector or target direction is zero")
            key = ("collective", shot["id"], number, root)
            if frame == event["baseline"]:
                context.previous[key] = facing
                continue
            turn = degrees(context.previous[key].angle(facing))
            # A snap starts on the cue; an eased turn reaches 2 degrees within 100 ms.
            if frame == event["cue"] and turn >= _MIN_MOTION_DEGREES:
                context.previous[(*key, "started")] = True
            if frame == window and turn < _CUE_TURN_DEGREES and not context.previous.get((*key, "started")):
                context.fail("COLLECTIVE_CUE", "declared head/root did not start rotating on the cue "
                             "(2° within 100 ms)", (root,))
            if frame == event["end"] and (
                turn < event["min_turn_deg"] or degrees(direction.angle(facing)) > event["max_error_deg"]
            ):
                context.fail("COLLECTIVE_TARGET", "declared head/root did not turn toward the target", (root, focus.name))


def _check_wardrobe_slots(context, state):
    """Count visible alternatives once per wardrobe item, regardless of geometry."""
    slots = state.get("wardrobe_slots", [])
    if not isinstance(slots, list):
        raise ValueError("wardrobe_slots must be a list")
    seen = set()
    for record in slots:
        root = context.object(record["root"])
        label = record["slot"]
        if not isinstance(label, str) or not label.strip() or (root.name, label) in seen:
            raise ValueError("wardrobe slot labels must be nonempty and unique per actor")
        seen.add((root.name, label))
        items = record["items"]
        if not isinstance(items, list) or len(items) < 2:
            raise ValueError("wardrobe slot requires at least two item groups")
        seen_meshes = set()
        active = []
        for item in items:
            if not isinstance(item, list) or not item or not all(isinstance(name, str) and name.strip() for name in item):
                raise ValueError("each wardrobe item requires a nonempty list of exact mesh names")
            if len(set(item)) != len(item) or seen_meshes.intersection(item):
                raise ValueError("a mesh can only occur once in a wardrobe slot")
            seen_meshes.update(item)
            meshes = [context.object(name) for name in item]
            if any(mesh.type != "MESH" for mesh in meshes):
                raise ValueError("wardrobe item names must refer to mesh objects")
            visible = [mesh.name for mesh in meshes if context.is_visible(mesh)]
            if visible:
                active.append(visible)
        if len(active) > 1:
            context.fail("WARDROBE_SLOT_CONFLICT", f"Multiple wardrobe items render in {root.name}'s {label} slot",
                         [name for item in active for name in item])


def _check_swaps_and_templates(context, shot, state, frame):
    for item in state["swaps"]:
        old, new = context.object(item["old"]), context.object(item["new"])
        if old == new or not shot["start"] <= item["hide_by"] < item["show_from"] <= shot["end"]:
            raise ValueError("wardrobe replacement requires different pieces and a valid hide/show order")
        old_rendered, new_rendered = context.is_visible(old), context.is_visible(new)
        if old_rendered and new_rendered:
            context.fail("DOUBLE_WARDROBE", "original and replacement wardrobe render on the same frame", (old.name, new.name))
        elif frame >= item["hide_by"] and (old_rendered or context.is_viewport_visible(old)):
            context.fail("DOUBLE_WARDROBE", "base wardrobe piece is active after its unequip frame", (old.name, new.name))
        if frame >= item["show_from"] and not new_rendered:
            context.fail("MISSING_WARDROBE", "replacement piece is missing after its debut", (old.name, new.name))
    for template in state["templates"]:
        if template["kind"] not in ("crouch", "kneel") or not (
            shot["start"] <= template["start"] <= template["end"] <= shot["end"]
        ):
            raise ValueError("floor action template requires a validated in-shot crouch or kneel")
        if template["start"] <= frame <= template["end"]:
            root = context.object(template["root"]).evaluated_get(context.depsgraph)
            owner = context.object(template["owner"]).evaluated_get(context.depsgraph)
            if not _related(root, owner) or not _active_action(owner, template["action"], frame):
                context.fail("CROUCH_TEMPLATE", "named validated Action does not drive actor over the floor-action interval", (root.name, owner.name))


def _check_teleports(context, shot, state, frame, cast):
    objects = {root: actor["meshes"] for root, actor in cast.items()}
    objects.update((prop["object"], prop["meshes"]) for prop in shot["props"])
    logical_ids = {root: actor.get("id", root) for root, actor in cast.items()}
    logical_ids.update((prop["object"], prop.get("id", prop["object"])) for prop in shot["props"])
    if len(logical_ids) != len(set(logical_ids.values())):
        raise ValueError("cast and hero props require distinct logical IDs within a shot")
    thresholds = state["teleport"]
    if set(thresholds) != set(objects):
        raise ValueError("teleport thresholds must cover every cast root and hero prop")
    fps = scene_fps(context.scene)
    shortest, longest = magic_frames(fps)
    magic = {}
    for cue in state["magic"]:
        root, first, spawn, end = (cue[name] for name in ("root", "anticipation", "spawn", "end"))
        if (
            root not in objects or root in magic
            or not shot["start"] <= first < spawn <= end - 2 < end <= shot["end"]
            or not shortest <= end - first + 1 <= longest
        ):
            raise ValueError(f"magic pop must bind a unique shot actor or prop to a {shortest}–{longest} frame "
                             f"(160–250 ms at {fps:g} fps) anticipation-to-settle interval")
        magic[root] = cue
    slots = {(cue.get("group", "pop"), cue["spawn"]) for cue in magic.values()}
    if len(slots) != len(magic):
        raise ValueError("duplicate magical spawns in the same beat need staggered spawn frames")
    entry_transition = getattr(context, "entry_transition", None)
    for root, meshes in objects.items():
        limit = thresholds[root]
        if not isfinite(limit) or not 0.0 < limit <= _MAX_STEP_METERS:
            raise ValueError(f"{root!r} has an invalid teleport limit")
        # ponytail: the manifest value stays m/frame (its JSON contract); only the 7.5 m/s cap is per second.
        limit = min(limit, _MAX_SPEED_MPS / fps)
        obj = context.object(root).evaluated_get(context.depsgraph)
        position = obj.matrix_world.translation
        showing = any(context.is_visible(context.object(mesh)) for mesh in meshes)
        key = ("movement", shot["block"], logical_ids[root])
        prior = context.previous.get(key)
        cue = magic.get(root)
        spawn_now = cue and frame == cue["spawn"]
        if prior is not None:
            prior_frame, prior_position, previously_showing, prior_shot = prior
            elapsed = frame - prior_frame
            if 0 < elapsed <= 1:
                distance = (position - prior_position).length * context.meters_per_unit
                # A relocation exactly at a cut is a new shot, not a teleport.
                if (showing and previously_showing and not spawn_now and prior_shot == shot["id"]
                        and distance > limit * elapsed + context.tolerance):
                    context.fail("TELEPORT", f"advanced {distance:.3f} m in {elapsed:g} frame, limit {limit:.3f} m/frame "
                                 f"({limit * fps:.1f} m/s)", (root,))
                if showing and not previously_showing and not spawn_now:
                    if entry_transition is None or not entry_transition(root, frame):
                        context.fail("POP_IN", "object became render-visible without a logged world-state entry or scripted spawn", (root,))
        context.previous[key] = (frame, position.copy(), showing, shot["id"])
        if cue is None:
            continue
        first, spawn, end = cue["anticipation"], cue["spawn"], cue["end"]
        if first <= frame <= end:
            if showing != (frame >= spawn):
                context.fail("MAGIC_VISIBILITY", "magical subject must appear on its scripted spawn frame", (root,))
            driver = context.object(cue["driver"]).evaluated_get(context.depsgraph)
            if not _related(obj, driver):
                raise ValueError("magical bounce driver must belong to the spawning subject")
            movement = driver.matrix_world.to_translation().z * context.meters_per_unit
            scale = driver.matrix_world.to_scale().length
            ear_rotation = None
            if root in cast and cast[root]["kind"] == "creature":
                ear_owner, ear = _pose_target(context, cue["ear"])
                if ear_owner == obj and ear == obj or not _related(obj, ear_owner):
                    raise ValueError("creature spawn needs a separate ear or equivalent appendage control")
                ear_rotation = _local_rotation(ear_owner, ear).to_quaternion()
            animation_key = ("magic", shot["id"], root)
            samples = context.previous.setdefault(animation_key, {})
            samples[frame] = (movement, scale, ear_rotation)
            if frame >= end:
                visible = [sample for time, sample in samples.items() if time >= spawn]
                height = max(sample[0] for sample in visible) - min(sample[0] for sample in visible)
                scale_motion = max(sample[1] for sample in visible) - min(sample[1] for sample in visible)
                if height <= context.tolerance or scale_motion <= 0.02:
                    context.fail("MAGIC_FROZEN", "magical spawn requires measured hop and scale bounce", (root, driver.name))
                if ear_rotation is not None and not any(
                    abs(degrees(visible[0][2].rotation_difference(sample[2]).angle)) > _MIN_MOTION_DEGREES
                    for sample in visible
                ):
                    context.fail("MAGIC_APPENDAGE", "magical animal has no measured ear or appendage motion", (root,))


def _shot_cast(shot):
    cast = {actor["root"]: actor for actor in shot["cast"]}
    if len(cast) != len(shot["cast"]):
        raise ValueError("shot cast root names must be unique")
    return cast


def _check_actor_state(context, shot, actor, frame):
    kind = actor["kind"]
    if kind not in ("blocky", "creature"):
        raise ValueError("cast kind must be blocky or creature")
    if kind == "blocky":
        _check_blocky_limits(context, actor)
    if any(context.is_visible(context.object(mesh)) for mesh in actor["meshes"]):
        _check_expression(context, shot, actor, frame)
    elif any(start <= frame <= end for start, end in actor["expressions"]["shouts"]):
        context.fail("SHOUT_ACTOR", "speaker is hidden during an on-screen shouted cue", (actor["root"],))


def audit_state(context, shot, frame, *, diagnostic_only=False):
    """Verify clip continuity, pose controls, wardrobe, cast, expressions and cues."""
    state = shot.get("state", {}) if diagnostic_only else shot["state"]

    def check(function, *args):
        if not diagnostic_only:
            return function(*args)
        try:
            return function(*args)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, RuntimeError) as error:
            context.fail("STATE_INPUT", f"{function.__name__}: {error}")
            return None

    cast = check(_shot_cast, shot) or {}
    for actor in cast.values():
        check(_check_actor_state, context, shot, actor, frame)
    audience = check(_check_persistence, context, shot, state, cast) or set()
    pairs = check(_check_seating, context, state, audience, cast, frame, (shot["start"], shot["end"])) or ()
    check(_check_crowd_actions, context, shot, frame, cast, pairs)
    check(_check_collective, context, shot, state, frame, cast)
    check(_check_wardrobe_slots, context, state)
    check(_check_swaps_and_templates, context, shot, state, frame)
    check(_check_teleports, context, shot, state, frame, cast)
