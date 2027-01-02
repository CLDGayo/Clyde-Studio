# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""Step 13 without Blender: turn the full-size Three.js pictures into the finished film.

    node three_review.mjs take.json final.html --frames final --final
    uv run three_film.py take.json final ../../05_output/Title.mp4 --audio ../../03_audio/mix.wav \
      --words ../../03_audio/words.json --finish ../qa/step11/finish_review.json \
      [--review-frames frames] [--protect projected.json] [--sfx sfx.json] [--until 149.6] [--looked-at 812,813]

The finish review must still be READY, with its Step 12 record beside it. It names the approved movie. Every full-size
picture is compared with the small one from that movie, in 30-pixel tiles: same place, same color, none black or frozen.
The words must be the movie's own, and the sound must be a passing master_audio.py mix as long as the film. With
`--until` it may end after the last caption. A chapter of a long film leaves out --audio and --words: it gets its silent
picture for join_chapters.py. Exit 1 and no film when anything differs. `--looked-at` lists pictures that somebody compared by eye and found right.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from finish_gate import check as check_finish
from production_blueprints import _read_json as read_json, _sha256 as file_sha256
from production_review import FINISH, verify_review
from three_workprint import check_binding, inputs, need, preview_boxes, verify_frames

SCRIPTS = Path(__file__).resolve().parent
BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
# Levels of 255. A correct film (Minecraft Part 4, 3,662 pictures) stays under 8 and 85, because fine edges and small
# lights differ with the size. 40% darker is 28 or more on the whole picture, and a block of 70 x 100 small pixels in a false color is over 100 in 99 of 100.
WHOLE, TILE = 12, 100


def _tiles(picture):
    rows, columns = picture.shape[0] // 30, picture.shape[1] // 30
    return picture[:rows * 30, :columns * 30].reshape(rows, 30, columns, 30, 3).mean((1, 3))


def _wrong(job):
    big, small = (np.asarray(picture).astype(np.float32) for picture in (
        Image.open(job[0]).convert("RGB").reduce(4), Image.open(job[1]).convert("RGB")))
    off = np.abs(_tiles(big) - _tiles(small)).max(2)
    return float(off.mean()), bool(off.mean() > WHOLE or off.max() > TILE or big.mean() < 1 <= small.mean())


def not_approved(take, final, review):
    """The film's middle difference from the approved movie, and the frames whose picture is another one."""
    frames = range(take["start"], take["end"] + 1)
    names = [f"{f:06d}.png" for f in frames]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(_wrong, ((final / name, review / name) for name in names), chunksize=16))
    big, small = (read_json(folder / "capture.json")["frames"] for folder in (final, review))
    frozen = {b for a, b in zip(names, names[1:]) if big[a] == big[b] and small[a] != small[b]}
    return float(np.median([off for off, _ in rows])), [
        f for f, name, (_, wrong) in zip(frames, names, rows) if wrong or name in frozen]


def _seconds(path):
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, check=True)
    return float(probe.stdout)


