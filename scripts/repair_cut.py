"""Build an interim comparison for archived Blender workprints only. Never certify or export."""

import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fast_eevee_scene import apply_location_culling  # noqa: E402
from prepreview_audit import (  # noqa: E402
    camera_for, file_sha256, need, read_json, render_repair_shots, resolve_file,
    render_object_names, revision_inputs, shot_range, source_files,
)
from rough_cut import assemble  # noqa: E402
from world_state import load_world_state  # noqa: E402


def describe(path):
    """Bind the approved full manifest, picture inputs and effective 25% workprint size."""
    need(bpy.app.background, "Use a fresh background Blender process")
    manifest = read_json(path)
    shots = shot_range(manifest)
    need(isinstance(manifest["source"]["dependencies"], list), "List all external dependencies")
    need(all(manifest[f"range_{k}"] == manifest[f"full_{k}"] for k in ("start", "end")),
         "Expected the full cut")
    blend = resolve_file(manifest["source"]["blend"], path.parent)
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)
    files = source_files(manifest, path)  # Includes blueprint_approval_path and declared dependencies.
    ledger = load_world_state(files["world_state"], shots)
    sizes = set()
    for shot in shots:
        scene = bpy.data.scenes[shot["scene"]]
        need(shot["view_layer"] in scene.view_layers, f"Missing view layer for {shot['id']}")
        camera = camera_for(scene, shot, manifest["fps"])
        layer = scene.view_layers[shot["view_layer"]]
        ledger.validate_culling(shot, layer)
        with apply_location_culling(scene, layer, shot.get("cull_collections", ())):
            need(camera.name in render_object_names(layer), f"{shot['id']} excludes its camera")
        sizes.add((scene.render.resolution_x // 4, scene.render.resolution_y // 4))
    need(len(sizes) == 1, "Inconsistent workprint sizes")
    return {"kind": "step9b-interim-v1", "manifest": manifest, "path": str(path),
            "inputs": revision_inputs(path, files), "blender": bpy.app.version_string,
            "raster": list(sizes.pop())}


def names(shot):
    return (f"{frame:06d}.png" for frame in range(shot["start"], shot["end"] + 1))


def frame_hashes(record, frames):
    expected = {name for shot in shot_range(record["manifest"]) for name in names(shot)}
    need({p.name for p in frames.glob("*.png")} == expected, "Incomplete or extra workprint frames")
    hashes = {}
    header = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", *record["raster"])
    for name in sorted(expected):
        path = frames / name
        need(path.is_file() and not path.is_symlink(), f"Expected a regular frame at {path}")
        with path.open("rb") as stream:
            need(stream.read(len(header)) == header, f"Invalid frame or wrong size at {path}")
        hashes[name] = file_sha256(path)
    return hashes


def write_record(path, record):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=1)
        stream.write("\n")
    return path


def snapshot(manifest, frames, target):
    """Run once on the reviewed Step 9 take, before changing any scene inputs."""
    if target.exists():
        raise FileExistsError(target)
    record = describe(manifest.resolve())
    frames = frames.resolve()
    record.update(frames=str(frames), hashes=frame_hashes(record, frames))
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "2",
                    "-start_number", str(record["manifest"]["full_start"]), "-i", str(frames / "%06d.png"),
                    "-f", "null", "-"], check=True)
    return write_record(target, record)


