"""Check seated collection instances using their owning native render instances."""

from collections import defaultdict
from itertools import chain
from math import dist, isfinite
from re import findall
from types import SimpleNamespace

from mathutils import Vector

from prepreview_geometry import _Mesh, bounds_in_camera, collision_pairs, mesh_shape
from world_state import NATIVE_SEAT_SUPPORT_ROLES, _FrameVisibility, _camera_visible, _show_surface, _surface


INSTANCE_MODE = "collection_instances"
_SUPPORT_ROLE_TAG = "kreelux_seat_support_role"
_FOOT_PART_NAMES = frozenset({
    "ankle", "ankles", "boot", "boots", "feet", "foot", "heel", "heels", "hoof", "hooves", "outsole",
    "outsoles", "paw", "paws", "sandal", "sandals", "shoe", "shoes", "sneaker", "sneakers", "sock",
    "socks", "sole", "soles", "toe", "toes",
})


def rows_for(shot):
    return [row for row in shot.get("state", {}).get("persistent", ())
            if row.get("member_mode") == INSTANCE_MODE]


def _is_collection_instance(obj):
    return obj is not None and obj.type == "EMPTY" and obj.instance_type == "COLLECTION" and obj.instance_collection


def _alternative_names(value):
    names = [value] if isinstance(value, str) else value
    if (
        not isinstance(names, list) or not names
        or not all(isinstance(name, str) and name.strip() for name in names)
        or len(names) != len(set(names))
    ):
        raise ValueError("Native chair colliders need nonempty exact source mesh names")
    return frozenset(names)


def _seat_support_roles(root, source, nominees):
    roles = {}
    for name in nominees:
        mesh = source[name]
        role = mesh.get(_SUPPORT_ROLE_TAG)
        words = findall(r"[a-z]+", mesh.name.casefold())
        if (not isinstance(role, str) or role not in NATIVE_SEAT_SUPPORT_ROLES
                or _FOOT_PART_NAMES.intersection(words)):
            raise ValueError(f"{root!r} support mesh {name!r} needs an anatomical pelvis or upper-leg role")
        roles[name] = role
    return roles


def seated_bindings(shot, scene):
    """Resolve literal objects. Prototype mesh names never stand in for a seat root."""
    groups = rows_for(shot)
    if not groups:
        return {}
    seats = shot["state"]["seating"]
    members = {}
    identifiers = set()
    direct_cast = {actor["root"] for actor in shot["cast"]}
    for group in groups:
        names = group["members"]
        ids = group["member_ids"]
        if (
            not names or len(names) != len(ids)
            or len(set(names)) != len(names) or len(set(ids)) != len(ids)
            or len(group["audience_roots"]) != len(names)
            or set(group["audience_roots"]) != set(names)
            or members.keys() & set(names) or identifiers & set(ids)
            or direct_cast & set(names)
            or not all(isinstance(value, str) and value.strip() for value in (*names, *ids))
        ):
            raise ValueError(f"{group['collection']!r} needs one exact instance root per stable seat ID")
        members.update(zip(names, ids))
        identifiers.update(ids)

    bindings = {}
    positions = set()
    chairs = set()
    for seat in seats:
        root = seat["root"]
        if root not in members:
            continue
        if seat.get("pose") != "seated":
            raise ValueError(f"{root!r} native chair binding requires pose='seated'. Native standing support is unsupported")
        if not all(isinstance(seat.get(field), str) and seat[field].strip()
                   for field in ("occupant_id", "source_family")):
            raise ValueError(f"{root!r} needs a stable occupant identity and native source family")
        chair_name = seat["chair"]
        chair = scene.objects.get(chair_name)
        actor = scene.objects.get(root)
        row, index = seat["row"], seat["seat"]
        gap = seat["max_gap_m"]
        seat_pan = _alternative_names(seat["seat_pan"])
        backrest = _alternative_names(seat["backrest"])
        support = _alternative_names(seat["seat_support"])
        if (
            root in bindings or chair_name in chairs
            or not _is_collection_instance(actor) or actor.instance_collection.name != seat["source"]
            or not _is_collection_instance(chair) or chair_name != seat["anchor"] or chair_name == root
            or seat["seat_id"] != members[root]
            or not isinstance(row, str) or not row.strip() or type(index) is not int or index < 1
            or type(gap) not in (int, float) or not isfinite(gap) or not 0 < gap <= .02
            or (row, index) in positions
            or seat_pan & backrest
        ):
            raise ValueError(f"{root!r} needs an exact native source and unique chair, row and stable seat ID")
        source = actor.instance_collection.all_objects
        variation = seat["variation"]
        if (
            not isinstance(variation, dict) or variation.keys() != {"hair", "outfit", "accessory"}
            or not variation["outfit"]
            or not all(isinstance(names, list)
                       and all(isinstance(name, str) and name.strip() for name in names)
                       and len(names) == len(set(names)) for names in variation.values())
        ):
            raise ValueError(f"{root!r} needs exact hair, outfit and accessory source witnesses")
        for name in set(chain.from_iterable(variation.values())) | support:
            mesh = source.get(name)
            if mesh is None or mesh.type != "MESH":
                raise ValueError(f"{root!r} source has no exact mesh witness {name!r}")
        idle = seat.get("idle")
        if idle and (not idle.get("action") or (idle["owner"] != root and source.get(idle["owner"]) is None)):
            raise ValueError(f"{root!r} needs an idle Action owner on the root or in its exact source")
        for name in seat_pan | backrest:
            mesh = chair.instance_collection.all_objects.get(name)
            if mesh is None or mesh.type != "MESH":
                raise ValueError(f"{root!r} chair has no exact mesh collider {name!r}")
        bindings[root] = {
            **seat, "seat_pan": seat_pan, "backrest": backrest, "seat_support": support,
            "seat_support_roles": _seat_support_roles(root, source, support),
        }
        chairs.add(chair_name)
        positions.add((row, index))
    if bindings.keys() != members.keys():
        raise ValueError(f"Native seated audience is missing exact chair bindings for {sorted(members.keys() - bindings.keys())}")
    return bindings


