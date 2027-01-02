"""Render a shot for less: what stays small on screen in a cheaper form, and not at all what never shows.

with far_detail(scene, layer, shot):  # inside picture_scene, after the checks have seen the whole scene
    bpy.ops.render.render(animation=True)

In memory only, for one shot. Each thing is measured over every frame of the shot and decided once, so nothing
changes mid-shot. Kept in full: everything the shot's audit row names (except a background cast row naming itself),
hero and persistent props, and the focus object; those still go when nothing of them shows. The cut-offs are pixels
of a 1920-tall frame; 0, or False, turns that saver off.

A shot built in Three.js has no audit row: stay_whole() makes one from its take, plan and finish review. Things within
reach of a named person's palm are kept there too, and scenery that would lose surface, such as leaves.
"""

from collections.abc import Iterable
from contextlib import contextmanager
from fnmatch import translate
import re

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROUGH = 60  # dressed extras no taller than this hold each pose for HOLD frames, baked once a pose
TRIM = 60  # dressed extras no taller than this lose the trim dress_cast marks as detail
SCENERY = 80  # unanimated meshes no bigger than this, from HEAVY faces up, keep THIN of their faces
HOLD, HEAVY, THIN = 2, 1000, 0.25
BAKES = 360  # the most poses baked for one shot, for time and memory; extras past it move in full
UNSEEN = True  # leave out what stays out of view, shadow and all
SHADOW = 12  # small things whose shadow also stays this small cast none
SURFACE = 0.85  # scenery built in Three.js that keeps less of its area than this when thinned is left as it is
GRIP, THING = 0.35, 2.5  # metres: how far from a palm a thing is still held, and the most a held thing measures
MARGIN = 0.15  # of the frame, added on each side before a thing counts as out of view
SHARE = True  # materials alike in everything but name become one
# What a material or a node knows about its place rather than its look.
PRIVATE = {"rna_type", "session_uid", "users", "links", "node_tree", "preview", "select", "node", "internal_links",
           "name_full", "original", "library_weak_reference", "diffuse_color"}
SHAPES = {"MESH", "CURVE", "SURFACE", "FONT"}
TALL = 5.1  # a stock figure, in rig units
PALM = re.compile(r"(?:(.+)_)?[Pp]alm[LR]?")  # a hand's marker, never a STREET_PALM
ROUTE = {"id", "scene", "view_layer", "camera", "block", "location", "scene_block_id", "time_block", "cull_collections"}


def stay_whole(take: dict, events: Iterable[dict], plan: dict, owner: dict, shot: dict,
               review: Iterable[dict]) -> dict | None:
    """Stand in for the audit row of a Three.js shot, or None when nobody is named, so nothing says what must stay.

    People: whoever has a face event, or a palm or limit in the take. Things: what the take's shot `owner`, the plan
    and the review's judgements of this shot name."""
    palms = {name: found[1] for name in take.get("controls", ()) if (found := PALM.fullmatch(name))}
    people = {*take.get("limits", ()), *(event["actor"] for event in events if event["type"] == "face"),
              *filter(None, palms.values())}
    if not people:
        return None
    named = [*people, *(f"{who}_*" for who in people), *plan.get("added_objects", ())]
    for row in review:
        if re.fullmatch(translate(row["shot"]), owner["id"]):
            named += [row["object"]] if isinstance(row["object"], str) else row["object"]
    fits = re.compile("|".join(map(translate, named))).fullmatch
    return {**owner, **shot, "whole": [*named, *(obj.name for obj in bpy.data.objects if fits(obj.name))],
            "palms": [*palms], "practicals": [*bpy.data.scenes[shot["scene"]].get("kreelux_practicals", ())]}


@contextmanager
def far_detail(scene, layer, shot):
    undo = []
    try:
        if "audit" in shot:  # without the audit row nothing says what must stay
            _simplify(scene, layer, shot, undo)
        yield
    finally:
        for step in reversed(undo):
            step()


