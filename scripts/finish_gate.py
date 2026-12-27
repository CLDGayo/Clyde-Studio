"""Decide whether a Three.js cut finished in Blender may render: only problems a viewer can see stop it.

python3 finish_gate.py qa/step11/finish_review.json

The review names the evidence for one saved finishing file, with paths relative to itself, and judges what was found:

{"take": "../../take.json",
 "binding": "binding.json",                     from three_handoff.py verify
 "preview": "preview/fast_eevee_report.json",   from render_fast_eevee_shots.py --mode preview
 "motion": ["motion_a.json", "motion_b.json"],  from motion_audit.py: every shot, step 1
 "watched": "video_sha256 of that preview",      so an old review cannot open a new movie
 "climax": "climax-contact-sheet.png",
 "shots": {"S01": "what the reviewer saw at normal speed and phone size"},
 "findings": [
  {"shot": "*", "code": "POSE_POP", "object": "Spark_*", "visible": false, "note": "sparks restarting their loop"},
  {"shot": "S04", "code": "HAND_GAP", "object": "MOM_hand", "start": 812, "end": 830, "visible": true,
   "note": "the cup floats off her hand", "clip": "clips/s04.mp4", "decision": "ship", "user": "ship it, 2026-12-22"}]}

"object" may be a list. An invisible family may use * patterns in "shot" and "object". A visible problem names its exact
shot, objects and frames. Personal acceptance requires the user's words. For delegated goals see references/goal-review.md.
The KEPT checks always count as visible and cannot be waived by a goal reviewer.
"""

import argparse
from fnmatch import fnmatchcase
from pathlib import Path

from prepreview_repair import rounds_exhausted
from production_blueprints import _read_json as read_json, _sha256 as file_sha256, validate_goal_review
from three_workprint import inputs

# These caught real mistakes nobody had seen, so a reviewer cannot wave them through as invisible.
KEPT = {"CAMERA_INSIDE_BODY", "STRAY_OBJECT", "WORLD_OCCUPANCY", "WORKPRINT_OVERLAY"}
SHOWN = 40


class FinishBlocked(ValueError):
    """What still stands between this cut and its render."""

    def __init__(self, reasons):
        self.reasons = reasons
        more = [f"and {len(reasons) - SHOWN} more"] if len(reasons) > SHOWN else []
        super().__init__("\n".join(["Not ready to render:", *(f"- {r}" for r in [*reasons[:SHOWN], *more])]))


def runs(found):
    """Join (shot, frame, code, detail, objects) notes on neighbouring frames into one finding each."""
    rows, last = [], {}
    for shot, frame, code, detail, objects in found:
        row = last.get((shot, code))
        if row and frame - row["end"] <= 1:
            row.update(end=frame, objects=sorted({*row["objects"], *objects}))
        else:
            row = last[shot, code] = dict(shot=shot, code=code, start=frame, end=frame, objects=sorted(objects), detail=detail)
            rows.append(row)
    return rows


def _filled(value):
    return isinstance(value, str) and bool(value.strip())


def _where(row):
    if "start" not in row:
        return f"{row['shot']} {row['code']}"
    frames = f"{row['start']}" if row["start"] == row["end"] else f"{row['start']}-{row['end']}"
    return f"{row['shot']} f{frames} {row['code']}"


def _patterns(row):
    return [row["object"]] if isinstance(row["object"], str) else row["object"]


def _covers(row, finding, name):
    return (row["code"] == finding["code"] and fnmatchcase(finding["shot"], row["shot"])
            and (row["visible"] or finding["code"] not in KEPT)
            and row.get("start", finding["start"]) <= finding["start"] and finding["end"] <= row.get("end", finding["end"])
            and (name is None or any(name == p or fnmatchcase(name, p) for p in _patterns(row))))


