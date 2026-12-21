"""Validate measured Step 12 outcomes and join Graphify reviews by stable mistake code."""

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import re


SEVERITY = ("unknown", "minor", "major", "blocker")
WORKFLOW_STEPS = 15
LEGACY_STEPS = 13


def skill_version():
    """Fingerprint the actual workflow at the start of production, before Step 12 edits."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for pattern in ("SKILL.md", "references/*.md", "scripts/*.py", "scripts/*.mjs", "scripts/delivery_formats.json"):
        for path in sorted(root.glob(pattern)):
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return "kreelux-" + digest.hexdigest()[:16]


def _text(row, field):
    if not isinstance(row.get(field), str) or not row[field].strip():
        raise ValueError(f"Missing performance field {field}")


def _count(row, field):
    value = row[field]
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"{field} must be a nonnegative integer or null")


def timestamp(value):
    if value is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    pattern = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3}(?:\d{3})?)?(?:Z|[+-]\d{2}:\d{2})"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Use YYYY-MM-DDTHH:MM:SS with Z or a UTC offset like +09:00 for completed_at")
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return date.astimezone(timezone.utc)


def validate_mistakes(rows, *, export=False, workflow_steps=WORKFLOW_STEPS):
    if type(workflow_steps) is not int or workflow_steps not in (LEGACY_STEPS, WORKFLOW_STEPS):
        raise ValueError("Unknown workflow_steps in production review")
    if not isinstance(rows, list):
        raise ValueError("Use a list of mistakes")
    codes = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each mistake must be an object")
        for field in ("code", "cause", "prevention", "evidence"):
            _text(row, field)
        code = row["code"]
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", code) or code in codes:
            raise ValueError(f"Use one uppercase entry per distinct mistake code: {code}")
        codes.add(code)
        if row.get("severity") not in SEVERITY:
            raise ValueError(f"Invalid severity for {code}")
        if not {"introduced_step", "detected_step", "repair_attempts"} <= row.keys():
            raise ValueError(f"Supply step numbers and repair_attempts for {code}, using null when unknown")
        _count(row, "repair_attempts")
        start, found = row["introduced_step"], row["detected_step"]
        if any(v is not None and (type(v) is not int or not 1 <= v <= workflow_steps) for v in (start, found)):
            raise ValueError(f"Invalid step for {code}")
        if start and found and start > found:
            raise ValueError(f"Detection precedes introduction for {code}")
        if export and found != 13 and not (workflow_steps == LEGACY_STEPS and found == 11):
            raise ValueError("Post-export observations require detected_step 13")


def validate_performance(row, *, historical=False, workflow_steps=WORKFLOW_STEPS):
    if not isinstance(row, dict) or row.get("coverage") not in ("partial", "complete"):
        raise ValueError("Set performance coverage to partial or complete")
    complete = row["coverage"] == "complete"
    if historical and complete:
        raise ValueError("Historical notes have partial coverage")
    fields = {"completed_at", "skill_version", "comparison_group", "first_pass", "repair_attempts",
              "major_story_defects", "production_seconds", "tokens", "mistakes"}
    if fields - row.keys():
        raise ValueError(f"Missing performance fields {sorted(fields - row.keys())}. Use null for unmeasured values.")
    _text(row, "evidence")
    for field in ("comparison_group", "skill_version", "completed_at"):
        if complete or row[field] is not None:
            _text(row, field)
    timestamp(row["completed_at"])
    for field in ("major_story_defects", "repair_attempts", "tokens"):
        _count(row, field)
    if row["first_pass"] is not None and type(row["first_pass"]) is not bool:
        raise ValueError("first_pass must be true, false or null")
    if row["first_pass"] and row["major_story_defects"]:
        raise ValueError("A first-pass success cannot include major Step 9 story defects")
    seconds = row["production_seconds"]
    if seconds is not None and (type(seconds) not in (int, float) or seconds <= 0 or
                                (type(seconds) is float and not math.isfinite(seconds))):
        raise ValueError("Use measured positive production_seconds or null")
    validate_mistakes(row["mistakes"], workflow_steps=workflow_steps)
    cutoff = 9 if workflow_steps == LEGACY_STEPS else 11
    if complete and any((m[key] or 0) > cutoff for m in row["mistakes"]
                        for key in ("introduced_step", "detected_step")):
        raise ValueError(f"Keep later findings separate from the Step {cutoff} comparison")


def add_mistakes(nodes, edges):
    """Use one snapshot per title for trends. Keep confirmed incidents from all takes."""
    titles = defaultdict(list)
    for node in nodes:
        if "performance" in node:
            titles[node["project"]].append(node)
    incidents = defaultdict(list)
    for reviews in titles.values():
        latest = max(reviews, key=lambda n: (n["kind"] == "review", timestamp(n["performance"]["completed_at"]),
                                             n["source_file"]))
        for node in reviews:
            node["counted"] = node is latest
            by_code = {}
            for field, rows in (("performance", node["performance"]["mistakes"]),
                                ("post_export", node.get("post_export", []))):
                for i, row in enumerate(rows):
                    code = row["code"]
                    if code not in by_code or SEVERITY.index(row["severity"]) > SEVERITY.index(by_code[code][0]["severity"]):
                        loc = f"performance.mistakes[{i}]" if field == "performance" else f"post_export[{i}]"
                        by_code[code] = row, node.get(field + "_source", node["source_file"]), loc
            for code, (row, source, loc) in by_code.items():
                incidents[code].append((node, row, source, loc))

    for code, instances in sorted(incidents.items()):
        # The strongest observation for each title represents that title on the graph.
        current = {}
        for item in sorted(instances, key=lambda x: (SEVERITY.index(x[1]["severity"]), x[0]["counted"])):
            current[item[0]["project"]] = item
        _, issue, file, loc = max(current.values(), key=lambda item: SEVERITY.index(item[1]["severity"]))
        key = "mistake_" + code.lower()
        noun = "video" if len(current) == 1 else "videos"
        label = f"{code} ({len(current)} {noun}) — {issue['prevention']}"
        nodes.append(dict(id=key, label=label, kind="mistake", code=code, affected_videos=len(current),
                          severity=issue["severity"], file_type="document", source_file=file, source_location=loc))
        for review, row, source, location in instances:
            edges.append(dict(source=review["id"], target=key, relation="observed", confidence="EXTRACTED",
                              confidence_score=1.0, source_file=source, source_location=location,
                              severity=row["severity"], counted=current[review["project"]][0] is review))


if __name__ == "__main__":
    print(skill_version())
