"""Sparse Blender diagnostics for blocking and repair. No rendering or certification."""

import bpy

from fast_eevee_scene import apply_location_culling
from prepreview_audit import FrameContext, Report, camera_for, need
from prepreview_geometry import _Frame, _camera, _support_gaps


def _contact(cache, row):
    ctx = cache.context
    point, anchor = row["point"], row["anchor"]
    need(point != anchor, "Use independent witnesses on the actor and the target")
    has_sole = "sole" in row
    need(has_sole == ("support" in row), "Plant checks need both sole and support meshes")
    limit = 0.002 if has_sole else ctx.tolerance
    distance = (cache.location(point) - cache.location(anchor)).length * ctx.meters_per_unit
    if distance > limit:
        ctx.fail("ANCHOR_DRIFT", f"Contact off target by {distance * 1000:.2f} mm", (point, anchor))
    if has_sole:
        sole, support = row["sole"], row["support"]
        gaps = _support_gaps(cache, [sole], support)
        if not gaps or min(gaps) < -cache.tolerance or min(gaps) > cache.tolerance:
            ctx.fail("SUPPORT_GAP", "Check for a missing, floating or buried plant", (sole, support))


def _clearance(cache, pair):
    a, b = pair
    need(a != b, "Use distinct collision proxies")
    first, second = cache.mesh(a), cache.mesh(b)
    if any(hi < low2 or hi2 < low for (low, hi), (low2, hi2) in zip(first.bounds, second.bounds)):
        return
    if cache.penetrates(tuple(sorted(pair)), first, second):
        cache.context.fail("PROXY_COLLISION", "Check clearance on the dressed rig", pair)


def probe_shot(shot, frames, *, contacts=(), clearances=()):
    """On the active shot layer sample cue frames and window extremes/midpoints once.

    Contacts pair independent point/anchor empties over inclusive start/end frames.
    Add sole/support for a planted foot. Clearances are mesh name pairs. Visibility
    uses the shot's existing geometry.camera_checks. Findings are advisory only.
    """
    scene, layer = bpy.context.scene, bpy.context.view_layer
    need(scene.name == shot["scene"] and layer.name == shot["view_layer"], "Activate the shot scene and layer")
    camera = camera_for(scene, shot, None)
    start, end = shot["start"], shot["end"]
    samples = {start, end, (start + end) // 2, *frames}
    contacts, clearances = list(contacts), list(clearances)
    views = shot.get("geometry", {}).get("camera_checks", [])
    for row in [*contacts, *views]:
        a, b = row["start"], row["end"]
        need(start <= a <= b <= end, "Contact and camera windows must lie in the shot")
        samples.update((a, (a + b) // 2, b))
    need(all(type(f) is int and start <= f <= end for f in samples), "Expected in-shot integer frames")
    samples = sorted(samples)
    with apply_location_culling(scene, layer, shot.get("cull_collections", ())):
        layer.update()
        return _sample(scene, layer, camera, shot["id"], samples, contacts, clearances, views)


def _sample(scene, layer, camera, shot_id, samples, contacts, clearances, views):
    report = Report()
    report.shot = shot_id
    ctx = FrameContext(scene, layer, {}, report, {}, complete_shot=False)
    need(camera.name in ctx.render_names, "The shot excludes its camera")

    def check(cache, function, item):
        try:
            function(cache, item)
        except (ValueError, KeyError, TypeError) as exc:
            report.fail("BLOCKING_INPUT", str(exc))

    previous = scene.frame_current, scene.frame_subframe, scene.camera
    try:
        for frame in samples:
            report.frame = frame
            ctx.evaluate(camera, frame)
            cache = _Frame(ctx)
            for row in contacts:
                if row["start"] <= frame <= row["end"]:
                    check(cache, _contact, row)
            for pair in clearances:
                check(cache, _clearance, pair)
            active = [row for row in views if row["start"] <= frame <= row["end"]]
            if not active:
                report.fail("BLOCKING_INPUT", "Camera visibility unverified at this sample")
            for row in active:
                check(cache, _camera, row)
    finally:
        scene.frame_set(previous[0], subframe=previous[1])
        scene.camera = previous[2]
    return {"shot": report.shot, "frames": samples, "findings": list(report.events.values())}
