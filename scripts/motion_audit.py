"""Read-only temporal motion audit for kreelux Blender scenes.

Blender -b FILE.blend --python-exit-code 1 --python motion_audit.py -- --out REPORT.json \
    [--start N --end N --step N --shots manifest.json --shot-ids REGEX --rigs REGEX --allow-hold START-END ...
     --allow-glide START-END[:RIG_REGEX] ... --allow-snap START-END ... --hero REGEX]

Each shot is sampled once per frame and its history resets at the cut. Limits are
per second and use the scene fps. Exits 1 when status is fail. Never saves the .blend.
Top-level scene and fps are the first shot's (each shot row carries its own scene), so
write one report per scene when it is Step 11 review evidence.
"""

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_verified_action import action_curves  # noqa: E402
from targets import LIMITS, episode, is_long, is_new, judge, reasons  # noqa: E402
from world_state import _belongs, render_object_names  # noqa: E402

THRESHOLDS = {
    "pop_accel_m_s2": 60.0, "pop_jump_m": 0.02, "pop_speed_ratio": 3.0, "pop_window_s": 0.1,
    "flip_limb_deg_s": 1800.0, "flip_core_deg_s": 900.0,
    "contact_gap_m": 0.010, "contact_vz_m_s": 0.05, "contact_min_s": 0.05,
    "slide_warn_m": 0.002, "slide_fail_m": 0.005, "float_search_m": 0.08, "float_speed_m_s": 0.25,
    "stepped_fraction": 0.3, "stepped_jump_m_s": 0.3, "stepped_max_hold_s": 0.25, "moving_speed_m_s": 0.2,
    "rest_snap_speed_m_s": 0.5,
    "static_eps_m": 1e-5,  # ponytail: exactness tolerance per sample (not a motion limit); lens uses 1e-6 mm
    "slide_band_m": 0.0005,  # a planted sole point's wobble that is not a slide: the stock leg IK misses by 0.1-0.45 mm
    "camera_accel_m_s2": 6.0, "camera_ang_accel_deg_s2": 900.0,
    "jitter_accel_m_s2": 2.0, "jitter_ang_accel_deg_s2": 50.0,
    "lens_rate_mm_s": 60.0, "camera_moving_fraction": 0.8,
    "hold_warn_s": 0.4, "hold_fail_s": 1.0,
}
ACTING_TURN = 10.0  # degrees a second. An arm's end then moves 0.07 body heights/s. The hero share was measured with it
KEY_CONTROLS = {"Lowertorso", "Uppertorso", "Head", "IkFeet.L", "IkFeet.R", "IkArm.L", "IkArm.R", "Master", "Root"}
CORE = re.compile(r"(?i)^(head|lowertorso|uppertorso|hips?|pelvis|root|master|torso)$")
FOOT = re.compile(r"(?i)^foot[._ ]?[lr]$")
FACE = re.compile(r'(?i)\["[^"]*(face|expression|talk|mouth|viseme)[^"]*"\]$')
BODY = re.compile(r'^(pose\.bones\["[^"]+"\]\.)?(location|rotation_euler|rotation_quaternion|rotation_axis_angle|scale)$')
STAGING = re.compile(r'^(pose\.bones\["[^"]+"\]\.)?(location|rotation_euler|rotation_quaternion)$')
BONE = re.compile(r'^pose\.bones\["(.+?)"\]')
TORSO = re.compile(r"(?i)^(.+)_(torso|chest)$")  # under NAME_ROOT: a person of a Three.js take, not a box called chest
DOWN = Vector((0.0, 0.0, -1.0))


# ---------------------------------------------------------------- shots

def _shots(scene, start, end, shots, shot_ids):
    """Shot rows to audit, and each scene's cuts (every shot start, filtered or not) mapped to the camera cut to."""
    if shots is not None:
        if isinstance(shots, (str, Path)):
            shots = json.loads(Path(shots).read_text())
        rows = [{"id": str(row["id"]), "scene": row.get("scene") or scene.name, "camera": row.get("camera") or "",
                 "start": int(row["start"]), "end": int(row["end"])}
                for row in (shots["shots"] if isinstance(shots, dict) else shots)]
        cuts = {}
        for row in rows:
            cuts.setdefault(row["scene"], {})[row["start"]] = row["camera"]
    else:
        lo = scene.frame_start if start is None else start
        hi = scene.frame_end if end is None else end
        markers = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)
        cuts = sorted({lo, *(m.frame for m in markers if lo < m.frame <= hi)})
        rows = []
        for index, (a, b) in enumerate(zip(cuts, [*cuts[1:], hi + 1]), 1):
            live = [m for m in markers if m.frame <= a]
            cam = live[-1].camera if live else scene.camera
            if cam is None:
                raise ValueError(f"{scene.name!r} frame {a} has no camera: bind a timeline marker or set scene.camera.")
            rows.append({"id": live[-1].name if live else f"S{index:03d}", "scene": scene, "camera": cam,
                         "start": a, "end": b - 1})
        cuts = {scene.name: {m.frame: m.camera.name for m in markers}}
    keep = re.compile(shot_ids or ".*")
    out = []
    for row in rows:
        row["start"] = max(row["start"], start) if start is not None else row["start"]
        row["end"] = min(row["end"], end) if end is not None else row["end"]
        if row["start"] <= row["end"] and keep.search(row["id"]):
            if isinstance(row["scene"], str):  # manifest rows resolve only once kept, so drafts can be filtered
                row["scene"], row["camera"] = bpy.data.scenes.get(row["scene"]), bpy.data.objects.get(row["camera"])
                if row["scene"] is None or row["camera"] is None or row["camera"].type != "CAMERA":
                    raise ValueError(f"Shot {row['id']!r} needs an existing scene and camera in the manifest.")
            out.append(row)
    return out, cuts


# ---------------------------------------------------------------- F-curve rules

def _bindings(ad):
    if ad.action:
        yield ad.action, ad.action_slot, lambda k: k
    if ad.use_nla:
        for track in ad.nla_tracks:
            for s in track.strips:
                if not track.mute and not s.mute and s.type == "CLIP" and s.action:
                    # ponytail: maps the first repeat only; later repeats of a strip reuse the same keys
                    yield s.action, s.action_slot, (lambda k, s=s: s.frame_start + (k - s.action_frame_start) * s.scale)


def _steady(c, a, b):
    """Whether key b is a waypoint the motion runs on through, not a staging move easing into it."""
    x, pace = b.co.x, (b.co.y - a.co.y) / (b.co.x - a.co.x)
    rate_in, rate_out = c.evaluate(x) - c.evaluate(x - 1), c.evaluate(x + 1) - c.evaluate(x)
    # ponytail: 25% rate tolerance through the key; under half the segment's pace on arrival is an ease-in
    return abs(rate_in - rate_out) < 0.25 * max(abs(rate_in), abs(rate_out)) and abs(rate_in) >= 0.5 * abs(pace)


