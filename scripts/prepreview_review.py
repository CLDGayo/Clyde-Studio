"""Verify rendered face probes and the Step 11 review evidence.

Each shot has id, start, end, and light_probes, a list of frame/path/roi
objects. Probe frames cover the start, midpoint, and end. Additional
light_probe_frames name important lighting transitions. Exact, user-approved
face-away samples require rendered frame evidence. A shot-wide approved
face_offscreen_reason may supply an empty light_probes list. ROI
coordinates are normalized x0, y0, x1, y1 measured from the image's bottom
left. They enclose the visible hero face, excluding scenery and hair.

The output directory contains a review_evidence.json object with preview and
contact_sheet paths and shots keyed by exact shot ID. Each shot has samples
keyed by start/mid/end, optional cues required for every review_cue_frames
entry, and checks keyed by CHECKLIST IDs. Each sample or cue has an integer
frame and PNG path. Each check has status "pass", a note, and an array of
evidence paths. The motion check's evidence includes a kreelux.motion_audit
report (scripts/motion_audit.py) for the reviewed .blend with no fail finding
inside the shot's frames. Full-cut review also verifies the climax sheet's pixel tiles
against the decoded cue witnesses. For an explicit partial preview, slates has header and end entries, each
with a PNG path, a positive integer frames hold, and the literal observed
text including the frame range.

The visual checklist records a human inspection. Matching decoded video
frames to sample and slate PNGs verifies their placement, while the reviewer
verifies text legibility and story-specific content.
"""

from array import array
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile

import bpy
import numpy as np


CHECKLIST = (
    "limb_clipping",
    "prop_support",
    "continuity",
    "expressions",
    "camera_clearance",
    "stray_rigs",
    "collective_motion",
    "script_and_setting",
    "light_readability",
    "playback_and_slates",
    "motion",
)
MIN_FACE_LUMINANCE = 0.05
MIN_FACE_PIXELS = 25
ARTIFACT_ERRORS = (KeyError, TypeError, ValueError, OSError, RuntimeError)