def _simplify(scene, layer, shot, undo):
    watch = shot.get("watch") or _walk(scene, layer, shot)
    if UNSEEN and not any(obj.type == "LIGHT_PROBE" for obj in bpy.data.objects):  # it sees all round, even instanced
        for obj in _hideable(obj for obj in watch.unseen() if not obj.hide_render and not _special(obj)):
            obj.hide_render = True
            undo.append(lambda obj=obj: setattr(obj, "hide_render", False))
    if SHADOW:
        for obj in watch.faint():
            if obj.visible_shadow:
                obj.visible_shadow = False
                undo.append(lambda obj=obj: setattr(obj, "visible_shadow", True))
    sizes = watch.sizes
    figures = [obj for obj in sizes if obj.type == "ARMATURE"]
    for rig in (rig for rig in figures if sizes[rig] <= TRIM):
        _drop_trim(rig, undo)
    _hold_poses(scene, shot, [rig for rig in figures if sizes[rig] <= ROUGH], undo)
    _thin([obj for obj in sizes if obj.type == "MESH" and obj not in watch.instanced], undo,
          SURFACE if "palms" in shot["audit"] else 0)


def _walk(scene, layer, shot):
    watch = Watch(scene, layer, shot)
    for frame in range(shot["start"], shot["end"] + 1):
        scene.frame_set(frame)
        watch.look()
    return watch


