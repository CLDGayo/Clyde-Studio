"""Read-only geometry checks for one evaluated Blender frame."""

from collections import Counter
from math import floor, isfinite, tau

from bpy.app import handlers
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from prepreview_optics import is_additive_sun_card


SUPPORT_CLEARANCE_M = 0.02


def _active(entry, frame):
    return entry["start"] <= floor(frame + 1e-7) <= entry["end"]


def _descendant(obj, ancestor):
    while obj is not None:
        if obj == ancestor:
            return True
        obj = obj.parent
    return False


def _planes(context, point):
    ndc = world_to_camera_view(context.scene, context.camera, point)
    depth = ndc.z
    factor = depth if context.camera.data.type == "PERSP" else 1
    return (
        ndc.x * factor, (1 - ndc.x) * factor, ndc.y * factor, (1 - ndc.y) * factor,
        depth - context.camera.data.clip_start, context.camera.data.clip_end - depth,
    )


def _corners(context, obj):
    evaluated = obj.evaluated_get(context.depsgraph)
    if evaluated.type != "MESH":
        raise ValueError(f"{obj.name} is not an evaluated mesh")
    return [evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box]


def in_camera(context, obj):
    """Conservative bounds/frustum test including the near and far planes."""
    return bounds_in_camera(context, _corners(context, obj))


def bounds_in_camera(context, corners):
    planes = list(zip(*(_planes(context, point) for point in corners)))
    return all(max(plane) >= 0 for plane in planes)


def mesh_shape(mesh):
    mesh.calc_loop_triangles()
    points = [vertex.co.copy() for vertex in mesh.vertices]
    triangles = [tuple(face.vertices) for face in mesh.loop_triangles]
    counts = Counter(
        (min(a, b), max(a, b))
        for v0, v1, v2 in triangles
        for a, b in ((v0, v1), (v1, v2), (v2, v0))
    )
    return points, triangles, all(value == 2 for value in counts.values())


class _Mesh:
    def __init__(self, context, obj, static=False, *, evaluated=None, matrix_world=None, shape=None):
        self.obj = obj
        self.static = static
        self.matrix_world = matrix_world
        self.shape = shape
        if evaluated is None:
            self.corners = _corners(context, obj)
        else:
            self.corners = [matrix_world @ Vector(corner) for corner in evaluated.bound_box]
        self.bounds = tuple((min(axis), max(axis)) for axis in zip(*self.corners))
        self.bvh = None

    def load(self, depsgraph):
        if self.bvh is not None:
            return self
        if self.shape is None:
            evaluated = self.obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                if mesh is None:
                    raise ValueError(f"{self.obj.name} has no evaluated mesh")
                points, self.triangles, self.closed = mesh_shape(mesh)
                self.points = [evaluated.matrix_world @ point for point in points]
            finally:
                evaluated.to_mesh_clear()
        else:
            points, self.triangles, self.closed = self.shape
            self.points = [self.matrix_world @ point for point in points]
        if not self.points or not self.triangles:
            raise ValueError(f"{self.obj.name} has no evaluated triangles")
        self.bvh = BVHTree.FromPolygons(self.points, self.triangles, all_triangles=True)
        return self

    def contains(self, point, tolerance):
        if not self.closed or any(
            coordinate < low or coordinate > high
            for coordinate, (low, high) in zip(point, self.bounds)
        ):
            return False
        _, _, _, distance = self.bvh.find_nearest(point)
        if distance is None or distance <= tolerance:
            return False
        # Majority ray parity reduces ambiguous hits at tessellation edges.
        votes = 0
        for vector in ((1, 0.181, 0.537), (0.313, 1, 0.743), (0.683, 0.457, 1)):
            direction = Vector(vector).normalized()
            origin = point
            hits = 0
            while True:
                location, _, _, _ = self.bvh.ray_cast(origin, direction)
                if location is None:
                    break
                hits += 1
                if hits > len(self.triangles):
                    raise ValueError(f"Ambiguous containment rays for {self.obj.name}")
                origin = location + direction * max(tolerance * 0.01, 1e-7)
            votes += hits % 2
        return votes >= 2