def _artifact(root, relative, suffixes=()):
    path = Path(relative)
    if path.is_absolute():
        raise ValueError(f"Expected an output-relative path: {relative}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file() or not resolved.stat().st_size:
        raise ValueError(f"Missing or invalid output artifact: {relative}")
    if suffixes and resolved.suffix.lower() not in suffixes:
        raise ValueError(f"Unexpected artifact type: {relative}")
    return resolved


def _png(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    if min(image.size) < 1 or not image.has_data:
        bpy.data.images.remove(image)
        raise ValueError(f"Unreadable PNG: {path.name}")
    return image


def _linear_component(encoded):
    if encoded <= 0.04045:
        return encoded / 12.92
    return ((encoded + 0.055) / 1.055) ** 2.4


def _face_luminance(image, roi):
    width, height = image.size
    if image.is_float or image.channels not in (3, 4) or image.colorspace_settings.name != "sRGB":
        raise ValueError("Provide a byte-backed sRGB PNG rendered with the intended view transform")
    if not isinstance(roi, list) or len(roi) != 4 or any(type(v) not in (int, float) for v in roi):
        raise ValueError(f"Invalid normalized face ROI: {roi}")
    x0, y0, x1, y1 = roi
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError(f"Face ROI must be ordered and inside the image: {roi}")
    left, right = math.ceil(x0 * width), math.floor(x1 * width)
    bottom, top = math.ceil(y0 * height), math.floor(y1 * height)
    area = (right - left) * (top - bottom)
    if min(right - left, top - bottom) < 3 or area < MIN_FACE_PIXELS:
        raise ValueError("Face ROI must contain at least 25 whole pixels and span 3 pixels on each axis")
    channels = image.channels
    pixels = array("f", [0.0]) * (width * height * channels)
    image.pixels.foreach_get(pixels)
    luminance = []
    for y in range(bottom, top):
        for x in range(left, right):
            index = channels * (y * width + x)
            if channels == 4 and pixels[index + 3] < 0.95:
                continue
            red, green, blue = [_linear_component(value) for value in pixels[index : index + 3]]
            luminance.append(0.2126 * red + 0.7152 * green + 0.0722 * blue)
    if len(luminance) < MIN_FACE_PIXELS or len(luminance) / area < 0.95:
        raise ValueError("Face ROI must contain at least 25 opaque samples and be at least 95% opaque")
    return median(luminance)


def _sample_frames(shot):
    start, end = shot["start"], shot["end"]
    return {"start": start, "mid": (start + end) // 2, "end": end}


def _frames_by_path(rows, artifact):
    frames = {}
    paths = {}
    for row in rows:
        frame = row["frame"]
        if type(frame) is not int:
            raise ValueError(f"Invalid evidence frame number: {frame}")
        path = artifact(row["path"], (".png",))
        if (frame in frames and frames[frame] != path) or (path in paths and paths[path] != frame):
            raise ValueError("A sample image must correspond to one frame")
        frames[frame] = path
        paths[path] = frame
    return frames



def _face_away_samples(shot, expected, artifact):
    """Read the approved frames with a rendered view of the offscreen face beat."""
    samples = shot.get("approved_face_away_samples", [])
    if not isinstance(samples, list):
        raise ValueError("Face-away samples must be a list of approved frames")
    approved = {}
    for sample in samples:
        frame = sample["frame"]
        if (type(frame) is not int or frame not in expected or frame in approved
                or sample.get("approved_by") != "user" or not isinstance(sample.get("reason"), str)
                or not sample["reason"].strip()):
            raise ValueError("Each face-away sample needs a distinct required frame and explicit user approval")
        path = artifact(sample["path"], (".png",))
        if path in approved.values():
            raise ValueError("A rendered face-away image must correspond to exactly one frame")
        with path.open("rb") as stream:
            if stream.read(8) != bytes.fromhex("89504e470d0a1a0a"):
                raise ValueError("A face-away witness must be a PNG, regardless of the filename")
        image = _png(path)
        bpy.data.images.remove(image)
        approved[frame] = path
    return approved

def _audit_light(manifest, artifact, fail, *, diagnostic_only=False):
    face_away_paths = set()
    visible_face_paths = set()
    for shot in manifest["shots"]:
        shot_id = shot["id"]
        try:
            probes = shot["light_probes"]
            offscreen = shot.get("face_offscreen_reason")
            if offscreen:
                if (not isinstance(offscreen, str) or not offscreen.strip() or probes
                        or shot.get("approved_face_away_samples")):
                    raise ValueError("An approved offscreen-face reason requires an empty probe list")
                continue
            expected = set(_sample_frames(shot).values()) | set(shot.get("light_probe_frames", []))
            if any(not shot["start"] <= frame <= shot["end"] for frame in expected):
                raise ValueError("Face probe lies outside its shot range")
            approved_face_away = _face_away_samples(shot, expected, artifact)
            paths = set(approved_face_away.values())
            if not paths.isdisjoint(face_away_paths | visible_face_paths):
                raise ValueError("A face-away witness cannot be reused by another frame or shot")
            face_away_paths.update(paths)
            expected -= approved_face_away.keys()
            if not expected:
                raise ValueError("Use an approved shot-wide reason when no required frame has a visible face")
            if diagnostic_only:
                frames, used_paths, available = {}, set(face_away_paths), []
                for probe in probes:
                    try:
                        row = _frames_by_path([probe], artifact)
                        frame = probe["frame"]
                        if (not shot["start"] <= frame <= shot["end"]
                                or frame in frames or frame in approved_face_away or row[frame] in used_paths):
                            raise ValueError("Face probe frame or image is duplicated or out of range")
                        frames.update(row)
                        used_paths.add(row[frame])
                        available.append(probe)
                    except ARTIFACT_ERRORS as error:
                        fail("FACE_PROBE_EVIDENCE", f"{shot_id}: {error}")
                if expected - frames.keys():
                    fail("FACE_PROBE_EVIDENCE", f"{shot_id}: missing face probes {sorted(expected - frames.keys())}")
                probes = available
            else:
                frames = _frames_by_path(probes, artifact)
                if (set(frames) != expected or len(frames) != len(probes)
                        or not set(frames.values()).isdisjoint(face_away_paths)):
                    raise ValueError(f"Expected one face probe for each frame {sorted(expected)}")
            visible_face_paths.update(frames.values())
        except ARTIFACT_ERRORS as error:
            fail("FACE_PROBE_EVIDENCE", f"{shot_id}: {error}")
            continue
        for probe in probes:
            frame = probe["frame"]
            try:
                image = _png(frames[frame])
                try:
                    measured = _face_luminance(image, probe["roi"])
                finally:
                    bpy.data.images.remove(image)
                if measured < MIN_FACE_LUMINANCE:
                    fail(
                        "FACE_LUMINANCE",
                        f"{shot_id} frame {frame}: median display-linear luma "
                        f"{measured:.3f} < {MIN_FACE_LUMINANCE:.3f}: {probe['path']}",
                    )
            except ARTIFACT_ERRORS as error:
                fail("FACE_PROBE_EVIDENCE", f"{shot_id} frame {frame}: {error}")


def _probe_preview(path, approved_fps):
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_streams", "-show_packets",
            "-show_entries",
            "stream=index,codec_type,width,height,avg_frame_rate,r_frame_rate,time_base:packet=stream_index,pts",
            "-of", "json", str(path),
        ],
        check=True, capture_output=True, timeout=60,
    )
    media = json.loads(probe.stdout)
    video = next((stream for stream in media["streams"] if stream["codec_type"] == "video"), None)
    audio = next((stream for stream in media["streams"] if stream["codec_type"] == "audio"), None)
    if not video or not audio or not any(packet["stream_index"] == audio["index"] for packet in media["packets"]):
        raise ValueError("Review preview must contain video and audio")
    for field in ("avg_frame_rate", "r_frame_rate"):
        rate = Fraction(video[field])
        if not math.isclose(float(rate), approved_fps, abs_tol=1e-6, rel_tol=0.0):
            raise ValueError(f"Preview {field} {rate} does not match approved FPS {approved_fps}")
    time_base = Fraction(video["time_base"])
    pts = sorted(int(packet["pts"]) for packet in media["packets"] if packet["stream_index"] == video["index"])
    size = (int(video["width"]), int(video["height"]))
    if min(size) < 1 or not pts or time_base <= 0:
        raise ValueError("Preview has no valid video frames")
    first = pts[0]
    if len(set(pts)) != len(pts) or any(
        abs(float((timestamp - first) * time_base) - index / approved_fps) > float(time_base) + 1e-6
        for index, timestamp in enumerate(pts)
    ):
        raise ValueError("Preview presentation timestamps do not follow the approved constant frame rate")
    return len(pts), size


def _slate_witnesses(manifest, evidence, artifact, *, partial_preview):
    start, end = manifest["range_start"], manifest["range_end"]
    if not partial_preview:
        if evidence.get("slates"):
            raise ValueError("Slate frames require an explicit --partial-preview review")
        return []
    if (start, end) == (manifest["full_start"], manifest["full_end"]):
        raise ValueError("Slate frames are supported only for an approved excerpt")
    witnesses = []
    for role in ("header", "end"):
        entry = evidence["slates"][role]
        text = entry["text"].strip()
        label = "preview" if role == "header" else "end"
        frame_tokens = re.findall(r"\d+", text)
        if not re.search(rf"\b{label}\b", text, re.IGNORECASE) or not all(
            str(number) in frame_tokens for number in (start, end)
        ):
            raise ValueError(f"{role} slate text must identify the {label} and both frame numbers")
        count = entry["frames"]
        if type(count) is not int or count <= 0:
            raise ValueError(f"{role} slate frames must be a positive integer")
        witnesses.append((count, artifact(entry["path"], (".png",))))
    return witnesses


def _witness_pixels(path, size):
    image = _png(path)
    try:
        if tuple(image.size) != size:
            raise ValueError(f"Evidence dimensions do not match the preview: {path.name}")
        if image.is_float or image.channels not in (3, 4) or image.colorspace_settings.name != "sRGB":
            raise ValueError(f"Expected an sRGB PNG frame witness: {path.name}")
        width, height = size
        pixels = np.empty((height, width, image.channels), dtype=np.float32)
        image.pixels.foreach_get(pixels.ravel())
        return (pixels[::-1, :, :3] * 255.0).reshape(-1)
    finally:
        bpy.data.images.remove(image)


def _compare_preview_frames(preview, size, samples, slate_paths):
    """Decode selected frame indices in one pass and keep the raw output on disk."""
    if not samples:
        raise ValueError("Review must include at least one preview sample")
    indices = sorted(samples)
    selection = "+".join(f"eq(n\\,{index})" for index in indices)
    byte_count = size[0] * size[1] * 3
    slate_pixels = {}
    with tempfile.TemporaryFile() as decoded:
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(preview), "-map", "0:v:0",
                "-vf", f"select={selection}", "-fps_mode", "passthrough",
                "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
            ],
            check=True, stdout=decoded, stderr=subprocess.PIPE, timeout=120,
        )
        decoded.seek(0)
        for index in indices:
            path = samples[index]
            actual = decoded.read(byte_count)
            if len(actual) != byte_count:
                raise ValueError(f"Missing decoded preview frame {index + 1}: {path.name}")
            if path in slate_paths:
                if path not in slate_pixels:
                    expected = _witness_pixels(path, size)
                    if float(np.ptp(expected)) < 64:
                        raise ValueError(f"Slate witness has insufficient contrast: {path.name}")
                    slate_pixels[path] = expected
                expected = slate_pixels[path]
            else:
                expected = _witness_pixels(path, size)
            difference = (np.frombuffer(actual, dtype=np.uint8) - expected) / 255.0
            rmse = float(np.sqrt(np.mean(difference * difference)))
            if rmse > 0.04:
                raise ValueError(f"Decoded preview frame {index + 1} does not match {path.name} (RGB RMSE {rmse:.3f})")
        if decoded.read(1):
            raise ValueError("Decoded preview evidence contains extra samples")


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _check_motion_report(path, shot, blend, digests):
    """Validate a kreelux.motion_audit v1 report and reject fail findings in this shot."""
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report, dict) or report.get("tool") != "kreelux.motion_audit" or report.get("version") != 1:
        raise ValueError(f"{path.name} is not a kreelux.motion_audit version 1 report")
    first, last = report["range"]
    summary, findings = report["summary"], report["findings"]
    if (not isinstance(report["blend"], str) or not isinstance(report["blend_sha256"], (str, type(None)))
            or not isinstance(report["scene"], str) or not _number(report["fps"]) or report["fps"] <= 0
            or type(first) is not int or type(last) is not int or type(report["step"]) is not int
            or not isinstance(report["thresholds"], dict) or not isinstance(report["shots"], list)
            or not isinstance(findings, list) or report["status"] not in ("pass", "fail")
            or type(summary["fail"]) is not int or type(summary["warn"]) is not int
            or not isinstance(summary["by_code"], dict)):
        raise ValueError(f"{path.name} does not match the motion report schema")
    for row in findings:
        if (not isinstance(row["code"], str) or row["severity"] not in ("fail", "warn") or type(row["frame"]) is not int
                or not isinstance(row["object"], str) or not _number(row["value"]) or not _number(row["limit"])
                or not isinstance(row["unit"], str) or type(row["on_screen"]) is not bool
                or not isinstance(row["detail"], str)
                or not all(row[key] is None or isinstance(row[key], str) for key in ("shot", "bone"))):
            raise ValueError(f"{path.name} has a malformed finding")
    failing = sorted({row["frame"] for row in findings if row["severity"] == "fail"})
    if failing and report["status"] != "fail":
        raise ValueError(f"{path.name} status disagrees with its findings")
    if Path(report["blend"]).resolve() != blend or report["scene"] != shot["scene"]:
        raise ValueError(f"{path.name} audits another .blend or scene")
    # Review always runs on a saved .blend, so the report must bind to this exact revision.
    if blend not in digests:
        with blend.open("rb") as stream:
            digests[blend] = hashlib.file_digest(stream, "sha256").hexdigest()
    if report["blend_sha256"] != digests[blend]:
        raise ValueError(f"{path.name} audits an earlier or unsaved revision of the .blend")
    if report["step"] != 1 or not first <= shot["start"] <= shot["end"] <= last:
        raise ValueError(f"{path.name} must audit every frame {shot['start']}-{shot['end']} (step 1)")
    inside = [frame for frame in failing if shot["start"] <= frame <= shot["end"]]
    if inside:
        raise ValueError(f"Motion audit fails at frames {inside}")