def viewport_audience_parts(context, roots):
    """Find actual viewport meshes of exact seat owners, never just visible EMPTYs."""
    parts = defaultdict(set)
    graph = context.depsgraph
    if graph.mode != "VIEWPORT":
        raise ValueError("Native audience viewport checks require the viewport dependency graph")
    for item in graph.object_instances:
        if not item.is_instance or item.parent is None or not item.show_self:
            continue
        owner = item.parent.original.name
        if owner not in roots:
            continue
        obj = item.object
        if (_surface(obj) and not obj.hide_viewport
                and (not obj.is_instancer or obj.show_instancer_for_viewport)):
            parts[owner].add(obj.original.name)
    return parts


def _render_parts(graph, roots, *, geometry):
    parts = defaultdict(dict)
    shapes = {}
    for item in graph.object_instances:
        if not item.is_instance or item.parent is None or not item.show_self:
            continue
        owner = item.parent.original.name
        obj = item.object
        if owner not in roots or not _camera_visible(obj) or not _show_surface(obj):
            continue
        if obj.type != "MESH":
            raise ValueError(f"{owner!r} has an unsupported native rendered surface {obj.name!r}")
        key = (obj.original.name, tuple(item.persistent_id))
        if key in parts[owner]:
            raise ValueError(f"{owner!r} repeats native instance identity {key!r}")
        # The depsgraph iterator temporarily owns each dupli object. Copy its
        # evaluated mesh data and transform before moving to another entry.
        shape = None
        if geometry:
            pointer = obj.data.as_pointer()
            if pointer not in shapes:
                shapes[pointer] = mesh_shape(obj.data)
            shape = shapes[pointer]
        parts[owner][key] = _Mesh(None, obj.original, evaluated=obj,
                                  matrix_world=item.matrix_world.copy(), shape=shape)
    return parts


def _support_gap(pan, supports, graph, tolerance):
    """Measure lowest actor vertices above their actual chair pan surface."""
    if not supports:
        return None
    pan.load(graph)
    gaps = []
    clearance = max(tolerance, 1e-5)
    top = pan.bounds[2][1] + clearance
    down = Vector((0, 0, -1))
    for support in supports:
        for point in support.load(graph).points:
            if any(not lo <= value <= hi for value, (lo, hi) in zip(point[:2], pan.bounds[:2])):
                continue
            hit, _, _, _ = pan.bvh.ray_cast(Vector((point.x, point.y, top)), down)
            if hit is not None:
                gaps.append(point.z - hit.z)
    return min(gaps, default=None)


