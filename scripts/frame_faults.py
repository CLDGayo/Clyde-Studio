# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
r"""List the moments where two renders of one cut disagree for a few frames, to catch one-off render faults.

Blender sometimes draws a face blank or speckled for a few frames. The same file comes out clean the next time, so
a second render of the cut shows the fault. Compare the full export with its reviewed preview:

    uv run "$HOME/.codex/skills/kreelux/scripts/frame_faults.py" 05_output/export 04_three/qa/step11/preview \
      --out 05_output/check

Both arguments are output folders of render_fast_eevee_shots.py. --out must not exist. It gets frame_faults.json and
close-up sheets, worst first, with the first render above the second. The list is not a verdict: motion blur and sparks
are in it too. Look at every close-up. Redraw the spans whose TOP picture is broken with redraw_frames.py, then compare
its folder with the preview again. A broken BOTTOM picture is a fault of the preview only.
"""

import argparse
import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw

BLOCKS = 34  # blocks across a frame. A tile is 2 x 2 blocks, and tiles overlap, so a small face never falls between them.
# The mean colour of a tile hides grain: the preview has 2 samples, the export 8.
AROUND = 30  # frames on each side that show how much a place usually differs. The window slides inward at a shot's ends.
USUAL = 40  # the percentile of those frames that counts as usual
# Colour levels (0-255) above that. The five known faults in Dad Dives Into Lava measured 42 or more.
# ponytail: a fault on over half the frames within AROUND (36 frames, or 60% of a short shot) looks usual and is missed.
# The longest seen had 23, in My Family Has Never Played.
JUMP = 25.0
GAP = 2  # a fault may dip under JUMP for a frame
REACH = 5  # tiles on each side that one close-up shows
NEAR = 6  # frames on each side that one close-up can speak for
CLOSE = 0.37  # width of a close-up, as a share of the frame
SIZE, COLUMNS, ROWS = 160, 12, 3  # pixels of a close-up on the sheet, and close-ups on one sheet


class Fault(NamedTuple):
    jump: float
    first: int
    last: int
    peak: int
    x: int  # preview pixels
    y: int


def frame_path(folder: Path, frame: int) -> Path:
    return folder / "frames" / f"{frame:06d}.png"


def block_size(size: tuple[int, int]) -> int:
    return max(1, round(min(size) / BLOCKS))


def tiles(path: Path, size: tuple[int, int]) -> np.ndarray:
    """Mean colour of each tile of a picture at the preview's size. Neighbouring tiles share half of their pixels."""
    with Image.open(path) as image:
        picture = np.asarray(image.convert("RGB").resize(size, Image.Resampling.BOX), np.float32)
    down, across = (np.arange(0, length, block_size(size)) for length in picture.shape[:2])
    total = np.add.reduceat(np.add.reduceat(picture, down, 0), across, 1)
    count = np.diff([*down, size[1]])[:, None] * np.diff([*across, size[0]])  # the last blocks may be smaller

    def four(x: np.ndarray) -> np.ndarray:
        return x[:-1, :-1] + x[1:, :-1] + x[:-1, 1:] + x[1:, 1:]

    return four(total) / four(count)[..., None]


def differences(first: Path, second: Path, frames: Sequence[int], size: tuple[int, int]) -> np.ndarray:
    """The largest colour-channel difference of every tile, as frame x row x column."""
    def one(frame: int) -> np.ndarray:
        return np.abs(tiles(frame_path(first, frame), size) - tiles(frame_path(second, frame), size)).max(-1)

    with ThreadPoolExecutor() as pool:
        return np.stack(list(pool.map(one, frames)))


def find(difference: np.ndarray, start: int, block: int) -> list[Fault]:
    """The places in one shot where the difference jumps up for a few frames and falls back, worst first.

    One close-up shows one frame, so it only settles the tiles that are off in that frame, while they stay off. What
    starts beside it a moment later, such as a broken face next to a passing rope, gets its own."""
    rest = np.empty_like(difference)
    for i, now in enumerate(difference):
        # As many frames at the ends of a shot as inside it, or a long fault there would look usual.
        left = max(0, min(i - AROUND, len(difference) - 2 * AROUND - 1))
        around = difference[left:left + 2 * AROUND + 1]
        middle = (len(around) - 1) * USUAL // 100
        rest[i] = now - np.partition(around, middle, axis=0)[middle]
    jumps, faults = rest.copy(), []
    while rest.max() > JUMP:
        peak, row, column = (int(i) for i in np.unravel_index(rest.argmax(), rest.shape))
        hot = np.flatnonzero(jumps[:, row, column] > JUMP)
        group = next(g for g in np.split(hot, np.flatnonzero(np.diff(hot) > GAP) + 1) if peak in g)
        faults.append(Fault(round(float(rest[peak, row, column]), 1), start + int(group[0]), start + int(group[-1]),
                            start + peak, (column + 1) * block, (row + 1) * block))
        shown = rest[:, max(0, row - REACH):row + REACH + 1, max(0, column - REACH):column + REACH + 1]  # a view of rest
        off = shown[peak] > JUMP
        for frames in (range(peak, min(peak + NEAR + 1, len(rest))), range(peak - 1, max(peak - NEAR, 0) - 1, -1)):
            still = off
            for frame in frames:
                still = still & (shown[frame] > JUMP)
                shown[frame][still] = 0
    return faults