def film(path, final, output, *, finish, audio=None, words=None, review_frames=None, protect=None, sfx=None, until=None, looked_at=()):
    need(not output.exists(), f"{output} exists")
    need(finish.name == FINISH, f"Step 12 records {FINISH}, so use that one")
    take, _, hashes = inputs(path)
    check_finish(finish, take=path.resolve())   # also proves that the watched movie is the one named in the review
    verify_review(finish.parent)
    movie = read_json(finish).get("movie")
    need(movie, "This review is about a Blender finish: render it there")
    approved = read_json(finish.parent / movie)
    check_binding(approved, hashes)
    count, fps = take["end"] - take["start"] + 1, take["fps"]
    need(bool(audio) == bool(words) and (audio or not (protect or sfx or until)),
         "Give both --audio and --words, or neither for a chapter's silent picture")
    boxes = preview_boxes(protect, take, hashes) if protect else None
    if audio:
        need(approved.get("words_sha256", file_sha256(words)) == file_sha256(words), "These are not the approved movie's words")
        need(protect or "protect_sha256" not in approved, "The approved movie kept its captions off the action: give --protect")
        master, heard = Path(f"{audio}.master.json"), _seconds(audio)
        need(master.is_file() and read_json(master)["status"] == "pass", f"Make {audio} with master_audio.py until it passes")
        need(read_json(master).get("sha256", file_sha256(audio)) == file_sha256(audio), f"{audio} changed after it was mastered")
        need(-1.5 / fps <= count / fps - heard <= (count / fps - until if until else 1.5 / fps),
             f"{audio} lasts {heard:.2f} s and the film {count / fps:.2f} s. Mix it again with --video and --room, so that "
             "the sound lasts to the last picture. For a planned silent ending give --until")
    small = review_frames or path.parent / "frames"
    need(verify_frames(take, small, hashes) == approved["capture_sha256"], "These small pictures are not the approved movie's")
    capture = verify_frames(take, final, hashes, scale=1)
    need(read_json(final / "capture.json").get("final") is True, "Draw the pictures with three_review.mjs --final")
    middle, odd = not_approved(take, final, small)
    odd = [f for f in odd if f not in looked_at]
    need(not odd, f"Not the approved picture at frames {', '.join(map(str, odd[:12]))} ({len(odd)} in all). Look at them")
    seconds = f"{count / fps:.9f}"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        video, captioned = Path(temp) / "video.mp4", Path(temp) / "captioned.mp4"
        done = Path(temp) / "done.mp4" if audio else video
        subprocess.run([
            "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-framerate", str(fps), "-start_number", str(take["start"]),
            "-i", str(final / "%06d.png"), "-frames:v", str(count), "-fps_mode", "cfr",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-pix_fmt", "yuv420p", *BT709,
            "-crf", "8", "-preset", "veryfast", str(video)], check=True)
        if audio:
            command = ["uv", "run", "--quiet", str(SCRIPTS / "burn_captions.py"), str(video), "--words", str(words),
                       "--output", str(captioned)]
            if boxes:
                path_boxes = Path(temp) / "protect.json"
                path_boxes.write_text(json.dumps({**boxes, "width": take["width"], "height": take["height"]}))
                command += ["--protect", str(path_boxes)]
            for flag, value in (("--sfx", sfx), ("--until", until)):
                command += [flag, str(value)] if value is not None else []
            subprocess.run(command, check=True)
            # master_audio.py tests the loudest peak at 192k. Another rate can go over the limit.
            subprocess.run([
                "ffmpeg", "-v", "error", "-nostdin", "-i", str(captioned), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                *BT709, "-af", "apad", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-t", seconds, "-movflags", "+faststart",
                str(done)], check=True)
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
            "stream=width,height,r_frame_rate,nb_read_frames", "-of", "json", str(done)], capture_output=True, text=True, check=True)
        got = json.loads(probe.stdout)["streams"][0]
        need(not probe.stderr.strip() and (got["width"], got["height"], got["r_frame_rate"], int(got["nb_read_frames"])) == (
            take["width"], take["height"], f"{fps}/1", count), f"The film came out wrong: {got} {probe.stderr[:200]}")
        if audio:
            sidecar = json.loads(Path(f"{captioned}.captions.json").read_text(encoding="utf-8"))
            Path(f"{output}.captions.json").write_text(json.dumps({**sidecar, "video": str(output)}, indent=1) + "\n")
        done.rename(output)
    record = {**hashes, "type": "Three.js film", "approved_movie_sha256": approved["movie_sha256"], "capture_sha256": capture,
              "film_sha256": file_sha256(output),
              "raster": [take["width"], take["height"]], "fps": fps, "frames": count, "middle_difference": round(middle, 2),
              "looked_at": sorted(looked_at)}
    if audio:
        record |= {"audio": str(audio), "audio_sha256": file_sha256(audio), "words_sha256": file_sha256(words)}
    Path(f"{output}.film.json").write_text(json.dumps(record, indent=1) + "\n")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("path", "final", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--finish", type=Path, required=True)
    for name in ("audio", "words", "review-frames", "protect", "sfx"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--until", type=float)
    parser.add_argument("--looked-at", type=lambda text: {int(f) for f in text.split(",")}, default=())
    try:
        print("Finished film:", film(**vars(parser.parse_args())))
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"No film: {' '.join(map(str, error.cmd[:4]))} ... stopped, as it says above\n")
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
