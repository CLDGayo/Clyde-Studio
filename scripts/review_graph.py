"""Build and query the local Graphify graph of saved Step 12 reviews."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile

from production_review import GRAPH_PENDING, LIBRARY, RECORD
from review_metrics import LEGACY_STEPS, WORKFLOW_STEPS, SEVERITY, add_mistakes, validate_mistakes, validate_performance

OUTPUT = LIBRARY / "graphify-out"
GRAPH = OUTPUT / "graph.json"
REPORT = OUTPUT / "improvement-report.md"
SCHEMA = 2
HISTORY = "step12-retrospective.md"
LEGACY_HISTORY = "step10-retrospective.md"


def _id(text):
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def _lessons(path, data, review, notes):
    """Use source-bound annotations for reviews written before the lessons field existed."""
    if "items" in notes:
        return notes["items"]
    if path.name == RECORD:
        if "lessons" in review:
            return [(f"lessons[{i}]", value) for i, value in enumerate(review["lessons"])]
        changes = [(f"changes[{i}]", row["change"]) for i, row in enumerate(review.get("changes", []))]
        return changes or [("reason", review["reason"])]
    items = []
    active = False
    for line, text in enumerate(data.decode().splitlines(), 1):
        if text.startswith("#"):
            active = text.strip().casefold() == "## lessons"
        if active and text.startswith("- "):
            items.append((f"L{line}", text[2:]))
    return items


def _records():
    for project in sorted(LIBRARY.iterdir()):
        if not project.is_dir() or project.is_symlink() or project.name.startswith(".") or project == OUTPUT:
            continue
        for qa in (project / "qa", project / "04_three/qa", project / "04_blender/qa"):
            if not qa.is_dir():
                continue
            for path in sorted(qa.rglob("*")):
                if (path.name != RECORD and path.suffix != ".md") or ".previous" in path.parts:
                    continue
                extra = path.with_suffix(".lessons.json")
                if path.resolve() != path or extra.resolve() != extra:
                    raise ValueError(f"Unexpected link under {qa}")
                data = path.read_bytes()
                if path.name in (RECORD, HISTORY, LEGACY_HISTORY) or re.search(rb"^## Lessons\s*$", data, re.I | re.M):
                    yield path, data, extra.read_bytes() if extra.is_file() else b""


def _measurements(path, data, extra, node):
    record = json.loads(data) if path.name == RECORD else {}
    workflow_steps = WORKFLOW_STEPS if path.name == HISTORY else record.get("workflow_steps", LEGACY_STEPS)
    notes = json.loads(extra) if extra else {}
    if extra and notes["sha256"] != hashlib.sha256(data).hexdigest():
        raise ValueError(f"Outdated lesson annotations for {path}")
    annotation = path.with_suffix(".lessons.json").relative_to(LIBRARY).as_posix()
    if "performance" in record and "performance" in notes:
        raise ValueError(f"Duplicate performance data for {path}")
    if "performance" in notes or "performance" in record:
        metrics = record.get("performance", notes.get("performance"))
        validate_performance(metrics, historical=path.name != RECORD, workflow_steps=workflow_steps)
        node["performance"] = metrics
        if "performance" in notes:
            node["performance_source"] = annotation
    if "post_export" in notes:
        validate_mistakes(notes["post_export"], export=True, workflow_steps=workflow_steps)
        node.update(post_export=notes["post_export"], post_export_source=annotation)
        if "performance" not in node:
            node["performance"] = dict(coverage="partial", completed_at=None, skill_version=None, mistakes=[],
                                       comparison_group=None, repair_attempts=None, first_pass=None, tokens=None,
                                       production_seconds=None, major_story_defects=None, evidence="Export only")
    return _lessons(path, data, record, notes)


def _build():
    sources = {}
    nodes, edges = [], []
    for path, data, extra in _records():
        relative = path.relative_to(LIBRARY)
        source = relative.as_posix()
        sources[source] = hashlib.sha256(data + b"\0" + extra).hexdigest()
        review = "review_" + _id(source)
        kind = "review" if path.name == RECORD else "historical"
        common = dict(source_file=source, file_type="document")
        node = dict(common, id=review, kind=kind, project=relative.parts[0], label=f"{relative.parts[0]} ({kind})")
        nodes.append(node)
        for i, (location, text) in enumerate(_measurements(path, data, extra, node)):
            label = " ".join(text.split())
            if not label:
                raise ValueError(f"Blank lesson in {path} at {location}")
            lesson = "lesson_" + _id(f"{source}:{i}")
            nodes.append(dict(common, id=lesson, kind="lesson", label=label, source_location=location))
            edges.append(dict(source=review, target=lesson, relation="documents", confidence="EXTRACTED",
                              confidence_score=1.0, source_file=source, source_location=location))
    add_mistakes(nodes, edges)
    if GRAPH.exists():
        existing = json.loads(GRAPH.read_bytes())
        previous = existing.get("graph", {}).get("kreelux_reviews")
        if previous is None or previous.keys() - sources.keys():
            raise ValueError("Existing graph is unrelated or a saved review is missing. Retained the current graph.")
        if (previous == sources and existing["graph"].get("performance_schema") == SCHEMA
                and len(existing["nodes"]) == len(nodes) and len(existing["links"]) == len(edges)):
            return
    if not sources:
        return
    from graphify.build import build_from_json
    from graphify.cluster import cluster
    from graphify.export import to_json

    graph = build_from_json({"nodes": nodes, "edges": edges}, root=LIBRARY)
    if len(graph) != len(nodes) or graph.number_of_edges() != len(edges):
        raise ValueError("Graphify omitted review data. Retained the current graph.")
    graph.graph["kreelux_reviews"] = sources
    graph.graph["performance_schema"] = SCHEMA
    groups = cluster(graph) if edges else {i: [node] for i, node in enumerate(graph)}
    if not to_json(graph, groups, str(GRAPH)):
        raise ValueError("Graphify declined to shrink the existing review graph.")
    total = sum(n["kind"] == "lesson" for n in nodes)
    print(f"Graphify updated {len(sources)} reviews and {total} lessons in {GRAPH}")


def _report():
    from improvement_report import render_report
    text = render_report(json.loads(GRAPH.read_bytes()))
    if REPORT.exists() and REPORT.read_text(encoding="utf-8") == text:
        return
    with NamedTemporaryFile(dir=OUTPUT, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        path.write_text(text, encoding="utf-8")
        path.replace(REPORT)
    finally:
        path.unlink(missing_ok=True)
    print(f"Improvement report: {REPORT}")


def update():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / ".update.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        stamp = GRAPH_PENDING.stat().st_mtime_ns if GRAPH_PENDING.exists() else None
        _build()
        if GRAPH.is_file():
            _report()
        if stamp is not None and GRAPH_PENDING.stat().st_mtime_ns == stamp:
            GRAPH_PENDING.unlink()


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def query(binary, terms):
    """Keep actual Graphify matches and their evidence links, omitting unrelated two-hop neighbors."""
    data = json.loads(GRAPH.read_bytes())
    vocabulary = {word for node in data["nodes"] for word in _words(node["label"])}
    risks = [n for n in data["nodes"] if n.get("kind") == "mistake" and n["affected_videos"]
             and (n["affected_videos"] >= 2 or n["severity"] in ("blocker", "major"))]
    risks.sort(key=lambda n: (-SEVERITY.index(n["severity"]), -n["affected_videos"], n["code"]))
    if not terms:
        for risk in risks[:3]:
            print("Priority:", risk["label"])
    requested = _words(" ".join(terms)) or [n["code"].split("_")[0].lower() for n in risks[:3]] or ["camera", "grip", "audio"]
    selected = [word for word in dict.fromkeys(requested) if word in vocabulary][:12]
    if not selected:
        print("No matching Graphify vocabulary. Try a specific failure code, action or asset.")
        return 0
    print("Graphify search terms:", ", ".join(selected), flush=True)
    result = subprocess.run([binary, "query", " ".join(selected), "--graph", str(GRAPH), "--budget", "500"],
                            cwd=LIBRARY, env={**os.environ, "GRAPHIFY_QUERY_LOG_DISABLE": "1"},
                            stdout=subprocess.PIPE, text=True)
    if result.returncode:
        return result.returncode
    matches = [line for line in result.stdout.splitlines() if line.startswith("NODE ")
               and set(selected).intersection(_words(line.split(" loc=", 1)[0]))]
    print("\n".join(matches) if matches else result.stdout.strip())
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("update", "query"))
    parser.add_argument("terms", nargs="*")
    args = parser.parse_args()
    binary = shutil.which("graphify")
    if not binary:
        parser.exit(1, "Graphify is unavailable. Keep the records and retry when graphify is on PATH.\n")
    if args.action == "update" or not GRAPH.exists() or not REPORT.exists() or GRAPH_PENDING.exists():
        # Graphify may be installed in its own uv or pipx environment.
        python = Path(binary).resolve().with_name("python3")
        if python.is_file() and not os.path.samefile(python.parent, Path(sys.executable).parent):
            result = subprocess.run([str(python), "-B", str(Path(__file__).resolve()), "update"])
            if result.returncode:
                return result.returncode
        else:
            update()
    if args.action == "query":
        if not GRAPH.exists():
            print("No saved reviews yet.")
            return 0
        return query(binary, args.terms)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, ImportError, KeyError, TypeError) as error:
        sys.exit(f"Review graph update failed: {error}")
