"""Shot comparison keeps distinct defects and never infers a passing verdict."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_shot_findings import compare, read_saved


def issue(code, objects, limits, detail=""):
    return dict(shot="S09", code=code, objects=objects, frame_runs=[limits], detail=detail)


class TestShotComparison(unittest.TestCase):
    def setUp(self):
        self.source = dict(stage="prepreview", status="fail", saved_snapshot=True,
                           inputs=dict.fromkeys(("script","words","narration","blueprint_approval","blend"),"a"),
                           audited_shots={"S09": {"frame_runs": [[1,10]]}}, failures=[])

    def test_split_intervals_and_duplicate_pairs(self):
        a, b = deepcopy(self.source), deepcopy(self.source)
        a["failures"] = [issue("PENETRATION", pair, [1, 6])
                         for pair in (["a","b"], ["b","a"], ["a","c"])]
        b["failures"] = [issue("PENETRATION", ["b","a"], [5,9])]
        diff = compare(a,b,"S09",3,8)
        self.assertEqual(diff["after_status"], "fail")
        x,y = diff["issues"]
        self.assertEqual(x["persistent"], [[5,6]])
        self.assertEqual(x["newly_reported"], [[7,8]])
        self.assertEqual(x["no_longer_reported"], [[3,4]])
        self.assertEqual(y["no_longer_reported"], [[3,6]])

    def test_features_and_unnamed_findings(self):
        a = deepcopy(self.source)
        a["failures"] = [issue("FACE_FRAMING",["eye","cam"],[f,f],str(f)) for f in (1,2,5)]
        a["failures"] += [issue("COLLISION_INPUT",[],[2,3],n) for n in ("head","collar")]
        diff = compare(a,a,"S09",1,5)
        self.assertEqual(len(diff["issues"]),3)
        self.assertEqual(diff["issues"][-1]["persistent"],[[1,2],[5,5]])

    def test_missing_coverage_changed_inputs_and_unscoped(self):
        a = self.source
        with self.assertRaises(ValueError):
            compare(a,a,"S09",1,11)
        b = deepcopy(a)
        b["inputs"]["words"] = "b"
        with self.assertRaises(ValueError):
            compare(a,b,"S09",1,5)
        b = deepcopy(a)
        b["failures"] = [{"code":"DRAFT"}]
        with self.assertRaises(ValueError):
            compare(a,b,"S09",1,5)

    def test_saved_hashes(self):
        with TemporaryDirectory() as folder:
            scene = Path(folder) / "scene"
            report = Path(folder) / "report"
            scene.write_bytes(b"fixture")
            digest = sha256(scene.read_bytes()).hexdigest()
            self.source["inputs"].update(blend=digest,manifest=digest)
            report.write_text(json.dumps(self.source))
            self.assertEqual(read_saved(report,scene,scene),self.source)
            scene.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                read_saved(report,scene,scene)


if __name__ == "__main__":
    unittest.main()