def selection(prior, current, scope):
    old, new = prior["manifest"], current["manifest"]
    before, after = shot_range(old), shot_range(new)
    ids = [shot["id"] for shot in after]
    need(ids == [shot["id"] for shot in before], "Shot order or coverage changed")
    need(all(old[k] == new[k] for k in ("fps", "range_start", "range_end", "full_start", "full_end")),
         "Workprint timeline changed")
    need(all(prior[k] == current[k] for k in ("kind", "blender", "raster")), "Incompatible frame cache")
    need(set(prior["inputs"]) == set(current["inputs"]), "Incomplete input history or changed dependencies")

    def shared(record):
        return {k: v for k, v in record["inputs"].items() if k not in ("blend", "manifest")}

    need(shared(prior) == shared(current), "Shared inputs or dependencies changed. Reuse is unsafe.")
    need(set(scope) == {"changed", "dependent", "cuts_after", "reuse"}, "Supply complete repair scope")
    for key in ("changed", "dependent", "cuts_after"):
        items = scope[key]
        need(isinstance(items, list) and all(item in ids for item in items) and len(set(items)) == len(items),
             f"Invalid or duplicate shot IDs in {key}")
    changed, dependent = set(scope["changed"]), set(scope["dependent"])
    need(changed and not changed & dependent, "Identify distinct changed and dependent shots")
    redraw = changed | dependent
    reuse = scope["reuse"]
    need(isinstance(reuse, dict) and reuse and set(reuse) == set(ids) - redraw,
         "Identify every reusable shot separately. No implicit full rerender.")
    for i, (a, b) in enumerate(zip(before, after)):
        sid = b["id"]
        if sid in scope["cuts_after"] or a["end"] != b["end"]:
            need(i + 1 < len(ids) and {sid, ids[i + 1]} <= redraw, f"Include both sides of cut after {sid}")
        if sid in reuse:
            need(a == b, f"{sid} shot definition or route changed")
            need(isinstance(reuse[sid], str) and reuse[sid].strip(), f"Missing reuse evidence for {sid}")
    return [sid for sid in ids if sid in redraw]


def compare(manifest, cache, scope_path, output, *, sfx=None):
    """Redraw approved ranges only. Copy all frames into an independent comparison sequence."""
    manifest, output = manifest.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError(output)
    prior_digest = file_sha256(cache)
    prior, scope = read_json(cache), read_json(scope_path)
    if sfx is not None:
        need(sfx.is_file(), "Missing SFX captions")
    sfx_digest = file_sha256(sfx) if sfx else None
    current = describe(manifest)
    redraw = selection(prior, current, scope)
    source = Path(prior["frames"])
    need(frame_hashes(prior, source) == prior["hashes"], "Stale or damaged workprint cache")
    output.mkdir(parents=True)
    fresh = render_repair_shots(manifest, output, redraw)
    combined = output / "comparison_frames"
    combined.mkdir()
    for shot in current["manifest"]["shots"]:
        origin = fresh if shot["id"] in redraw else source
        for name in names(shot):
            shutil.copyfile(origin / name, combined / name)
    hashes = frame_hashes(current, combined)
    for shot in current["manifest"]["shots"]:
        if shot["id"] in scope["reuse"]:
            need(all(hashes[n] == prior["hashes"][n] for n in names(shot)), "Cache changed during render")
    need(file_sha256(manifest) == current["inputs"]["manifest"], "Manifest changed during render")
    movie = assemble(manifest, combined, output, sfx=sfx)
    need(describe(manifest) == current, "Revision changed during render or assembly")
    need(file_sha256(cache) == prior_digest, "Source record changed during comparison")
    need(not sfx or file_sha256(sfx) == sfx_digest, "Captioned sounds changed during comparison")
    current.update(scope=scope, frames=str(combined), hashes=hashes, movie=str(movie),
                   previous=str(cache.resolve()), previous_sha256=prior_digest, redrawn=redraw, sfx_sha256=sfx_digest)
    write_record(output / "comparison.json", current)
    return movie


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(required=True)
    for action, fields in ((snapshot, ("manifest", "frames", "target")),
                           (compare, ("manifest", "cache", "scope_path", "output"))):
        command = modes.add_parser(action.__name__)
        command.set_defaults(action=action)
        for name in fields:
            command.add_argument(name, type=Path)
        if action is compare:
            command.add_argument("--sfx", type=Path)
    args = vars(parser.parse_args(sys.argv[sys.argv.index("--") + 1:]))
    print("Interim workprint only:", args.pop("action")(**args))


if __name__ == "__main__":
    main()

