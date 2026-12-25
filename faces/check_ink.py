"""Compare the ink faces inside a saved .blend with what Three.js drew. Nothing is changed or saved.

    blender -b FILE.blend --factory-startup --python-exit-code 1 -P check_ink.py -- ink-proof.json [first frame]

ink-proof.json joins the `proof` of every animateFace() call, up to 32 frames of each face. three_handoff.py checks where
objects stand, not their shapes, so a frozen or damaged face passes there and fails here.
"""
import json
import sys

import bpy
import numpy as np

LIMIT = 0.0005  # metres

args = sys.argv[sys.argv.index("--") + 1:]
proof, first = json.load(open(args[0], encoding="utf-8")), int(args[1]) if len(args) > 1 else 0
if not proof:
    raise SystemExit("The proof is empty")
extra = {o.name for o in bpy.data.objects if "_ink_" in o.name and o.type == "MESH"} ^ set(proof)
if extra:
    raise SystemExit(f"Ink in only one of the two files: {sorted(extra)}")
scene, bad, worst, count, moved = bpy.context.scene, [], 0.0, 0, 0.0
rest, faults, seen = {}, set(), set()
for name in proof:
    obj = bpy.data.objects[name]
    if not obj.parent or obj.parent.name != name.split("_ink_")[0] + "_head":
        faults.add(f"{name} is not under its own head")
    for slot in obj.material_slots:
        if not slot.material or slot.material.name.split(".")[0] != name:
            faults.add(f"{name} has another material")
    if not obj.material_slots:
        faults.add(f"{name} has no material")
for frame in sorted({int(f) for rows in proof.values() for f in rows}):
    scene.frame_set(first + frame)
    graph = bpy.context.evaluated_depsgraph_get()
    for name, rows in proof.items():
        source = bpy.data.objects[name]
        if source.hide_render or source.hide_viewport:
            if source.parent and not source.parent.hide_render:
                faults.add(f"{name} is hidden while its head shows")
            continue  # the whole head is hidden here
        seen.add(name)
        want = np.array(rows[str(frame)]).reshape(-1, 3)[:, [0, 2, 1]] * (1, -1, 1)
        obj = bpy.data.objects[name].evaluated_get(graph)
        if source.parent:
            apart = np.array(obj.matrix_world) - np.array(source.parent.evaluated_get(graph).matrix_world)
            if np.abs(apart).max() > 1e-4:
                faults.add(f"{name} was moved on the head")
        mesh = obj.to_mesh()
        got = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", got)
        obj.to_mesh_clear()
        got, scale = got.reshape(-1, 3)[::7], max(obj.matrix_world.to_scale())
        if got.shape != want.shape:
            raise SystemExit(f"{name} has a different number of points")
        off = float(np.linalg.norm(got - want, axis=1).max()) * scale
        moved = max(moved, float(np.abs(want - rest.setdefault(name, want)).max()) * scale)
        worst, count = max(worst, off), count + len(want)
        if not off <= LIMIT:
            bad.append((name, first + frame, round(off * 1000, 2)))
shiny = [m.name for m in bpy.data.materials if "_ink_" in m.name and "_teeth" not in m.name and m.use_nodes
         for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED" and n.inputs["Specular IOR Level"].default_value > .01]
if bad or shiny or faults:
    raise SystemExit(f"INK FAULT: {len(bad)} wrong shapes (name, frame, mm) {bad[:8]}; shiny ink {shiny[:8]}; {sorted(faults)[:8]}")
if moved < LIMIT:
    raise SystemExit("The proof itself never moves")
if seen != set(proof):
    print("Not checked, hidden on every checked frame:", sorted(set(proof) - seen))
print(f"INK OK {len(seen)} ink meshes, {count} points, worst {worst * 1000:.4f} mm")
