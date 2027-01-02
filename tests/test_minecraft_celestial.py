"""Run with Python 3 and with Blender 5.2 in background factory mode."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import minecraft_look as look

try:
    import bpy
except ImportError:
    bpy = None


class CelestialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v2 = look.verify("v2")
        cls.v3 = look.verify()
        cls.old = json.loads(json.dumps(cls.v3))
        cls.old["environment"].pop("celestial")

    def test_verified_texture_pixels(self):
        sky = self.v3["environment"]["celestial"]
        self.assertEqual(sky["revision"], 1)
        expected = {
            "sun": (128, "f395c550625466ce0ce664d0d817b7fb12524f7a35030fe3c99934cc7292a84b"),
            "moon": (64, "cbf7ee121cc341d1541b6e37b3eba5f9d0ab17e6396c6fbad45e676cce6d969b"),
        }
        for key, (height, checksum) in expected.items():
            data = base64.b64decode(sky[key], validate=True)
            self.assertEqual(len(data), 128 * height * 4)
            self.assertEqual(hashlib.sha256(data).hexdigest(), checksum)

    def test_prior_profiles_and_tamper_detection(self):
        self.assertNotIn("environment", self.v2)
        for profile in (self.v2, self.old, self.v3):
            look._check_settings(json.loads(json.dumps(profile)))
            with self.assertRaises(ValueError):
                look._check_settings(dict(profile, tilePixels=16))
        with self.assertRaises(ValueError):
            look._check_settings(self.old, allow_legacy=False)
        for key in ("sun", "moon", "revision"):
            copy = json.loads(json.dumps(self.v3))
            copy["environment"]["celestial"][key] = None
            with self.assertRaises(ValueError):
                look._check_settings(copy)

    def test_lens_rejects_incompatible_requests_before_scene_changes(self):
        for profile, options in ((self.v2, {}), (self.old, {}), (self.v3, {"bloom": False}),
                                 (self.v3, {"biome": "lush_caves"})):
            with self.assertRaises(ValueError):
                look.finish(None, profile, sky_lens=True, **options)

    @unittest.skipIf(bpy is None, "Run in Blender for native compositor tests")
    def test_native_lens_is_opt_in_and_preserves_existing_nodes(self):
        for profile, lens in ((self.v2, False), (self.old, False), (self.v3, False), (self.v3, True)):
            scene = bpy.data.scenes.new("Kreelux lens test")
            tree = None
            try:
                report = look.finish(scene, profile, sky_lens=lens)
                tree = scene.compositing_node_group
                self.assertTrue(report["bloom_added"])
                self.assertEqual(report["sky_lens_added"], lens)
                output = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT")
                last = output.inputs["Image"].links[0].from_node
                if lens:
                    self.assertEqual(last.inputs["Type"].default_value, "Ghosts")
                    self.assertLess(last.inputs["Strength"].default_value, .1)
                    last = last.inputs["Image"].links[0].from_node
                self.assertEqual(last.inputs["Type"].default_value, "Fog Glow")
                before = (len(tree.nodes), len(tree.links))
                retry = look.finish(scene, self.v3, sky_lens=True)
                self.assertFalse(retry["sky_lens_added"])
                self.assertEqual(scene.compositing_node_group, tree)
                self.assertEqual((len(tree.nodes), len(tree.links)), before)
            finally:
                bpy.data.scenes.remove(scene)
                if tree is not None:
                    bpy.data.node_groups.remove(tree)


if __name__ == "__main__":
    run = unittest.main(argv=[__file__], exit=False)
    if not run.result.wasSuccessful():
        raise SystemExit(1)
