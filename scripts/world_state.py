"""Validate the reviewed occupancy ledger independently of camera framing."""

import json
import math
from pathlib import Path


PRESENCE = {"present", "absent", "hidden"}
NATIVE_SEAT_SUPPORT_ROLES = frozenset({"pelvis", "upper_leg_l", "upper_leg_r"})
SURFACE_TYPES = {"CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME", "GREASEPENCIL"}


def _require(condition, detail):
    if not condition:
        raise ValueError(detail)


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _names(values):
    return isinstance(values, list) and all(_name(value) for value in values) and len(set(values)) == len(values)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _vector(value):
    return isinstance(value, list) and len(value) == 3 and all(_number(n) for n in value)


def _validate_anchor(anchor, label):
    _require(isinstance(anchor, dict), f"{label} needs an anchor object")
    if set(anchor) == {"point", "tolerance"}:
        _require(_vector(anchor["point"]) and _number(anchor["tolerance"]) and anchor["tolerance"] > 0,
                 f"{label} needs a world-space point and positive tolerance")
    else:
        _require(set(anchor) == {"min", "max"} and _vector(anchor["min"]) and _vector(anchor["max"])
                 and all(lo < hi for lo, hi in zip(anchor["min"], anchor["max"])),
                 f"{label} needs ordered world-space zone bounds")


def _validate_state(kind, state, anchor, anchors, label):
    _require(isinstance(state, dict) and isinstance(state.get("presence"), str) and state["presence"] in PRESENCE,
             f"{label} needs presence present, absent, or hidden")
    _require((anchor is None and (kind == "crowd" or state["presence"] != "present"))
             or (_name(anchor) and anchor in anchors), f"{label} needs a declared anchor or zone")
    if kind == "character":
        _require(_name(state.get("wardrobe")), f"{label} needs an active wardrobe label")
    if kind == "prop":
        _require(isinstance(state.get("support"), str) and state["support"] in {"attached", "grounded", "free"},
                 f"{label} needs support attached, grounded, or free")


def _validate_bindings(entity, label):
    bindings = entity.get("bindings")
    _require(isinstance(bindings, dict) and all(_name(name) for name in bindings),
             f"{label} needs exact scene bindings")
    roster = entity.get("seat_roster")
    if entity["kind"] == "crowd":
        _require(type(entity.get("expected_count")) is int and entity["expected_count"] > 0,
                 f"{label} needs a positive crowd count")
        if roster is not None:
            _validate_seat_roster(roster, entity["expected_count"], label)
    for scene, binding in bindings.items():
        where = f"{label} in {scene}"
        _require(isinstance(binding, dict), f"{where} needs a binding object")
        if entity["kind"] == "crowd":
            _require(_name(binding.get("collection")) and _names(binding.get("members")),
                     f"{where} needs a collection and unique member roots")
            if roster is not None:
                seats = binding.get("seat_members")
                _require(isinstance(seats, dict) and seats.keys() == roster.keys()
                         and _names(list(seats.values())) and set(seats.values()) == set(binding["members"]),
                         f"{where} needs the approved stable seat IDs bound to its exact member roots")
        else:
            _require(_name(binding.get("object")) and _names(binding.get("required_objects", [])),
                     f"{where} needs an object root and optional unique required objects")
            wardrobe = binding.get("wardrobe", {})
            _require(isinstance(wardrobe, dict) and all(_name(style) and _names(parts) and parts
                                                      for style, parts in wardrobe.items()),
                     f"{where} has invalid wardrobe witnesses")


