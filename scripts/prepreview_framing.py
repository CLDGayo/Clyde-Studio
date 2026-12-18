"""Audit visible framing directly from Blender's evaluated picture scene."""

import math
import re

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from prepreview_optics import is_additive_sun_card, is_clear_glass
from world_state import render_object_names


FACE_LOW = 0.18
FACE_HIGH = 0.82
LENS_DISTANCE_M = 0.6
COVERAGE_LIMIT = 0.20
ACTING = {'speaking', 'reacting', 'eating'}
HERO_ROLES = {'hero', 'lead', 'protagonist'}
SURFACES = {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT', 'CURVES', 'POINTCLOUD', 'VOLUME'}
OVERLAY = re.compile(
    r'\b(?:work\s*print|hud|debug\s*(?:range|slate|overlay)|range\s*slate|preview\s*slate)\b', re.I
)
ACTING_ACTION = re.compile(r'\b(?:speak\w*|talk\w*|react\w*|eat\w*|chew\w*|shout\w*)\b', re.I)
BOX_EDGES = ((0, 1), (0, 3), (0, 4), (1, 2), (1, 5), (2, 3), (2, 6),
             (3, 7), (4, 5), (4, 7), (5, 6), (6, 7))


def _words(value):
    return re.sub(r'[^\w]+|_', ' ', value.casefold())


def _tagged_overlay(item, *labels):
    return (item.get('kreelux_workprint') is True or item.get('kreelux_debug_overlay') is True
            or any(OVERLAY.search(_words(value)) for value in labels if isinstance(value, str)))


def _camera_visible(obj):
    return not obj.hide_render and not obj.is_holdout and obj.visible_camera


def _pictured_instances(graph, permitted):
    for item in graph.object_instances:
        obj = item.object
        if not item.show_self or not _camera_visible(obj):
            continue
        if not item.is_instance and obj.original.name not in permitted:
            continue
        if obj.type in SURFACES and (not obj.is_instancer or obj.show_instancer_for_render):
            yield item


def _bounds(obj, matrix):
    return [matrix @ Vector(corner) for corner in obj.bound_box]


def _screen_rect(scene, camera, inverse, corners, *, include_front=False):
    near = 1e-7 if include_front else camera.data.clip_start
    depths = [-(inverse @ point).z for point in corners]
    if max(depths) <= near or min(depths) >= camera.data.clip_end:
        return None
    visible = [point for point, depth in zip(corners, depths) if depth >= near]
    # Bounds across the clip plane still have a projected silhouette.
    for i, j in BOX_EDGES:
        if (depths[i] < near) != (depths[j] < near):
            visible.append(corners[i].lerp(corners[j], (near - depths[i]) / (depths[j] - depths[i])))
    uv = [world_to_camera_view(scene, camera, point) for point in visible]
    low_x, high_x = max(0, min(p.x for p in uv)), min(1, max(p.x for p in uv))
    low_y, high_y = max(0, min(p.y for p in uv)), min(1, max(p.y for p in uv))
    if low_x <= high_x and low_y <= high_y:
        return low_x, high_x, low_y, high_y
    return None


def _point_to_bounds(origin, bounds):
    return sum(max(lo - value, value - hi, 0) ** 2 for value, (lo, hi) in zip(origin, bounds))


def _aabb_near(obj, matrix, origin, distance):
    # Broad phase via transformed bound center and absolute matrix extents.
    local = obj.bound_box
    center = matrix @ ((Vector(local[0]) + Vector(local[6])) * 0.5)
    half = (Vector(local[6]) - Vector(local[0])) * 0.5
    extent = [sum(abs(matrix[i][j] * half[j]) for j in range(3)) for i in range(3)]
    bounds = [(center[i] - extent[i], center[i] + extent[i]) for i in range(3)]
    return _point_to_bounds(origin, bounds) <= distance * distance


class _NearMesh:
    def __init__(self, name, matrix, rect, bvh):
        self.name = name
        self.inverse = matrix.inverted_safe()
        self.rect = rect
        self.bvh = bvh

    def hit(self, origin, direction, maximum):
        local_direction = self.inverse.to_3x3() @ direction
        scale = local_direction.length
        if not scale:
            return None
        _, _, _, distance = self.bvh.ray_cast(self.inverse @ origin, local_direction / scale, maximum * scale)
        return distance / scale if distance is not None else None

    def contains(self, point):
        local = self.inverse @ point
        # Three exit-facing first hits avoid treating isolated backfaces as a solid.
        for vector in (Vector((1, .29, .47)), Vector((-.31, 1, -.23)), Vector((-.13, -.33, -1))):
            vector.normalize()
            _, normal, _, distance = self.bvh.ray_cast(local, vector)
            if distance is None or normal.dot(vector) <= 0:
                return False
        return True


def _mesh_bvh(mesh, cache):
    key = mesh.as_pointer()
    if key not in cache:
        mesh.calc_loop_triangles()
        cache[key] = BVHTree.FromPolygons(
            [vertex.co for vertex in mesh.vertices],
            [tri.vertices for tri in mesh.loop_triangles], all_triangles=True,
        )
    return cache[key]


def _object_overlay(scene, camera, inverse, obj, matrix):
    data = obj.data
    if _tagged_overlay(obj, obj.original.name, getattr(data, 'name', ''), getattr(data, 'body', '')):
        return _screen_rect(scene, camera, inverse, _bounds(obj, matrix)) is not None
    return False


def visual_workprint_names(scene, graph, camera):
    """Return render-visible in-frame slate and HUD object names for a partial preview."""
    camera = camera.evaluated_get(graph)
    inverse = camera.matrix_world.normalized().inverted_safe()
    permitted = render_object_names(graph.view_layer_eval)
    return {item.object.original.name for item in _pictured_instances(graph, permitted)
            if _object_overlay(scene, camera, inverse, item.object, item.matrix_world)}


def _picture_camera(scene, graph, camera, partial_preview, distance, permitted):
    origin = camera.matrix_world.translation
    inverse = camera.matrix_world.normalized().inverted_safe()
    meshes, overlays, embedded, direct = [], set(), set(), set()
    cache = {}
    for item in _pictured_instances(graph, permitted):
        obj = item.object
        name = obj.original.name
        if not item.is_instance:
            direct.add(name)
        matrix = item.matrix_world.copy()
        data = obj.data
        if not partial_preview and _object_overlay(scene, camera, inverse, obj, matrix):
            overlays.add(name)
        if obj.type != 'MESH' or not data.polygons or not _aabb_near(obj, matrix, origin, distance):
            continue
        if is_additive_sun_card(obj):
            continue
        corners = _bounds(obj, matrix)
        rect = _screen_rect(scene, camera, inverse, corners, include_front=True)
        if rect is None:
            continue
        mesh = _NearMesh(name, matrix, rect, _mesh_bvh(data, cache))
        if all(min(point[i] for point in corners) <= origin[i] <= max(point[i] for point in corners)
               for i in range(3)) and mesh.contains(origin):
            embedded.add(name)
        # Clear glass still counts for CAMERA_INSIDE_BODY but never blocks the picture.
        if not is_clear_glass(obj, scene):
            meshes.append(mesh)
    return meshes, overlays, embedded, direct


def _compositor_overlays(scene):
    tree = getattr(scene, 'compositing_node_group', None)
    if tree is None or not scene.render.use_compositing:
        return set()
    overlays, visited = set(), set()

    def traverse(node):
        if node.as_pointer() in visited:
            return
        visited.add(node.as_pointer())
        if node.mute:
            for link in node.internal_links:
                for source in link.from_socket.links:
                    traverse(source.from_node)
            return
        image = getattr(node, 'image', None)
        if _tagged_overlay(node, node.name, node.label, getattr(image, 'name', ''), getattr(image, 'filepath', '')):
            overlays.add(node.name)
        if node.type == 'GROUP' and node.node_tree is not None:
            for output in node.node_tree.nodes:
                if output.type == 'GROUP_OUTPUT' and output.is_active_output:
                    traverse(output)
        for socket in node.inputs:
            for link in socket.links:
                if not link.is_muted:
                    traverse(link.from_node)

    for node in tree.nodes:
        if node.type == 'COMPOSITE' or (node.type == 'GROUP_OUTPUT' and node.is_active_output):
            traverse(node)
    return overlays


def _root_membership(root, obj):
    item = obj
    while item is not None:
        if item == root:
            return True
        item = item.parent
    return any(mod.type == 'ARMATURE' and mod.object == root for mod in obj.modifiers)


def _is_hero(obj):
    return (obj.get('kreelux_hero') is True
            or str(obj.get('kreelux_actor_role', '')).casefold() in HERO_ROLES)


def _action_is_acting(obj, frame):
    animation = obj.animation_data
    if animation is None:
        return False
    active = [animation.action] if animation.action is not None else []
    active += [strip.action for track in animation.nla_tracks if not track.mute
               for strip in track.strips if not strip.mute and strip.action is not None
               and strip.frame_start <= frame <= strip.frame_end]
    return any(ACTING_ACTION.search(_words(action.name)) is not None for action in active)


def _acting_roots(scene, shot, frame):
    cast = [row for row in shot.get('cast', ()) if isinstance(row, dict)]
    roots = {row.get('root') for row in cast
             if isinstance(row.get('role'), str) and row['role'].casefold() in HERO_ROLES}
    if isinstance(shot.get('hero'), str):
        roots.add(shot['hero'])
    roots.update(obj.name for obj in scene.objects if _is_hero(obj))
    active = set()
    for row in shot.get('face_actions', ()):
        if (not isinstance(row, dict) or row.get('kind') not in ACTING
                or not isinstance(row.get('actor'), str) or not row['actor'].strip()
                or type(row.get('start')) is not int or type(row.get('end')) is not int
                or not shot['start'] <= row['start'] <= row['end'] <= shot['end']):
            raise ValueError('face_actions needs the exact actor root, acting kind, and inclusive in-shot frame range.')
        if row['start'] <= frame <= row['end']:
            active.add(row['actor'])
    for row in shot.get('cue_map') or ():
        if (isinstance(row, dict) and isinstance(row.get('actor'), str)
                and (not roots or row['actor'] in roots)):
            active.add(row['actor'])
    for row in cast:
        if isinstance(row.get('root'), str) and (not roots or row['root'] in roots) and any(
            start <= frame <= end for start, end in (row.get('expressions') or {}).get('shouts', ())
        ):
            active.add(row['root'])
    for name in roots:
        root = scene.objects.get(name) if isinstance(name, str) else None
        if root is not None and (
            _action_is_acting(root, frame)
            or any(_action_is_acting(child, frame) for child in root.children_recursive)
        ):
            active.add(name)
    return sorted(active)


def _face_role(obj):
    tag = obj.get('kreelux_face_feature')
    if isinstance(tag, str):
        key = tag.casefold()
        if key in {'left_eye', 'right_eye', 'eyes', 'eye', 'mouth'}:
            return 'mouth' if key == 'mouth' else 'eye'
    tokens = set(_words(obj.name).split())
    if tokens.intersection({'eye', 'eyes', 'eyeball', 'iris', 'pupil'}):
        return 'eye'
    if tokens.intersection({'mouth', 'lips', 'lip'}):
        return 'mouth'
    return None


def _family_surface(obj, direct):
    item = obj
    while item is not None:
        if item.name in direct:
            return item.name
        item = item.parent
    return None


def _witness_position(obj):
    if obj.type in SURFACES:
        points = obj.bound_box
        return obj.matrix_world @ ((Vector(points[0]) + Vector(points[6])) * 0.5)
    return obj.matrix_world.translation.copy()


def _face_witnesses(scene, graph, shot, roots, direct, permitted):
    witnesses, missing = [], []
    rigs = {row.get('root'): scene.objects.get(row['rig']) for row in shot.get('cast', ())
            if isinstance(row, dict) and isinstance(row.get('rig'), str)}
    # Check only the nominated actor's real feature geometry or anchored Empty points.
    for name in roots:
        root = scene.objects.get(name)
        if root is None:
            missing.append((name, 'actor root'))
            continue
        features = {'eye': [], 'mouth': []}
        rig = rigs.get(name)
        related = [obj for obj in scene.objects if _root_membership(root, obj)
                   or (rig is not None and rig != root and _root_membership(rig, obj))]
        has_picture = any(obj.name in direct for obj in related)
        if not has_picture:
            missing.append((name, 'render-visible actor'))
            continue
        for obj in related:
            role = _face_role(obj)
            if role is None or obj.type not in SURFACES | {'EMPTY'}:
                continue
            if obj.type != 'EMPTY' and obj.name not in direct:
                continue
            if obj.type == 'EMPTY' and (obj.name not in permitted or not _camera_visible(obj.evaluated_get(graph))):
                continue
            evaluated = obj.evaluated_get(graph)
            features[role].append((obj.name, _witness_position(evaluated), _family_surface(obj, direct)))
        missing_roles = [role for role, points in features.items() if not points]
        if missing_roles:
            missing.append((name, ' and '.join(missing_roles) + ' witnesses'))
        witnesses.extend(feature for points in features.values() for feature in points)
    return witnesses, missing


def _contact_witnesses(scene, graph, shot, frame, direct):
    named = {}
    for row in shot.get('geometry', {}).get('camera_checks', ()):
        if row.get('start', frame) <= frame <= row.get('end', frame):
            named[row['point']] = row['subject']
    for obj in scene.objects:
        if (obj.get('kreelux_contact_witness') is True
                and obj.get('kreelux_contact_start', frame) <= frame <= obj.get('kreelux_contact_end', frame)):
            named.setdefault(obj.name, _family_surface(obj, direct))
    return [(name, _witness_position(obj.evaluated_get(graph)), surface)
            for name, surface in named.items() if (obj := scene.objects.get(name)) is not None]


class _PictureRays:
    def __init__(self, scene, camera, distance):
        frame = camera.data.view_frame(scene=scene)
        self.transform = camera.matrix_world.normalized()
        self.rotation = self.transform.to_3x3()
        self.near = camera.data.clip_start
        self.ortho = camera.data.type == 'ORTHO'
        self.distance = distance
        self.left, self.bottom = (min(point[i] for point in frame) for i in (0, 1))
        self.width = max(point.x for point in frame) - self.left
        self.height = max(point.y for point in frame) - self.bottom
        self.depth = frame[0].z

    def at(self, u, v):
        x, y = self.left + u * self.width, self.bottom + v * self.height
        if self.ortho:
            # Orthographic rays are parallel, so the lens-radius sphere can miss side rays.
            origin = self.transform @ Vector((x, y, -self.near))
            direction = self.rotation @ Vector((0, 0, -1))
            remaining_square = self.distance ** 2 - x ** 2 - y ** 2
            limit = math.sqrt(remaining_square) - self.near if remaining_square > 0 else -1
            return origin, direction, limit
        local = Vector((x, y, self.depth))
        offset = local * (self.near / -self.depth)
        return self.transform @ offset, (self.rotation @ local).normalized(), self.distance - offset.length


def _hit_in_picture(meshes, origin, direction, maximum, u, v, ignored=None):
    if maximum <= 0:
        return None
    best = maximum
    name = None
    for mesh in meshes:
        low_x, high_x, low_y, high_y = mesh.rect
        if mesh.name == ignored or not (low_x <= u <= high_x and low_y <= v <= high_y):
            continue
        hit = mesh.hit(origin, direction, best)
        if hit is not None and hit < best:
            best, name = hit, mesh.name
    return name


def _coverage(meshes, rays, samples):
    names, blocked = set(), 0
    for y in range(samples):
        v = (y + 0.5) / samples
        for x in range(samples):
            u = (x + 0.5) / samples
            origin, direction, limit = rays.at(u, v)
            name = _hit_in_picture(meshes, origin, direction, limit, u, v)
            if name is not None:
                names.add(name)
                blocked += 1
    return blocked / (samples * samples), tuple(sorted(names))


def _cleared_blockers(shot, frame):
    declared = shot.get('near_plane_exemptions', ())
    if any(
        not isinstance(row, dict) or not isinstance(row.get('object'), str)
        or not row['object'].strip() or row.get('approved_by') != 'user'
        or not isinstance(row.get('reason'), str) or not row['reason'].strip()
        or type(row.get('start')) is not int or type(row.get('end')) is not int
        or not shot['start'] <= row['start'] <= row['end'] <= shot['end']
        for row in declared
    ):
        raise ValueError('near_plane_exemptions require an exact object, in-shot range, reason, and user approval.')
    return {row['object'] for row in declared if row['start'] <= frame <= row['end']}


def audit_framing(scene, graph, camera, shot, frame, *, partial_preview=False):
    """Return hard findings from a single evaluated frame and its chosen camera."""
    camera = camera.evaluated_get(graph)
    if camera.data.type not in {'PERSP', 'ORTHO'}:
        return [('FRAMING_INPUT', 'Visual audit needs a perspective or orthographic camera.', (camera.name,))]
    units = scene.unit_settings.scale_length
    if not math.isfinite(units) or units <= 0:
        return [('FRAMING_INPUT', 'Scene unit scale must be positive to measure the 0.6 m lens clearance.', (camera.name,))]
    distance = LENS_DISTANCE_M / units
    failures = []
    try:
        cleared = _cleared_blockers(shot, frame)
    except (KeyError, TypeError, ValueError) as error:
        failures.append(('FRAMING_INPUT', str(error), (camera.name,)))
        cleared = set()
    try:
        roots = _acting_roots(scene, shot, frame)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        failures.append(('FRAMING_INPUT', str(error), (camera.name,)))
        roots = []
    permitted = render_object_names(graph.view_layer_eval)
    near, overlays, embedded, direct = _picture_camera(scene, graph, camera, partial_preview, distance, permitted)
    if not partial_preview:
        overlays.update(_compositor_overlays(scene))
    if overlays:
        failures.append(('WORKPRINT_OVERLAY', 'Workprint or debug overlay enters the picture outside a partial preview.',
                         tuple(sorted(overlays))))
    if embedded:
        failures.append(('CAMERA_INSIDE_BODY', 'Camera lens sits inside evaluated picture geometry.', tuple(sorted(embedded))))
    faces, missing = _face_witnesses(scene, graph, shot, roots, direct, permitted)
    if missing:
        for root, point in missing:
            failures.append(('FACE_EVIDENCE', f'{root} has no {point} for this acting shot.', (root,)))
    clip_start, clip_end = camera.data.clip_start, camera.data.clip_end
    for name, location, _ in faces:
        uv = world_to_camera_view(scene, camera, location)
        if not (0 <= uv.x <= 1 and FACE_LOW <= uv.y <= FACE_HIGH and clip_start <= uv.z <= clip_end):
            failures.append(('FACE_FRAMING', f'{name} projects to ({uv.x:.3f}, {uv.y:.3f}); face points need 18%–82% frame height.',
                             (name, camera.name)))
    if not near:
        return failures
    rays = _PictureRays(scene, camera, distance)
    tolerance = 0.001 / units
    for name, location, surface in faces + _contact_witnesses(scene, graph, shot, frame, direct):
        uv = world_to_camera_view(scene, camera, location)
        if not (0 <= uv.x <= 1 and 0 <= uv.y <= 1 and clip_start <= uv.z <= clip_end):
            continue
        origin, direction, limit = rays.at(uv.x, uv.y)
        limit = min(limit, (location - origin).dot(direction) - tolerance)
        blocker = _hit_in_picture(near, origin, direction, limit, uv.x, uv.y, ignored=surface)
        if blocker is not None:
            failures.append(('NEAR_PLANE_BLOCKER', f'{blocker} within 0.6 m of the lens occludes {name}.', (blocker, name)))
    candidates = [item for item in near if item.name not in cleared]
    # First reject screen rectangles whose sum is too small to exceed the limit.
    upper_bound = sum((right - left) * (top - bottom) for left, right, bottom, top in
                      (item.rect for item in candidates))
    if upper_bound > COVERAGE_LIMIT:
        covered, names = _coverage(candidates, rays, 32)
        if 0.18 <= covered <= 0.22:
            covered, names = _coverage(candidates, rays, 80)
        if covered > COVERAGE_LIMIT:
            failures.append(('NEAR_PLANE_BLOCKER', f'Geometry within 0.6 m covers {covered:.1%} of sampled frame area (limit 20%).',
                             names))
    return failures