def _is_static_mesh(obj):
    return (
        obj.type == "MESH" and obj.mode == "OBJECT"
        and obj.parent is None and obj.rigid_body is None
        and obj.animation_data is None and obj.data.animation_data is None
        and obj.data.shape_keys is None and not obj.data.is_editmode
        and not (obj.constraints or obj.modifiers or obj.particle_systems)
        and obj.instance_type == "NONE"
    )


class _Frame:
    def __init__(self, context):
        self.context = context
        self.tolerance = context.tolerance / context.meters_per_unit
        self.meshes = {}
        persistent = getattr(context, "geometry_cache", None)
        if any((handlers.frame_change_pre, handlers.frame_change_post,
                handlers.depsgraph_update_pre, handlers.depsgraph_update_post)):
            # A Python handler can mutate geometry outside Blender's animation data.
            if persistent is not None:
                persistent.clear()
            persistent = None
        self.static_meshes = persistent.setdefault("static_meshes", {}) if persistent is not None else {}
        self.static_pairs = persistent.setdefault("static_pairs", {}) if persistent is not None else {}
        self.can_share = persistent is not None

    def mesh(self, name):
        if name not in self.meshes:
            shared = self.static_meshes.get(name)
            if shared is None:
                obj = self.context.object(name)
                shared = _Mesh(self.context, obj, self.can_share and _is_static_mesh(obj))
                if shared.static:
                    self.static_meshes[name] = shared
            self.meshes[name] = shared
        return self.meshes[name]

    def load(self, name):
        return self.mesh(name).load(self.context.depsgraph)

    def penetrates(self, pair, first, second):
        if not (first.static and second.static):
            return _penetrates(first, second, self.tolerance, self.context.depsgraph)
        key = (*pair, self.tolerance)
        if key not in self.static_pairs:
            self.static_pairs[key] = _penetrates(first, second, self.tolerance, self.context.depsgraph)
        return self.static_pairs[key]

    def location(self, name):
        return self.context.object(name).evaluated_get(self.context.depsgraph).matrix_world.translation


def _crosses(vertices, triangle, tolerance):
    a, b, c = triangle
    normal = (b - a).cross(c - a)
    if normal.length <= 1e-14:
        return False
    normal.normalize()
    distances = [(vertex - a).dot(normal) for vertex in vertices]
    return min(distances) < -tolerance and max(distances) > tolerance


def _penetrates(first, second, tolerance, depsgraph):
    first.load(depsgraph)
    second.load(depsgraph)
    overlaps = first.bvh.overlap(second.bvh)
    for ia, ib in overlaps:
        va = [first.points[i] for i in first.triangles[ia]]
        vb = [second.points[i] for i in second.triangles[ib]]
        # Both triangles must straddle: a flat floor touching a prop's bottom
        # edge may straddle the side-face plane without entering the prop.
        if _crosses(va, vb, tolerance) and _crosses(vb, va, tolerance):
            return True
    for index, (source, target) in enumerate(((first, second), (second, first))):
        if not target.closed:
            continue
        if any(target.contains(point, tolerance) for point in source.points):
            return True
        for face in {pair[index] for pair in overlaps}:
            a, b, c = (source.points[i] for i in source.triangles[face])
            if target.contains((a + b + c) / 3, tolerance):
                return True
    # Coincident skins can conceal shared volume even without an interior vertex.
    if overlaps and first.closed and second.closed:
        a, b, c = (first.points[i] for i in first.triangles[overlaps[0][0]])
        center = (a + b + c) / 3
        offset = (b - a).cross(c - a).normalized() * 2.5 * tolerance
        return any(first.contains(p, tolerance) and second.contains(p, tolerance) for p in (center + offset, center - offset))
    return False


def _folds(mesh, tolerance):
    """Detect strict overlap of nonadjacent evaluated faces in a deformed skin."""
    for first, second in mesh.bvh.overlap(mesh.bvh):
        if first >= second or set(mesh.triangles[first]).intersection(mesh.triangles[second]):
            continue
        a = [mesh.points[index] for index in mesh.triangles[first]]
        b = [mesh.points[index] for index in mesh.triangles[second]]
        if _crosses(a, b, tolerance) and _crosses(b, a, tolerance):
            return True
    return False