def _validate_seat_roster(roster, count, label):
    _require(isinstance(roster, dict) and len(roster) == count and all(_name(seat) for seat in roster),
             f"{label} needs one stable seat record for each occupant")
    occupants = set()
    sources = {}
    for seat, row in roster.items():
        where = f"{label} seat {seat!r}"
        _require(isinstance(row, dict) and _name(row.get("occupant_id")) and _name(row.get("source_family"))
                 and _names(row.get("sources")) and bool(row["sources"]),
                 f"{where} needs an occupant identity and an approved source family with exact native variants")
        supports = row.get("support_by_source")
        _require(isinstance(supports, dict) and supports.keys() == set(row["sources"]),
                 f"{where} needs exact support mesh roles for every approved native source variant")
        for source, parts in supports.items():
            _require(isinstance(parts, dict) and bool(parts)
                     and all(_name(name) and _name(role) and role in NATIVE_SEAT_SUPPORT_ROLES
                             for name, role in parts.items()),
                     f"{where} source {source!r} needs named pelvis or upper-leg support meshes")
        occupant = row["occupant_id"]
        _require(occupant not in occupants, f"{where} repeats occupant identity {occupant!r}")
        occupants.add(occupant)
        for source in row["sources"]:
            family = sources.setdefault(source, row["source_family"])
            _require(family == row["source_family"], f"{where} native source {source!r} is in two source families")


def _validate_block(block):
    keys = ("scene_block_id", "location", "time_block")
    _require(isinstance(block, dict) and all(_name(block.get(key)) for key in keys),
             "Every scene block needs a scene_block_id, location, and time_block")
    block_id = block["scene_block_id"]
    first, last = block.get("start_frame"), block.get("end_frame")
    _require(type(first) is int and type(last) is int and first <= last, f"{block_id} needs an inclusive frame range")
    anchors = block.get("anchors")
    _require(isinstance(anchors, dict) and all(_name(key) for key in anchors), f"{block_id} needs a named anchors map")
    for key, anchor in anchors.items():
        _validate_anchor(anchor, f"{block_id}/{key}")
    entities = {}
    physical_roots = {}
    _require(isinstance(block.get("occupants"), list), f"{block_id} needs an occupants list")
    for entity in block["occupants"]:
        _require(isinstance(entity, dict) and _name(entity.get("entity_id")), f"{block_id} has an unnamed occupant")
        entity_id = entity["entity_id"]
        label = f"{block_id}/{entity_id}"
        kind = entity.get("kind")
        _require(entity_id not in entities and kind in ("character", "crowd", "prop"),
                 f"{label} has duplicate identity or invalid kind")
        _validate_state(kind, entity.get("state"), entity.get("anchor"), anchors, label)
        _validate_bindings(entity, label)
        for scene, binding in entity["bindings"].items():
            roots = binding["members"] if kind == "crowd" else (binding["object"],)
            for root in roots:
                previous = physical_roots.setdefault((scene, root), entity_id)
                _require(previous == entity_id,
                         f"{label} shares physical root {root!r} in {scene!r} with occupant {previous!r}")
        entities[entity_id] = entity
    for entity_id, entity in entities.items():
        neighbors = entity.get("neighbors", [])
        _require(_names(neighbors) and all(name != entity_id and name in entities
                                         and entities[name]["kind"] == "character" for name in neighbors),
                 f"{block_id}/{entity_id} names an unknown or invalid adjacent character")
    _require(isinstance(block.get("transitions"), list), f"{block_id} needs a transitions list")
    events = {entity_id: [] for entity_id in entities}
    for event in block["transitions"]:
        _require(isinstance(event, dict) and _name(event.get("entity_id")) and event["entity_id"] in entities,
                 f"{block_id} has a transition for an unknown occupant")
        entity_id = event["entity_id"]
        label = f"{block_id}/{entity_id} transition"
        low, high = event.get("from_frame"), event.get("to_frame")
        _require(type(low) is int and type(high) is int and first <= low < high <= last and _name(event.get("reason")),
                 f"{label} needs ascending in-block frames and a reason")
        kind = entities[entity_id]["kind"]
        for endpoint in ("from", "to"):
            _require(f"{endpoint}_anchor" in event, f"{label} needs {endpoint}_anchor")
            _validate_state(kind, event.get(f"{endpoint}_state"), event[f"{endpoint}_anchor"], anchors, label)
        events[entity_id].append(event)
    for entity_id, transitions in events.items():
        transitions.sort(key=lambda event: event["from_frame"])
        entity = entities[entity_id]
        state, anchor, last_frame = entity["state"], entity.get("anchor"), first
        wardrobe_states = [state]
        for event in transitions:
            _require(event["from_frame"] >= last_frame and event["from_state"] == state and event["from_anchor"] == anchor,
                     f"{block_id}/{entity_id} transition overlaps or disagrees with the previous state")
            _require((state, anchor) != (event["to_state"], event["to_anchor"]),
                     f"{block_id}/{entity_id} transition changes neither state nor anchor")
            state, anchor, last_frame = event["to_state"], event["to_anchor"], event["to_frame"]
            wardrobe_states.append(state)
        if entity["kind"] == "character":
            styles = {state["wardrobe"] for state in wardrobe_states if state["presence"] == "present"}
            if len(styles) > 1:
                for scene, binding in entity["bindings"].items():
                    _require(styles <= binding.get("wardrobe", {}).keys(),
                             f"{block_id}/{entity_id} needs render witnesses for each changed wardrobe in {scene!r}")
    return events