def _audit_shot_review(shot, review, artifact, digests):
    samples = review["samples"]
    expected = _sample_frames(shot)
    if set(samples) != set(expected) or any(samples[name]["frame"] != frame for name, frame in expected.items()):
        raise ValueError("Start, middle, and end samples must match the exact shot frames")
    cues = review.get("cues", [])
    frames = _frames_by_path([*samples.values(), *cues], artifact)
    if {row["frame"] for row in cues} != set(shot.get("review_cue_frames", [])):
        raise ValueError("Critical cue samples must match the shot plan")
    if any(not shot["start"] <= frame <= shot["end"] for frame in frames):
        raise ValueError("Review evidence contains a frame outside the shot range")
    checks = review["checks"]
    if set(checks) != set(CHECKLIST):
        raise ValueError(f"Expected all {len(CHECKLIST)} checklist IDs. Missing {sorted(set(CHECKLIST) - set(checks))}")
    for name in CHECKLIST:
        entry = checks[name]
        artifacts = entry["evidence"]
        if entry["status"] != "pass" or not entry["note"].strip() or not isinstance(artifacts, list) or not artifacts:
            raise ValueError(f"Checklist item is unresolved or lacks an inspection note and evidence: {name}")
        paths = [artifact(path) for path in artifacts]
        if name == "motion":
            reports = [path for path in paths if path.suffix.lower() == ".json"]
            if not reports:
                raise ValueError("The motion check needs a motion_audit report JSON as evidence")
            for path in reports:
                _check_motion_report(path, shot, Path(bpy.data.filepath).resolve(), digests)
    return frames