def close_ups(first: Path, second: Path, faults: Sequence[Fault], size: tuple[int, int], out: Path) -> list[str]:
    names, side = [], round(size[0] * CLOSE)
    for start in range(0, len(faults), COLUMNS * ROWS):
        part = faults[start:start + COLUMNS * ROWS]
        sheet = Image.new("RGB", (COLUMNS * SIZE, ROWS * 2 * SIZE))
        draw = ImageDraw.Draw(sheet)
        for index, fault in enumerate(part):
            left, top = (min(max(at - side // 2, 0), max(length - side, 0)) for at, length in zip((fault.x, fault.y), size))
            for half, folder in enumerate((first, second)):
                with Image.open(frame_path(folder, fault.peak)) as image:
                    scale = image.width / size[0]
                    box = [round(v * scale) for v in (left, top, left + side, top + side)]
                    crop = image.convert("RGB").crop(box).resize((SIZE, SIZE), Image.Resampling.BICUBIC)
                at = index % COLUMNS * SIZE, (index // COLUMNS * 2 + half) * SIZE
                sheet.paste(crop, at)
                label = f"{start + index + 1}: {fault.first}-{fault.last}" if not half else f"second {fault.peak}"
                draw.text((at[0] + 4, at[1] + 3), label, fill="yellow", stroke_width=2, stroke_fill="black")
        name = f"close-ups-{start // (COLUMNS * ROWS) + 1:02d}.png"
        sheet.save(out / name)
        names.append(name)
    return names


def load(folder: Path) -> dict:
    report = json.loads((folder / "fast_eevee_report.json").read_text(encoding="utf-8"))
    if report["status"] != "complete" or report["mode"] not in ("export", "preview") or "picture" not in report:
        raise ValueError(f"{folder} is not a finished export or preview of a Three.js cut.")
    return report


def compare(first: Path, second: Path, out: Path) -> dict:
    a, b = load(first), load(second)
    same = ("blend_sha256", "picture", "range_start", "range_end", "fps")
    if changed := [key for key in same if a[key] != b[key]]:
        raise ValueError(f"These are not two renders of the same cut: {', '.join(changed)} differ.")
    with Image.open(frame_path(first, a["range_start"])) as one, Image.open(frame_path(second, a["range_start"])) as two:
        size = min(one.size, two.size)
        if one.width * two.height != one.height * two.width:
            raise ValueError(f"The frames have different shapes: {one.size} and {two.size}.")
    out.mkdir(parents=True)
    faults = []
    for shot in a["picture"]["shots"]:
        frames = range(shot["start"], shot["end"] + 1)
        faults += [(fault, shot["id"]) for fault in find(differences(first, second, frames, size), shot["start"],
                                                         block_size(size))]
    faults.sort(key=lambda row: -row[0].jump)
    report = {
        "first": str(first), "second": str(second), "frames": a["frame_count"], "blend_sha256": a["blend_sha256"],
        "jump": JUMP,
        "moments": [{"number": i, "shot": shot, **fault._asdict()} for i, (fault, shot) in enumerate(faults, 1)],
        "sheets": close_ups(first, second, [fault for fault, _ in faults], size, out),
    }
    (out / "frame_faults.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("first", type=Path, help="the export, or the folder from redraw_frames.py")
    parser.add_argument("second", type=Path, help="the reviewed preview")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.first.resolve(), args.second.resolve(), args.out.resolve())
    print(f"{report['frames']} frames compared, {len(report['moments'])} moments to look at, worst first:")
    for row in report["moments"][:12]:
        print(f"{row['number']:>4}  {row['shot']}  {row['first']}-{row['last']}  jump {row['jump']}")
    print("Close-ups:", *(args.out.resolve() / name for name in report["sheets"]), sep="\n  ")


if __name__ == "__main__":
    main()
