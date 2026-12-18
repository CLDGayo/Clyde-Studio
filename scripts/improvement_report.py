"""Render the local Kreelux trend report from Graphify review nodes."""

from collections import Counter, defaultdict
from html import escape
import re
from statistics import fmean
from urllib.parse import quote

from review_metrics import SEVERITY, timestamp


WINDOW = 10
METRICS = (
    ("recurring", "Recurring mistake classes per video"),
    ("repair_attempts", "Repair attempts per video"),
    ("first_pass", "First-pass success"),
    ("production_seconds", "Production seconds per video"),
    ("tokens", "Tokens per video"),
    ("major_story_defects", "Major story defects per video"),
)


def _text(value):
    """Keep source text on one line and inside a single Markdown cell."""
    return re.sub(r"([\\|`*_\[\]])", r"\\\1", escape(" ".join(value.split()), quote=False))


def _stamp(metrics):
    return timestamp(metrics["completed_at"])


def _recurrences(videos):
    by_code = defaultdict(dict)
    for node in videos:
        project = node["project"]
        for items, field in [(node["performance"]["mistakes"], "performance_source"),
                             (node.get("post_export", []), "post_export_source")]:
            for issue in items:
                found = by_code[issue["code"]]
                prior = found.get(project)
                if prior is None or SEVERITY.index(issue["severity"]) > SEVERITY.index(prior[0]["severity"]):
                    found[project] = (issue, node.get(field) or node["source_file"])
    return {code: hits for code, hits in by_code.items() if len(hits) >= 2}


def _risks(repeats):
    if not repeats:
        return ["No mistake code has been confirmed in two distinct videos yet."]
    rows = ["| Mistake | Videos | Highest severity | Prevention | Example evidence |",
            "| --- | ---: | --- | --- | --- |"]
    for code, hits in sorted(repeats.items(), key=lambda pair: (-len(pair[1]), pair[0])):
        ranked = sorted(hits.items(), key=lambda pair: (-SEVERITY.index(pair[1][0]["severity"]), pair[0]))
        issue = ranked[0][1][0]
        links = [f"[{_text(title)}](../{quote(path)})" for title, (_, path) in ranked[:2]]
        rows.append(f"| `{code}` | {len(hits)} | {issue['severity'].title()} | "
                    f"{_text(issue['prevention'])} | {', '.join(links)} |")
    return rows


def _number(value):
    if 0 < value < .01:
        return "<0.01"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _measure(sample, rate):
    count = sum(n is not None for n in sample)
    if count < len(sample):
        return None, "Unavailable", f"{count}/{len(sample)}"
    mean = fmean(sample)
    return mean, _number(100 * mean) + "%" if rate else _number(mean), f"{count}/{len(sample)}"


def _metric_row(key, title, values):
    rate = key == "first_pass"
    if len(values) < 2 * WINDOW:
        _, cell, coverage = _measure(values, rate)
        return f"| {title} | {cell} | {coverage} |"
    old, earlier, coverage = _measure(values[:WINDOW], rate)
    new, latest, recent = _measure(values[WINDOW:], rate)
    if old is None or new is None:
        if old is None:
            earlier += f" ({coverage})"
        if new is None:
            latest += f" ({recent})"
        change = "—"
    elif old == new:
        change = "Unchanged"
    elif rate:
        change = ("Improved " if new > old else "Worse ") + _number(abs(new - old) * 100) + " pp"
    elif old == 0:
        change = "Worse (from zero)"
    else:
        change = ("Improved " if new < old else "Worse ") + _number(abs(new - old) * 100 / old) + "%"
    return f"| {title} | {earlier} | {latest} | {change} |"


def _period(sample):
    versions = dict.fromkeys((row.get("skill_version") or "unknown").removeprefix("kreelux-") for row in sample)
    return (f"{_stamp(sample[0]).date()} to {_stamp(sample[-1]).date()} UTC · "
            f"Kreelux {', '.join(_text(v) for v in versions)}")


def _comparison(group):
    recent = sorted(group, key=_stamp)[-2 * WINDOW:]
    per_video = [{issue["code"] for issue in row["mistakes"]} for row in recent]
    frequency = Counter(code for codes in per_video for code in codes)
    repeats = [sum(frequency[code] >= 2 for code in codes) for codes in per_video]
    if len(recent) < 2 * WINDOW:
        lines = [f"Baseline · {len(recent)}/20 complete videos · {_period(recent)}", "",
                 "| Measure | Current baseline | Coverage |", "| --- | ---: | ---: |"]
    else:
        lines = [f"- Earlier 10 · {_period(recent[:WINDOW])}",
                 f"- Latest 10 · {_period(recent[WINDOW:])}", "",
                 "| Measure | Earlier 10 | Latest 10 | Change |", "| --- | ---: | ---: | --- |"]
    for key, title in METRICS:
        values = repeats if key == "recurring" else [row.get(key) for row in recent]
        lines.append(_metric_row(key, title, values))
    return lines


def render_report(graph: dict) -> str:
    """Use the counted review for each title. Historical evidence can contribute to the risk list."""
    videos = [node for node in graph["nodes"] if node.get("kind") in ("review", "historical")
              and node.get("counted") is True and node.get("performance")]
    titles = {video["project"] for video in videos}
    repeats = _recurrences(node for node in graph["nodes"]
                           if node.get("project") in titles and node.get("performance"))
    groups = defaultdict(list)
    partial_titles = []
    for video in videos:
        metrics = video["performance"]
        if metrics["coverage"] != "complete" or video["kind"] == "historical":
            partial_titles.append(_text(video["project"]))
        elif metrics.get("comparison_group") and metrics.get("completed_at"):
            groups[metrics["comparison_group"]].append(metrics)

    count = len(videos)
    partial = len(partial_titles)
    lines = ["# Kreelux improvement report", "",
             f"**{count} {'video' if count == 1 else 'videos'} with evidence** · {count - partial} complete · "
             f"{partial} partial · {len(repeats)} recurring mistake {'code' if len(repeats) == 1 else 'codes'}", "",
             "## Recurring mistakes", "",
             "Each code counts once per video, including confirmed historical and export findings.", ""]
    if partial:
        names = ", ".join(sorted(partial_titles)[:5])
        if partial > 5:
            names += f" and {partial - 5} more"
        lines.extend([f"**Partial coverage** — {names}. These reviews document specific incidents "
                      "and may omit others.", ""])
    lines.extend([*_risks(repeats), "", "## Improvement over time", ""])
    ready = any(len(group) >= 2 * WINDOW for group in groups.values())
    if not ready:
        lines.extend(["**Baseline only.** A trend requires 20 complete, comparable videos in one group. "
                      "Partial and historical records stay out of trend calculations.", ""])
    if not groups:
        lines.extend(["Future runs will show recurring mistake classes, repairs, first-pass success, "
                      "production time, tokens and major story defects.", ""])
    for name, group in sorted(groups.items()):
        lines.extend([f"### {_text(name)}", "", *_comparison(group), ""])
    if groups:
        lines.extend(["A recurring code must appear in at least two videos in the displayed group. "
                      "These measures exclude post-export findings. Each value requires all videos in its period.", ""])
    if ready:
        lines.extend(["Each comparison uses the same code set across the group's 20 latest complete videos. "
                      "Higher first-pass success is better, measured in percentage points (pp). "
                      "Lower values are better elsewhere. "
                      "Changes describe the runs and cannot establish which skill update caused them."])
    return "\n".join(lines).rstrip() + "\n"