def _seam(cache, contact, owners):
    pair = tuple(sorted(contact["objects"]))
    if len(pair) != 2 or pair[0] == pair[1]:
        raise ValueError("Contact requires two distinct mesh objects")
    a, b = (cache.mesh(name).obj for name in pair)
    anchor = cache.context.object(contact["anchor"])
    radius = contact["radius_m"]
    if not isfinite(radius) or not 0 < radius <= 0.05:
        raise ValueError("Contact witness radius must be in (0, 0.05] m")
    if not contact.get("rigid_seam"):
        return None
    if (
        not owners.get(a.name) or owners.get(a.name) != owners.get(b.name)
        or a.parent is None or a.parent != b.parent
        or a.parent_type != b.parent_type or a.parent_bone != b.parent_bone
        or a.constraints or b.constraints or a.animation_data or b.animation_data
        or a.modifiers or b.modifiers or a.data.shape_keys or b.data.shape_keys
        or not _descendant(anchor, a.parent)
    ):
        raise ValueError("Rigid seam requires the same rigid parent/bone and fixed undeformed meshes")
    overlap = [(max(alo, blo), min(ahi, bhi)) for (alo, ahi), (blo, bhi) in zip(cache.mesh(a.name).bounds, cache.mesh(b.name).bounds)]
    if all(lo <= hi for lo, hi in overlap):
        center = cache.location(anchor.name)
        distance = sum(max(abs(lo - coord), abs(hi - coord)) ** 2 for coord, (lo, hi) in zip(center, overlap)) ** 0.5
        if distance * cache.context.meters_per_unit > radius:
            raise ValueError(f"Rigid seam extends beyond its named witness region: {pair}")
    return pair


def _separation_bound_mm(first, second, meters_per_unit):
    # Separating the AABBs also separates the geometry. Use exit distance,
    # rather than the overlap width, so full containment gets a safe bound.
    distance = min(
        min(a_high - b_low, b_high - a_low)
        for (a_low, a_high), (b_low, b_high) in zip(first.bounds, second.bounds)
    )
    return distance * meters_per_unit * 1000


def collision_pairs(context, shot, frame, instance_parts, audience):
    _pairs(_Frame(context), shot, shot["geometry"], frame, instance_parts=instance_parts, audience=audience)


def _pairs(cache, shot, geometry, frame, *, instance_parts=None, audience=()):
    context = cache.context
    owners = {}
    participants = set()
    for actor in shot["cast"]:
        for name in actor["meshes"]:
            if name in owners:
                raise ValueError(f"Duplicate cast mesh: {name}")
            owners[name] = actor["root"]
            mesh = cache.mesh(name)
            if context.is_visible(mesh.obj):
                participants.add(name)
                _check_folds(cache, name)
    prop_owners = {}
    for prop in shot["props"]:
        for name in prop["meshes"]:
            if name in owners or name in prop_owners:
                raise ValueError(f"Duplicate prop/cast mesh: {name}")
            prop_owners[name] = prop["object"]
    participants.update(prop_owners)
    obstacles = set(geometry["obstacles"])
    for prop in shot["props"]:
        if prop.get("support"):
            obstacles.add(prop["support"])
        obstacles.update(
            state["support"] for state in prop.get("states", [])
            if state.get("support") and _active(state, frame)
        )
    for aperture in geometry["apertures"]:
        if _active(aperture, frame):
            if set(aperture["moving"]) & set(aperture["solids"]):
                raise ValueError("An aperture mesh cannot move through itself")
            participants.update(aperture["moving"])
            obstacles.update(aperture["solids"])
    seams = {
        seam for row in geometry["contacts"] if _active(row, frame)
        if (seam := _seam(cache, row, owners)) is not None
    }
    if instance_parts:
        for (owner, source, path), mesh in instance_parts.items():
            indices = ".".join(str(index) for index in path if index != 2147483647)
            name = f"{owner} > {source} [{indices}]"
            if name in participants or name in obstacles or name in cache.meshes:
                raise ValueError(f"Native collision witness name is ambiguous: {name}")
            cache.meshes[name] = mesh
            if owner in audience:
                participants.add(name)
                _check_folds(cache, name)
            else:
                obstacles.add(name)
    if participants and not obstacles and len(participants) <= 1:
        raise ValueError("Declared cast/props lack mesh collision-pair coverage")
    waivers = {
        tuple(sorted(row["objects"])): row
        for row in shot.get("approved_waivers", ())
        if row["approved_by"] == "user" and row["shot_id"] == shot["id"]
        and row["start"] <= frame <= row["end"]
    }
    meshes = sorted(
        ((name, cache.mesh(name)) for name in participants | obstacles),
        key=lambda item: (item[1].bounds[0][0], item[0]),
    )
    for index, (a, first) in enumerate(meshes):
        for following in range(index + 1, len(meshes)):
            b, second = meshes[following]
            if second.bounds[0][0] > first.bounds[0][1]:
                break
            if any(ahi < blo or bhi < alo for (alo, ahi), (blo, bhi) in zip(first.bounds, second.bounds)):
                continue
            if a not in participants and b not in participants:
                continue
            if a in prop_owners and b in prop_owners and prop_owners[a] == prop_owners[b]:
                continue  # The rigid stand and body form one prop.
            pair = tuple(sorted((a, b)))
            if pair in seams or not cache.penetrates(pair, first, second):
                continue
            waiver = waivers.get(pair)
            detail = "Evaluated mesh crossing or enclosed volume"
            if waiver is not None:
                bound_mm = _separation_bound_mm(first, second, context.meters_per_unit)
                maximum = waiver["max_depth_mm"]
                if bound_mm <= maximum:
                    reporter = getattr(context, "waiver_used", None)
                    if not callable(reporter):
                        raise ValueError("Cannot apply a waiver without recording it in the audit report")
                    reporter(waiver, bound_mm)
                    continue
                detail += f" (separation bound {bound_mm:.3f} mm exceeds waiver {maximum:g} mm)"
            context.fail("PENETRATION", detail, pair)