def unjudged(found, rows):
    """One line for each finding with a part that no usable row covers."""
    lines = []
    for f in found:
        if missed := [name for name in f["objects"] or [None] if not any(_covers(row, f, name) for row in rows)]:
            lines.append(f"Nobody has judged {_where(f)} ({', '.join(name or 'no object' for name in missed[:4])}): {f['detail']}"
                         + (" This check cannot be marked invisible." if f["code"] in KEPT else ""))
    return lines


def _malformed(row, shots):
    """Why a judgement cannot be used at all, or None."""
    if not isinstance(row, dict) or not all(_filled(row.get(k)) for k in ("shot", "code", "note")):
        return f"Every finding needs a shot, a code and a note: {row}"
    label, names = f"{row['shot']} {row['code']}", row.get("object")
    if not (_filled(names) or isinstance(names, list) and names and all(map(_filled, names))):
        return f"{label} needs an object, or a list of them"
    if type(row.get("visible")) is not bool:
        return f"{label} needs visible: true or false"
    bounded = all(type(row.get(k)) is int for k in ("start", "end")) and row["start"] <= row["end"]
    if not bounded and (row["visible"] or "*" in _patterns(row) or "start" in row or "end" in row):
        return f"{label} needs its start and end frames"
    if row["visible"] and any(c in name for name in (row["shot"], *_patterns(row)) for c in "*?["):
        return f"{label} is visible: name its exact shot and objects"
    if not any(fnmatchcase(shot, row["shot"]) for shot in shots):
        return f"{label} matches no shot in the take"
    return None


def _ledger(take_path):
    """Use the film-wide budget only for the documented long-form chapter layout."""
    episode = next((p.parent for p in take_path.parents if p.name == "04_three"), take_path.parent)
    film = episode.parent
    prefix = film.name + " - Chapter "
    if (episode.name.startswith(prefix) and episode.name[len(prefix):].isdecimal()
            and (film / "shared").is_dir()):
        episode = film
    return episode / "qa" / "repair-attempts.sqlite3"


def _check_delegated(review, rows, take_path):
    """Check recorded evidence. Only the coordinator can confirm the live goal's scope."""
    delegated = any(row.get("approved_by") == "goal" for row in rows)
    if not delegated and "goal_review" not in review:
        return []
    try:
        validate_goal_review(review.get("goal_review"), review.get("watched"))
        if delegated and not rounds_exhausted(_ledger(take_path)):
            return ["A goal can accept minor defects only after two repair rounds in the video ledger"]
    except ValueError as error:
        return [f"Invalid goal review: {error}"]
    return []


def _still_open(row, base, shots):
    """What is left to do about one usable judgement."""
    delegated = row.get("approved_by") == "goal"
    if row.get("approved_by", "user") not in ("goal", "user") or "goal_review" in row:
        return [f"{_where(row)} needs a valid personal or goal approval source"]
    if delegated and (not row["visible"] or row.get("decision") != "ship" or "user" in row
                      or row.get("reserved") or row.get("severity") != "minor" or row["code"] in KEPT
                      or not _filled(row.get("reason"))):
        return [f"{_where(row)} cannot be accepted by a goal reviewer. Only unreserved minor defects qualify"]
    if not row["visible"]:
        return []
    if row.get("decision") != "ship":
        return [f"{_where(row)}: {row['note']} Fix it within budget or record an authorized decision"]
    if not _filled(row.get("clip")) or not (base / row["clip"]).is_file():
        return [f"{_where(row)} needs a review clip"]
    if not delegated:
        return [] if _filled(row.get("user")) else [f"{_where(row)} needs the user's own words in user"]
    first, last = shots[row["shot"]]
    if not first <= row["start"] <= row["end"] <= last:
        return [f"{_where(row)} goal decision lies outside the shot"]
    clip = base / row["clip"]
    try:
        if not clip.stat().st_size or row.get("clip_sha256") != file_sha256(clip):
            return [f"{_where(row)} needs a matching review clip digest"]
    except OSError as error:
        return [f"{_where(row)} cannot read the review clip: {error}"]
    return []