class Watch:
    """What a shot shows: look() on each of its frames, whatever is stepping through them."""

    def __init__(self, scene, layer, shot):
        layer.update()  # an earlier shot's removals may still be pending
        self.scene, self.layer = scene, layer
        self.objects = list(layer.objects)
        audit = shot.get("audit", {})
        self.kept = _kept(scene, audit)
        self.palms = [i for i, obj in enumerate(self.objects) if obj.name in audit.get("palms", ())]
        self.practicals = bool(audit.get("practicals"))
        self.key = scene.objects.get(shot.get("shadow_key", ""))
        extras = {row["rig"] for row in audit.get("cast", ()) if row.get("role") == "background"}
        self.things = {}  # object: (its largest cut-off, a function giving its space, its centre and size there)
        for obj in self.objects:
            if obj in self.kept:
                continue
            if obj.type == "ARMATURE" and obj.name in extras and obj.get("kreelux_outfits"):
                self.things[obj] = (max(ROUGH, TRIM),
                                    lambda rig=obj: rig.matrix_world @ rig.pose.bones["Uppertorso"].matrix,
                                    Vector(), TALL)
            elif (obj.type == "MESH" and len(obj.data.polygons) >= HEAVY and not obj.hide_render and not obj.modifiers
                  and not obj.data.shape_keys and not _on_rig(obj)):
                low, high = Vector(obj.bound_box[0]), Vector(obj.bound_box[6])
                self.things[obj] = (SCENERY, lambda obj=obj: obj.matrix_world, (low + high) / 2, (high - low).length)
        self.sizes = dict.fromkeys(self.things, 0.0)  # the largest so far; a thing over its cut-off drops out
        self.instanced = set()  # what is drawn as an instance, and what draws instances: their bounds say too little
        self.shapes = np.array([obj.type in SHAPES for obj in self.objects], bool)
        self.out = self.shapes.copy()  # nothing of it, or of its shadow, has shown yet
        self.sides = None  # the sides of the frame each was beyond at the last look
        self.cast = np.zeros(len(self.objects))  # the largest size so far with its shadow
        # The lowest an instance reaches. ponytail: on the first frame; look each time if instanced ground ever sinks.
        self.low = min(((item.matrix_world @ Vector(corner)).z
                        for item in bpy.context.evaluated_depsgraph_get().object_instances
                        if item.is_instance and item.show_self and item.object.type in SHAPES
                        for corner in item.object.bound_box), default=np.inf)

    def look(self):
        _measure(self)
        for item in bpy.context.evaluated_depsgraph_get().object_instances:
            if item.is_instance:
                self.instanced.update((item.object.original, item.parent.original))
        count = len(self.objects)
        turn, box = np.empty(count * 16, "f"), np.empty(count * 24, "f")
        self.layer.objects.foreach_get("matrix_world", turn)
        self.layer.objects.foreach_get("bound_box", box)
        turn = turn.reshape(count, 4, 4).astype(float)  # by columns, so points multiply from the left
        points = box.reshape(count, 8, 3) @ turn[:, :3, :3] + turn[:, 3, None, :3]
        for palm in turn[self.palms, 3, :3]:
            self._hold(palm, points)
        ends, spread = self._shadows(points)
        camera = self.scene.camera
        view = np.array(camera.matrix_world.normalized().inverted()).T
        points, ends = (p @ view[:3, :3] + view[3, :3] for p in (points, ends))
        corners = np.array([corner[:] for corner in camera.data.view_frame(scene=self.scene)])
        (right, top), (left, bottom) = (side(corners[:, :2], 0) for side in (np.max, np.min))
        away = abs(corners[0, 2])
        if camera.data.type != "PERSP":  # ponytail: other lenses keep everything
            self.out[:], self.cast[:] = False, np.inf
            return
        wide, tall = right - left, top - bottom
        planes = np.array([(0, 0, 1), (1, 0, (right + MARGIN * wide) / away), (-1, 0, -(left - MARGIN * wide) / away),
                           (0, 1, (top + MARGIN * tall) / away), (0, -1, -(bottom - MARGIN * tall) / away)])
        planes /= np.linalg.norm(planes, axis=1)[:, None]
        sides = (points @ planes.T > 0).all(1) & (ends @ planes.T > spread[..., None]).all(1)
        shown = np.array([not obj.hide_render and not obj.visible_get(view_layer=self.layer) for obj in self.objects])
        sides[shown] = False  # it renders, but nothing here keeps its bounds up to date
        # Beyond one side at two looks running, it crossed nothing in between, so blur cannot show it either.
        self.out &= (sides if self.sides is None else sides & self.sides).any(1)
        self.sides = sides
        both = np.concatenate((points, ends), 1)
        with np.errstate(divide="ignore", invalid="ignore"):
            size = np.ptp(both[..., :2] / both[..., 2:], axis=1).max(1) * away / tall * 1920
        known = (both[..., 2] < 0).all(1) & np.isfinite(spread).all(1)
        self.cast = np.maximum(self.cast, np.where(known, size, np.inf))

    def _hold(self, palm, points):
        """Keep each thing within reach of a palm, up to the largest family round it that is no bigger than a thing."""
        low, high = points.min(1), points.max(1)
        near = np.linalg.norm(np.maximum(low - palm, palm - high).clip(0), axis=1) < GRIP
        for held in (self.objects[i] for i in np.flatnonzero(near & self.shapes)):
            if held in self.kept:
                continue
            thing, family = held, {held}
            while (thing := thing.parent) is not None:
                around = {thing, *thing.children_recursive}
                part = self.shapes & np.array([obj in around for obj in self.objects])
                if np.linalg.norm(high[part].max(0) - low[part].min(0)) > THING:
                    break
                family = around
            self.kept |= family
            for obj in family:
                self.sizes.pop(obj, None)

    def _shadows(self, points):
        """Where the key could throw each corner's shadow at most, and how far its blur spreads there."""
        ends, spread = points.copy(), np.zeros(points.shape[:2])
        # ponytail: only one sun's shadows are worked out, and not those of a sun Blender finds in a sky picture
        if self.practicals or self.key is None or self.key.data.type != "SUN" or _sky_sun(self.scene.world):
            spread[:] = np.inf
        else:
            drawn = np.array([not obj.hide_render for obj in self.objects], bool)
            solid, way = points[self.shapes & drawn], -np.array(self.key.matrix_world.normalized())[:3, 2]
            reach = np.linalg.norm(np.ptp(solid.reshape(-1, 3), axis=0)) if len(solid) else 0.0
            low = min(self.low, solid[..., 2].min() if len(solid) else np.inf)
            fall = (points[..., 2] - low) / -way[2] if way[2] < -1e-3 and low > -np.inf else reach
            fall = np.clip(fall, 0, reach) * np.ones(points.shape[:2])  # nothing lies lower to catch it
            ends += fall[..., None] * way
            spread = fall * np.tan(self.key.data.angle / 2)
        none = [i for i, obj in enumerate(self.objects) if not obj.visible_shadow]
        ends[none], spread[none] = points[none], 0.0
        return ends, spread

    def unseen(self):
        return [obj for obj, out in zip(self.objects, self.out) if out and obj not in self.instanced]

    def faint(self):
        return [obj for obj, size, shape in zip(self.objects, self.cast, self.shapes)
                if shape and size <= SHADOW and obj not in self.instanced and obj not in self.kept]