def _check_folds(cache, name):
    obj = cache.mesh(name).obj
    deforms = obj.data.shape_keys or any(
        modifier.type in {"ARMATURE", "MESH_DEFORM", "SURFACE_DEFORM", "LATTICE"}
        for modifier in obj.modifiers
    )
    if deforms and _folds(cache.load(name), cache.tolerance):
        cache.context.fail("SELF_FOLD", "Nonadjacent evaluated skin triangles cross", (name,))


def _drop(cache, point, support):
    collider = cache.load(support)
    origin = Vector((point.x, point.y, collider.bounds[2][1] + 2 * cache.tolerance))
    result, _, _, _ = collider.bvh.ray_cast(origin, Vector((0, 0, -1)))
    return point.z - result.z if result is not None else None


def _support_gaps(cache, contact_meshes, support):
    points = [point for name in contact_meshes for point in cache.load(name).points]
    if not points:
        return []
    lowest = min(point.z for point in points)
    return [
        gap for point in points if point.z <= lowest + cache.tolerance
        if (gap := _drop(cache, point, support)) is not None
    ]


def _valid_parent_link(context, target, bone):
    if target is None:
        return False
    target = target.original
    if context.scene.objects.get(target.name) != target:
        return False
    return not bone or (target.type == "ARMATURE" and bone in target.pose.bones)


def _has_support_attachment(context, obj, live):
    if obj.parent_type == "BONE":
        parented = bool(obj.parent_bone) and _valid_parent_link(context, obj.parent, obj.parent_bone)
    else:
        parented = _valid_parent_link(context, obj.parent, "")
    return parented or any(
        c.enabled and c.is_valid and c.influence > 0.5
        and _valid_parent_link(context, c.target, c.subtarget)
        and all(getattr(c, f"use_location_{axis}") for axis in "xyz")
        for c in live
    )


def _grip_witness(cache, obj, state):
    context = cache.context
    target = context.object(state["target"])
    bone = state["subtarget"]
    grip, socket = (context.object(state[key]) for key in ("grip", "socket"))
    if target.type != "ARMATURE" or bone not in target.pose.bones:
        raise ValueError(f"Grip target {target.name}/{bone} is not an existing armature bone")
    if not _descendant(grip, obj) or (socket.parent, socket.parent_type, socket.parent_bone) != (target, "BONE", bone):
        raise ValueError(f"{obj.name} grip and socket must follow the prop and exact hand bone")
    return target, grip, socket, (cache.location(grip.name) - cache.location(socket.name)).length