def _effective_state(entity, transitions, frame):
    state, anchor = entity["state"], entity.get("anchor")
    for event in transitions:
        if frame <= event["from_frame"]:
            break
        if frame < event["to_frame"]:
            # Enter after the source endpoint. Remain present until an exit's destination endpoint.
            if state["presence"] != "present" and event["to_state"]["presence"] == "present":
                state = event["to_state"]
            return state, anchor, anchor != event["to_anchor"]
        state, anchor = event["to_state"], event["to_anchor"]
    return state, anchor, False


def _in_anchor(position, anchor):
    if "point" in anchor:
        return math.dist(position, anchor["point"]) <= anchor["tolerance"]
    return all(lo <= value <= hi for value, lo, hi in zip(position, anchor["min"], anchor["max"]))


def _render_layers(layer):
    if layer.exclude or layer.holdout or layer.collection.hide_render:
        return
    yield layer
    for child in layer.children:
        yield from _render_layers(child)


def _all_layers(layer):
    yield layer
    for child in layer.children:
        yield from _all_layers(child)


def render_object_names(layer):
    """Capture the render-eligible collection layout once for a shot in this view layer."""
    return {obj.name for node in _render_layers(layer.layer_collection) for obj in node.collection.objects}


def _surface(obj):
    if obj.type == "MESH":
        return bool(obj.data.polygons)
    return obj.type in SURFACE_TYPES


def _camera_visible(obj):
    return not obj.hide_render and not obj.is_holdout and obj.visible_camera


def _show_surface(obj):
    return _surface(obj) and (not obj.is_instancer or obj.show_instancer_for_render)


def _belongs(root, obj):
    ancestor = obj
    while ancestor is not None:
        if ancestor == root:
            return True
        ancestor = ancestor.parent
    return any(mod.type == "ARMATURE" and mod.object == root for mod in obj.modifiers)