def _curve_events(scene, cuts):
    events = []
    for ob in scene.objects:
        for idb in (ob, ob.data if ob.type == "CAMERA" else None):
            if idb is None or idb.animation_data is None:
                continue
            for action, slot, to_scene in _bindings(idb.animation_data):
                quats, leaks = {}, {}
                staged = action == idb.animation_data.action  # staging is keyed directly; NLA strips are library motion
                for c in action_curves(action, slot):
                    path = c.data_path
                    match = BONE.match(path)
                    base = {"object": ob.name, "kind": ob.type, "bone": match.group(1) if match else None, "path": path}
                    if path.endswith("rotation_quaternion"):
                        quats.setdefault(path, {})[c.array_index] = c
                    kps = list(c.keyframe_points)
                    for a, b in zip(kps, kps[1:]):
                        fa, fb, dv = to_scene(a.co.x), to_scene(b.co.x), b.co.y - a.co.y
                        if path.endswith("rotation_euler") and abs(dv) > math.pi:
                            events.append({**base, "code": "KEY_WRAP", "from": fa, "frame": fb, "value": math.degrees(abs(dv)),
                                           "limit": 180.0, "unit": "deg",
                                           "detail": f"{path}[{c.array_index}] keys differ by more than 180 deg; "
                                                     "key an intended spin in steps under 180 deg"})
                        cut = round(fb)
                        if (staged and abs(dv) > 1e-4 and STAGING.match(path) and a.interpolation != "CONSTANT"
                                and abs(fb - cut) < 1e-3 and cut in cuts and fa < cut - 1
                                and (ob.type != "CAMERA" or cuts[cut] == ob.name)  # a camera cut away from stages nothing
                                and not _steady(c, a, b)):  # a staging key on the cut drags the outgoing tail
                            x = a.co.x + (cut - 1 - fa) * (b.co.x - a.co.x) / (fb - fa)  # cut - 1 in action time
                            leak = leaks.setdefault((base["bone"], cut), {"from": fa, "m": {}, "deg": 0.0, "quat": None})
                            leak["from"] = min(leak["from"], fa)
                            if path.endswith("location"):
                                leak["m"][c.array_index] = c.evaluate(x) - a.co.y
                            elif path.endswith("rotation_euler"):
                                leak["deg"] = max(leak["deg"], abs(math.degrees(c.evaluate(x) - a.co.y)))
                            else:
                                leak["quat"] = leak["quat"] or (path, a.co.x, x)
                        if abs(dv) <= 1e-6:
                            continue
                        if a.interpolation == "CONSTANT" and (ob.type == "CAMERA" or ob.type == "ARMATURE" and BODY.match(path)):
                            code = "CAMERA_STEP" if ob.type == "CAMERA" else "STEPPED_MOTION"
                            events.append({**base, "code": code, "from": fb, "frame": fb,
                                           "detail": f"{path}[{c.array_index}] steps by {abs(dv):.4g} at {fb:g}"})
                        if FACE.search(path):  # a selector swap is visible change, so it breaks a DEAD_HOLD
                            events.append({**base, "code": "FACE_CHANGE", "frame": fb,
                                           "from": fb - 1 if a.interpolation == "CONSTANT" else fa})
                            if a.interpolation != "CONSTANT":
                                events.append({**base, "code": "FACE_SELECTOR_INTERP", "from": fa, "frame": fa, "value": 1.0,
                                               "limit": 0.0, "unit": "keys",
                                               "detail": f"{path} is {a.interpolation} from {fa:g}; selectors must be CONSTANT"})
                for path, chans in quats.items():
                    if len(chans) == 4:
                        xs = sorted({k.co.x for c in chans.values() for k in c.keyframe_points})
                        qs = [Quaternion([chans[i].evaluate(x) for i in range(4)]) for x in xs]
                        for (xa, qa), (xb, qb) in zip(zip(xs, qs), zip(xs[1:], qs[1:])):
                            if qa.dot(qb) < 0:
                                match = BONE.match(path)
                                events.append({"object": ob.name, "kind": ob.type, "bone": match.group(1) if match else None,
                                               "path": path,
                                               "code": "KEY_WRAP", "from": to_scene(xa), "frame": to_scene(xb),
                                               "value": qa.dot(qb), "limit": 0.0, "unit": "dot",
                                               "detail": f"{path} adjacent keys in opposite hemispheres"})
                for (bone, cut), leak in leaks.items():
                    if leak["quat"] and len(quats.get(leak["quat"][0], {})) == 4:
                        path, xa, x = leak["quat"]
                        qa, qc = (Quaternion([quats[path][i].evaluate(t) for i in range(4)]) for t in (xa, x))
                        angle = qa.rotation_difference(qc).angle
                        leak["deg"] = max(leak["deg"], math.degrees(min(angle, 2 * math.pi - angle)))
                    # location keys are in the bone's rest frame or the parent's space: drift in world metres
                    # ponytail: matrices at the current frame; a parent bone's pose scale is ignored
                    rest = ob.data.bones.get(bone) if bone else None
                    space = (ob.matrix_world.to_3x3() @ (rest.matrix_local.to_3x3() if rest else Matrix.Identity(3)) if bone
                             else (ob.parent.matrix_world @ ob.matrix_parent_inverse).to_3x3() if ob.parent
                             else Matrix.Identity(3))
                    m = (space @ Vector([leak["m"].get(i, 0.0) for i in range(3)])).length
                    events.append({"object": ob.name, "kind": ob.type, "bone": bone, "path": None, "code": "CUT_LEAK",
                                   "from": leak["from"], "frame": cut - 1, "m": m, "deg": leak["deg"],
                                   "detail": f"keyed on cut {cut} with an interpolated key from {leak['from']:g}, so the "
                                             f"outgoing tail drifts {m * 1000:.0f} mm and {leak['deg']:.1f} deg toward the "
                                             f"next staging; key a CONSTANT hold on {cut - 1}"})
    return events


# ---------------------------------------------------------------- sampling

def _animated(ob):
    ad = ob.animation_data
    return ad is not None and (ad.action is not None or len(ad.nla_tracks) > 0)


def _supports(scene, layer):
    """Meshes that can carry a foot: everything outside armature hierarchies and skins."""
    out = []
    for o in scene.objects:
        parent = o.parent
        while parent is not None and parent.type != "ARMATURE":
            parent = parent.parent
        if o.type == "MESH" and parent is None and o.visible_get(view_layer=layer) \
                and not any(m.type == "ARMATURE" for m in o.modifiers):
            corners = [Vector(c) for c in o.bound_box]
            centre = sum(corners, Vector()) / 8
            out.append((o, centre, max((c - centre).length for c in corners)))
    return out


def _support(dg, placed, xy, z, sole):
    """Highest support under xy, cast down from 5 cm above z: (z, (name, matrix)) or (None, None).

    Only a walkable face (at most 60 degrees steep) carries it, and an underside never does unless it is the first
    hit at the sole (a floor with flipped normals). A solid lying wholly above the sole (an overhang, or a thin floor
    the sole sank right through) counts only when nothing reaches the sole; then the lowest such top does."""
    origin, best, over = Vector((xy.x, xy.y, z + 0.05)), (None, None), (None, None)
    for o, mw, centre, radius in placed:
        if (centre.xy - origin.xy).length > radius or centre.z - radius > origin.z:
            continue
        inv = mw.inverted()
        start, down, normal = inv @ origin, inv.to_3x3() @ DOWN, inv.to_3x3().transposed()
        hits = []  # (world z, world normal z) down the ray, until one at the sole
        try:
            while len(hits) < 16 and (not hits or hits[-1][0] > sole + 0.01):
                hit, loc, n, _i = o.ray_cast(start, down, depsgraph=dg)
                if not hit:
                    break
                hits.append(((mw @ loc).z, (normal @ n).normalized().z))
                start = loc + down * 1e-4  # 0.1 mm on, in world units
        except RuntimeError:  # evaluates to no mesh (instances or empty geometry), so it carries no foot
            continue
        for k, (hz, nz) in enumerate(hits):
            below, up, at_sole = hits[k + 1] if k + 1 < len(hits) else None, nz >= 0.5, hz <= sole + 0.01
            if (up and (at_sole or below is None or below[1] >= 0.5 or below[0] <= sole)  # stood on or sunk into
                    or k == 0 and at_sole and nz <= -0.5):
                if best[0] is None or hz > best[0]:
                    best = (hz, (o.name, mw))
                break
            if up and (over[0] is None or hz < over[0]):
                over = (hz, (o.name, mw))
    return best if best[0] is not None else over