def check(path, *, blend=None, take=None):
    """Return the judged rows of a review that may render, or raise FinishBlocked with everything still open.

    An export passes its own blend and take, so a review of another pair cannot open it.
    """
    path = Path(path).resolve()
    review, base = read_json(path), path.parent
    try:
        take_path = (base / review["take"]).resolve()
        plan, _, hashes = inputs(take_path)
        binding, preview = (read_json(base / review[key]) for key in ("binding", "preview"))
        motion = [read_json(base / name) for name in review["motion"]]
        climax, notes, rows = base / review["climax"], review["shots"], list(review["findings"])
        finishing = Path(preview["blend"])
        saved = file_sha256(finishing)
        video = Path(preview["video"])
        reasons = []
        if blend not in (None, finishing) or take not in (None, take_path):
            reasons.append("This review is about another finishing file or take")
        if (binding.get("type") != "Blender binding evidence" or any(binding[k] != v for k, v in hashes.items())
                or binding["frames"] != plan["end"] - plan["start"] + 1):
            reasons.append("The binding does not prove this take: run three_handoff.py verify again")
        if (preview["mode"], preview["status"], preview["range_start"], preview["range_end"]) != (
                "preview", "complete", plan["start"], plan["end"]) or preview["take_sha256"] != hashes["take_sha256"]:
            reasons.append("The preview is not a complete run of this take: render --mode preview again")
        elif not video.is_file() or file_sha256(video) != preview["video_sha256"]:
            reasons.append("The preview movie is missing or changed")
        elif review["watched"] != preview["video_sha256"]:
            reasons.append("This review is about an earlier preview: watch the new one and judge it again")
        for name, record in (("binding", binding), ("preview", preview), *(("motion report", r) for r in motion)):
            if record["blend_sha256"] != saved:
                reasons.append(f"The {name} belongs to another version: the finishing file was saved again")
        if any(r["tool"] != "kreelux.motion_audit" or r["step"] != 1 for r in motion):
            reasons.append("Run the motion audit on every frame (step 1)")
        audited = {s["id"]: (s["start"], s["end"]) for r in motion for s in r["shots"]}
        shots = {s["id"]: (s["start"], s["end"]) for s in plan["shots"]}
        reasons += [f"The motion audit does not cover {i}" for i in shots if audited.get(i) != shots[i]]
        reasons += [f"Write what the reviewer saw in {i}" for i in shots if not _filled(notes.get(i))]
        if not climax.is_file():
            reasons.append("The climax contact sheet is missing")
        found = preview["findings"] + [
            dict(shot=f["shot"], code=f["code"], start=f["frame"], end=f["frame"], objects=f.get("objects") or [f["object"]],
                 detail=f.get("detail", "")) for r in motion for f in r["findings"]
            if f["severity"] == "fail" and f["on_screen"]]
    except (KeyError, TypeError, AttributeError, OSError) as error:
        raise FinishBlocked([f"The review or its evidence is incomplete ({type(error).__name__}: {error})"]) from error
    broken = {i: problem for i, row in enumerate(rows) if (problem := _malformed(row, shots))}
    usable = [row for i, row in enumerate(rows) if i not in broken]
    reasons += _check_delegated(review, usable, take_path)
    reasons += [*broken.values(), *(r for row in usable for r in _still_open(row, base, shots)), *unjudged(found, usable)]
    if reasons:
        raise FinishBlocked(reasons)
    return dict(rows=rows, shipped=[row for row in rows if row["visible"]], logged=sum(not row["visible"] for row in rows),
                picture=preview.get("picture"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("review", type=Path)
    try:
        result = check(parser.parse_args().review)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    delegated = sum(row.get("approved_by") == "goal" for row in result["shipped"])
    print(f"READY: {result['logged']} logged, {len(result['shipped']) - delegated} accepted by the user, "
          f"{delegated} minor findings accepted by goal review")


if __name__ == "__main__":
    main()