class _FrameVisibility:
    def __init__(self, scene, layer, depsgraph, render_names):
        self.scene = scene
        self.layer = layer
        self.depsgraph = depsgraph
        self._render_names = render_names
        self._visible_collections = None
        self._source_surfaces = {}
        self._rendered_surfaces = None
        self._family = None

    @property
    def render_names(self):
        if self._render_names is None:
            self._render_names = render_object_names(self.layer)
        return self._render_names

    def evaluated(self, obj):
        return obj.evaluated_get(self.depsgraph)

    def visible(self, obj):
        return (obj.name in self.render_names and _camera_visible(self.evaluated(obj))
                and not obj.holdout_get(view_layer=self.layer))

    def family(self, root):
        if self._family is None:
            self._family = {}
            for obj in self.scene.objects:
                parent = obj.parent
                while parent is not None:
                    self._family.setdefault(parent.name, set()).add(obj)
                    parent = parent.parent
                for mod in obj.modifiers:
                    if mod.type == "ARMATURE" and mod.object is not None:
                        self._family.setdefault(mod.object.name, set()).add(obj)
        return self._family.get(root.name, ())

    def collection_members(self, name):
        if self._visible_collections is None:
            self._visible_collections = {}
            for layer in _render_layers(self.layer.layer_collection):
                self._visible_collections.setdefault(layer.collection.name, []).append(layer)
        matches = self._visible_collections.get(name, ())
        if not matches or len({layer.collection for layer in matches}) != 1:
            return None
        return {obj.name for layer in matches for descendant in _render_layers(layer)
                for obj in descendant.collection.objects}

    def _source_surface(self, collection, seen):
        # VIEWPORT graphs can include render-hidden sources or omit render-only sources.
        # Follow the instancer's actual collection links and render flags in either case.
        if collection is None or collection.hide_render or collection in seen:
            return False
        if collection not in self._source_surfaces:
            seen = seen | {collection}
            self._source_surfaces[collection] = any(
                _camera_visible(member) and (_show_surface(member) or (
                    member.instance_type == "COLLECTION" and self._source_surface(member.instance_collection, seen)
                )) for member in map(self.evaluated, collection.objects)
            ) or any(self._source_surface(child, seen) for child in collection.children)
        return self._source_surfaces[collection]

    def _rendered_names(self):
        if self._rendered_surfaces is None:
            self._rendered_surfaces = set()
            for item in self.depsgraph.object_instances:
                obj = item.object
                if not item.show_self or not _camera_visible(obj) or not _show_surface(obj):
                    continue
                if item.is_instance:
                    if item.parent is not None:
                        self._rendered_surfaces.add(item.parent.original.name)
                else:
                    self._rendered_surfaces.add(obj.original.name)
        return self._rendered_surfaces

    def surface(self, obj):
        if not self.visible(obj):
            return False
        if self.depsgraph.mode == "RENDER":
            return obj.name in self._rendered_names()
        evaluated = self.evaluated(obj)
        return _show_surface(evaluated) or (evaluated.instance_type == "COLLECTION"
                                           and self._source_surface(evaluated.instance_collection, set()))

    def renders(self, root):
        return self.surface(root) or any(self.surface(obj) for obj in self.family(root))


def _check_crowd(view, entity, binding, state, anchor):
    collection = binding["collection"]
    membership = view.collection_members(collection)
    expected = entity["expected_count"]
    declared = binding["members"]
    if state["presence"] != "present":
        if state["presence"] == "hidden":
            removed = [name for name in declared if view.scene.objects.get(name) is None]
            if removed:
                return f"crowd logged hidden has omitted members: {', '.join(removed)}"
        rendered = [obj.name for obj in map(view.scene.objects.get, declared) if obj is not None and view.renders(obj)]
        if rendered:
            return f"crowd logged {state['presence']} still renders: {', '.join(rendered)}"
        return None
    if membership is None:
        return f"crowd collection {collection!r} is missing, ambiguous, render-hidden, or excluded; expected {expected} members"
    missing = []
    displaced = []
    for name in declared:
        obj = view.scene.objects.get(name)
        if obj is None or name not in membership or not view.visible(obj) or not view.renders(obj):
            missing.append(name)
            continue
        if anchor is not None and not _in_anchor(view.evaluated(obj).matrix_world.translation, anchor):
            displaced.append(name)
    count = len(declared) - len(missing)
    if count < expected or missing:
        detail = f"; missing or hidden members: {', '.join(missing)}" if missing else ""
        return f"crowd collection {collection!r} has {count} active members; expected {expected}{detail}"
    if displaced:
        return f"crowd members outside their anchor/zone: {', '.join(displaced)}"
    return None


def _check_object(view, binding, state, anchor):
    name = binding["object"]
    obj = view.scene.objects.get(name)
    if state["presence"] != "present":
        if obj is None and state["presence"] == "hidden":
            return f"object {name!r} logged hidden is omitted from the picture scene"
        if obj is not None and view.renders(obj):
            return f"object {name!r} logged {state['presence']} still renders"
        return None
    if obj is None:
        return f"required object {name!r} is omitted from the picture scene"
    if not view.visible(obj):
        return f"required object {name!r} is render-hidden, camera-hidden, masked, or excluded from the view layer"
    wardrobe = binding.get("wardrobe", {})
    style = state.get("wardrobe")
    if wardrobe and style not in wardrobe:
        return f"required wardrobe {style!r} has no render binding"
    active_outfit = set(wardrobe.get(style, ()))
    required = sorted(set(binding.get("required_objects", ())) | active_outfit)
    if not required and not view.renders(obj):
        return f"required object {name!r} has no render-visible surface or collection instance"
    for part_name in required:
        part = view.scene.objects.get(part_name)
        if part is None or not _belongs(obj, part) or not view.surface(part):
            return f"required surface {part_name!r} for {name!r} is missing, unrelated, render-hidden, or excluded"
    old_parts = set().union(*map(set, wardrobe.values())) - active_outfit
    for part_name in sorted(old_parts):
        part = view.scene.objects.get(part_name)
        if part is not None and view.surface(part):
            return f"inactive wardrobe surface {part_name!r} for {name!r} still renders"
    if anchor is not None:
        position = view.evaluated(obj).matrix_world.translation
        if not _in_anchor(position, anchor):
            return f"object {name!r} at {tuple(round(n, 4) for n in position)} is outside its assigned anchor/zone"
    return None


