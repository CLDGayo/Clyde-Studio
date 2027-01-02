"""Build a narrated Step 9 movie from verified Three.js frames in plain Python."""

import argparse
import json
from pathlib import Path
import struct
import subprocess

from delivery_format import verify_format
from production_blueprints import _read_json as read_json, _sha256 as file_sha256, verify_approval
from rough_cut import caption_and_mux


def need(condition, detail):
    if not condition:
        raise ValueError(detail)


def inputs(path):
    take = read_json(path)
    verify_format("take", take)
    glb = (path.parent / take["glb"]).resolve()
    need(glb.suffix.lower() == ".glb", "Use a packed GLB")
    need(all(type(take[k]) is int for k in ("start", "end", "width", "height", "fps"))
         and 0 <= take["start"] < take["end"] <= 999999 and take["fps"] > 0
         and all(take[k] >= 8 and take[k] % 8 == 0 for k in ("width", "height")), "Invalid take settings")
    frame = take["start"]
    ids = set()
    for shot in take["shots"]:
        need(all(isinstance(shot[k], str) and shot[k].strip() for k in ("id", "camera"))
             and shot["id"] not in ids and all(type(shot[k]) is int for k in ("start", "end"))
             and frame == shot["start"] <= shot["end"], "Invalid shot route")
        frame = shot["end"] + 1
        ids.add(shot["id"])
    need(frame == take["end"] + 1, "Missing last shot")
    return take, glb, {"take_sha256": file_sha256(path), "glb_sha256": file_sha256(glb)}


def check_binding(record, hashes):
    need(all(record[k] == v for k, v in hashes.items()), "Stale take or GLB")


def need_triangles(glb):
    """Blender 5.2 crashes on a glTF mesh that has points but no triangle, so name it before the import."""
    with glb.open("rb") as stream:
        head = stream.read(20)
        need(len(head) == 20 and head[:4] == b"glTF" and head[16:] == b"JSON", "Not a packed GLB")
        data = json.loads(stream.read(struct.unpack("<I", head[12:16])[0]))
    counts = [row["count"] for row in data.get("accessors", ())]
    names = {node["mesh"]: node.get("name", "unnamed") for node in data.get("nodes", ()) if "mesh" in node}
    empty = [names.get(i, f"mesh {i}") for i, mesh in enumerate(data.get("meshes", ())) if any(
        p.get("mode", 4) == 4 and counts[p.get("indices", p["attributes"]["POSITION"])] < 3 for p in mesh["primitives"])]
    need(not empty, f"Meshes with no triangle: {', '.join(empty[:8])}. Leave them out of the Three.js export")


def verify_frames(take, frames, hashes, *, scale=4):
    capture_path = frames / "capture.json"
    capture = read_json(capture_path)
    check_binding(capture, hashes)
    names = {f"{i:06d}.png" for i in range(take["start"], take["end"] + 1)}
    need({p.name for p in frames.glob("*.png")} == names == set(capture["frames"]),
         "Incomplete or extra workprint frames")
    header = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", take["width"] // scale, take["height"] // scale)
    for name in names:
        path = frames / name
        need(path.is_file() and not path.is_symlink(), f"Expected a regular frame at {name}")
        with path.open("rb") as stream:
            need(stream.read(len(header)) == header, f"Invalid frame or wrong size at {name}")
        need(file_sha256(path) == capture["frames"][name], f"Changed Three.js frames at {name}")
    return file_sha256(capture_path)


def preview_boxes(protect, take, hashes):
    """Normalized master boxes retain their coordinates in the quarter-size workprint."""
    data = read_json(protect)
    master = (take["width"], take["height"])
    preview = (master[0] // 4, master[1] // 4)
    need((data["width"], data["height"]) in (master, preview) and data["fps"] == take["fps"],
         "Use projected boxes for this take's master or quarter-size preview")
    for key, source in (("takeSha256", "take_sha256"), ("glbSha256", "glb_sha256")):
        for field in (key, source):
            if field in data:
                need(data[field] == hashes[source], "Stale caption protection input")
    rows = data["frames"]
    need(len(rows) == take["end"] - take["start"] + 1, "Incomplete caption protection input")
    for shot in take["shots"]:
        for frame in range(shot["start"], shot["end"] + 1):
            index = frame - take["start"]
            row = rows[index]
            need(row["f"] == index + 1 and row["shot"] == shot["id"],
                 "Protected boxes must follow the take's shot IDs and one-based playback order")
    return dict(width=preview[0], height=preview[1], fps=take["fps"], frames=rows, **hashes)


def assemble_review(path, manifest_path, frames, output, *, sfx=None, protect=None):
    """Validate approval, complete camera route, frame integrity and encoded playback."""
    if output.exists():
        raise FileExistsError(output)
    take, _, hashes = inputs(path)
    manifest = read_json(manifest_path)
    verify_format("manifest", manifest, against=take)
    first, last, fps = take["start"], take["end"], take["fps"]
    count = last - first + 1
    shots = manifest["shots"]
    route = ("id", "start", "end", "camera")
    need(all(type(manifest[k]) is int and manifest[k] == expected for k, expected in (
             ("fps", fps), ("full_start", first), ("range_start", first),
             ("full_end", last), ("range_end", last)))
         and len(shots) == len(take["shots"])
         and all(s["block"] and s["location"] and type(s["start"]) is int and type(s["end"]) is int
                 and all(a[k] == s[k] for k in route) for a, s in zip(take["shots"], shots)),
         "Take must match the entire approved timeline and camera route")
    source = manifest["source"]
    locked = {k: manifest_path.parent / source[k] for k in ("script", "narration", "words")}
    verify_approval(manifest_path.parent / source["blueprint_approval"], **locked, fps=fps, frame_count=count)
    capture_hash = verify_frames(take, frames, hashes)
    extras = dict(words_sha256=file_sha256(locked["words"]))
    boxes = None
    if protect is not None:
        protect = Path(protect)
        extras["protect_sha256"] = file_sha256(protect)
        boxes = preview_boxes(protect, take, hashes)
        need(file_sha256(protect) == extras["protect_sha256"], "Protected boxes changed while loading")
    output = output.resolve()
    output.mkdir(parents=True)
    preview = None
    if boxes is not None:
        preview = output / "protected-action.json"
        preview.write_text(json.dumps(boxes, separators=(",", ":")) + "\n", encoding="utf-8")
        extras["preview_protect_sha256"] = file_sha256(preview)
    video = output / "video.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-n", "-framerate", str(fps),
        "-start_number", str(first), "-i", str(frames / "%06d.png"), "-frames:v", str(count),
        "-fps_mode", "cfr", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-color_range", "tv", "-crf", "18", "-preset", "fast", str(video),
    ], check=True)
    movie = caption_and_mux(video, output / "rough-cut.mp4", locked["words"], locked["narration"],
                            count, fps, sfx=sfx, protect=preview)
    record = {
        **hashes, **extras, "type": "Three.js rough cut", "manifest_sha256": file_sha256(manifest_path),
        "capture_sha256": capture_hash, "movie_sha256": file_sha256(movie),
    }
    with (output / "workprint.json").open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=1)
    return movie


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("path", "manifest_path", "frames", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--sfx", type=Path)
    parser.add_argument("--protect", type=Path, help="Normalized action boxes for each frame, master or preview size")
    print(assemble_review(**vars(parser.parse_args())))


if __name__ == "__main__":
    main()
