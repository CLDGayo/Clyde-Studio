"""Run with Blender's Python to test evaluated prop support and attachment."""

from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepreview_geometry as geometry


class Context:
    meters_per_unit = 1.0
    tolerance = 0.001

    def __init__(self):
        bpy.context.view_layer.update()
        self.scene = bpy.context.scene
        self.depsgraph = bpy.context.evaluated_depsgraph_get()
        self.failures = []

    def object(self, name):
        return self.scene.objects[name]

    def is_visible(self, obj):
        return not obj.evaluated_get(self.depsgraph).hide_render

    def fail(self, code, detail, objects=()):
        self.failures.append((code, detail, tuple(objects)))


def cube(name, center, side):
    bpy.ops.mesh.primitive_cube_add(size=side, location=center)
    obj = bpy.context.object
    obj.name = name
    return obj


def empty(name, parent):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def grounded(obj):
    return {"mode": "grounded", "start": 1, "end": 3, "base": obj.name, "support": floor.name}


def check(obj, *states, frame=1, reject=None):
    bpy.context.scene.frame_set(frame)
    context = Context()
    row = {"object": obj.name, "meshes": [obj.name], "states": list(states), "support": floor.name}
    try:
        geometry._prop(geometry._Frame(context), row, frame)
    except ValueError as exc:
        assert reject and reject in str(exc), exc
    else:
        assert reject is None, f"Expected {reject!r}"
    return {code for code, *_ in context.failures}


def settle_angled_mesh(obj):
    # Rounded props have no vertex on the lowest rotated box corner.
    sample = geometry._Frame(Context()).load(obj.name)
    obj.location.z += 0.001 - min(point.z for point in sample.points)
    settled = geometry._Frame(Context()).load(obj.name)
    assert min(point.z for point in settled.points) - settled.bounds[2][0] > 0.01
    assert not check(obj, grounded(obj))


bpy.ops.wm.read_factory_settings(use_empty=True)
floor = cube("Stage Deck", (0, 0, -0.2), 4)
floor.scale.z = 0.1
bpy.ops.mesh.primitive_torus_add(rotation=(0.37, 0.72, 0.11), major_radius=0.5, minor_radius=0.04)
hoop = bpy.context.object
hoop.name = "Angled hoop"
settle_angled_mesh(hoop)
bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=0.43, rotation=(0.27, 0.48, 0.21))
cylinder = bpy.context.object
cylinder.name = "Angled cylinder"
settle_angled_mesh(cylinder)

hero = cube("Hero prop", (0.0, 0.0, 0.35), 0.2)
cube("Hand mesh touching prop", (0.15, 0.0, 0.35), 0.1)
assert check(hero, grounded(hero)) == {"PROP_UNCONSTRAINED", "PROP_GROUNDING"}
assert check(hero, reject="exactly one explicit support state") == {"PROP_UNCONSTRAINED"}

holder = empty("Holder", None)
constraint = hero.constraints.new("CHILD_OF")
constraint.target = holder
constraint.influence = 0.5
assert check(hero, grounded(hero), reject="still has an active grip") == {"PROP_UNCONSTRAINED"}
constraint.influence = 0.51
assert not check(hero, grounded(hero), reject="still has an active grip")
constraint.mute = True
assert check(hero, grounded(hero)) == {"PROP_UNCONSTRAINED", "PROP_GROUNDING"}
hero.constraints.remove(constraint)

for mode in ("airborne", "thrown"):
    transit = {"mode": mode, "start": 1, "end": 1}
    resumed = {**grounded(hero), "start": 2}
    assert not check(hero, transit, resumed)
    assert check(hero, transit, resumed, frame=2) == {"PROP_UNCONSTRAINED", "PROP_GROUNDING"}

bpy.ops.object.armature_add(location=(0.4, 0, 0.5))
rig = bpy.context.object
rig.name = "Holder armature"
bone = rig.pose.bones[0].name
socket = empty("Hand socket", rig)
socket.parent_type = "BONE"
socket.parent_bone = bone
hero.parent = socket
hero.location = (0, 0, 0)
grip = empty("Hero contact", hero)
held = {
    "mode": "constrained",
    "start": 1,
    "end": 3,
    "support": floor.name,
    "target": rig.name,
    "subtarget": bone,
    "constraint": None,
    "grip": grip.name,
    "socket": socket.name,
}
assert not check(hero, held)

print("GROUNDING REGRESSIONS PASSED: evaluated contacts, off-floor prop, weak attachment, exceptions, attached grip")