def _sole(ft, ev):
    """World points of an evaluated skin that the foot bone's weight dominates (cached while the topology holds)."""
    verts = ev.data.vertices
    count, index = ft["sole"].get(ev.name, (None, None))
    if count != len(verts):
        bones = {g.index for g in ev.original.vertex_groups if g.name in ft["rig"].pose.bones}
        foot = ev.original.vertex_groups[ft["bone"]].index
        index = []
        for v in verts:
            ws = {g.group: g.weight for g in v.groups if g.group in bones}
            if ws.get(foot, 0.0) > 0 and ws[foot] >= max(ws.values()):
                index.append(v.index)
        ft["sole"][ev.name] = (len(verts), index)
    mw = ev.matrix_world
    return [mw @ verts[i].co for i in index]


def _in_picture(scene: bpy.types.Scene, cam: bpy.types.Object, ob: bpy.types.Object) -> bool:
    """Whether the object's box reaches into the picture. A sea does, though its middle lies behind the camera."""
    corners = [world_to_camera_view(scene, cam, ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    sides = zip(*((v.z, v.x * v.z, (1 - v.x) * v.z, v.y * v.z, (1 - v.y) * v.z) for v in corners))
    return all(max(side) > 0 for side in sides)   # no side of the picture has all eight corners outside


def _sample(shot, rig_re, step, shapes=False):
    scene, cam = shot["scene"], shot["camera"]
    layer = bpy.context.view_layer if scene == bpy.context.scene else scene.view_layers[0]
    frames = list(range(shot["start"], shot["end"] + 1, step))
    rigs = [o for o in scene.objects if o.type == "ARMATURE" and rig_re.search(o.name)]
    props = [o for o in scene.objects if o.type not in {"ARMATURE", "CAMERA"} and _animated(o)]
    tracks, feet = [], []
    for rig in rigs:
        tracks.append({"object": rig.name, "bone": None, "rig": rig.name, "core": True, "length": 1.0})
        for pb in rig.pose.bones:
            if pb.bone.use_deform or pb.name in KEY_CONTROLS:
                tracks.append({"object": rig.name, "bone": pb.name, "rig": rig.name, "core": bool(CORE.match(pb.name)),
                               "length": pb.length})
            if FOOT.match(pb.name):
                meshes = [o for o in rig.children_recursive
                          if o.type == "MESH" and o.parent_type == "BONE" and o.parent_bone == pb.name]
                # soles are bone-parented meshes, else the rendered skin (evaluated with shape keys and modifiers)
                # restricted to vertices the foot's weight dominates, else the bone segment
                skin = [o for o in ([] if meshes else scene.objects) if o.type == "MESH" and pb.name in o.vertex_groups
                        and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]
                root = pb.parent_recursive[-1].name if pb.parent else None  # a glide carries the foot with this
                feet.append({"rig": rig, "bone": pb.name, "verts": [(o, [v.co.copy() for v in o.data.vertices]) for o in meshes],
                             "skin": skin, "root": root, "anchor": [], "sole": {}, "corners": [], "gap": [], "support": [],
                             "low": [], "seen": [], "head": [], "hgap": []})
    for o in props:
        tracks.append({"object": o.name, "bone": None, "rig": None, "core": False, "length": 1.0})
    for t in tracks:
        t.update(pos=[], rot=[], seen=[], shown=[])
    supports = _supports(scene, layer) if feet else []
    cam_s = {"pos": [], "q": [], "lens": []}
    rest = {r.name: [] for r in rigs}
    rig_mw = {r.name: [] for r in rigs}
    visible = render_object_names(layer)
    owned = {r.name: [o for o in scene.objects if o.type == "MESH" and o.name in visible and _belongs(r, o)] for r in rigs}
    visible |= {name for name, meshes in owned.items() if meshes}
    shaped = [o for o in scene.objects if o.name in visible and getattr(o.data, "shape_keys", None)] if shapes else []
    keys, waves = {}, []  # shape key values by object, and whether a visible object changes shape on each sample
    def shown(o, ev):  # a foot mesh rendered this frame: never the unposed cage or a hidden costume swap's stale shoe
        return ev.is_evaluated and not ev.hide_render and o.name in visible
    for f in frames:
        scene.frame_set(f)
        dg = layer.depsgraph
        ce = cam.evaluated_get(dg)
        m = ce.matrix_world
        cam_s["pos"].append(m.translation.copy())
        cam_s["q"].append(m.to_3x3().normalized().to_quaternion())
        cam_s["lens"].append(ce.data.lens)
        def seen(co, ce=ce):
            v = world_to_camera_view(scene, ce, co)
            return v.z > 0 and -0.05 <= v.x <= 1.05 and -0.05 <= v.y <= 1.05
        evals = {o.name: o.evaluated_get(dg) for o in rigs + props}
        # a rig shows while a mesh it owns renders: armatures are often hidden from render while their meshes are not
        shows = {name: not e.hide_render for name, e in evals.items()}
        shows.update({name: any(not o.evaluated_get(dg).hide_render for o in meshes) for name, meshes in owned.items() if meshes})
        for t in tracks:
            e = evals[t["object"]]
            mw = e.matrix_world
            if t["bone"] is None:
                pts, mat = [mw.translation.copy()], mw
            else:
                pb = e.pose.bones[t["bone"]]
                pts, mat = [mw @ pb.head, mw @ pb.tail], mw @ pb.matrix
            t["pos"].append(pts)
            t["rot"].append(mat.to_3x3().normalized().to_quaternion())
            t["shown"].append(shows[t["object"]])
            t["seen"].append(t["object"] in visible and shows[t["object"]] and seen(pts[0]))
        for rig in rigs:
            rig_mw[rig.name].append(evals[rig.name].matrix_world.copy())
            rest[rig.name].append(all(abs(v - (i == j)) < 1e-4 for pb in evals[rig.name].pose.bones
                                      for i, row in enumerate(pb.matrix_basis) for j, v in enumerate(row)))
        waves.append(False)
        for o in shaped:
            now = [k.value for k in o.data.shape_keys.evaluated_get(dg).key_blocks if not k.mute]
            changed, ev = any(abs(a - b) > 1e-5 for a, b in zip(keys.get(o.name, now), now)), o.evaluated_get(dg)
            keys[o.name] = now
            waves[-1] = waves[-1] or changed and not ev.hide_render and _in_picture(scene, ce, ev)
        placed = []
        for o, centre, radius in supports:
            mw = o.evaluated_get(dg).matrix_world.copy()
            placed.append((o, mw, mw @ centre, radius * max(mw.to_scale())))
        for ft in feet:
            e = evals[ft["rig"].name]
            pb, mw = e.pose.bones[ft["bone"]], e.matrix_world
            if ft["verts"]:
                corners = [ev.matrix_world @ co for o, local in ft["verts"] for ev in (o.evaluated_get(dg),) if shown(o, ev)
                           for co in local]
            else:
                corners = [p for o in ft["skin"] for ev in (o.evaluated_get(dg),) if shown(o, ev) for p in _sole(ft, ev)]
            unshown = not corners and bool(ft["verts"] or ft["skin"])  # it has a sole, none renders: nothing to judge
            corners = corners or [mw @ pb.head, mw @ pb.tail]
            anchor = mw @ e.pose.bones[ft["root"]].matrix if ft["root"] else mw
            zmin, head = min(c.z for c in corners), mw @ pb.head
            low = [i for i, c in enumerate(corners) if c.z - zmin <= 0.003]
            centre = sum((corners[i] for i in low), Vector()) / len(low)
            hit_z, support = (None, None) if unshown else _support(dg, placed, centre, max(zmin, head.z), zmin)  # from
            # above the bone: a sunk sole's floor
            # Keep contact arithmetic near the first foot sample. Multiplying distant
            # float32 support matrices can accumulate apparent slide on a stationary sole.
            # Use one fixed origin for the whole shot so real travel is preserved.
            if not ft["head"]:
                ft["origin"] = head.copy()
                ft["local"] = Matrix.Translation(-head)
            ft["anchor"].append(ft["local"] @ anchor)
            ft["corners"].append([point - ft["origin"] for point in corners])
            ft["low"].append(set(low))
            ft["gap"].append(None if hit_z is None else zmin - hit_z)
            ft["head"].append([head - ft["origin"]])
            ft["hgap"].append(None if hit_z is None else head.z - hit_z)
            ft["support"].append(None if support is None else (support[0], ft["local"] @ support[1]))
            ft["seen"].append(ft["rig"].name in visible and shows[ft["rig"].name] and seen(centre))
    return frames, tracks, feet, cam_s, rest, rig_mw, rigs, visible, waves


# ---------------------------------------------------------------- per-shot checks

def _rotvec(a, b):
    """Rotation vector (radians, world axes) that turns quaternion a into b: float64, angle 2*atan2(|v|, |w|).

    mathutils is float32: a turn under about 0.06 deg puts w within 2 float steps of 1, so 2*acos(w) reads 0 or jumps,
    and Quaternion.axis stays unscaled under a 0.0005 rad half angle, so axis * angle reads almost no turn. A smooth
    camera turning 0.05-0.07 deg a frame then reads spin alternating with none (false CAMERA_JITTER at 30 and 60 fps),
    and slower turns, camera pans and bone rolls alike, as none at all."""
    w0, x0, y0, z0 = a
    w1, x1, y1, z1 = b
    w = w1 * w0 + x1 * x0 + y1 * y0 + z1 * z0  # b times the conjugate of a
    v = (w0 * x1 - w1 * x0 - y1 * z0 + z1 * y0, w0 * y1 - w1 * y0 - z1 * x0 + x1 * z0, w0 * z1 - w1 * z0 - x1 * y0 + y1 * x0)
    s = math.hypot(*v)
    k = math.copysign(2 * math.atan2(s, abs(w)) / s, w) if s else 0.0  # the shorter way round
    return Vector([c * k for c in v])


def _runs(flags):
    out, start = [], None
    for i, flag in enumerate([*flags, False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            out.append((start, i - 1))
            start = None
    return out


def _covers(track, frame):
    """Whether an NLA track evaluates at frame: inside a strip, a hold after one, or a first HOLD strip held back."""
    strips = sorted((s for s in track.strips if not s.mute), key=lambda s: s.frame_start)
    if any(s.frame_start <= frame <= s.frame_end for s in strips):
        return True
    before = [s for s in strips if s.frame_end < frame]
    return before[-1].extrapolation != "NOTHING" if before else bool(strips) and strips[0].extrapolation == "HOLD"


def _people(scene: bpy.types.Scene, rigs: list, tracks: list[dict]) -> dict[str, list[dict]]:
    """Each person's tracks by name: an armature with a torso bone, or the objects of a body from a Three.js take."""
    people = {r.name: [t for t in tracks if t["rig"] == r.name] for r in rigs
              if any("torso" in b.name.lower() for b in r.data.bones)}
    for o in scene.objects:
        if match := TORSO.match(o.name):
            root = o.parent
            while root and root.name.lower() != f"{match[1]}_root".lower():
                root = root.parent
            if root:
                people[match[1]] = [t for t in tracks if not t["rig"] and _belongs(root, scene.objects[t["object"]])]
    return people


def _audit_shot(shot, events, rig_re, step, th, allow, glides, snaps, out, missed, acting):
    frames, tracks, feet, cam, rest, rig_mw, rigs, visible, waves = _sample(shot, rig_re, step, bool(missed))
    scene, sid = shot["scene"], shot["id"]
    fps = scene.render.fps / scene.render.fps_base
    dt, n, eps = step / fps, len(frames), th["static_eps_m"]
    found = []

    def add(code, sev, frame, obj, bone, value, limit, unit, seen, detail):
        found.append({"code": code, "severity": sev if seen else "warn", "frame": int(round(frame)), "shot": sid,
                      "object": obj, "bone": bone, "value": round(float(value), 6), "limit": float(limit),
                      "unit": unit, "on_screen": bool(seen), "detail": detail})

    # pose: speed, acceleration, angular speed per track
    moved = set()  # pops whose head itself jumps: the bone's own flip does not explain them (an IK/FK hand jump)
    for t in tracks:
        p = t["pos"]
        t["v"] = [0.0] + [max((b - a).length for a, b in zip(p[i - 1], p[i])) / dt for i in range(1, n)]
        t["turn"] = [0.0] + [_rotvec(t["rot"][i - 1], t["rot"][i]).length for i in range(1, n)]  # radians, at most pi
        acc = [0.0, 0.0] + [max((c - 2 * b + a).length for a, b, c in zip(p[i - 2], p[i - 1], p[i])) / dt ** 2
                            for i in range(2, n)]
        # metres a sample lands off its smooth path: a snap is spatial, so 24/30 fps catch the snap d*fps^2 misses;
        # the first sample after a cut has no history, so it is judged against the next three (third difference)
        jump = [0.0, max((a - 3 * b + 3 * c - d).length for a, b, c, d in zip(*p[:4])) if n > 3 else 0.0]
        jump += [x * dt ** 2 for x in acc[2:]]
        w = max(1, round(th["pop_window_s"] / dt))
        # an object switched on or off (a hat put on, a face layer swapped) jumps while hidden: not a pop or flip
        live = [all(t["shown"][max(0, i - 2):i + 1]) for i in range(n)]
        for i in range(1, n):
            if not live[i]:
                continue
            near = t["v"][max(1, i - w):i] + t["v"][i + 1:i + 1 + w]
            if t["v"][i] <= th["pop_speed_ratio"] * (statistics.median(near) if near else 0.0):
                continue
            value, limit, unit = ((acc[i], th["pop_accel_m_s2"], "m/s2") if acc[i] > th["pop_accel_m_s2"]
                                  else (jump[i], th["pop_jump_m"], "m"))
            if value > limit:
                add("POSE_POP", "fail", frames[i], t["object"], t["bone"], value, limit, unit, t["seen"][i],
                    f"jump at {t['v'][i]:.2f} m/s")
                if (p[i][0] - p[i - 1][0]).length > th["pop_jump_m"]:
                    moved.add((t["object"], t["bone"], frames[i]))
        limit = th["flip_core_deg_s"] if t["core"] else th["flip_limb_deg_s"]
        for i in range(1, n):
            if not live[i]:
                continue
            rate = math.degrees(t["turn"][i]) / dt
            if rate > limit:
                add("ROT_FLIP", "fail", frames[i], t["object"], t["bone"], rate, limit, "deg/s", t["seen"][i],
                    "angular speed over the limit")

    # rest snaps and NLA tails
    suppress = set()
    for rig in rigs:
        mine = [t for t in tracks if t["rig"] == rig.name]
        flags, mws = rest[rig.name], rig_mw[rig.name]
        for i in range(1, n):
            if not flags[i] or flags[i - 1]:
                continue
            carry = mws[i] @ mws[i - 1].inverted()  # pose-space speed: a gliding rig is not a snap
            speed = max(max((b - carry @ a).length for a, b in zip(t["pos"][i - 1], t["pos"][i])) / dt for t in mine)
            if speed >= th["rest_snap_speed_m_s"]:
                add("REST_POSE", "fail", frames[i], rig.name, None, speed,
                    th["rest_snap_speed_m_s"], "m/s", any(t["seen"][i] for t in mine), "rig snaps to its rest pose")
                back = next((j for j in range(i, n) if not flags[j]), None)
                suppress |= {(rig.name, frames[i])} | ({(rig.name, frames[back])} if back is not None else set())
        ad = rig.animation_data
        if ad and ad.action is None and ad.use_nla:
            nla = [tr for tr in ad.nla_tracks if not tr.mute]
            for s in [s for tr in nla for s in tr.strips if not s.mute and s.extrapolation == "NOTHING"]:
                e = math.floor(s.frame_end) + 1
                if shot["start"] < e <= shot["end"] and not any(_covers(tr, e) for tr in nla):
                    i = min(range(n), key=lambda k: abs(frames[k] - e))
                    add("REST_POSE", "fail", e, rig.name, None, s.frame_end, shot["end"], "frame",
                        any(t["seen"][i] for t in mine),
                        f"NLA strip {s.name!r} ends at {s.frame_end:g} with extrapolation NOTHING inside the shot")
                    suppress.add((rig.name, e))

    # stepping: short exact holds between jumps
    for rig in rigs:
        mine = [t for t in tracks if t["rig"] == rig.name]
        speed = [max(t["v"][i] for t in mine) for i in range(n)]
        hold = [i > 0 and speed[i] * dt < eps for i in range(n)]
        held = [(a, b) for a, b in _runs(hold) if (b - a + 1) * dt <= th["stepped_max_hold_s"] and a > 1 and b + 1 < n
                and speed[a - 1] > th["stepped_jump_m_s"] and speed[b + 1] > th["stepped_jump_m_s"]]
        fraction = sum(b - a + 1 for a, b in held) / max(1, n - 1)
        if held and max(speed) > th["moving_speed_m_s"] and fraction >= th["stepped_fraction"]:
            add("STEPPED_MOTION", "fail", frames[held[0][0]], rig.name, None, fraction, th["stepped_fraction"], "fraction",
                any(any(t["seen"]) for t in mine), f"{fraction:.0%} of frames are short exact holds between jumps")
    seen_at = {(t["object"], t["bone"]): t["seen"] for t in tracks}

    def seen_between(obj, bone, lo, hi):  # untracked owners and unsampled spans count as on screen
        inside = [s for f, s in zip(frames, seen_at.get((obj, bone)) or seen_at.get((obj, None)) or []) if lo <= f <= hi]
        return any(inside) or not inside

    keyed_steps, talk, cname, names = {}, [False] * n, shot["camera"].name, {r.name for r in rigs}
    for ev in events:
        if ev["kind"] == "CAMERA" and ev["object"] != cname or ev["kind"] == "ARMATURE" and ev["object"] not in names:
            continue  # other cameras and rigs outside --rigs are not in this shot's picture
        lo, hi = max(ev["from"], shot["start"]), min(ev["frame"], shot["end"])
        if ev["code"] == "FACE_CHANGE":
            if ev["frame"] > shot["start"] and ev["from"] < shot["end"] and seen_between(ev["object"], ev["bone"], lo, hi):
                for i in range(1, n):
                    talk[i] = talk[i] or ev["from"] < frames[i] and ev["frame"] > frames[i - 1]
        elif ev["code"] in {"KEY_WRAP", "FACE_SELECTOR_INTERP"} and lo <= hi:  # at the first key of the pair
            add(ev["code"], "fail", lo, ev["object"], ev["bone"], ev["value"],
                ev["limit"], ev["unit"], seen_between(ev["object"], ev["bone"], lo, hi), ev["detail"])
        elif ev["code"] == "CUT_LEAK" and shot["start"] <= ev["frame"] <= shot["end"]:
            m, deg = ev["m"] / th["slide_fail_m"], ev["deg"]  # degrees over the 1 deg limit
            seen = seen_between(ev["object"], ev["bone"], lo, hi)
            add("CUT_LEAK", "fail" if max(m, deg) > 1.0 else "warn", hi, ev["object"], ev["bone"],
                ev["m"] if m >= deg else deg, th["slide_fail_m"] if m >= deg else 1.0, "m" if m >= deg else "deg",
                seen, ev["detail"])
        elif shot["start"] < ev["frame"] <= shot["end"] and ev["code"] in {"CAMERA_STEP", "STEPPED_MOTION"}:
            keyed_steps.setdefault((ev["code"], ev["object"]), []).append(ev)
    for (code, name), steps in keyed_steps.items():
        first = min(steps, key=lambda ev: ev["frame"])
        seen = code == "CAMERA_STEP" or any(any(t["seen"]) for t in tracks if t["rig"] == name)
        add(code, "fail", first["frame"], name, None, len(steps), 0.0, "keys", seen,
            f"{len(steps)} CONSTANT key steps inside the shot, first: {first['detail']}")

    # contacts: support-relative drift and float; a story glide window only exempts the drift
    def planted(g, ok, skip=()):  # runs of at least contact_min_s where g holds still against the support
        flags = [i > 0 and i not in skip and None not in (g[i], g[i - 1]) and abs(g[i] - g[i - 1]) / dt < th["contact_vz_m_s"]
                 and ok(i) for i in range(n)]
        return [(a, b) for a, b in _runs(flags) if b - a + 1 >= th["contact_min_s"] / dt - 1e-9]

    def frame_delta(previous, current):
        # Avoid compounding round-off on a stationary, scaled support. Compare
        # exact components because mathutils equality tolerates small motion.
        if all(tuple(a) == tuple(b) for a, b in zip(previous, current)):
            return Matrix.Identity(4)
        return current @ previous.inverted()

    band = th["slide_band_m"]
    for ft in feet:
        glide = [(lo, hi) for lo, hi, rx in glides if rx is None or re.search(rx, ft["rig"].name)]
        gap, sup = ft["gap"], ft["support"]
        soles = planted(gap, lambda i: gap[i] <= th["float_search_m"])
        covered = {i for a, b in soles for i in range(a, b + 1)}
        # a skinned sole can sink or roll off its bone (Fancy Feet off): the rest of its plants are the foot bone head
        # held still while the sole touches or sinks into the support, and the slide is judged on that head
        ankles = [(a, b) for a, b in (planted(ft["hgap"], lambda i: True, covered) if ft["skin"] else [])
                  if min(gap[a:b + 1]) <= th["contact_gap_m"]]
        for a, b, points, lows in ([(a, b, ft["corners"], ft["low"]) for a, b in soles]
                                   + [(a, b, ft["head"], [{0}] * n) for a, b in ankles]):
            steps, drags, posed, held = [], [], 0.0, []
            for i in range(a, b + 1):
                c0, c1, both = points[i - 1], points[i], lows[i - 1] & lows[i]
                same = sup[i][0] == sup[i - 1][0]  # ponytail: a change of support object counts as world-fixed
                carry = frame_delta(sup[i - 1][1], sup[i][1]) if same else Matrix.Identity(4)
                steps.append(min(((c1[k] - carry @ c0[k]).to_2d().length for k in both), default=0.0))
                # every sole point, low or not, drags a follower held within slide_band_m of it, so a wobble inside
                # the band moves none and never adds up, while a slide drags them all (a heel-first skid included)
                held = [carry @ h for h in (held if len(held) == len(c0) else c0)]
                pulls = []
                for k, (c, h) in enumerate(zip(c1, held)):
                    v = (c - h).to_2d()
                    pulls.append(max(0.0, v.length - band))
                    if pulls[-1]:
                        held[k] = h + (v * (pulls[-1] / v.length)).to_3d()
                drags.append(min((pulls[k] for k in both), default=0.0))
                root = frame_delta(ft["anchor"][i - 1], ft["anchor"][i])
                posed += min(((c1[k] - root @ c0[k]).to_2d().length for k in both), default=0.0)
            median_gap, secs = statistics.median(gap[a:b + 1]), (b - a + 1) * dt
            seen = any(ft["seen"][a:b + 1])
            hover = median_gap > th["contact_gap_m"] and points is ft["corners"]
            if hover and sum(steps) / secs < th["float_speed_m_s"]:
                add("FOOT_FLOAT", "fail", frames[a], ft["rig"].name, ft["bone"], median_gap, th["contact_gap_m"], "m", seen,
                    f"still foot hovers {median_gap * 1000:.1f} mm above its support over frames {frames[a]}-{frames[b]}")
            elif not hover or posed / secs < th["float_speed_m_s"]:  # a hovering sole its rig carries is a skate too
                total, cross = 0.0, None
                for i, d in zip(range(a, b + 1), drags):
                    if any(lo <= frames[i] <= hi for lo, hi in glide):
                        continue
                    total += d
                    drift = total + band if total else 0.0  # once dragged, a follower trails its point by the band
                    for lim in (th["slide_warn_m"], th["slide_fail_m"]):
                        if cross is None and drift > lim or cross is not None and cross[1] < lim < drift:
                            cross = (i, lim)
                if cross:
                    total += band  # the drift: a straight slide reads its full length
                    sev = "fail" if total > th["slide_fail_m"] else "warn"
                    what = f"foot hovering {median_gap * 1000:.1f} mm and carried by its rig" if hover else "planted foot"
                    add("FOOT_SLIDE", sev, frames[cross[0]], ft["rig"].name, ft["bone"], total, cross[1], "m", seen,
                        f"{what} drifts {total * 1000:.1f} mm over frames {frames[a]}-{frames[b]}")
        sunk = [g is not None and g < -th["contact_gap_m"] for g in gap]
        for a, b in _runs(sunk):
            shown = _runs(ft["seen"][a:b + 1])
            depth, long = -min(gap[a:b + 1]), any(e - s + 1 >= th["contact_min_s"] / dt - 1e-9 for s, e in shown)
            add("FOOT_SINK", "fail" if long else "warn", frames[a], ft["rig"].name, ft["bone"], depth, th["contact_gap_m"],
                "m", bool(shown), f"sole sinks {depth * 1000:.1f} mm below its support over frames {frames[a]}-{frames[b]}")

    # camera: angular acceleration from angular velocity vectors, so a constant-rate pan reads 0
    moving, lin, ang = [False] * n, [0.0] * n, [0.0] * n
    vec, spin, turn = [Vector()] * n, [Vector()] * n, [Vector()] * n
    for i in range(1, n):
        zoom = abs(cam["lens"][i] - cam["lens"][i - 1])
        spin[i] = _rotvec(cam["q"][i - 1], cam["q"][i]) / dt
        moving[i] = zoom > 1e-6 or (cam["pos"][i] - cam["pos"][i - 1]).length > eps or spin[i].length * dt > eps
        if zoom / dt > th["lens_rate_mm_s"] and not any(lo <= frames[i] <= hi for lo, hi in snaps):
            add("CAMERA_STEP", "fail", frames[i], cname, None, zoom, th["lens_rate_mm_s"] * dt, "mm", True,
                "lens jumps inside the shot")
    for i in range(2, n):
        vec[i] = (cam["pos"][i] - 2 * cam["pos"][i - 1] + cam["pos"][i - 2]) / dt ** 2
        lin[i] = vec[i].length
        turn[i] = (spin[i] - spin[i - 1]) / dt
        ang[i] = math.degrees(turn[i].length)
    alt = [i > 2 and (lin[i] > th["jitter_accel_m_s2"] and lin[i - 1] > th["jitter_accel_m_s2"] and vec[i].dot(vec[i - 1]) < 0
                      or ang[i] > th["jitter_ang_accel_deg_s2"] and ang[i - 1] > th["jitter_ang_accel_deg_s2"]
                      and turn[i].dot(turn[i - 1]) < 0) for i in range(n)]
    jitter = [(a, b) for a, b in _runs(alt) if b > a]
    shaky = {k for a, b in jitter for k in range(a - 2, b + 2)}  # jerks inside a jitter run are the jitter
    for a, b in jitter:  # report the aim's shake when it is the worse one over its limit
        m, d = max(lin[a - 1:b + 1]), max(ang[a - 1:b + 1])
        aim = d / th["jitter_ang_accel_deg_s2"] > m / th["jitter_accel_m_s2"]
        add("CAMERA_JITTER", "fail", frames[a - 1], cname, None, d if aim else m,
            th["jitter_ang_accel_deg_s2"] if aim else th["jitter_accel_m_s2"], "deg/s2" if aim else "m/s2", True,
            f"{'angular ' if aim else ''}acceleration alternates sign over frames {frames[a - 1]}-{frames[b]}")
    for i in set(range(2, n)) - shaky:
        if any(lo <= frames[i] <= hi + 1 for lo, hi in snaps):  # a dead stop shows one frame after it
            continue
        if lin[i] > th["camera_accel_m_s2"]:
            add("CAMERA_JERK", "fail", frames[i], cname, None, lin[i], th["camera_accel_m_s2"], "m/s2", True,
                "camera slams or lurches")
        elif ang[i] > th["camera_ang_accel_deg_s2"]:
            add("CAMERA_JERK", "fail", frames[i], cname, None, ang[i], th["camera_ang_accel_deg_s2"], "deg/s2", True,
                "camera aim snaps")
    fraction = sum(moving) / (n - 1) if n > 1 else 0.0
    if fraction < th["camera_moving_fraction"]:
        add("STATIC_CAMERA", "warn", frames[0], cname, None, fraction, th["camera_moving_fraction"], "fraction", True,
            f"camera moves in {fraction:.0%} of frames; " + (
                f"a new video wants {LIMITS['camera-moves'][1]}% of its time, and a still shot its reason in plan 08" if missed
                else "the long-take profile wants 95%, a planned still shot wants none"))

    # dead holds. A new video also counts a part that turns about its own point and shape keys that change
    still = [i > 0 and not moving[i] and not talk[i] and not waves[i]
             and not any(t["seen"][i] and (t["v"][i] * dt > eps or missed and t["turn"][i] * t["length"] > eps)
                         for t in tracks)
             and not any(lo <= frames[i] <= hi for lo, hi in allow) for i in range(n)]
    dead = set()
    for a, b in _runs(still):
        secs = (b - a + 1) * dt
        if secs >= th["hold_warn_s"]:
            dead.update(range(a, b + 1))
            stop, long = missed and missed("longest-stop", secs), secs >= th["hold_fail_s"]
            if stop:
                add("STOPPED_PICTURE", stop, frames[a - 1], cname, None, secs, LIMITS["longest-stop"][2], "s", True,
                    f"camera and everything on screen are still over frames {frames[a - 1]}-{frames[b]}; let someone "
                    "act or the camera drift, or pass the hold that plan 08 names as --allow-hold")
                if stop == "fail" or not long:   # over a note the older rule still decides
                    continue
            long = long and (stop or not missed)   # a written reason leaves a warning
            add("DEAD_HOLD", "fail" if long else "warn", frames[a - 1], cname, None, secs,
                th["hold_fail_s"] if long else th["hold_warn_s"], "s", True,
                f"camera and every on-screen rig and prop are frozen over frames {frames[a - 1]}-{frames[b]}")

    # frozen rigs under a live camera: body pose (root, bone heads, tails and turns) still, face swaps aside
    for rig in rigs:
        mine = [t for t in tracks if t["rig"] == rig.name]
        frozen = [i > 0 and all(t["v"][i] * dt <= eps and t["turn"][i] * t["length"] <= eps for t in mine)
                  and not any(lo <= frames[i] <= hi for lo, hi in allow) for i in range(n)]
        for a, b in _runs(frozen) if rig.name in visible else []:
            secs = (b - a + 1) * dt
            if secs >= th["hold_warn_s"] and not set(range(a, b + 1)) <= dead:
                add("RIG_FROZEN", "fail" if secs >= th["hold_fail_s"] else "warn", frames[a - 1], rig.name, None, secs,
                    th["hold_fail_s"] if secs >= th["hold_fail_s"] else th["hold_warn_s"], "s",
                    any(t["seen"][k] for t in mine for k in range(a - 1, b + 1)),
                    f"rig body is frozen over frames {frames[a - 1]}-{frames[b]}; add an idle layer (apply_idle) "
                    "or pass the planned freeze as --allow-hold")

    # how much each person on screen acts, in steps of 1/6 s: a part turns or travels
    back = max(1, round(fps / 6 / step))
    pace, turning = th["moving_speed_m_s"] * back * dt, math.radians(ACTING_TURN) * back * dt
    for name, parts in _people(scene, rigs, tracks).items() if missed else ():
        rests = []
        for i in range(back, n, back):
            j = i - back
            acts = any(t["shown"][j] and t["shown"][i] and (_rotvec(t["rot"][j], t["rot"][i]).length > turning or max(
                (b - a).length for a, b in zip(t["pos"][j], t["pos"][i])) > pace) for t in parts)
            seen = any(t["seen"][i] for t in parts)
            if seen:
                acting.setdefault(name, []).append((back * dt, acts))
            rests.append(seen and not acts and not any(lo <= frames[i] <= hi for lo, hi in allow))
        a, b = max(_runs(rests), key=lambda run: run[1] - run[0], default=(0, -1))
        secs = (b - a + 1) * back * dt
        if severity := missed("pose", secs):
            add("LONG_POSE", severity, frames[a * back], name, None, secs, LIMITS["pose"][2], "s", True,
                f"keeps one pose over frames {frames[a * back]}-{frames[(b + 1) * back]}; "
                "give it a glance, a step or a turn")

    # one glitch, one code: drop pops explained by a rest snap, a flip, a whole-rig jump, stepping or a camera step
    flips = {(f["object"], f["bone"], f["frame"]) for f in found if f["code"] == "ROT_FLIP"} - moved
    flips |= {(f["object"], b, f["frame"]) for f in found if f["code"] == "POSE_POP" and f["bone"] is None
              for b in [t["bone"] for t in tracks if t["object"] == f["object"] and t["bone"]]}  # a rig moved whole
    stepped = {f["object"] for f in found if f["code"] == "STEPPED_MOTION" and f["unit"] == "fraction"}
    stepped |= {(name, round(ev["frame"]) + k * step) for (code, name), evs in keyed_steps.items()
                if code == "STEPPED_MOTION" for ev in evs for k in (0, 1, 2)}
    cam_steps = {round(f) + k * step for f in [f["frame"] for f in found if f["code"] == "CAMERA_STEP"]
                 + [ev["frame"] for ev in keyed_steps.get(("CAMERA_STEP", cname), [])] for k in (0, 1, 2)}
    found = [f for f in found if not (
        f["code"] in {"POSE_POP", "ROT_FLIP"} and (f["object"], f["frame"]) in suppress
        or f["code"] == "POSE_POP" and ((f["object"], f["bone"], f["frame"]) in flips
                                        or f["object"] in stepped or (f["object"], f["frame"]) in stepped)
        or f["code"] == "CAMERA_JERK" and f["frame"] in cam_steps)]
    unique = {(f["code"], f["object"], f["bone"], f["frame"]): f for f in reversed(found)}  # first evidence per frame wins
    def root(ob):  # the rig that owns ob, else the top-most ancestor that no rig owns
        rig, top = next((r.name for r in rigs if _belongs(r, ob)), None), ob
        while rig is None and ob.parent is not None:
            ob = ob.parent
            top = top if any(_belongs(r, ob) for r in rigs) else ob
        return rig or top.name

    owner, pops = {}, {}  # one stutter, one finding: a rig and the meshes it owns, or one prop hierarchy, on one frame
    for k, f in unique.items():
        if f["code"] == "POSE_POP":
            pops.setdefault((owner.setdefault(f["object"], root(bpy.data.objects[f["object"]])), f["frame"]), []).append(k)
    for (rig, frame), keys in pops.items():
        if len(keys) > 1:
            group = [unique.pop(k) for k in keys]
            worst = max(group, key=lambda f: f["value"] / f["limit"])
            unique[("POSE_POP", rig, None, frame)] = {
                **worst, "object": rig, "bone": worst["bone"] if worst["object"] == rig else None,
                "severity": "fail" if any(f["severity"] == "fail" for f in group) else "warn",
                "on_screen": any(f["on_screen"] for f in group),
                "objects": sorted({f["object"] for f in group if f["severity"] == "fail"} or {f["object"] for f in group}),
                "detail": f"{len(group)} POSE_POPs on this {'rig and its meshes' if rig in names else 'object and its children'}"
                          f"; worst {' '.join(x for x in (worst['object'], worst['bone']) if x)}: {worst['detail']}"}
    kept = {}  # collapse consecutive frames of one glitch: first frame, worst value; a rig's pops whatever the part,
    def merge_key(f):  # but a prop's only on that prop: a sibling popping a frame later is its own glitch
        pop = f["code"] == "POSE_POP"
        rig = owner.get(f["object"]) if pop else None
        return f["code"], rig if rig in names else f["object"], None if pop else f["bone"], f["unit"]
    for f in sorted(unique.values(), key=lambda f: (*merge_key(f)[:2], merge_key(f)[2] or "", f["frame"])):
        key = merge_key(f)
        last = kept.get(key)
        f.setdefault("objects", [f["object"]])  # every part behind the finding, so one name never hides the others
        if last and 0 <= f["frame"] - last["_end"] <= step:
            last["value"] = min(last["value"], f["value"]) if f["unit"] == "dot" else max(last["value"], f["value"])
            last["_end"] = f["frame"]
            if f["severity"] == last["severity"]:
                last["objects"] = sorted({*last["objects"], *f["objects"]})
            elif f["severity"] == "fail":
                last["objects"] = f["objects"]
            last["severity"] = "fail" if "fail" in (last["severity"], f["severity"]) else "warn"
            last["on_screen"] = last["on_screen"] or f["on_screen"]
            continue
        f["_end"] = f["frame"]
        kept[key] = f
        out.append(f)
    for f in out:
        f.pop("_end", None)
        if f.get("objects") == [f["object"]]:
            del f["objects"]
    return {"id": sid, "scene": scene.name, "camera": cname, "start": shot["start"], "end": shot["end"],
            "moving_fraction": round(fraction, 4), "peak_camera_accel": round(max(lin), 4)}


# ---------------------------------------------------------------- API

def audit_motion(*, scene=None, start=None, end=None, step=1, shots=None, rigs=None, thresholds=None, blend_path=None,
                 shot_ids=None, allow_holds=(), allow_glides=(), allow_snaps=(), hero=None):
    """Audit motion continuity and return the kreelux.motion_audit v1 report dict.

    allow_holds: (start, end) planned freezes. allow_glides: (start, end, rig regex or None) story glides from the
    approved plan (skating, ice, riding); FOOT_SLIDE is not reported there for matching rigs, FOOT_FLOAT still is.
    allow_snaps: (start, end) crash-ins named in the approved plan; CAMERA_JERK and lens speed are not reported there, CAMERA_JITTER still is.
    hero: regex (capitals or not) on the person whose moving share is reported; without it, whoever is on screen longest.
    A file in the episode folder of a new video (targets.py) also gets STOPPED_PICTURE, LONG_POSE and HERO_STILL.
    """
    if blend_path and Path(blend_path).resolve() != Path(bpy.data.filepath or "-").resolve():
        bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False)
    if not isinstance(step, int) or step < 1:
        raise ValueError("step must be a whole number of frames, 1 or more.")
    unknown = set(thresholds or {}) - set(THRESHOLDS)
    if unknown:
        raise ValueError(f"Unknown motion thresholds {sorted(unknown)}; use keys from THRESHOLDS.")
    th = {**THRESHOLDS, **(thresholds or {})}
    scene = bpy.data.scenes[scene] if isinstance(scene, str) else scene or bpy.context.scene
    allow = [(int(a), int(b)) for a, b in allow_holds]
    snaps = [(int(a), int(b)) for a, b in allow_snaps]
    glides = [(int(a), int(b), rx if rx is None else re.compile(rx).pattern) for a, b, rx in allow_glides]
    rig_re = re.compile(rigs or ".*")
    rows, cuts = _shots(scene, start, end, shots, shot_ids)
    if not rows:
        raise ValueError("No shots fall inside the requested range and --shot-ids filter.")
    events = {}
    findings, shot_reports = [], []
    current = {r["scene"].name: r["scene"].frame_current for r in rows}
    path = Path(bpy.data.filepath) if bpy.data.filepath else None
    folder, first, acting = path and episode(path), rows[0]["scene"], {}
    let = reasons(folder) if folder else {}
    long = folder and is_long(folder, (first.frame_end - first.frame_start + 1) * first.render.fps_base / first.render.fps)

    def missed(check: str, value: float) -> str | None:
        """The severity of a miss, None when the number is met or a reason is written."""
        return {"miss": "fail", "note": "warn"}.get(judge(check, round(value, 3), let, long)["status"])
    if not folder or not is_new(folder):  # a rig or a set on its own is no film
        missed = None
    try:
        for row in rows:
            if row["scene"].name not in events:
                events[row["scene"].name] = _curve_events(row["scene"], cuts.get(row["scene"].name, set()))
            shot_reports.append(_audit_shot(row, events[row["scene"].name], rig_re, step, th, allow, glides, snaps,
                                            findings, missed, acting))
    finally:  # leave every audited scene on the frame it was on
        for name, frame in current.items():
            bpy.data.scenes[name].frame_set(frame)
    star = None
    named = {name: steps for name, steps in acting.items() if re.search(hero or "", name, re.IGNORECASE)}
    if hero and missed and not named:
        print(f"--hero {hero}: nobody on screen has that name, so nobody's moving time was looked at. "
              f"On screen: {', '.join(sorted(acting)) or 'nobody'}.", flush=True)
    if named:
        name, steps = max(named.items(), key=lambda item: len(item[1]))
        seconds = sum(s for s, _ in steps)
        share = sum(s for s, acts in steps if acts) / seconds * 100
        star = {"object": name, "seconds": round(seconds, 2), "value": round(share, 1)}
        if severity := missed("hero-moves", star["value"]):
            low = LIMITS["hero-moves"][1]
            findings.append({"code": "HERO_STILL", "severity": severity, "frame": rows[0]["start"],
                             "shot": rows[0]["id"], "object": name, "bone": None, "value": star["value"],
                             "limit": float(low), "unit": "%", "on_screen": True,
                             "detail": f"{name} moves in {star['value']}% of {star['seconds']} s on screen; "
                                       f"at least {low}% is wanted"})
    findings.sort(key=lambda f: (f["frame"], f["code"], f["object"]))
    by_code = {}
    for f in findings:
        by_code[f["code"]] = by_code.get(f["code"], 0) + 1
    digest = None
    if path and path.is_file():
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        digest = h.hexdigest()
    fail = sum(f["severity"] == "fail" for f in findings)
    return {"tool": "kreelux.motion_audit", "version": 1, "blend": bpy.data.filepath, "blend_sha256": digest,
            "scene": first.name, "fps": first.render.fps / first.render.fps_base,
            "range": [min(r["start"] for r in rows), max(r["end"] for r in rows)], "step": step, "thresholds": th,
            "shots": shot_reports, **({"hero": star} if star else {}), "findings": findings,
            "summary": {"fail": fail, "warn": len(findings) - fail, "by_code": by_code}, "status": "fail" if fail else "pass",
            "allowed": {"holds": [list(w) for w in allow], "glides": [list(w) for w in glides],
                        "snaps": [list(w) for w in snaps]}}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="motion_audit.py")
    parser.add_argument("--out", required=True)
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--step", type=int, default=1)
    parser.add_argument("--shots", help="kreelux shot manifest JSON")
    parser.add_argument("--shot-ids", help="regex on shot ids")
    parser.add_argument("--rigs", help="regex on armature names")
    parser.add_argument("--allow-hold", action="append", default=[], metavar="START-END")
    parser.add_argument("--allow-glide", action="append", default=[], metavar="START-END[:RIG_REGEX]",
                        help="a story glide named in the approved shot plan")
    parser.add_argument("--allow-snap", action="append", default=[], metavar="START-END",
                        help="a camera crash-in named in the approved shot plan")
    parser.add_argument("--hero", help="regex on the person whose moving share is reported; default: on screen longest")
    args = parser.parse_args(argv)
    holds, glides, snaps = [], [], []
    for flag, texts, spans in (("--allow-hold", args.allow_hold, holds), ("--allow-snap", args.allow_snap, snaps)):
        for text in texts:
            match = re.fullmatch(r"(\d+)-(\d+)", text)
            if not match:
                raise ValueError(f"{flag} {text!r} must look like START-END, for example 120-180.")
            spans.append((int(match[1]), int(match[2])))
    for text in args.allow_glide:
        match = re.fullmatch(r"(\d+)-(\d+)(?::(.+))?", text)
        if not match:
            raise ValueError(f"--allow-glide {text!r} must look like START-END or START-END:RIG_REGEX, for example 120-180:SKATER.")
        glides.append((int(match[1]), int(match[2]), match[3]))
    report = audit_motion(start=args.start, end=args.end, step=args.step, shots=args.shots, rigs=args.rigs,
                          shot_ids=args.shot_ids, allow_holds=holds, allow_glides=glides, allow_snaps=snaps,
                          hero=args.hero)
    Path(args.out).write_text(json.dumps(report, indent=1))
    print("MOTION_AUDIT", report["status"], json.dumps(report["summary"]))
    if report["status"] == "fail":
        sys.exit(1)


if __name__ == "__main__":
    main()
