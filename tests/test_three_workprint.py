"""Run in plain Python with the retained fixture from test_three_review.mjs."""
import json
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory

import test_production_blueprints as blueprints
from three_workprint import assemble_review


def run(folder):
    fixture = blueprints.ProductionBlueprintTests()
    fixture.setUp()
    try:
        fixture.write_audio(fixture.narration, blueprints.SAMPLE_RATE // 3)
        approval = fixture.approve()
        source = dict(script=str(fixture.script), narration=str(fixture.narration),
                      words=str(fixture.words), blueprint_approval=str(approval))
        take = folder / "take.json"
        shots = json.loads(take.read_text())["shots"]
        manifest = dict(fps=24, full_start=1, full_end=8, range_start=1, range_end=8,
                        shots=[dict(s, location="Hall", block="Day") for s in shots], source=source)
        assert "bpy" not in sys.modules
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            route = root / "manifest.json"
            frames = copytree(folder / "frames", root / "frames")
            out = root / "review"
            sfx = root / "sfx.json"
            sfx.write_text(json.dumps([{"text": "CLINK", "start": 0.25}]))
            for change in ({"range_end": 7}, {"fps": 25}, {"shots": manifest["shots"][:1]}):
                route.write_text(json.dumps({**manifest, **change}))
                with fixture.assertRaises(ValueError):
                    assemble_review(take, route, frames, out)
                assert not out.exists()
            route.write_text(json.dumps(manifest))
            subprocess.run([sys.executable, str(blueprints.SCRIPTS / "three_workprint.py"), str(take),
                            str(route), str(frames), str(out), "--sfx", str(sfx)], check=True)
            assert (out / "rough-cut.mp4").stat().st_size
            assert (out / "workprint.json").is_file()
            captions = json.loads((out / "rough-cut.mp4.captions.json").read_text())
            assert captions["frames"] == 8 and captions["first_frame_caption"]
            assert captions["events"][-1]["text"] == "CLINK"
            bad = root / "bad"
            fixture.script.write_text("Changed")
            with fixture.assertRaisesRegex(ValueError, "Stale"):
                assemble_review(take, route, frames, bad)
            assert not bad.exists()
        print("PASS standalone Three.js movie, captions and SFX, approved inputs, complete timeline")
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    run(Path(sys.argv[-1]).resolve())
