"""Run in plain Python: a GLB mesh with points but no triangle is refused by name before Blender opens it."""
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from three_workprint import need_triangles  # noqa: E402


def packed(path, indices):
    data = json.dumps({"asset": {"version": "2.0"}, "nodes": [{"name": "FUR_SCRAP", "mesh": 0}],
                       "accessors": [{"count": 9}, {"count": indices}],
                       "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}]}).encode()
    data += b" " * (-len(data) % 4)
    path.write_bytes(b"glTF" + struct.pack("<III", 2, 20 + len(data), len(data)) + b"JSON" + data)
    return path


with TemporaryDirectory() as temp:
    need_triangles(packed(Path(temp) / "good.glb", 3))
    try:
        need_triangles(packed(Path(temp) / "bad.glb", 0))
    except ValueError as error:
        assert "FUR_SCRAP" in str(error)
    else:
        raise AssertionError("an empty mesh was accepted")
print("PASS empty GLB meshes are refused by name")