def _sky_sun(world):
    """Whether Blender may draw shadows from a bright spot in the sky: a picture's, or a sky texture's."""
    if world is None or not world.use_sun_shadow or not world.sun_threshold:
        return False
    trees, seen = [world.node_tree], set()
    while trees:
        tree = trees.pop()
        if tree is None or tree in seen:
            continue
        seen.add(tree)
        if any(node.type in ("TEX_ENVIRONMENT", "TEX_IMAGE", "TEX_SKY") for node in tree.nodes):
            return True
        trees += [node.node_tree for node in tree.nodes if node.type == "GROUP"]
    return False


def _hideable(objects):
    """Those of the objects that only each other, plain children, collections and scenes make use of."""
    hide, users, holders = set(objects), bpy.data.user_map(), (bpy.types.Collection, bpy.types.Scene)
    for collection in bpy.data.collections:  # instanced, or read by nodes
        if not all(isinstance(user, holders) for user in users.get(collection, ())):
            hide.difference_update(collection.all_objects)

    def needed(obj):
        return any(not isinstance(user, holders) and user not in hide and not (
            isinstance(user, bpy.types.Object) and user.parent == obj and not user.modifiers
            and not user.constraints and user.animation_data is None) for user in users.get(obj, ()))
    while drop := set(filter(needed, hide)):
        hide -= drop
    return hide


def _special(obj):
    """Whether hiding it could change more than itself, or its bounds could be wrong."""
    return (obj.instance_type != "NONE" or obj.rigid_body or obj.particle_systems
            or any(m.type == "COLLISION" or (m.show_render != m.show_viewport and m.type != "WEIGHTED_NORMAL")
                   for m in obj.modifiers)
            or any(_emits(slot.material) for slot in obj.material_slots if slot.material))


def _emits(material):
    """Whether a material gives off light, or moves the surface out of its bounds."""
    for node in material.node_tree.nodes if material.node_tree else ():
        strength = node.inputs.get("Emission Strength") or (node.type == "EMISSION" and node.inputs["Strength"])
        if strength and (strength.is_linked or strength.default_value > 0):
            return True
        if node.type == "OUTPUT_MATERIAL" and node.inputs["Displacement"].is_linked:
            return True
    return False


def _on_rig(obj):
    while obj is not None and obj.type != "ARMATURE":
        obj = obj.parent
    return obj is not None