class WorldState:
    def __init__(self, data, shots):
        _require(isinstance(data, dict) and type(data.get("schema_version")) is int and data["schema_version"] == 1
                 and data.get("draft") is False, "Complete and review a non-draft schema_version 1 world_state.json")
        self.collection_locations = data.get("collection_locations")
        _require(isinstance(self.collection_locations, dict)
                 and all(_name(name) and _name(location) for name, location in self.collection_locations.items()),
                 "World state needs exact collection ownership by location")
        _require(isinstance(data.get("scene_blocks"), list) and data["scene_blocks"], "World state needs scene blocks")
        self.blocks = {}
        self.transitions = {}
        scopes = set()
        for block in data["scene_blocks"]:
            events = _validate_block(block)
            block_id = block["scene_block_id"]
            scope = block["location"], block["time_block"]
            _require(block_id not in self.blocks, f"Duplicate scene block {block_id}")
            _require(scope not in scopes,
                     f"Scene blocks repeat location {scope[0]!r} and time {scope[1]!r}; reuse one continuous roster")
            scopes.add(scope)
            self.blocks[block_id] = block
            self.transitions[block_id] = events
        for shot in shots:
            block = self._block(shot)
            _require(block["start_frame"] <= shot["start"] <= shot["end"] <= block["end_frame"],
                     f"Shot {shot['id']} extends outside its scene block")

    def _block(self, shot):
        block_id = shot.get("scene_block_id")
        _require(_name(block_id) and block_id in self.blocks, f"Shot {shot['id']} needs a reviewed scene_block_id")
        block = self.blocks[block_id]
        _require(shot.get("location") in (None, block["location"]), f"Shot {shot['id']} disagrees with scene block location")
        _require(shot.get("time_block") in (None, block["time_block"]), f"Shot {shot['id']} disagrees with scene block time")
        return block

    def validate_culling(self, shot, layer):
        location = self._block(shot)["location"]
        names = shot.get("cull_collections", [])
        _require(_names(names), f"Shot {shot['id']} needs unique exact collection names for location culling")
        if not names:
            return
        roots = list(_all_layers(layer.layer_collection))[1:]
        for name in names:
            owner = self.collection_locations.get(name)
            _require(owner is not None and owner != location,
                     f"Shot {shot['id']} cannot cull {name!r} at {location!r}: collection needs other-location ownership")
            candidates = [node for node in roots if node.collection.name == name]
            _require(candidates and len({node.collection for node in candidates}) == 1,
                     f"Shot {shot['id']} cannot cull missing or ambiguous collection {name!r}")
            for node in candidates:
                for descendant in _all_layers(node):
                    child = descendant.collection.name
                    _require(self.collection_locations.get(child) != location,
                             f"Shot {shot['id']} cannot cull {name!r}: contains active-location collection {child!r}")

    def _states(self, shot, frame):
        block = self._block(shot)
        _require(_number(frame) and shot["start"] <= frame <= shot["end"],
                 f"Frame {frame} is outside shot {shot['id']}")
        for entity in block["occupants"]:
            events = self.transitions[block["scene_block_id"]][entity["entity_id"]]
            state, anchor, moving = _effective_state(entity, events, frame)
            yield entity, state, anchor, None if moving else block["anchors"].get(anchor)

    def check_native_seats(self, shot, frame, groups, seats, observed_sources, previous):
        """Check native seat identity and its actual source against the shared ledger."""
        active = {
            (binding["collection"], frozenset(binding["members"])): (entity, binding)
            for entity, state, _, _ in self._states(shot, frame)
            if entity["kind"] == "crowd" and state["presence"] == "present"
            if (binding := entity["bindings"].get(shot["scene"])) is not None
        }
        failures = []
        for group in groups:
            collection, roots = group["collection"], frozenset(group["members"])
            approved = active.get((collection, roots))
            if approved is None:
                failures.append((group["id"], "native audience collection and roster differ from the active world-state binding"))
                continue
            entity, binding = approved
            roster = entity.get("seat_roster")
            if not roster:
                failures.append((entity["entity_id"], "native crowd needs the independent world-state seat roster"))
                continue
            signature = []
            group_failed = False
            for root in sorted(roots):
                row = seats[root]
                seat_id = row["seat_id"]
                expected = roster.get(seat_id)
                source = observed_sources.get(root)
                if (
                    expected is None or binding["seat_members"].get(seat_id) != root
                    or expected["occupant_id"] != row["occupant_id"] or expected["source_family"] != row["source_family"]
                    or source != row["source"] or source not in expected["sources"]
                ):
                    failures.append((entity["entity_id"],
                                     f"seat {seat_id!r} at {root!r} has an occupant or evaluated source {source!r} "
                                     "different from the independently approved seat and source family"))
                    group_failed = True
                elif row["seat_support_roles"] != expected["support_by_source"][source]:
                    failures.append((entity["entity_id"],
                                     f"seat {seat_id!r} at {root!r} has different evaluated support parts or roles "
                                     "from the independently approved native source"))
                    group_failed = True
                else:
                    signature.append((seat_id, row["occupant_id"], row["source_family"]))
            if not group_failed:
                pinned = ("native-seat-roster", shot["scene_block_id"], entity["entity_id"])
                signature = tuple(sorted(signature))
                if previous.setdefault(pinned, signature) != signature:
                    failures.append((entity["entity_id"], "stable seat occupant or source family changed across the scene block"))
        return failures

    def allowed_roots(self, shot, frame):
        actors, props = set(), set()
        for entity, state, _, _ in self._states(shot, frame):
            binding = entity["bindings"].get(shot["scene"])
            if state["presence"] != "present" or binding is None:
                continue
            if entity["kind"] == "crowd":
                actors.update(binding["members"])
            elif entity["kind"] == "character":
                actors.add(binding["object"])
            else:
                props.add(binding["object"])
        return actors, props

    def allows_entry(self, shot, frame, root):
        """Permit a legacy appearance check only at the exact logged first present frame."""
        block = self._block(shot)
        for entity in block["occupants"]:
            binding = entity["bindings"].get(shot["scene"])
            if binding is None or (root not in binding.get("members", ()) and root != binding.get("object")):
                continue
            for event in self.transitions[block["scene_block_id"]][entity["entity_id"]]:
                if (frame == event["from_frame"] + 1 and event["from_state"]["presence"] != "present"
                        and event["to_state"]["presence"] == "present"):
                    return True
        return False

    def check_frame(self, scene, layer, depsgraph, shot, frame, render_names=None):
        view = _FrameVisibility(scene, layer, depsgraph, render_names)
        failures = []
        for entity, state, anchor_id, anchor in self._states(shot, frame):
            binding = entity["bindings"].get(scene.name)
            if binding is None:
                detail = f"occupant logged {state['presence']} has no binding in picture scene {scene.name!r}"
            elif entity["kind"] == "crowd":
                detail = _check_crowd(view, entity, binding, state, anchor)
            else:
                detail = _check_object(view, binding, state, anchor)
            if detail:
                if anchor is not None and "anchor/zone" in detail:
                    detail += f" {anchor_id!r}"
                failures.append((entity["entity_id"], detail))
        return failures


def load_world_state(path, shots):
    """Read the same reviewed ledger for a complete cut, scoped shot, or camera trial."""
    with Path(path).open(encoding="utf-8") as stream:
        return WorldState(json.load(stream), shots)