def _prop(cache, prop, frame):
    context = cache.context
    obj = context.object(prop["object"])
    names = set(prop["meshes"])
    if not names or any(not _descendant(cache.mesh(name).obj, obj) for name in names):
        raise ValueError(f"Prop {obj.name} must own all declared meshes")
    states = [entry for entry in prop.get("states", []) if _active(entry, frame)]
    state = states[0] if len(states) == 1 else {}
    mode = state.get("mode")
    if mode in {"airborne", "thrown"}:
        return

    evaluated = obj.evaluated_get(context.depsgraph)
    live = [c for c in evaluated.constraints if c.type == "CHILD_OF" and not c.mute and c.influence > 1e-4]
    clearance = SUPPORT_CLEARANCE_M / context.meters_per_unit
    support = state.get("support", prop.get("support"))
    base = state.get("base", prop.get("base"))
    if mode == "grounded":
        base, support = state["base"], state["support"]
    if base is not None and (base not in names or not context.is_visible(context.object(base))):
        raise ValueError(f"Prop {obj.name} needs a visible base from its own assembly")
    gaps = []
    if support:
        contact_meshes = [base] if base else [name for name in names if context.is_visible(context.object(name))]
        gaps = _support_gaps(cache, contact_meshes, support)
        if gaps and min(gaps) > clearance and not _has_support_attachment(context, obj, live):
            gap_cm = min(gaps) * context.meters_per_unit * 100
            context.fail(
                "PROP_UNCONSTRAINED",
                f"Prop is {gap_cm:.2f} cm above its named support without an active attachment",
                (obj.name, support),
            )

    if len(states) != 1:
        raise ValueError(f"Prop {obj.name} needs exactly one explicit support state on each frame")
    if mode == "grounded":
        if base is None or not support:
            raise ValueError(f"Grounded prop {obj.name} needs a visible base from its own assembly")
        if live or (obj.parent and obj.parent_type == "BONE"):
            raise ValueError(f"Grounded prop {obj.name} still has an active grip")
        if not gaps or min(gaps) < -cache.tolerance or min(gaps) > clearance:
            context.fail("PROP_GROUNDING", "Base misses or intersects its named support, or has a gap above 2 cm", (obj.name, base, support))
        if "push" in state:
            _, grip, socket, gap = _grip_witness(cache, obj, state["push"])
            if gap > cache.tolerance:
                context.fail("PROP_PUSH_CONTACT", "Grounded prop loses hand contact during push", (obj.name, grip.name, socket.name))
        return
    if mode != "constrained":
        raise ValueError(f"Unknown prop mode: {mode}")
    target, grip, socket, gap = _grip_witness(cache, obj, state)
    bone = state["subtarget"]
    if state["constraint"] is None:
        valid = not live and (_descendant(obj, socket) or (obj.parent, obj.parent_type, obj.parent_bone) == (target, "BONE", bone))
    else:
        valid = len(live) == 1 and any(
            c.name == state["constraint"] and c.influence >= 0.999 and c.is_valid
            and c.target is not None
            and ((c.target.original == target and c.subtarget == bone) or (c.target.original == socket and not c.subtarget))
            and all(getattr(c, f"use_{channel}_{axis}") for channel in ("location", "rotation") for axis in "xyz")
            for c in live
        )
    grip_orientation, socket_orientation = (
        witness.evaluated_get(context.depsgraph).matrix_world.to_quaternion()
        for witness in (grip, socket)
    )
    angle = grip_orientation.rotation_difference(socket_orientation).angle
    if not valid or gap > cache.tolerance or min(angle, tau - angle) > 0.01:
        context.fail("PROP_GRIP", f"Constraint/parent or evaluated socket alignment invalid ({gap * context.meters_per_unit:.4f} m)", (obj.name, target.name, socket.name))