def _names(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for part in value.values():
            yield from _names(part)
    elif isinstance(value, list):
        for part in value:
            yield from _names(part)


def _kept(scene, audit):
    """The objects a shot's audit row names, with their whole families, and the tagged and focused ones."""
    named = {key: value for key, value in audit.items() if key not in ROUTE and key != "cast"}
    named["cast"] = [row for row in audit.get("cast", ()) if row.get("role") != "background"]
    names = set(_names(named))
    kept = {obj for obj in scene.objects if obj.name in names or any(
        obj.get(tag) for tag in ("kreelux_hero", "kreelux_hero_prop", "kreelux_persistent_prop"))}
    for collection in bpy.data.collections:
        if collection.name in names:
            kept.update(collection.all_objects)
    kept.add(scene.camera.data.dof.focus_object)
    kept.discard(None)
    for obj in tuple(kept):
        kept.update(obj.children_recursive)
        while obj.parent is not None:
            obj = obj.parent
            kept.add(obj)
    return kept


def _measure(watch):
    """Grow each thing's largest size on screen to this frame's, and drop what passes its cut-off."""
    camera, sizes = watch.scene.camera, watch.sizes
    view = camera.matrix_world.normalized().inverted()
    corners = camera.data.view_frame(scene=watch.scene)
    tall, away = corners[0].y - corners[2].y, abs(corners[0].z)
    for obj in tuple(sizes):
        cutoff, space, centre, size = watch.things[obj]
        space = space()
        size *= max(space.to_scale())  # this frame's: things pop up and grow
        # Taken from its nearest point, and beside or behind the camera as if in front: never too small.
        depth = away if camera.data.type == "ORTHO" else max(abs((view @ space @ centre).z) - size / 2, 1e-6)
        sizes[obj] = max(sizes[obj], size * away / depth / abs(tall) * 1920)
        if sizes[obj] > cutoff:
            del sizes[obj]


def _swap(obj, mesh, undo):
    old, obj.data = obj.data, mesh
    undo.append(lambda: setattr(obj, "data", old))


def _drop_trim(rig, undo):
    for obj in rig.children:
        small = obj.type == "MESH" and obj.data.attributes.get("kreelux_detail")
        if not small or not any(item.value for item in small.data):
            continue
        mesh = obj.data.copy()
        undo.append(lambda mesh=mesh: bpy.data.meshes.remove(mesh))
        bm = bmesh.new()
        bm.from_mesh(mesh)
        tag = bm.faces.layers.bool["kreelux_detail"]
        bmesh.ops.delete(bm, geom=[face for face in bm.faces if face[tag]], context="FACES")
        bm.to_mesh(mesh)
        bm.free()
        _swap(obj, mesh, undo)


def _pose_nodes(poses, first):
    """Show the child collection of `poses` for the frame: sub-frames round to it, so blur never spans two poses."""
    group = bpy.data.node_groups.new("Kreelux held poses", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, link = group.nodes, group.links.new
    source, place = nodes.new("GeometryNodeCollectionInfo"), nodes.new("GeometryNodeInstanceOnPoints")
    source.inputs["Collection"].default_value = poses
    source.inputs["Separate Children"].default_value = place.inputs["Pick Instance"].default_value = True
    value = nodes.new("GeometryNodeInputSceneTime").outputs["Frame"]
    for operation, number in (("SUBTRACT", first - 0.5), ("DIVIDE", HOLD), ("FLOOR", 0)):
        math = nodes.new("ShaderNodeMath")
        math.operation, math.inputs[1].default_value = operation, number
        link(value, math.inputs[0])
        value = math.outputs[0]
    link(value, place.inputs["Instance Index"])
    link(nodes.new("GeometryNodePoints").outputs[0], place.inputs["Points"])
    link(source.outputs[0], place.inputs["Instance"])
    link(place.outputs[0], nodes.new("NodeGroupOutput").inputs[0])
    return group


def _alone(scene, rig):
    """Whether a rig and its meshes move by themselves: nothing rides on them, and they ride on nothing. A rig with a
    part that does not show the same here as in the render is not."""
    family = {rig, *rig.children_recursive}
    return (rig.parent is None and not rig.constraints and all(o.type in ("MESH", "EMPTY") for o in family - {rig})
            and not any(any(c.hide_render for c in o.users_collection) or not (o.hide_render or o.visible_get())
                        for o in family if o.type == "MESH")  # a part its collection or the viewport hides
            and not any(getattr(c, "target", None) in family for o in scene.objects for c in o.constraints))


def _hold_poses(scene, shot, rigs, undo):
    """Swap each rig for one object that instances its meshes as posed every HOLD frames. Nothing on it is worked out
    again while it renders, which is the saving: Blender re-poses and re-smooths a rig every frame, held or not."""
    frames = range(shot["start"], shot["end"] + 1, HOLD)
    rigs = [rig for rig in rigs if _alone(scene, rig)][:BAKES // len(frames)]
    if not rigs:
        return
    spare, rigid, parts = [], {}, {rig: [[] for _ in frames] for rig in rigs}
    undo.append(lambda: bpy.data.batch_remove(spare))  # one at a time takes a time that grows with their square
    for index, frame in enumerate(frames):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        for rig in rigs:
            for part in (o for o in rig.children_recursive if o.type == "MESH"):
                seen = part.evaluated_get(graph)
                if seen.hide_render:
                    continue
                mesh = rigid.get(part)  # hair and the head keep their shape: one mesh does for every pose
                if mesh is None:
                    mesh = bpy.data.meshes.new_from_object(seen, preserve_all_data_layers=True, depsgraph=graph)
                    spare.append(mesh)
                    if not any(m.type == "ARMATURE" or m.name == "Kreelux trim" for m in part.modifiers):
                        rigid[part] = mesh
                parts[rig][index].append((part, mesh, seen.matrix_world.copy()))
    for rig in rigs:  # only now: what a step adds is sorted into the scene again at the next
        poses = bpy.data.collections.new("Kreelux held poses")
        spare.append(poses)
        for index, found in enumerate(parts[rig]):
            pose = bpy.data.collections.new(f"{index:05d}")  # Collection Info sorts by name
            poses.children.link(pose)
            spare.append(pose)
            for part, mesh, place in found:
                held = part.copy()
                spare.append(held)
                held.animation_data_clear()
                held.modifiers.clear()
                held.constraints.clear()
                held.parent, held.data, held.matrix_world = None, mesh, place
                held.hide_render = held.hide_viewport = False
                pose.objects.link(held)
        for obj in (rig, *rig.children_recursive):
            for home in obj.users_collection:
                home.objects.unlink(obj)
                undo.append(lambda h=home, o=obj: h.objects.link(o))
        group = _pose_nodes(poses, shot["start"])
        stand_in = bpy.data.objects.new(f"{rig.name} held", bpy.data.meshes.new("Kreelux held poses"))
        spare += (group, stand_in, stand_in.data)
        stand_in.modifiers.new("Kreelux held poses", "NODES").node_group = group
        scene.collection.objects.link(stand_in)


def _area(mesh):
    areas = np.empty(len(mesh.polygons), "f")
    mesh.polygons.foreach_get("area", areas)
    return areas.sum()


def _thin(objects, undo, surface=0):
    """Give far scenery decimated meshes: one for each source mesh, whatever the number of objects sharing it.
    One that keeps less than `surface` of its area stays as it is: loose leaves vanish instead of getting simpler."""
    if not objects:
        return
    bench = bpy.data.scenes.new("Kreelux far scenery")  # a scene of its own, so the set is not worked out again
    thinned = {}
    for obj in objects:
        if obj.data not in thinned:
            thinned[obj.data] = copy = bpy.data.objects.new("Kreelux far scenery", obj.data)
            copy.modifiers.new("Thin", "DECIMATE").ratio = THIN
            bench.collection.objects.link(copy)
    layer = bench.view_layers[0]
    layer.update()
    graph = layer.depsgraph
    for mesh, copy in thinned.items():
        thinned[mesh] = bpy.data.meshes.new_from_object(copy.evaluated_get(graph), preserve_all_data_layers=True,
                                                        depsgraph=graph)
        bpy.data.objects.remove(copy)
        undo.append(lambda m=thinned[mesh]: bpy.data.meshes.remove(m))
    bpy.data.scenes.remove(bench)
    lossy = {mesh for mesh, thin in thinned.items() if _area(thin) < surface * _area(mesh)}
    for obj in objects:
        if obj.data not in lossy:
            _swap(obj, thinned[obj.data], undo)


def share_materials(reading=""):
    """Give meshes whose materials are alike in everything but name one of them, and return how many went spare.

    Once a run, after the checks; never saved, so never undone. Left alone: materials with animation or drivers of
    their own, those anything but a mesh or a curve uses, and those whose name is anywhere in the text `reading`.
    """
    if not SHARE:
        return 0
    users, first, twin, kinds = bpy.data.user_map(), {}, {}, (bpy.types.Mesh, bpy.types.Curve)
    for material in bpy.data.materials:
        tree = material.node_tree
        if (material.name in reading or material.library or tree is None or material.animation_data
                or tree.animation_data or not all(isinstance(user, kinds) for user in users.get(material, ()))):
            continue
        links = [(link.from_node.name, link.from_socket.identifier, link.to_node.name, link.to_socket.identifier,
                  link.is_muted) for link in tree.links]
        alike = repr((_values(material), [_values(node) for node in tree.nodes], links, sorted(
            (key, str(value)) for key, value in material.items())))
        if first.setdefault(alike, material) != material:
            twin[material] = first[alike]
    for mesh in {mesh for material in twin for mesh in users.get(material, ())}:
        for index, material in enumerate(mesh.materials):
            if material in twin:
                mesh.materials[index] = twin[material]
    return len(twin)


def _values(block):
    """Every setting of a material, node or socket, down to its colour ramps and curves."""
    found = []
    for prop in block.bl_rna.properties:
        name = prop.identifier
        if name in PRIVATE or (name == "name" and isinstance(block, bpy.types.ID)):
            continue
        value = getattr(block, name)
        if isinstance(value, bpy.types.ID):
            value = value.as_pointer()  # the same picture or group, not one like it
        elif prop.type == "POINTER":
            value = value and _values(value)
        elif prop.type == "COLLECTION":
            value = [_values(item) for item in value]
        elif getattr(prop, "is_array", False):
            value = tuple(value)
        found.append((name, value))
    return found
