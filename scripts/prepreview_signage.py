"""Find camera-visible 3D sign lettering without relying on the shot manifest."""

from collections import defaultdict
from dataclasses import dataclass
import re

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from build_signage import BOARD_TAG, HEIGHT_FRACTION, TEXT_TAG, WIDTH_FRACTION
from world_state import render_object_names


BOARD_TYPES = {"MESH", "CURVE", "SURFACE"}
BOARD_NAME = re.compile(r"\b(?:sign(?:board|age)?|board|panel|plaque|placard|poster|banner|label|menu|chalkboard|nameplate)\b", re.I)
LETTERING_NAME = re.compile(r"\b(?:lettering|(?:sign|board)[ -]+(?:text|letters|inscription))\b", re.I)


@dataclass
class Placement:
    obj: object
    matrix: object
    instancer: object

    @property
    def name(self):
        return self.obj.original.name


def _ranges(points):
    return tuple((min(axis), max(axis)) for axis in zip(*points))


def _in_camera(scene, camera, placement):
    planes = []
    for corner in placement.obj.bound_box:
        x, y, depth = world_to_camera_view(scene, camera, placement.matrix @ Vector(corner))
        factor = depth if camera.data.type == "PERSP" else 1
        planes.append((x * factor, (1 - x) * factor, y * factor, (1 - y) * factor,
                       depth - camera.data.clip_start, camera.data.clip_end - depth))
    return all(max(values) >= 0 for values in zip(*planes))


def _points(obj, meshes):
    key = obj.as_pointer()
    if key not in meshes:
        mesh = obj.to_mesh()
        if mesh is None:
            meshes[key] = ()
        else:
            try:
                meshes[key] = tuple(vertex.co.copy() for vertex in mesh.vertices)
            finally:
                obj.to_mesh_clear()
    return meshes[key]


def _board_geometry(lettering, board, vertices):
    transform = board.matrix.inverted_safe() @ lettering.matrix
    # Cross the transformed text tangents to find the normal in the board's
    # own coordinates, including nonuniform scaling and legacy XZ signs.
    normal = transform.col[0].to_3d().cross(transform.col[1].to_3d())
    axis = max(range(3), key=lambda index: abs(normal[index]))
    if normal.length < 1e-10:
        return None
    axes = [index for index in range(3) if index != axis]
    y = max(axes, key=lambda index: abs(transform.col[1][index]))
    x = next(index for index in axes if index != y)
    board_limits = _ranges(board.obj.bound_box)
    if not board_limits:
        return None
    text_limits = _ranges(transform @ point for point in vertices)
    if any(board_limits[index][1] - board_limits[index][0] < 1e-8 for index in axes):
        return None
    return x, y, axis, board_limits, text_limits


def _resolve_board(lettering, vertices, placements, candidates):
    linked = lettering.obj.get(BOARD_TAG)
    # A stamped parent survives board renames, unlike the saved name field.
    parent = lettering.obj.parent
    while parent is not None:
        parent_name = parent.original.name
        if parent.type in BOARD_TYPES and (not linked or parent.get(BOARD_TAG) is True or parent_name == linked):
            linked = parent_name
            break
        parent = parent.parent
    if isinstance(linked, str):
        compatible = placements.get((lettering.instancer, linked), ())
        if not compatible:
            return None, None
        # Map an evaluated source board through the same instance transform.
        expected = lettering.matrix @ lettering.obj.matrix_world.inverted_safe()
        board = min(compatible, key=lambda item: (
            (expected @ item.obj.matrix_world).translation - item.matrix.translation
        ).length_squared)
        return board, _board_geometry(lettering, board, vertices)

    # Imported lettering often sits in front of a board without parenting or
    # tags. Match a named or stamped backing by face-plane proximity and
    # in-plane overlap. An ambiguous backing is a hard missing-binding result.
    ranked = []
    lettering_bounds = [Vector(corner) for corner in lettering.obj.bound_box]
    for board in candidates.get(lettering.instancer, ()):
        geometry = _board_geometry(lettering, board, lettering_bounds)
        if geometry is None:
            continue
        x, y, normal, bounds, text = geometry
        if any(min(text[i][1], bounds[i][1]) <= max(text[i][0], bounds[i][0]) for i in (x, y)):
            continue
        scales = [board.matrix.col[i].to_3d().length for i in range(3)]
        distance = min(abs(a - b) for a in text[normal] for b in bounds[normal]) * scales[normal]
        width, height = ((bounds[i][1] - bounds[i][0]) * scales[i] for i in (x, y))
        if distance > min(max(width, height) * 0.08, 0.15):
            continue
        offset = sum(abs(sum(text[i]) - sum(bounds[i])) / (bounds[i][1] - bounds[i][0])
                     for i in (x, y))
        ranked.append((distance + offset * 0.02 * min(width, height), board))
    ranked.sort(key=lambda item: item[0])
    if not ranked or (len(ranked) > 1 and ranked[1][0] - ranked[0][0] < 1e-5):
        return None, None
    _, board = ranked[0]
    return board, _board_geometry(lettering, board, vertices)


