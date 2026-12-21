"""Evidence-backed production checks. Independent of the editorial retention rubric."""
import argparse
import hashlib
import json
from pathlib import Path

# A failed check and an untested check both earn zero. Keep them separate.
RUBRIC = {
    "world": [
        ("occupancy", 2, "Detect missing or hidden occupants and leaks between locations in a saved test."),
        ("depth", 4, "Show foreground, action plane, built or natural middle distance, far landmark and sky together."),
        ("horizon", 3, "Check every camera path for exposed edges and far clipping, with full-playback review."),
        ("assets", 3, "Show at least three distinct constructed features and three sizes of terrain detail in the same location."),
        ("scale", 3, "Match the reference crowd density, distant activity and set detail in two wide views.")],
    "cast": [
        ("distinct", 3, "Resolve five distinct silhouettes or costumes at review size."),
        ("acting", 3, "Show two readable face states plus a timed blink, with the same identity before and after."),
        ("continuity", 4, "Verify approved hero identity, stock expressions, wardrobe and spoken mouth changes across three cuts.")],
    "motion": [
        ("gait", 4, "Verify walk and run with fixed limb lengths and less than 1 mm drift during loaded stance."),
        ("grip", 4, "Lift a prop by at least 0.5 m with less than 1 mm hand slip. Check midpoint interpolation."),
        ("overlap", 3, "Five staggered paths over ten seconds with no inter-actor mesh-box overlap."),
        ("vertical", 3, "Alternate four-limb contacts across at least three rungs with loaded errors under 1 mm."),
        ("transfer", 3, "Reopen an animated Blender file and compare the full saved route within 0.1 mm and 0.01 degrees."),
        ("rescue", 3, "Show a two-actor load or catch, a change of prop or body support and a settled reaction without visible intersections.")],
    "physics": [
        ("retreat", 4, "A continuous waterline retreats at least ten actor heights, exposes a graded bed, then advances."),
        ("breaker", 3, "Show a crest over twice the actor height, moving foam, spray and a changing wave front in sync."),
        ("impact", 3, "Resolve obstacle-aware overtopping, impact spray and a readable aftermath in one continuous test.")],
    "camera": [
        ("routes", 2, "Replay two or more named moving cameras with correct cut frames."),
        ("moving", 4, "At least 95% of within-shot frame pairs move in a four-shot study without fit-induced speed jumps."),
        ("framing", 4, "Compose square and portrait from 3D. Keep the active hero and prop inside a 5% frame inset on all samples."),
        ("ride", 3, "Execute a continuous 6–8 s opening move with three distinct scales and foreground parallax."),
        ("cuts", 2, "On a complete cut match at least 70% of hard cuts to sentence starts within −0.10 to +0.30 s.")],
    "light": [
        ("surface", 3, "Verify three or more separately finished non-cast materials in reopened renders."),
        ("light", 3, "Compare the same three or more poses before and after finishing for shadow direction, readable faces and atmosphere."),
        ("match", 4, "Match reference wet specular detail, foam translucency, grain and atmospheric depth in wide, mid and close moving views.")],
    "story": [
        ("setup", 3, "A full original cut establishes a visible anomaly, personal stake and rule in the opening."),
        ("payoff", 4, "In an original cut a planted detail changes meaning, causes a decision and changes the last image."),
        ("timing", 3, "Check an original complete cut for profile duration, pacing, ending hold and narration against approved cues.")],
    "sound": [
        ("caption", 2, "Encode readable single-word captions and a timed sound cue. Verify event frames and visible text."),
        ("master", 1, "Verify a mastered WAV and AAC test for loudness and peak compliance."),
        ("sync", 2, "Verify final narration, music, accent and word timing across a complete story with no end drift.")],
    "edit": [
        ("integrity", 2, "Verify every frame in a multi-shot test and reject missing or stale inputs."),
        ("formats", 2, "Test all four delivery rasters at 24 and 60 fps including square pixels, timing and caption bounds."),
        ("episode", 1, "Watch a complete original episode with no dropped cues or unintended discontinuities.")],
}


def score(record, root):
    rows = record["checks"]
    revision = record["revision"]
    if not isinstance(revision, str) or not revision.strip() or not isinstance(rows, dict):
        raise ValueError("Name the revision and supply a checks object.")
    allowed = {key for checks in RUBRIC.values() for key, _, _ in checks}
    if rows.keys() - allowed:
        raise ValueError("Unknown production check")
    groups = {}
    fingerprints = {}
    root = Path(root).resolve()
    for group, checks in RUBRIC.items():
        earned = assessed = 0
        details = []
        for key, points, rule in checks:
            result = rows.get(key, {})
            status = result.get("status", "unverified")
            if status not in ("pass", "fail", "unverified"):
                raise ValueError(f"Invalid status for {key}")
            if status != "unverified":
                evidence = result.get("evidence")
                if not isinstance(evidence, list) or not evidence or not str(result.get("note") or "").strip():
                    raise ValueError(f"{key} needs evidence and a finding")
                for name in evidence:
                    path = (root / name).resolve()
                    if root not in path.parents or not path.is_file() or not path.stat().st_size:
                        raise ValueError(f"Missing or external proof for {key}")
                    if name not in fingerprints:
                        digest = hashlib.sha256()
                        with path.open("rb") as stream:
                            for chunk in iter(lambda: stream.read(1048576), b""):
                                digest.update(chunk)
                        fingerprints[name] = digest.hexdigest()
                assessed += points
                if status == "pass":
                    earned += points
            details.append(dict(id=key, points=points, criterion=rule, status=status,
                                evidence=result.get("evidence", []), note=result.get("note", "")))
        groups[group] = dict(earned=earned, assessed=assessed, possible=sum(v for _, v, _ in checks), details=details)
    total = sum(g["earned"] for g in groups.values())
    tested = sum(g["assessed"] for g in groups.values())
    return dict(rubric="production-fidelity-v1", revision=revision, demonstrated=total, assessed=tested,
                untested=100-tested, target=95, target_verified=tested == 100 and total >= 95,
                categories=groups, evidence_sha256=fingerprints)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="Evidence paths are relative to this JSON file.")
    args = parser.parse_args()
    print(json.dumps(score(json.loads(args.record.read_text(encoding="utf-8")), args.record.parent),
                     ensure_ascii=False, indent=2))
