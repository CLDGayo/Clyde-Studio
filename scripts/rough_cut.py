"""Legacy Blender projects only. Render the complete Step 9 workprint for human feedback in background Blender."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))


def assemble(manifest_file, frames, output, *, sfx=None):
    """Encode a complete numbered sequence with the approved narration and aligned words."""
    from prepreview_audit import blueprint_approval_path, need, read_json, resolve_file, shot_range
    from render_fast_eevee_shots import encode

    manifest_file = Path(manifest_file).resolve()
    manifest = read_json(manifest_file)
    blueprint_approval_path(manifest, manifest_file)
    shot_range(manifest)
    first, last = manifest["full_start"], manifest["full_end"]
    need((manifest["range_start"], manifest["range_end"]) == (first, last), "Expected the full cut")
    source = manifest["source"]
    audio = resolve_file(source["narration"], manifest_file.parent)
    words = resolve_file(source["words"], manifest_file.parent)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    draft = output / "rough-cut.mp4"
    need(not any((output / name).exists() for name in ("video.mp4", "video.partial.mp4", "captioned-picture.mp4", draft.name)),
         "Use a fresh rough-cut output directory")
    frames = Path(frames)
    for frame in range(first, last + 1):
        path = frames / f"{frame:06d}.png"
        need(path.is_file() and path.stat().st_size, f"Missing rough frame {frame}")
    count = last - first + 1
    # Adding audio after the frame-limited caption pass preserves its last AAC packet.
    video = encode("ffmpeg", frames, output, first, count, manifest["fps"], None)
    return caption_and_mux(video, draft, words, audio, count, manifest["fps"], sfx=sfx)


def caption_and_mux(video, draft, words, audio, count, fps, *, sfx=None, protect=None):
    """Shared FFmpeg finishing for both Three.js and legacy Blender workprints."""
    picture = draft.with_name("captioned-picture.mp4")
    command = ["uv", "run", str(SCRIPTS / "burn_captions.py"), str(video),
               "--words", str(words), "--output", str(picture)]
    if sfx:
        command.extend(["--sfx", str(sfx)])
    if protect is not None:
        command.extend(["--protect", str(protect)])
    subprocess.run(command, check=True)
    seconds = count / fps
    subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(picture), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", "apad",
        "-c:a", "aac", "-b:a", "192k", "-t", f"{seconds:.9f}", "-movflags", "+faststart", str(draft),
    ], check=True)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
         "stream=codec_type,nb_read_frames,duration", "-of", "json", str(draft)],
        capture_output=True, text=True, check=True,
    )
    streams = {s["codec_type"]: s for s in json.loads(probe.stdout)["streams"]}
    if probe.stderr.strip() or int(streams["video"]["nb_read_frames"]) != count:
        raise ValueError("Incomplete rough-cut picture")
    if "audio" not in streams or abs(float(streams["audio"]["duration"]) * fps - count) > 1:
        raise ValueError("Check rough-cut audio length and sync")
    captions = json.loads(Path(f"{picture}.captions.json").read_text(encoding="utf-8"))
    captions["video"] = str(draft)
    Path(f"{draft}.captions.json").write_text(json.dumps(captions, indent=1) + "\n", encoding="utf-8")
    return draft


def main():
    from prepreview_audit import render_rough_cut

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sfx", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    frames = render_rough_cut(args.manifest, args.output)
    print("Full rough cut for human review:", assemble(args.manifest, frames, args.output, sfx=args.sfx))


if __name__ == "__main__":
    main()
