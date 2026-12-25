# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""Run Kreelux's caption-over-face check for actors with ink faces.

    uv run check_captions.py take.json review/rough-cut.mp4.captions.json ink-proof.json

take.json stays as it is, with no `faces`. Every ACTOR_head in the proof must be in the take's `controls`.
The proof says where each actor's eyes and mouth really are, so hair and hats do not count as face.
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.home() / ".codex/skills/kreelux/scripts"))
import caption_faces  # noqa: E402

caption_faces.COVER = 0.08  # one line across the eyes is a small part of the face in a tight close-up


def quads(proof: dict) -> dict[str, np.ndarray]:
    """Eyebrow-to-mouth box of each actor in the head's own space, averaged over the proof's frames."""
    found = {}
    for actor in {name.split("_ink_")[0] for name in proof}:
        parts = [proof[f"{actor}_ink_{ink}"] for ink in ("brows", "eyes", "lips")]
        boxes = []
        for frame in parts[0]:
            points = np.concatenate([np.array(p[frame]).reshape(-1, 3) for p in parts])
            boxes.append((points.min(0), points.max(0)))
        (x0, y0, _), (x1, y1, z) = np.mean([b[0] for b in boxes], 0), np.mean([b[1] for b in boxes], 0)
        found[f"{actor}_head"] = np.array([(x0, y0, z, 1), (x1, y0, z, 1), (x1, y1, z, 1), (x0, y1, z, 1)])
    return found


def check(take_path: Path, captions: Path, proof: dict) -> list:
    raw = take_path.read_bytes()
    take, faces = json.loads(raw), quads(proof)
    glb = take_path.parent / take["glb"]
    if take.get("faces") or not faces or set(faces) - set(take["controls"]):
        raise SystemExit(f"List {sorted(faces)} in take.controls, and leave faces out of the take")
    first, rows = (take_path.parent / "world.ndjson").read_text(encoding="utf-8").split("\n", 1)
    record, sha = json.loads(first), lambda b: hashlib.sha256(b).hexdigest()
    if (record["take_sha256"], record["glb_sha256"]) != (sha(raw), sha(glb.read_bytes())):
        raise SystemExit("world.ndjson was recorded from another version of this take")
    caption_faces.face_quads = lambda _glb, names: {n: faces[n] for n in names}
    with tempfile.TemporaryDirectory() as tmp:  # the same take and motion, with the heads listed as faces
        copy = Path(tmp) / "take.json"
        copy.write_text(json.dumps({**take, "glb": "motion.glb", "faces": [[h] for h in sorted(faces)]}), encoding="utf-8")
        (Path(tmp) / "motion.glb").symlink_to(glb.resolve())
        (Path(tmp) / "world.ndjson").write_text(json.dumps({**record, "take_sha256": sha(copy.read_bytes())}) + "\n" + rows, encoding="utf-8")
        return caption_faces.check(copy, captions)


if __name__ == "__main__":
    take_file, caption_file, proof_file = (Path(p).resolve() for p in sys.argv[1:4])
    found = check(take_file, caption_file, json.loads(proof_file.read_text(encoding="utf-8")))
    for r in found:
        print(f"{r.shot} {r.face}: frames {r.first}-{r.last}, worst {r.worst}, covers {r.cover:.0%}: {' '.join(r.words)}")
    print(f"{len(found)} places to look at")
