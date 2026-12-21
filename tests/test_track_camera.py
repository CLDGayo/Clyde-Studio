"""Deterministic optical-flow and 3D fit checks with no film inputs."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from track_camera import fit, project, propagate


class TrackingTests(unittest.TestCase):
    def test_flow(self):
        frames = []
        for i in range(10):
            frame = np.zeros((120, 140), np.uint8)
            cv2.rectangle(frame, (40+i, 50), (90+i, 85), 230, -1)
            frames.append(frame)
        seed = {"point": "roof", "reference": [44, 50]}
        tracks = propagate(frames, {4: [seed]}, [140, 120], 6)
        self.assertEqual(len(tracks), 9)
        for t in tracks:
            self.assertAlmostEqual(t["reference"][0], 40+t["frame"], delta=.25)

    def test_hold_and_recovery(self):
        xyz = np.array([[-2., 1., -6.], [2., 1., -7.], [1., -2., -5.], [-3., -2., -9.]])
        focal = np.full(4, 500)
        seen, _ = project(np.array([.04, -.05, .01, .07, 0., 0.]), xyz, focal)
        trajectory = fit({i: (xyz, seen, focal) for i in range(16)}, 60, 60)
        start, _ = project(np.zeros(6), xyz, focal)
        new, _ = project(trajectory[5], xyz, focal)
        self.assertLess(np.linalg.norm(new-seen), np.linalg.norm(start-seen)*.2)
        self.assertTrue(np.allclose(trajectory[-1], 0))


if __name__ == "__main__":
    unittest.main()
