"""Track annotated fixed landmarks and fit bounded 3D camera offsets in shot-local frames."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def propagate(gray, seeds, size, radius):
    """Reject failed forward/backward tracks and those that leave the image."""
    out = {}
    dims = np.array(size)
    for start, items in seeds.items():
        for direction in (-1, 1):
            live = items
            points = np.float32([d["reference"] for d in live])
            for step in range(1, radius + 1):
                j = start + direction * step
                if not 0 <= j < len(gray) or not live:
                    break
                a, b = gray[j - direction], gray[j]
                nxt, ok, error = cv2.calcOpticalFlowPyrLK(a, b, points, None, winSize=(23, 23))
                back, good, _ = cv2.calcOpticalFlowPyrLK(b, a, nxt, None, winSize=(23, 23))
                valid = (ok[:, 0] > 0) & (good[:, 0] > 0) & (error[:, 0] < 24)
                valid &= np.linalg.norm(back - points, axis=1) < 1.05
                valid &= ((nxt > 3) & (nxt < dims - 3)).all(axis=1)
                valid &= np.linalg.norm(nxt - points, axis=1) < .12 * min(size)
                points = nxt[valid]
                live = [item for item, keep in zip(live, valid) if keep]
                for item, pt in zip(live, points):
                    key = j, item["point"]
                    if key not in out or out[key]["step"] > step:
                        out[key] = dict(item, frame=j, reference=pt.tolist(), step=step)
    return list(out.values())


def local(point, camera):
    x, y, z, w = camera["orientation"]
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    rotation = np.eye(3) + 2 * (w * cross + cross @ cross)
    return (np.asarray(point) - camera["position"]) @ rotation


def rays(records, cameras, size):
    xyz = np.array([local(d["world"], cameras[d["frame"]]) for d in records])
    coords = np.array([d["reference"] for d in records]) - np.array(size) / 2
    focal = [size[1] / 2 / np.tan(np.radians(cameras[d["frame"]]["fov"]) / 2)
             for d in records]
    return xyz, coords, np.asarray(focal)


def project(pose, xyz, focal):
    # Local rotation vector, focal-length multiplier and camera-local lateral shifts.
    rotated = (xyz - np.r_[pose[4:6], 0.]) @ cv2.Rodrigues(pose[:3])[0]
    depth = -rotated[:, 2]
    xy = rotated[:, :2] * [1, -1]
    screen = xy * (np.exp(pose[3]) * focal / np.maximum(.01, depth))[:, None]
    return screen, depth


def fit(groups, count, fps):
    prior = np.array([.095, .095, .042, .15, .125, .125])
    limits = np.array([.18, .18, .067, .235, .28, .28])
    keys = np.zeros((count, 6))
    confidence = np.zeros(count)
    for f, (xyz, coord, focal) in groups.items():
        p = np.zeros(6)
        for _ in range(6):
            screen, depth = project(p, xyz, focal)
            resid = screen - coord
            weights = (1 + (np.linalg.norm(resid, axis=1) / 35)**2)**(-.35)
            weights *= depth > .3
            weights = np.repeat(weights, 2)
            jac = np.stack([(project(p + perturb, xyz, focal)[0] - screen).ravel()
                            for perturb in np.eye(6) * .00001], axis=1) / .00001
            a = np.vstack((jac * weights[:, None], np.diag(13 / prior)))
            b = np.r_[resid.ravel() * weights, 13 * p / prior]
            p -= np.linalg.lstsq(a, b, rcond=None)[0]
            p = np.clip(p, -limits, limits)
        keys[f] = p
        confidence[f] = min(1, len(xyz) / 3)
    # Confidence-weighted, symmetric smoothing inside this shot only. Fade to
    # the authored camera during unobserved stretches, without a pose reset.
    sigma = max(1.2, fps * .057)
    radius = int(4 * sigma)
    weight = np.exp(-.5 * (np.arange(-radius, radius + 1) / sigma)**2)
    def smooth(values):
        return np.convolve(np.pad(values, radius, mode="edge"), weight, mode="valid")
    denom = smooth(confidence)
    curve = np.column_stack([smooth(confidence * row) for row in keys.T])
    curve /= np.maximum(.035 * sum(weight), denom)[:, None]
    curve *= np.minimum(1, denom[:, None] / (.25 * sum(weight)))
    return np.column_stack([smooth(channel) / weight.sum() for channel in curve.T])


def compare(records, cameras, size, curve):
    before, after = [], []
    for item in records:
        xyz, target, focal = rays([item], cameras, size)
        for values, pose in [(before, np.zeros(6)), (after, curve[item["frame"]])]:
            xy, depth = project(pose, xyz, focal)
            if depth[0] <= 0:
                raise ValueError("Landmark behind the camera")
            values.append(float(np.linalg.norm(xy - target)))
    def stats(v):
        if not v:
            return None
        return dict(n=len(v), median_px=float(np.median(v)), p90_px=float(np.percentile(v, 90)),
                    maximum_px=max(v))
    return {"before": stats(before), "after": stats(after)}


def solve(source, meta, annotations):
    entry, cameras = meta["entry"], meta["meta"]
    n = len(cameras)
    if n != entry["end"] - entry["start"] or any(
            r["index"] != i + entry["start"] for i, r in enumerate(cameras)):
        raise ValueError("Camera samples out of sequence")
    fit_rows, test_rows = {}, []
    reserved = set(annotations["holdout"])
    for item in annotations["samples"]:
        f = item["frame"]
        if not 0 <= f < n or not np.isfinite([*item["world"], *item["reference"]]).all():
            raise ValueError("Invalid anchor")
        if f in reserved:
            test_rows.append(item)
        else:
            fit_rows.setdefault(f, []).append(item)
    if not fit_rows or not test_rows:
        raise ValueError("Need separate fitting and evaluation frames")
    cap = cv2.VideoCapture(str(source))
    try:
        size = [int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)]
        fps = cap.get(cv2.CAP_PROP_FPS)
        if size != annotations["size"] or abs(fps - annotations["fps"]) > .001:
            raise ValueError("Reference camera raster or frame rate mismatch")
        cap.set(cv2.CAP_PROP_POS_FRAMES, entry["start"])
        gray = []
        for _ in range(n):
            ok, image = cap.read()
            if not ok:
                raise ValueError("Missing reference frame")
            gray.append(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    finally:
        cap.release()
    tracks = propagate(gray, fit_rows, size, annotations.get("radius", 14))
    used = 0
    seeded = {(f, item["point"]) for f, rows in fit_rows.items() for item in rows}
    for track in tracks:
        f = track["frame"]
        if f not in reserved and (f, track["point"]) not in seeded:
            fit_rows.setdefault(f, []).append(track)
            used += 1
    groups = {f: rays(rows, cameras, size) for f, rows in fit_rows.items()}
    curve = fit(groups, n, fps)
    if not np.isfinite(curve).all():
        raise ValueError("Invalid offsets")
    report = dict(shot=entry["id"], tracks_used=used, annotated=len(annotations["samples"]),
                  holdout_frames=sorted(reserved), holdout=compare(test_rows, cameras, size, curve),
                  all=compare(annotations["samples"], cameras, size, curve))
    return dict(entry=entry, offsets=curve.round(8).tolist(), report=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "metadata", "marks", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    result = solve(args.source, json.loads(args.metadata.read_text()), json.loads(args.marks.read_text()))
    with args.output.open("x") as output:
        json.dump(result, output, allow_nan=False)
    print(result["report"])
