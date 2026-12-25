"""Redraw a few frames of a finished export exactly as the render tool drew it, and put them into a copy of the export.

For one-off render faults that frame_faults.py listed and someone confirmed by eye. Open the saved file that the plan
names in source.blend, and name only the broken frames. From the episode folder:

    "$BLENDER" -b 04_three/finishing.blend --factory-startup --python-exit-code 1 -P "$K/redraw_frames.py" -- \
      --plan 04_three/qa/step11/plan.json --export 05_output/export --spans 1306-1309 2051-2054 \
      --audio 05_output/master.wav --output 05_output/corrected

A --mode preview folder works the same way, before its review: --export 04_three/qa/step11/preview.

The export must be of this saved file and plan. Its finish review, Step 12 record and picture checks run again. Two
frames on each side of a span are drawn too: they must match the export, or nothing is replaced. The export is never
changed. --output must not exist. It gets the redrawn frames, a full set of frames, video.mp4 and a report, and can be
the --export of another round. Unchanged frames are hard links to the export: they take no space, so never edit one.
"""

import argparse
import json
import os
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_fast_eevee_shots as tool

EXTRA = 2  # good frames drawn on each side of a span as proof
# A good frame came out within 9 of 255 levels, or with 0.005% of its pixels further off. A broken face covers about 1%.
LEVELS, SHARE = 9, 0.001


def read_spans(texts: Sequence[str], shots: Sequence[dict]) -> list[tuple[dict, int, int, range]]:
    """Each span as shot, first, last and the frames to draw, which hold at least one good frame as proof."""
    spans, named = [], set()
    for text in texts:
        first, last = (int(part) for part in text.split("-"))
        shot = next((s for s in shots if s["start"] <= first <= last <= s["end"]), None)
        if shot is None or named & set(range(first, last + 1)):
            raise ValueError(f"{text} must lie inside one shot and share no frame with another span.")
        named |= set(range(first, last + 1))
        spans.append((shot, first, last, range(max(shot["start"], first - EXTRA), min(shot["end"], last + EXTRA) + 1)))
    if alone := [f"{first}-{last}" for _, first, last, frames in spans if named.issuperset(frames)]:
        raise ValueError(f"{', '.join(alone)} leaves no good frame beside it to prove the redraw. Export the cut again.")
    return spans


def share_changed(one: Path, two: Path) -> float:
    """How much of a frame differs by more than redrawing it can explain."""
    return float((np.abs(tool.pixels(one) - tool.pixels(two)) * 255 > LEVELS + 0.5).mean())


def redraw(plan_path: Path, export: Path, texts: Sequence[str], audio: Path, output: Path) -> Path:
    plan, blend, fps, samples = tool.load_plan(plan_path)
    source = plan["source"]
    if "take" not in source:
        raise ValueError("This redraws cuts built in Three.js. Render an audited Blender cut again with its own route.")
    report = json.loads((export / "fast_eevee_report.json").read_text(encoding="utf-8"))
    mode = "preview" if report.get("mode") == "preview" else "export"  # a preview has no finish review yet
    take_path, rows, picture = tool.verify_three_route(plan_path, plan, blend, fps, mode)
    blueprint = tool.source_path(plan_path, source, "blueprint_approval")
    tool.verify_approval(blueprint)
    ledger_path = tool.source_path(plan_path, source, "world_state") if "world_state" in source else None
    expected = {"status": "complete", "mode": mode, "blend_sha256": tool.file_sha256(blend), "picture": picture,
                "take_sha256": tool.file_sha256(take_path), "blueprint_approval_sha256": tool.file_sha256(blueprint),
                "world_state_sha256": tool.file_sha256(ledger_path) if ledger_path else None, "fps": fps,
                "samples": tool.PREVIEW_SAMPLES if mode == "preview" else samples}
    if changed := [key for key, value in expected.items() if report.get(key) != value]:
        raise ValueError(f"{export} is not a finished export of this saved file and plan ({', '.join(changed)}).")
    spans = read_spans(texts, plan["shots"])
    ffmpeg = shutil.which("ffmpeg")
    if not (ffmpeg and shutil.which("ffprobe") and audio.is_file()):
        raise ValueError("Install FFmpeg and FFprobe, and pass the approved mix as --audio.")
    ledger = tool.load_world_state(ledger_path, plan["shots"]) if ledger_path else tool.NoLedger()
    output.mkdir(parents=True)

    # The same preparation as an export, for the shots that need it.
    bpy.context.preferences.system.gl_texture_limit = "CLAMP_1024"
    shots = [shot for shot in plan["shots"] if any(shot is span[0] for span in spans)]
    tool.inspect_geometry({**plan, "shots": shots}, samples, fps, None, ledger)
    if rows is not None and (missed := tool.unjudged(
            tool.runs(note for shot in shots for note in shot["found"]), rows)):
        raise tool.FinishBlocked(missed)
    tool.share_materials("".join(str(json.loads(path.read_text(encoding="utf-8")))
                                 for path in (ledger_path, take_path) if path))

    broken = {frame for _, first, last, _ in spans for frame in range(first, last + 1)}
    replacement, redrawn, unlike = {}, [], []
    for shot, first, last, frames in spans:
        folder = output / "redrawn" / f"{first}-{last}"
        folder.mkdir(parents=True)
        tool.render_span(shot, frames[0], frames[-1], folder, samples, fps, ledger)
        beside = {frame: share_changed(folder / f"{frame:06d}.png", export / "frames" / f"{frame:06d}.png")
                  for frame in frames if frame not in broken}
        unlike += [frame for frame, share in beside.items() if share > SHARE]
        replacement |= {frame: folder / f"{frame:06d}.png" for frame in range(first, last + 1)}
        redrawn.append({"shot": shot["id"], "first": first, "last": last, "share_changed_beside": beside,
                        "sha256": {frame: tool.file_sha256(replacement[frame]) for frame in range(first, last + 1)}})
    if unlike:
        raise RuntimeError(f"Nothing was replaced: the redraw differs from the export at {unlike}, beside the named "
                           f"frames. Compare them with {output / 'redrawn'}. If the export is broken there too, name a "
                           "wider span. If the redraw is broken, run it again. Use a new --output either way.")

    folder = output / "frames"
    folder.mkdir()
    start, count = report["range_start"], report["frame_count"]
    for frame in range(start, start + count):
        name = f"{frame:06d}.png"
        os.link(replacement.get(frame, export / "frames" / name), folder / name)
    video = tool.encode(ffmpeg, folder, output, start, count, fps, audio)
    tool.write_report(output / "fast_eevee_report.json", {
        **report, "video": str(video), "video_sha256": tool.file_sha256(video), "redrawn_from": str(export),
        "redrawn": [*report.get("redrawn", []), *redrawn]})
    print(f"Replaced {len(broken)} of {count} frames: {video}", flush=True)
    return video


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("plan", "export", "audio", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--spans", nargs="+", required=True, metavar="FIRST-LAST")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    redraw(args.plan.resolve(), args.export.resolve(), args.spans, args.audio.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