def _camera(cache, row):
    context = cache.context
    camera = context.camera
    surface = cache.load(row["subject"])
    witness = context.object(row["point"])
    location = cache.location(witness.name)
    if not _descendant(witness, surface.obj):
        raise ValueError(f"Camera witness {witness.name} must follow {surface.obj.name}")
    if not context.is_visible(surface.obj) or min(_planes(context, location)) <= 0:
        context.fail("CAMERA_CLIP", "Required witness is hidden or outside the clip/crop region", (witness.name, surface.obj.name))
        return
    if any(_planes(context, point)[4] <= 0 for point in surface.corners):
        context.fail("CAMERA_NEAR_CLIP", "Required subject crosses the near clip plane", (surface.obj.name,))
    _, _, _, distance = surface.bvh.find_nearest(location)
    if distance is None or distance > cache.tolerance:
        raise ValueError(f"Camera witness {witness.name} must be on its evaluated mesh surface")
    if camera.data.type == "ORTHO":
        local = camera.matrix_world.inverted() @ location
        origin = camera.matrix_world @ Vector((local.x, local.y, -camera.data.clip_start))
    else:
        origin = camera.matrix_world.translation
        depth = world_to_camera_view(context.scene, camera, location).z
        origin += (location - origin) * (camera.data.clip_start / depth)
    direction = (location - origin).normalized()
    for _ in range(len(context.scene.objects) * 4 + 1):
        remaining = (location - origin).dot(direction)
        if remaining <= cache.tolerance:
            return
        hit, point, _, _, obj, _ = context.scene.ray_cast(context.depsgraph, origin, direction, distance=remaining)
        if not hit:
            return
        if context.is_visible(obj.original) and not is_additive_sun_card(obj):
            if (point - location).length > cache.tolerance:
                context.fail("CAMERA_OBSTRUCTION", "Required witness is occluded", (witness.name, obj.original.name))
            return
        origin = point + direction * max(cache.tolerance * 0.01, 1e-7)
    raise ValueError("Camera occlusion ray did not terminate")


def _foreground(cache, row):
    context = cache.context
    anchor = cache.mesh(row["anchor"])
    if not row["limbs"]:
        raise ValueError("Foreground check needs named limb meshes")
    for name in row["limbs"]:
        limb = cache.mesh(name)
        if not context.is_visible(limb.obj) or not in_camera(context, limb.obj):
            continue
        if not context.is_visible(anchor.obj):
            context.fail("FLOATING_LIMB", "Visible limb lacks a rendered torso/shoulder", (name, anchor.obj.name))
            continue
        anchor_planes = list(zip(*(_planes(context, point) for point in anchor.corners)))
        limb_planes = list(zip(*(_planes(context, point) for point in limb.corners)))
        if min(anchor_planes[4]) <= 0 or min(limb_planes[4]) <= 0:
            context.fail("FOREGROUND_NEAR_CLIP", "Foreground body or limb crosses near plane", (anchor.obj.name, name))
        exits = [index for index in range(4) if max(anchor_planes[index]) < 0]
        if exits and not any(min(limb_planes[index]) <= 0 for index in exits):
            context.fail("FLOATING_LIMB", "Visible limb fails to meet the offscreen torso at the crop edge", (name, anchor.obj.name))


def _crouch(cache, row, frame):
    context = cache.context
    owner, hand = (context.object(row[key]) for key in ("owner", "hand"))
    anim = owner.evaluated_get(context.depsgraph).animation_data

    def matches(action):
        return action and action.name == row["action"] and action.get("kreelux_role") in {"crouch", "kneel"}

    tracks = [track for track in anim.nla_tracks if not track.mute] if anim else []
    solos = [track for track in tracks if track.is_solo]
    template_active = anim and (
        (not solos and matches(anim.action)) or any(
            matches(strip.action) and not strip.mute and strip.influence > 0
            and strip.frame_start <= frame <= strip.frame_end
            for track in (solos or tracks) for strip in track.strips
        )
    )
    if not row["keepout"] or not _descendant(hand, owner) or not template_active:
        raise ValueError("Crouch requires live crouch/kneel Action, attached hand witness, and leg/shoe keepouts")
    if not row["start"] <= row["contact_start"] <= row["contact_end"] <= row["end"]:
        raise ValueError("Crouch contact must have a nonempty interval within the Action")
    if row["contact_start"] <= floor(frame + 1e-7) <= row["contact_end"]:
        point = cache.location(hand.name)
        for name in row["keepout"]:
            bounds = cache.mesh(name).bounds
            if all(lo - cache.tolerance <= coord <= hi + cache.tolerance for coord, (lo, hi) in zip(point, bounds)):
                context.fail("CROUCH_KEEPOUT", "Floor-contact hand enters leg/shoe bounds", (hand.name, name))
        surface = row.get("contact_surface", row["ground"])
        gap = _drop(cache, point, surface)
        if gap is None or abs(gap) > cache.tolerance:
            context.fail("CROUCH_CONTACT", "Hand does not touch the declared floor/prop surface", (hand.name, surface))


