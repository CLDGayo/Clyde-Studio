# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""From an approved movie to the finished film without Blender, and the camera check. Needs the graphics chip.

uv run tests/test_three_film.py TAKE_FOLDER     the folder kept by test_three_review.mjs (KREELUX_TEST_DIR)
"""
import json
from pathlib import Path
from shutil import copytree
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import test_production_blueprints as blueprints
import three_film
from production_blueprints import _sha256 as sha
from three_workprint import assemble_review

REVIEW = blueprints.SCRIPTS / "three_review.mjs"


def node(*args):
    return subprocess.run(["node", str(REVIEW), *map(str, args)], check=True, capture_output=True, text=True).stdout


def box_take(folder, half=1, blocks=1, **material):
    """A camera that flies from far away into the middle of a closed box, or of a row of boxes that touch."""
    row = range(-(blocks // 2), blocks // 2 + 1)
    points = [((x + 2 * i) * half, y * half, z * half) for i in row for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4, 1, 5, 7, 1, 7, 3]
    faces = [f + 8 * i for i in range(blocks) for f in faces]
    parts = [struct.pack("<8f", *(f / 24 for f in range(8))),
             struct.pack("<24f", *(v for f in range(8) for v in (0, 0, 5 * half if f < 4 else f / 100))),
             struct.pack(f"<{24 * blocks}f", *(v for p in points for v in p)), struct.pack(f"<{36 * blocks}H", *faces)]
    at, views = 0, []
    for part in parts:
        views.append(dict(buffer=0, byteOffset=at, byteLength=len(part)))
        at += len(part)
    data = dict(asset={"version": "2.0"}, scene=0, scenes=[{"nodes": [0, 1]}],
                nodes=[dict(name="Cam", camera=0), dict(name="Box", mesh=0)],
                cameras=[dict(type="perspective", perspective=dict(yfov=1, znear=.1, zfar=50))],
                meshes=[dict(primitives=[dict(attributes=dict(POSITION=2), indices=3, material=0)])], materials=[material], bufferViews=views,
                buffers=[dict(byteLength=at)], accessors=[
                    dict(bufferView=0, componentType=5126, count=8, type="SCALAR", min=[0], max=[7 / 24]),
                    dict(bufferView=1, componentType=5126, count=8, type="VEC3"),
                    dict(bufferView=2, componentType=5126, count=8 * blocks, type="VEC3",
                         min=[-half * blocks, -half, -half], max=[half * blocks, half, half]),
                    dict(bufferView=3, componentType=5123, count=36 * blocks, type="SCALAR")],
                animations=[dict(samplers=[dict(input=0, output=1, interpolation="STEP")],
                                 channels=[dict(sampler=0, target=dict(node=0, path="translation"))])])
    text = json.dumps(data).encode()
    text += b" " * (-len(text) % 4)
    body = b"".join(parts)
    (folder / "box.glb").write_bytes(
        struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(body), len(text), 0x4E4F534A) + text
        + struct.pack("<II", len(body), 0x004E4942) + body)
    (folder / "box.json").write_text(json.dumps(dict(
        title="Box", glb="box.glb", start=0, end=7, fps=24, width=1080, height=1920,
        shots=[dict(id="S01", start=0, end=7, camera="Cam")])))


def run(kept):
    fixture = blueprints.ProductionBlueprintTests()
    fixture.setUp()
    try:
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "node_modules").symlink_to((kept / "node_modules").resolve())
            for i, (half, material) in enumerate(((1, {}), (.5, dict(doubleSided=True)), (.5, dict(alphaMode="BLEND")), (9, {}), (.5, dict(blocks=3)))):
                box_take(root, half, **material)
                node(root / "box.json", root / f"box{i}.html", "--camera", root / f"new{i}/camera.json")
                found = json.loads((root / f"new{i}/camera.json").read_text())["findings"]
                assert [(f["shot"], f["code"], f["start"], f["end"], f["objects"]) for f in found] == [
                    ("S01", "CAMERA_INSIDE_BODY", 4, 7, ["Box"])], (half, material, found)
            node(root / "box.json", root / "stills.html", "--frames", root / "stills", "--final", "--only", "2,6")
            assert sorted(p.name for p in (root / "stills").glob("*.png")) == ["000002.png", "000006.png"]

            take = root / "take.json"
            plan = json.loads((kept / "take.json").read_text())
            (root / plan["glb"]).write_bytes((kept / plan["glb"]).read_bytes())
            take.write_text(json.dumps(plan))
            node(take, root / "review.html", "--frames", root / "frames")
            said = node(take, root / "final.html", "--frames", root / "final", "--final", "--camera", root / "camera.json")
            assert f"Drawing {plan['width']} x {plan['height']} at {plan['fps']} fps on" in said, said

            fixture.write_audio(fixture.narration, blueprints.SAMPLE_RATE // 3)
            source = dict(script=str(fixture.script), narration=str(fixture.narration), words=str(fixture.words),
                          blueprint_approval=str(fixture.approve()))
            (root / "manifest.json").write_text(json.dumps(dict(
                fps=24, full_start=1, full_end=8, range_start=1, range_end=8, source=source,
                shots=[dict(s, location="Hall", block="Day") for s in plan["shots"]])))
            assemble_review(take, root / "manifest.json", root / "frames", root / "review")
            (root / "climax.png").write_bytes(b"sheet")
            finish = root / "finish_review.json"
            finish.write_text(json.dumps(dict(
                take="take.json", movie="review/workprint.json", camera="camera.json", climax="climax.png", findings=[],
                watched=sha(root / "review/rough-cut.mp4"), shots={s["id"]: "fine" for s in plan["shots"]})))

            sound = root / "mix.wav"
            sound.write_bytes(fixture.narration.read_bytes())
            master = root / "mix.wav.master.json"
            master.write_text('{"status": "pass"}')

            def film(name, final=root / "final", **change):
                with patch.object(three_film, "verify_review") as learned:
                    made = three_film.film(take, final, root / name, **{
                        **dict(audio=sound, words=fixture.words, finish=finish), **change})
                learned.assert_called_once_with(root)
                return made

            made = film("film.mp4")
            probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,channels,nb_frames",
                                               "-of", "json", str(made)], check=True, capture_output=True).stdout)["streams"]
            assert (probe[0]["width"], probe[0]["height"], probe[0]["nb_frames"]) == (plan["width"], plan["height"], "8"), probe
            assert probe[1]["channels"] == 2, probe
            assert json.loads(Path(f"{made}.film.json").read_text())["film_sha256"] == sha(made)

            # Whole but wrong pictures. Their checksums are right, so only the comparison can see it.
            from PIL import Image

            def spoiled(name, frames, paint):
                folder = copytree(root / "final", root / name)
                record = json.loads((folder / "capture.json").read_text())
                for f in frames:
                    picture = folder / f"{f:06d}.png"
                    paint(Image.open(picture).convert("RGB"), f).save(picture)
                    record["frames"][picture.name] = sha(picture)
                (folder / "capture.json").write_text(json.dumps(record))
                return folder

            dark = spoiled("dark", [5], lambda picture, f: Image.new("RGB", picture.size))
            every = spoiled("every", range(1, 9), lambda picture, f: picture.point(lambda v: 255 - v))
            frozen = spoiled("frozen", range(2, 9), lambda picture, f: Image.open(root / "final/000001.png").convert("RGB"))
            short, loud, other = root / "short.wav", root / "loud.wav", root / "other.json"
            fixture.write_audio(short, blueprints.SAMPLE_RATE // 6)
            loud.write_bytes(sound.read_bytes())
            for path, status in ((short, "pass"), (loud, "fail")):
                Path(f"{path}.master.json").write_text(json.dumps(dict(status=status)))
            other.write_text(fixture.words.read_text() + " ")
            second = root / "finish_review_v2.json"
            second.write_text(finish.read_text())
            for change, said in ((dict(final=dark), "picture at frames 5 .1 in all"), (dict(final=every), "8 in all"),
                                 (dict(final=frozen), "picture at frames"), (dict(final=root / "frames"), "wrong size"),
                                 (dict(audio=short), "lasts 0.17 s"), (dict(audio=loud), "until it passes"),
                                 (dict(words=other), "approved movie's words")):
                with fixture.assertRaisesRegex(ValueError, said):
                    film("bad.mp4", **change)
            with fixture.assertRaisesRegex(ValueError, "finish_review.json, so use that one"):
                three_film.film(take, root / "final", root / "bad.mp4", audio=sound, words=fixture.words, finish=second)
            assert not list(root.glob("bad*"))
            film("seen.mp4", dark, looked_at={5})

            # A planned silent ending, a chapter's silent picture, and captions that the approved movie kept off the action.
            film("ending.mp4", audio=short, until=.15)
            chapter = film("chapter.mp4", audio=None, words=None)
            kinds = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(chapter)],
                                   check=True, capture_output=True, text=True).stdout.split()
            assert kinds == ["video"], kinds
            master.write_text('{"status": "pass", "sha256": "another"}')
            with fixture.assertRaisesRegex(ValueError, "changed after it was mastered"):
                film("bad.mp4")
            master.write_text('{"status": "pass"}')
            approved = root / "review/workprint.json"
            approved.write_text(json.dumps({**json.loads(approved.read_text()), "protect_sha256": "boxes"}))
            with fixture.assertRaisesRegex(ValueError, "give --protect"):
                film("bad.mp4")
        print("PASS finished film at full size from Three.js alone, wrong pictures refused, camera check")
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    run(Path(sys.argv[-1]).resolve())
