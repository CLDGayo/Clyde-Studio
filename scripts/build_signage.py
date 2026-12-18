"""Build a readable 3D sign with lettering fitted to its evaluated face."""

import argparse
from math import isfinite, radians
from pathlib import Path
import sys
from textwrap import wrap

import bpy


WIDTH_FRACTION = 0.85
HEIGHT_FRACTION = 0.80
BOARD_TAG = "kreelux_sign_board"
TEXT_TAG = "kreelux_sign_text"


def _bounds(points):
    coordinates = tuple(zip(*points))
    if not coordinates:
        raise ValueError("The lettering has no renderable glyph geometry.")
    return [(min(axis), max(axis)) for axis in coordinates]


def _wrap_options(text):
    lines = text.splitlines()
    longest = max(map(len, lines))
    columns = {longest, *(max(1, round(longest * step / 12)) for step in range(1, 12))}
    yield from dict.fromkeys(
        "\n".join(piece for line in lines for piece in
                  (wrap(line, width=width, break_on_hyphens=False) or [""]))
        for width in sorted(columns, reverse=True)
    )


def _fit_lettering(lettering, text, width, height, view_layer):
    curve = lettering.data
    best = None
    for option in _wrap_options(text):
        curve.body = option
        view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        evaluated = lettering.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        if mesh is None:
            raise ValueError("The lettering could not be evaluated.")
        try:
            bounds = _bounds([vertex.co[:] for vertex in mesh.vertices])
        finally:
            evaluated.to_mesh_clear()
        extent_x, extent_y = (high - low for low, high in bounds[:2])
        if extent_x <= 0 or extent_y <= 0:
            continue
        scale = min(width * WIDTH_FRACTION / extent_x, height * HEIGHT_FRACTION / extent_y)
        if best is None or scale > best[0]:
            best = (scale, option, bounds)
    if best is None:
        raise ValueError("The lettering needs glyphs with positive width and height.")
    scale, curve.body, bounds = best
    lettering.scale = (scale, scale, scale)
    lettering.location.x, lettering.location.y = (-scale * (low + high) / 2 for low, high in bounds[:2])


def _material(name, color):
    material = next((item for item in bpy.data.materials if item.get("kreelux_sign_material") == name), None)
    if material is not None:
        return material
    material = bpy.data.materials.new(name)
    material["kreelux_sign_material"] = name
    material.diffuse_color = color
    material.use_nodes = True
    material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = color
    return material


def build_signage(name, text, width, height, *, scene=None, collection=None,
                  location=(0, 0, 0), rotation=(0, 0, 0), depth=0.06, font=None,
                  board_material=None, text_material=None):
    """Return (board, lettering) on a stamped local XY face pointing along +Z.

    Dimensions are Blender units and rotation is XYZ radians. Manual line breaks
    are preserved. Additional line breaks are chosen based on measured glyphs.
    """
    if not isinstance(name, str) or not name.strip() or not isinstance(text, str) or not text.strip():
        raise ValueError("A sign needs both a name and visible text.")
    if any(not isfinite(size) or size <= 0 for size in (width, height, depth)):
        raise ValueError("Sign width, height, and depth must be finite and positive.")
    if any(len(axis) != 3 or not all(map(isfinite, axis)) for axis in (location, rotation)):
        raise ValueError("Sign location and rotation each need three finite coordinates.")

    scene = scene or bpy.context.scene
    collection = collection if collection is not None else scene.collection
    if collection != scene.collection and collection not in scene.collection.children_recursive:
        raise ValueError("The destination collection must belong to the sign's scene.")
    view_layer = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
    mesh = bpy.data.meshes.new(f"{name} Board")
    half = (width / 2, height / 2, depth / 2)
    vertices = [tuple(sign * size for sign, size in zip(corner, half))
                for corner in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                               (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))]
    mesh.from_pydata(vertices, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                                    (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    mesh.update()
    board = bpy.data.objects.new(f"{name} Board", mesh)
    curve = bpy.data.curves.new(f"{name} Lettering", "FONT")
    lettering = bpy.data.objects.new(f"{name} Lettering", curve)
    try:
        collection.objects.link(board)
        collection.objects.link(lettering)
        board.location, board.rotation_euler = location, rotation
        board[BOARD_TAG] = True
        lettering.parent = board
        lettering[TEXT_TAG] = True
        lettering[BOARD_TAG] = board.name
        lettering.location.z = depth / 2 + min(width, height) * 0.001
        curve.align_x = "CENTER"
        curve.align_y = "CENTER"
        if font is not None:
            curve.font = font
        with bpy.context.temp_override(scene=scene, view_layer=view_layer):
            _fit_lettering(lettering, text.strip("\n"), width, height, view_layer)
        mesh.materials.append(board_material or _material("Kreelux Sign Board", (0.028, 0.09, 0.13, 1)))
        curve.materials.append(text_material or _material("Kreelux Sign Ink", (0.96, 0.89, 0.72, 1)))
    except Exception:
        bpy.data.objects.remove(lettering, do_unlink=True)
        bpy.data.objects.remove(board, do_unlink=True)
        bpy.data.curves.remove(curve)
        bpy.data.meshes.remove(mesh)
        raise
    return board, lettering


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--width", type=float, required=True)
    parser.add_argument("--height", type=float, required=True)
    parser.add_argument("--depth", type=float, default=0.06)
    parser.add_argument("--location", nargs=3, type=float, default=(0, 0, 0))
    parser.add_argument("--rotation-degrees", nargs=3, type=float, default=(0, 0, 0))
    parser.add_argument("--output", type=Path, help="Write a new .blend file.")
    args = parser.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1:]
                             if "--" in sys.argv else [])
    if args.output is None and bpy.app.background:
        parser.error("--output is required in background mode to retain the sign.")
    if args.output is not None:
        args.output = args.output.expanduser().resolve()
        if args.output.suffix.lower() != ".blend" or args.output.exists():
            parser.error("--output must be a new .blend file.")
    board, lettering = build_signage(
        args.name, args.text, args.width, args.height, depth=args.depth, location=args.location,
        rotation=tuple(map(radians, args.rotation_degrees)),
    )
    if args.output is not None:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.output))
    print(f"Built {board.name!r} with {lettering.name!r}.")


if __name__ == "__main__":
    main()