def _aperture(cache, row, frame):
    context = cache.context
    if not row["moving"] or not row["solids"] or row["direction"] not in (-1, 1):
        raise ValueError("Aperture needs moving meshes, rim/base meshes, and a signed direction")
    if row["shape"] not in {"rectangle", "ellipse"} or not row["start"] < row["cross_frame"] <= row["end"]:
        raise ValueError("Aperture needs a rectangle/ellipse and an in-range crossing frame")
    guide = context.object(row["guide"]).evaluated_get(context.depsgraph).matrix_world
    rotation, translation = guide.to_quaternion().inverted(), guide.translation
    scale = context.meters_per_unit
    sx = row["width_m"] / (2 * scale) - cache.tolerance
    sy = row["height_m"] / (2 * scale) - cache.tolerance
    depth = row["half_depth_m"] / scale
    if not all(isfinite(value) and value > 0 for value in (sx, sy, depth)):
        raise ValueError("Aperture width, height and half-depth must be positive")
    point = context.object(row["point"])
    if not any(_descendant(point, context.object(name)) for name in row["moving"]):
        raise ValueError("Aperture witness must follow a moving mesh")
    signed = (rotation @ (cache.location(point.name) - translation)).z * row["direction"]
    if frame == row["start"] and signed >= -depth:
        context.fail("APERTURE_ENTRY", "Witness starts inside or beyond aperture", (point.name,))
    if frame == row["cross_frame"] and signed <= depth:
        context.fail("APERTURE_CROSS", "Witness fails to reach far side on cue", (point.name,))
    for name in row["moving"]:
        mesh = cache.load(name)
        vertices = [rotation @ (point - translation) for point in mesh.points]
        # Intersections of each triangle with the slab are convex. In-slab
        # vertices and slab-edge crossings suffice for rectangle/ellipse containment.
        for indices in mesh.triangles:
            a, b, c = (vertices[i] for i in indices)
            samples = [point for point in (a, b, c) if abs(point.z) <= depth]
            for p, q in ((a, b), (b, c), (c, a)):
                for limit in (-depth, depth):
                    if min(p.z, q.z) < limit < max(p.z, q.z):
                        samples.append(p.lerp(q, (limit - p.z) / (q.z - p.z)))
            xy = [(abs(p.x / sx), abs(p.y / sy)) for p in samples]
            outside = any(max(x, y) > 1 if row["shape"] == "rectangle" else x * x + y * y > 1 for x, y in xy)
            if outside:
                context.fail("APERTURE_CLEARANCE", "Moving evaluated mesh exceeds the verified opening", (name, row["guide"]))
                break


def audit_geometry(context, shot, frame):
    """Check one evaluated frame and add hard failures to the caller's report."""
    if context.camera.data.type not in {"PERSP", "ORTHO"}:
        raise ValueError("Geometry audit requires a perspective or orthographic camera")
    cache = _Frame(context)
    geometry = shot["geometry"]
    for key in ("obstacles", "contacts", "camera_checks", "foreground", "crouches", "apertures"):
        if not isinstance(geometry[key], list):
            raise ValueError(f"Geometry {key} must be an explicit list")
    camera_checks = [row for row in geometry["camera_checks"] if _active(row, frame)]
    if (shot["cast"] or shot["props"]) and not camera_checks:
        context.fail("MISSING_CAMERA_WITNESS", "Shot needs face or action-surface witnesses at every sampled frame")
    checks = (
        ("COLLISION_INPUT", [] if getattr(context, "native_audience_collision", False) else [geometry],
         lambda row: _pairs(cache, shot, row, frame)),
        ("PROP_INPUT", shot["props"], lambda row: _prop(cache, row, frame)),
        ("CAMERA_INPUT", camera_checks, lambda row: _camera(cache, row)),
        ("FOREGROUND_INPUT", [row for row in geometry["foreground"] if _active(row, frame)], lambda row: _foreground(cache, row)),
        ("CROUCH_INPUT", [row for row in geometry["crouches"] if _active(row, frame)], lambda row: _crouch(cache, row, frame)),
        ("APERTURE_INPUT", [row for row in geometry["apertures"] if _active(row, frame)], lambda row: _aperture(cache, row, frame)),
    )
    for code, entries, check in checks:
        for row in entries:
            try:
                check(row)
            except (KeyError, TypeError, ValueError) as error:
                context.fail(code, str(error))
