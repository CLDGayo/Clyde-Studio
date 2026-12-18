"""Run with Blender --background --factory-startup -t 2 --python-exit-code 1 --python tests/test_repair_cut.py."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_state import digest, fixture, render_rough_cut, revised, write_json
from repair_cut import compare, read_json, snapshot


def check(root):
    test = TestCase()
    manifest, _, _ = fixture(root)
    original = root / "manifest.json"
    asset = root / "set-material.txt"
    asset.write_text("Approved set")
    manifest["source"]["dependencies"] = [asset.name]
    write_json(original, manifest)
    source = render_rough_cut(original, root / "first-view")
    hashes = {item.name: digest(item) for item in source.glob("*.png")}
    cache = root / "first.json"
    snapshot(original, source, cache)
    with test.assertRaises(FileExistsError):
        snapshot(original, source, cache)

    def change():
        bpy.data.objects["Second Camera"].location.x += 0.2

    revision = revised(root, manifest, "new", change)
    scope = {"changed": ["S02"], "dependent": [], "cuts_after": [],
             "reuse": {"S01": "Compared revisions. Only the Second Camera moved, inactive during frames 1–3."}}
    plan = root / "scope.json"
    output = root / "comparison"

    def blocked(candidate=scope, path=revision):
        write_json(plan, candidate)
        with patch("repair_cut.render_repair_shots") as render, test.assertRaises(ValueError):
            compare(path, cache, plan, output)
        render.assert_not_called()
        assert not output.exists()

    blocked({**scope, "changed": ["S99"]})
    blocked({**scope, "dependent": ["S01"]})
    blocked({**scope, "cuts_after": ["S01"]})
    blocked({**scope, "reuse": {}})
    blocked({**scope, "reuse": {"S01": " "}})
    wrong = read_json(revision)
    wrong["shots"][0]["cull_collections"] = []
    write_json(root / "reroute.json", wrong)
    blocked(path=root / "reroute.json")
    raster = revised(root, manifest, "other-size", lambda: setattr(bpy.context.scene.render, "resolution_x", 640))
    blocked(path=raster)
    hidden = revised(root, manifest, "hidden", lambda: setattr(bpy.data.collections["Courtyard trees"], "name", "Lost"))
    blocked(path=hidden)

    def exclude_camera():
        scene = bpy.context.scene
        camera = scene.objects["Main Camera"]
        bpy.data.collections["Courtyard trees"].objects.link(camera)
        scene.collection.objects.unlink(camera)

    blocked(path=revised(root, manifest, "excluded", exclude_camera))
    for item in (root / "map.json", asset, source / "000002.png"):
        before = item.read_bytes()
        item.write_bytes(before + b"\n")
        blocked()
        item.write_bytes(before)

    # A save during caption encoding invalidates the entire comparison.
    words = root / manifest["source"]["words"]
    original_words = words.read_bytes()
    interrupted = root / "interrupted"
    with patch("repair_cut.render_repair_shots", return_value=source), \
            patch("repair_cut.assemble", side_effect=lambda *a, **kw: words.write_bytes(original_words + b" ")), \
            test.assertRaises(ValueError):
        compare(revision, cache, plan, interrupted)
    assert not (interrupted / "comparison.json").exists()
    words.write_bytes(original_words)

    movie = compare(revision, cache, plan, output)
    result = read_json(output / "comparison.json")
    assert result["scope"] == scope and movie.is_file()
    assert result["previous_sha256"] == digest(cache) and result["redrawn"] == ["S02"]
    assert sorted(p.name for p in (output / "repair_frames").glob("*.png")) == sorted(hashes)[3:]
    combined = output / "comparison_frames"
    assert sorted(p.name for p in combined.glob("*.png")) == sorted(hashes)
    assert all(digest(source / name) == sha for name, sha in hashes.items())
    assert digest(combined / "000001.png") == hashes["000001.png"]
    assert digest(combined / "000004.png") != hashes["000004.png"]
    assert not list(output.glob("*diagnostic*.json"))
    with test.assertRaises(FileExistsError):
        compare(revision, cache, plan, output)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="kreelux-comparison-") as temp:
        check(Path(temp).resolve())
    print("PASS: Legacy partial redraw, full assembly, cache and scope rejection, original isolation")