def _overflow(geometry):
    x, y, _, bounds, text = geometry
    for axis, fraction in ((x, WIDTH_FRACTION), (y, HEIGHT_FRACTION)):
        low, high = bounds[axis]
        margin = (high - low) * (1 - fraction) / 2
        tolerance = (high - low) * 1e-5
        if text[axis][0] < low + margin - tolerance or text[axis][1] > high - margin + tolerance:
            return True
    return False


def audit_signage(scene, graph, camera, *, ignore=()):
    """Return (code, detail, object names) for all lettering in the camera frustum.

    Use a real render dependency graph so inactive layers, modifiers, and
    collection instances match the shot. Temporary occlusion does not waive
    the margins. Slates are checked by the separate overlay gate.
    """
    camera = camera if camera.is_evaluated else camera.evaluated_get(graph)
    ignored = set(ignore)
    placements = defaultdict(list)
    candidates = defaultdict(list)
    lettering = []
    meshes = {}
    permitted = render_object_names(graph.view_layer_eval)
    for item in graph.object_instances:
        obj = item.object
        if not item.is_instance and obj.original.name not in permitted:
            continue
        if obj.type == "MESH" and obj.original.type == "FONT":
            continue  # The render graph also exposes the FONT's generated mesh.
        label = obj.original.name.replace("_", " ")
        is_board = obj.get(BOARD_TAG) is True
        is_text = (obj.type == "FONT" or obj.get(TEXT_TAG, False)
                   or (obj.type in BOARD_TYPES and not is_board
                       and (isinstance(obj.get(BOARD_TAG), str) or LETTERING_NAME.search(label))))
        if not is_text and obj.type not in BOARD_TYPES:
            continue
        if (not item.show_self or obj.hide_render or obj.is_holdout or not obj.visible_camera
                or (obj.instance_type != "NONE" and not obj.show_instancer_for_render)):
            continue
        parent = item.parent
        instancer = parent.original.as_pointer() if item.is_instance and parent is not None else None
        # The dependency-graph iterator reuses its instance object records.
        # Keep the source's stable evaluated object and a copy of this matrix.
        placement = Placement(obj.original.evaluated_get(graph), item.matrix_world.copy(), instancer)
        if is_text:
            if placement.name not in ignored and _in_camera(scene, camera, placement):
                lettering.append(placement)
        else:
            placements[instancer, placement.name].append(placement)
            if is_board or BOARD_NAME.search(label):
                candidates[instancer].append(placement)

    failures = []
    for text in lettering:
        vertices = _points(text.obj, meshes)
        if not vertices:
            continue
        board, geometry = _resolve_board(text, vertices, placements, candidates)
        if geometry is None:
            failures.append(("SIGN_BOARD_MISSING",
                             f"Visible 3D lettering {text.name!r} needs an unambiguous render-visible sign board.",
                             (text.name,)))
        elif _overflow(geometry):
            failures.append(("SIGN_TEXT_OVERFLOW",
                             f"{text.name!r} exceeds the centered 85% width or 80% height of {board.name!r}.",
                             (text.name, board.name)))
    return list(dict.fromkeys(failures))