def _verify_climax(manifest, evidence, artifact, size):
    climax = evidence["climax"]
    if climax["hero_faces_readable"] is not True or climax["no_workprint"] is not True:
        raise ValueError("Review every climax frame for readable hero faces and zero workprint overlays")
    shots = {shot["id"]: shot for shot in manifest["shots"]}
    samples = climax["samples"]
    if not samples:
        raise ValueError("Climax contact sheet must identify its aligned payoff cues")
    sheet_path = artifact(climax["contact_sheet"], (".png",))
    image = _png(sheet_path)
    sheet_size = tuple(image.size)
    bpy.data.images.remove(image)
    sheet_width, sheet_height = sheet_size
    sheet = _witness_pixels(sheet_path, sheet_size).reshape(sheet_height, sheet_width, 3)
    width, height = size
    used = set()
    tiles = []
    for sample in samples:
        shot = shots[sample["shot"]]
        frame = sample["frame"]
        witnesses = {row["frame"]: row["path"] for row in evidence["shots"][shot["id"]]["cues"]}
        if (type(frame) is not int or frame not in shot["review_cue_frames"] or frame not in witnesses
                or not sample["payoff_verb"].strip() or (shot["id"], frame) in used):
            raise ValueError(f"{shot['id']} f{frame} needs a distinct decoded cue sample and payoff verb")
        left, top = sample["tile"]
        if (type(left) is not int or type(top) is not int or not 0 <= left <= sheet_width - width
                or not 0 <= top <= sheet_height - height
                or any(abs(left - x) < width and abs(top - y) < height for x, y in tiles)):
            raise ValueError(f"{shot['id']} f{frame} needs a distinct full-size tile inside the climax sheet")
        expected = _witness_pixels(artifact(witnesses[frame], (".png",)), size).reshape(height, width, 3)
        actual = sheet[top:top + height, left:left + width]
        if not np.allclose(actual, expected, atol=1.0, rtol=0):
            raise ValueError(f"{shot['id']} f{frame} does not match its climax contact sheet tile")
        tiles.append((left, top))
        used.add((shot["id"], frame))