def _render_seat_checks(context, shot, view, bindings, parts, *, geometry):
    for root, seat in bindings.items():
        chair_name = seat["chair"]
        chair = context.scene.objects[chair_name]
        visible = view.visible(chair)
        chair_parts = parts[chair_name]
        colliders = {}
        for label in ("seat_pan", "backrest"):
            matches = [mesh for (name, _), mesh in chair_parts.items() if name in seat[label]]
            if not visible or len(matches) != 1:
                context.fail("SEAT_COLLIDER", f"exactly one native chair {label} collider must render",
                             (root, chair_name, *sorted(seat[label])))
            else:
                colliders[label] = matches[0]
        if geometry and "seat_pan" in colliders:
            support_parts = [mesh for (name, _), mesh in parts[root].items() if name in seat["seat_support"]]
            tolerance = context.tolerance / context.meters_per_unit
            gap = _support_gap(colliders["seat_pan"], support_parts, view.depsgraph, tolerance)
            if gap is None or not -context.tolerance <= gap * context.meters_per_unit <= seat["max_gap_m"]:
                context.fail("SEAT_SUPPORT", "native support meshes miss, float above, or enter the seat pan",
                             (root, chair_name, *sorted(seat["seat_support"])))
        origin = view.evaluated(context.scene.objects[root]).matrix_world.translation
        anchor = view.evaluated(chair).matrix_world.translation
        gap = (origin - anchor).length * context.meters_per_unit
        if gap > seat["max_gap_m"]:
            context.fail("SEAT_ANCHOR", f"root is {gap:.3f} m from its native chair anchor", (root, chair_name))
        position = (seat["row"], seat["seat"], tuple(anchor))
        pinned = context.previous.setdefault(("native-seat", shot["block"], seat["seat_id"]), position)
        if pinned[:2] != position[:2] or dist(pinned[2], anchor) * context.meters_per_unit > context.tolerance:
            context.fail("SEAT_COVERAGE", "stable seat ID changed row or position within the block", (root, chair_name))


def _part_motion(mesh):
    points = mesh.shape[0]
    stride = max(1, len(points) // 12)
    pose = tuple(value for point in points[::stride] for value in point)
    matrix = mesh.matrix_world
    return tuple(value for row in matrix for value in row) + pose


def inspect_native_audience(context, shot, camera, graph, frame, *, geometry=True, ledger=None):
    """Return plain evidence only; native data cannot escape this callback."""
    groups = rows_for(shot)
    if not groups:
        return None
    if graph.mode != "RENDER":
        raise ValueError("Native seated audience must be checked in the render dependency graph")
    bindings = seated_bindings(shot, context.scene)
    chairs = {seat["chair"] for seat in bindings.values()}
    view = _FrameVisibility(context.scene, context.layer, graph, context.world_render_names)
    if ledger is not None:
        observed_sources = {}
        for root in bindings:
            actor = view.evaluated(context.scene.objects[root])
            observed_sources[root] = actor.instance_collection.name if _is_collection_instance(actor) else None
        failures = ledger.check_native_seats(shot, frame, groups, bindings, observed_sources, context.previous)
        if failures:
            return {"world_state_failures": failures}
    parts = _render_parts(graph, chairs | bindings.keys(), geometry=geometry)
    for owner, meshes in parts.items():
        source = context.scene.objects[owner].instance_collection.all_objects
        if any(source.get(name) is None for name, _ in meshes):
            raise ValueError(f"{owner!r} has rendered meshes outside its exact source collection")
    projection = SimpleNamespace(scene=context.scene, camera=camera.evaluated_get(graph))
    if projection.camera.data.type not in {"PERSP", "ORTHO"}:
        raise ValueError("Native seated audience needs a perspective or orthographic camera")
    visible = set()
    in_crop = set()
    for group in groups:
        collection = group["collection"]
        members = view.collection_members(collection)
        expected = set(group["members"])
        if members is None or not expected <= members:
            context.fail("COLLECTION_PARITY", "native roots are absent from the active persistent collection",
                         (collection, *sorted(expected - (members or set()))))
        extra = sorted(
            name for name in (members or set()) - expected
            if _is_collection_instance(context.scene.objects.get(name))
            and view.visible(context.scene.objects[name]) and view.surface(context.scene.objects[name])
        )
        if extra:
            context.fail("COLLECTION_SCOPE", "active collection renders undeclared native instance roots", (collection, *extra))
        for name in group["members"]:
            obj = context.scene.objects[name]
            if not view.visible(obj) or not parts[name]:
                continue
            visible.add(name)
            if any(bounds_in_camera(projection, mesh.corners) for mesh in parts[name].values()):
                in_crop.add(name)
    _render_seat_checks(context, shot, view, bindings, parts, geometry=geometry)

    if geometry:
        def visible_in_render(obj):
            return view.visible(obj) and view.surface(obj)

        native = SimpleNamespace(
            scene=context.scene, depsgraph=graph, tolerance=context.tolerance,
            meters_per_unit=context.meters_per_unit, object=context.object,
            is_visible=visible_in_render, fail=context.fail, waiver_used=context.waiver_used,
        )
        # Include every rendered chair surface as a real obstacle. Reuse the same
        # cast/prop/obstacle, tolerance and BVH crossing tests as the direct path.
        collision_pairs(native, shot, frame, {
            (owner, name, path): mesh
            for owner, meshes in parts.items() for (name, path), mesh in meshes.items()
        }, bindings)
    return {
        "visible": visible,
        "in_crop": in_crop,
        "roots": set(bindings),
        "seats": bindings,
        "parts": {root: {name for name, _ in parts[root]} for root in visible},
        "motion": {
            root: {
                key: _part_motion(part) for key, part in parts[root].items()
            }
            for root in visible
        } if geometry else {},
    }
