"""Record, verify or preserve Step 12 findings outside the editable video project."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from finish_gate import check as check_finish
from review_metrics import LEGACY_STEPS, WORKFLOW_STEPS, validate_mistakes, validate_performance


RECORD = "production_review.json"
FINISH = "finish_review.json"  # a Three.js cut: finish_gate.py judges it instead of the strict report pair
LIBRARY = Path.home() / "Documents" / "ChatGPT" / "Kreelux Records"
GRAPH_PENDING = LIBRARY / "graphify-out" / ".reviews_pending"


def _validate_notes(notes):
    def require_text(row, fields):
        for field in fields:
            if not isinstance(row, dict) or not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Step 12 needs a nonempty {field} entry.")

    require_text(notes, ("execution", "audit", "reason"))
    if "performance" in notes:
        validate_performance(notes["performance"], workflow_steps=notes.get("workflow_steps", LEGACY_STEPS))
    lessons = notes.get("lessons", [])
    if not isinstance(lessons, list) or any(not isinstance(item, str) or not item.strip() for item in lessons):
        raise ValueError("Step 12 lessons must be a list of nonempty text entries.")
    changes = notes.get("changes", [])
    if notes.get("outcome") == "updated":
        if not isinstance(changes, list) or not changes:
            raise ValueError("Step 12 needs the verified changes for an updated skill.")
        for change in changes:
            require_text(change, ("change", "recovery", "verification"))
    elif notes.get("outcome") not in ("no_change", "deferred") or changes != []:
        raise ValueError("Step 12 expects no_change or deferred without edits, or updated with changes.")


def _read_reports(take, certified=None):
    """Check the report pair here. Blender separately verifies the live sources and all evidence."""
    if certified is None and (take / FINISH).is_file():
        return {"finish": hashlib.sha256((take / FINISH).read_bytes()).hexdigest()}, None
    hashes = {}
    revision = None
    evidence = {}
    for stage in ("prepreview", "review"):
        path = take / f"{stage}_diagnostic.json"
        data = path.read_bytes()
        report = json.loads(data)
        if (not isinstance(report, dict) or report.get("stage") != stage or report.get("status") != "pass"
                or report.get("failures") != [] or (stage == "prepreview" and report.get("saved_snapshot") is not True)
                or any(report.get(key) is not False for key in ("scoped", "diagnostic_only", "partial_preview"))):
            raise ValueError(f"Step 12 requires a passing strict full-cut report in {path}.")
        if certified is not None and report != certified[stage]:
            raise ValueError(f"Step 12 report changed during export checks: {path}")
        inputs = report.get("inputs")
        start, end = report.get("range_start"), report.get("range_end")
        if (not isinstance(inputs, dict) or not inputs.get("blend") or not inputs.get("manifest")
                or type(start) is not int or type(end) is not int or start > end
                or (revision is not None and revision != (inputs, start, end))):
            raise ValueError("Step 12 requires both reports to cover the same saved revision and range.")
        revision = inputs, start, end
        current = report.get("evidence_sha256")
        if not isinstance(current, dict) or any(current.get(key) != value for key, value in evidence.items()):
            raise ValueError("Step 12 requires a matching pair of evidence records.")
        evidence = current
        hashes[stage] = hashlib.sha256(data).hexdigest()
    review = (take / "review_evidence.json").resolve()
    if not review.is_file() or evidence.get(str(review)) != hashlib.sha256(review.read_bytes()).hexdigest():
        raise ValueError("Step 12 requires the original review_evidence.json for this take.")
    return hashes, revision


def record_review(take, notes, manifest_path=None):
    """Bind newly authored findings once. A prior review cannot be re-stamped."""
    if not isinstance(notes, dict):
        raise ValueError("Step 12 needs a review object.")
    notes = {**notes, "workflow_steps": WORKFLOW_STEPS}
    _validate_notes(notes)
    if "reports" in notes:
        raise ValueError("Step 12 needs fresh notes for this take. Do not resubmit a bound record.")
    reports, revision = _read_reports(take)
    if revision is None:
        check_finish(take / FINISH)
    else:
        _match_manifest(manifest_path, *revision)
    record = {**notes, "reports": reports}
    path = take / RECORD
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return path


def _match_manifest(manifest_path, inputs, start, end):
    if manifest_path is None:
        raise ValueError("Step 12 needs --manifest for a take with strict reports.")
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != inputs["manifest"]:
        raise ValueError("Step 12 requires the exact shot manifest reviewed in Step 11.")
    manifest = json.loads(manifest_bytes)
    # A non-slated excerpt also has partial_preview=False and skips the climax check.
    bounds = ("range_start", "range_end", "full_start", "full_end")
    if (not isinstance(manifest, dict) or any(type(manifest.get(key)) is not int for key in bounds)
            or tuple(manifest[key] for key in bounds) != (start, end, start, end)):
        raise ValueError("Step 12 requires the full cut in both reports and the shot manifest.")


def verify_review(take, *, certified=None):
    path = take / RECORD
    try:
        notes = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"Step 12 production review is missing or unreadable: {path}") from error
    _validate_notes(notes)
    reports, _ = _read_reports(take, certified)
    if notes.get("reports") != reports:
        raise ValueError(f"Step 12 production review is stale or unbound: {path}")
    return notes


def _save_copy(source: Path, target: Path, *, fixed: bool) -> None:
    """Publish complete files only. Keep earlier log versions and never replace a review."""
    if source.is_symlink() or target.is_symlink():
        raise ValueError(f"Use independent review files for {source} and {target}.")
    data = source.read_bytes()
    target.parent.mkdir(parents=True, exist_ok=True)
    old = target.read_bytes() if target.exists() else None
    if old is not None:
        if old == data and not target.samefile(source):
            return
        if fixed:
            raise ValueError(f"Existing review differs or shares a file with the project: {target}")
    with TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "pending"
        staged.write_bytes(data)
        if old is None:
            os.link(staged, target)  # Atomic, exclusive, independent of the production file.
        else:
            prior = target.parent / ".previous" / hashlib.sha256(old).hexdigest() / target.name
            if prior.resolve() != prior:
                raise ValueError(f"Unexpected link in the log history: {prior}")
            prior.parent.mkdir(parents=True, exist_ok=True)
            if not prior.exists():
                os.link(target, prior)
            if prior.read_bytes() != old or target.read_bytes() != old:
                raise ValueError(f"Cannot verify the previous log version: {prior}")
            staged.replace(target)
    if target.read_bytes() != source.read_bytes():
        raise ValueError(f"Record changed during preservation: {source}")


def preserve_review(path: Path) -> Path:
    """Save a verified take or historical QA note with its small supporting records."""
    path = path.absolute()
    record = path / RECORD if path.is_dir() else path
    qa = next((p for p in record.parents if p.name == "qa"), None)
    if qa is None or not (record.name == RECORD or record.suffix == ".md"):
        raise ValueError("Provide a take directory or a historical Markdown note under project/qa, project/04_three/qa or project/04_blender/qa.")
    project = qa.parent.parent if qa.parent.name in ("04_three", "04_blender") else qa.parent
    root = project.resolve()
    library = LIBRARY.resolve()
    if root == library or root in library.parents or library in root.parents:
        raise ValueError("The records folder and project must be separate.")
    fixed = [record]
    if record.name == RECORD:
        verify_review(record.parent)
        fixed.extend(record.parent / name for name in (
            (FINISH,) if (record.parent / FINISH).is_file() else
            ("review_evidence.json", "prepreview_diagnostic.json", "review_diagnostic.json")))
    files = list(fixed)
    for pattern in ("production-review.md", "review_log.md", "review-notes.md", "judge-findings.md",
                    "step9/review.json", "step11/review.json", "final*-measure.json"):
        for logs in dict.fromkeys((qa, project / "qa")):  # Some projects keep the log in their main qa folder.
            files.extend(logs.glob(pattern))
    folder = library / root.name
    # Publish the searchable record only after all its supporting files succeeded.
    copies = {}
    for source in dict.fromkeys(files):
        target = folder / source.relative_to(project)
        if source.resolve() != root / source.relative_to(project) or target.resolve() != target:
            raise ValueError(f"Unexpected link in review path: {source} or {target}")
        if source in fixed and target.exists() and target.read_bytes() != source.read_bytes():
            raise ValueError(f"Existing review differs from the project: {target}")
        copies[source] = target
    for source in [s for s in copies if s != record] + [record]:
        target = copies[source]
        _save_copy(source, target, fixed=source in fixed)
    return copies[record]


def save_export_findings(record, rows):
    """Extend the independent review's existing annotations without rewriting the approved take."""
    if record.name != RECORD or not rows:
        raise ValueError("Use --post-export with a reviewed take and a nonempty list of Step 13 findings")
    target = record.with_suffix(".lessons.json")
    content = record.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    workflow_steps = json.loads(content).get("workflow_steps", LEGACY_STEPS)
    validate_mistakes(rows, export=True, workflow_steps=workflow_steps)
    if target.is_symlink():
        raise ValueError("Use an independent file for export observations")
    data = json.loads(target.read_bytes()) if target.exists() else {"sha256": digest}
    if data.get("sha256") != digest:
        raise ValueError("Export findings refer to a different Step 12 record")
    previous = data.get("post_export", [])
    # An old take can be exported again. Retain earlier observations under their original numbers.
    old_exports = {item["code"]: item for item in previous if item["detected_step"] == 11}
    if old_exports != {item["code"]: item for item in rows if item["detected_step"] == 11}:
        raise ValueError("Preserve historical observations and use detected_step 13 for new export findings")
    if {item["code"] for item in previous} - {item["code"] for item in rows}:
        raise ValueError("Include previous export findings when adding new ones")
    data["post_export"] = rows
    with TemporaryDirectory() as temp:
        source = Path(temp) / "updated"
        source.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        _save_copy(source, target, fixed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path, help="Reviewed take directory or a historical QA note for --preserve")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--record", action="store_true", help="Create and preserve production_review.json from stdin")
    modes.add_argument("--preserve", action="store_true", help="Save or refresh the independent copy")
    parser.add_argument("--post-export", action="store_true", help="With --preserve, read Step 13 incidents from stdin")
    parser.add_argument("--manifest", type=Path, help="Full-cut shot manifest, for --record on a take with strict reports")
    args = parser.parse_args()
    if args.manifest is not None and not args.record:
        parser.error("Use --manifest with --record.")
    if args.post_export and not args.preserve:
        parser.error("Use --post-export with --preserve.")
    recorded = False
    try:
        if args.record:
            print(record_review(args.take, json.load(sys.stdin), args.manifest))
            recorded = True
        if args.record or args.preserve:
            copy = preserve_review(args.take)
            print("Independent review:", copy, flush=True)
            GRAPH_PENDING.parent.mkdir(parents=True, exist_ok=True)
            GRAPH_PENDING.touch()
            if args.post_export:
                rows = json.load(sys.stdin)
                with (GRAPH_PENDING.parent / ".update.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    save_export_findings(copy, rows)
                    GRAPH_PENDING.touch()
            helper = Path(__file__).with_name("review_graph.py")
            if subprocess.run([sys.executable, "-B", str(helper), "update"]).returncode:
                parser.exit(1, "Review files saved. Retry scripts/review_graph.py update to refresh Graphify.\n")
        else:
            print("Step 12 record matches both reports:", verify_review(args.take)["outcome"])
    except (OSError, ValueError) as error:
        retry = " The take record was saved. Retry the same take with --preserve only." if recorded else ""
        parser.exit(1, f"Production review blocked: {error}{retry}\n")


if __name__ == "__main__":
    main()
