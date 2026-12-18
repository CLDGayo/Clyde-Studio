"""Compare scoped saved-scene findings without changing an audit or its verdict."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json


def _runs(frames):
    result = []
    for frame in sorted(frames):
        if result and result[-1][1] + 1 == frame:
            result[-1][1] = frame
        else:
            result.append([frame, frame])
    return result


def _scoped(runs, start, end):
    return {f for a, b in runs for f in range(max(start, a), min(end, b) + 1)}


def read_saved(report_path, blend, manifest):
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    if report.get("saved_snapshot") is not True or report.get("stage") != "prepreview":
        raise ValueError("Expected a saved prepreview report")
    for key, path in (("blend", blend), ("manifest", manifest)):
        if report["inputs"][key] != sha256(Path(path).read_bytes()).hexdigest():
            raise ValueError(f"Stale {key} in {report_path}")
    return report


def _by_issue(report, shot, start, end):
    coverage = report["audited_shots"][shot]["frame_runs"]
    if len(_scoped(coverage, start, end)) != end - start + 1:
        raise ValueError(f"Missing frames in {shot}")
    issues = defaultdict(set)
    for row in report["failures"]:
        if not row.get("shot") or not row.get("frame_runs"):
            raise ValueError("Resolve unscoped findings before comparing intervals")
        if row["shot"] != shot:
            continue
        hit = _scoped(row["frame_runs"], start, end)
        if not hit:
            continue
        objects = tuple(row["objects"])
        if row["code"] == "PENETRATION":
            objects = tuple(sorted(objects))
        # Framing coordinates change with every frame. Keep the actual feature
        # and camera as the identity. A missing object list needs the detail.
        detail = "" if row["code"] == "FACE_FRAMING" and objects else row["detail"]
        issues[row["code"], objects, detail].update(hit)
    return issues


def compare(before, after, shot, start, end):
    """Return inclusive frame differences, not a certificate or waiver."""
    if start < 1 or end < start:
        raise ValueError("Invalid comparison interval")
    for key in ("script", "words", "narration", "blueprint_approval"):
        if before["inputs"][key] != after["inputs"][key]:
            raise ValueError(f"Changed locked input: {key}")
    old = _by_issue(before, shot, start, end)
    new = _by_issue(after, shot, start, end)
    items = []
    for key in sorted(old.keys() | new.keys()):
        code, objects, detail = key
        a, b = old.get(key, set()), new.get(key, set())
        items.append(dict(code=code, objects=list(objects), detail=detail,
                          no_longer_reported=_runs(a - b), persistent=_runs(a & b),
                          newly_reported=_runs(b - a)))
    return dict(shot=shot, frame_range=[start, end], diagnostic_only=True,
                before=before["inputs"]["blend"], after=after["inputs"]["blend"],
                before_status=before["status"], after_status=after["status"], issues=items)