def _audit_review_evidence(manifest, artifact, fail, *, partial_preview):
    try:
        evidence = json.loads(artifact("review_evidence.json").read_text(encoding="utf-8"))
        preview = artifact(evidence["preview"], (".mp4",))
        contact_sheet = _png(artifact(evidence["contact_sheet"], (".png",)))
        bpy.data.images.remove(contact_sheet)
        frame_count, size = _probe_preview(preview, manifest["fps"])
        if "delivery" in manifest:
            from delivery_format import verify_format
            verify_format("manifest", manifest)
            if size != tuple(d // 4 for d in manifest["resolution"]):
                raise ValueError("Review movie must match the selected quarter-resolution delivery raster")
        slates = _slate_witnesses(manifest, evidence, artifact, partial_preview=partial_preview)
        range_start = manifest["range_start"]
        source_count = manifest["range_end"] - range_start + 1
        expected_count = source_count + sum(count for count, _ in slates)
        if frame_count != expected_count:
            raise ValueError(f"Preview contains {frame_count} frames; approved range and slates require {expected_count}")
        shots = evidence["shots"]
        if set(shots) != {shot["id"] for shot in manifest["shots"]}:
            raise ValueError("Review evidence must cover the approved shot list exactly")
        if (manifest["range_start"], manifest["range_end"]) == (manifest["full_start"], manifest["full_end"]):
            _verify_climax(manifest, evidence, artifact, size)
    except (*ARTIFACT_ERRORS, AttributeError, ArithmeticError, subprocess.SubprocessError) as error:
        fail("REVIEW_ARTIFACT", str(error))
        return
    samples = {}
    digests = {}
    header_length = 0
    if slates:
        (header_length, header), (end_length, end) = slates
        samples.update((index, header) for index in range(header_length))
        samples.update((index, end) for index in range(frame_count - end_length, frame_count))
    for shot in manifest["shots"]:
        try:
            frames = _audit_shot_review(shot, shots[shot["id"]], artifact, digests)
            samples.update((frame - range_start + header_length, path) for frame, path in frames.items())
        except (*ARTIFACT_ERRORS, AttributeError) as error:
            fail("REVIEW_CHECKLIST", f"{shot['id']}: {error}")
    try:
        _compare_preview_frames(preview, size, samples, {path for _, path in slates})
    except (*ARTIFACT_ERRORS, subprocess.SubprocessError) as error:
        fail("REVIEW_ARTIFACT", str(error))


def audit_review(manifest, output_dir, stage, fail, *, diagnostic_only=False, partial_preview=False):
    """Record failed gates and return the resolved evidence files checked."""
    root = Path(output_dir).resolve()
    checked_artifacts = set()

    def artifact(relative, suffixes=()):
        path = _artifact(root, relative, suffixes)
        checked_artifacts.add(path)
        return path

    if stage == "prepreview":
        _audit_light(manifest, artifact, fail, diagnostic_only=diagnostic_only)
    elif stage == "review":
        _audit_review_evidence(manifest, artifact, fail, partial_preview=partial_preview)
    else:
        fail("REVIEW_STAGE", f"Unknown diagnostic stage: {stage}")
    return checked_artifacts
