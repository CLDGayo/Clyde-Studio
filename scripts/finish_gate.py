"""Decide whether a Three.js cut may render: only problems a viewer can see stop it.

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
A film that Three.js draws itself has no finishing file. Instead of binding, preview and motion its review names

 "movie": "../../review/workprint.json"   from three_workprint.py, with rough-cut.mp4 beside it. "watched" is its movie_sha256
 "camera": "camera.json"                  from three_review.mjs --camera: whether the camera is ever inside something

The KEPT checks always count as visible and cannot be waived by a goal reviewer.

Every video needs a word for each effect of plans 06 and 07 in its code. A new one (targets.py) also needs a world scan
and test frames without a miss, with a frame for all that these plans promise. The effects alone:

python3 finish_gate.py planned EPISODE
"""

import argparse
from collections.abc import Iterator
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re

from plan_counts import _full, _number
from prepreview_repair import rounds_exhausted
from production_blueprints import (PLAN_NAMES, TABLE_DIVIDER, _read_json as read_json, _sha256 as file_sha256,
                                   _visible_markdown, validate_goal_review)
from targets import (LOG, episode, is_new, lines as numbers, plan as plan_text, reasons as let_off,
                     rows as table_rows, story)
from three_workprint import inputs

# These caught real mistakes nobody had seen, so a reviewer cannot wave them through as invisible.
KEPT = {"CAMERA_INSIDE_BODY", "STRAY_OBJECT", "WORLD_OCCUPANCY", "WORKPRINT_OVERLAY"}
SHOWN = 40
CODE = {".mjs", ".js", ".cjs", ".py", ".sh", ".command"}
NOT_SCENE = {"node_modules", "qa", "sound"}
LIBRARY = {path.name for path in Path(__file__).parent.iterdir()}
TEXT = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
JS_COMMENT = re.compile(rf"({TEXT}|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/", re.DOTALL)
COMMENT = re.compile(rf"\"{{3}}.*?\"{{3}}|'{{3}}.*?'{{3}}|({TEXT})|#[^\n]*", re.DOTALL)
# Scripts that put something in the picture. The others a plan names are checks, and no scene imports those.
SCRIPT = re.compile(r"`(?:[^`\s]*/)?([\w-]+\.mjs|(?:build_(?:sky|world|crowd|signage|modular_set)|finish_fx"
                    r"|finish_surfaces|surface_effects|minecraft_look)\.py)`")
# effect: (how a plan says it, how code may call it). Wide on the code side: a false alarm is worse than a gap.
EFFECTS = {name: (re.compile(said, re.IGNORECASE), re.compile(made)) for name, (said, made) in {
    "dust": (r"\bdust\b|\bdusty (?:air|light|room)\b", r"(?i:(?<!in)dust|(?<!e)mote(?!l))"),
    "bloom": (r"\bbloom\b|\b(?:neon|soft) glow\b", r"(?i:bloom|glare|minecraft_look|star: ?true)"),
    "light shafts": (r"\blight (?:shafts?|beams?)\b|\b(?:shafts?|beams?) of (?:sun)?light\b|\bgod ?rays?\b|\bsunbeams?\b"
                     r"|\b(?:sun|light) ?rays?\b", r"(?i:shaft|beam|(?:god|sun|light)_?ray|volum)"),
    "sparks": (r"\b(?:sparks?|sparkles|embers)\b", r"(?i:spark|(?<![a-z])ember|magic_?light)"),
    "foam": (r"\bfoam\b", r"(?i:foam|froth|surf_|surfline|whitewater|tidal_surface)"),
    "splash": (r"\bsplash(?:es)?\b", r"(?i:splash|spray|droplet|tidal_surface)"),
    "rain": (r"\brain(?:s|drops?|fall|ing|storms?|y)?\b|\bdrizzl(?:es?|ing|y)\b|\b(?:downpours?|monsoon)\b",
             r"(?<![A-Za-z])(?i:rain)(?!bow)|(?<=[a-z])Rain(?!bow)|(?i:weather)"),
    "snow": (r"(?<!as )(?<!like )\bsnow(?:s|fall|flakes?|ing|storms?|y)?\b|\b(?:blizzard|sleet|flurry|flurries)\b",
             r"(?i:snow|flake|weather)"),
    "fog": (r"\b(?:fog|foggy|mist|misty|haze|hazy)\b", r"(?i:fog|mist(?!ak)|haz[ey]|volum)"),
    "steam or smoke": (r"\b(?:steam|smoke)\b", r"(?i:steam|smoke|puff)"),
    "lightning": (r"\blightning\b", r"(?i:lightning|weather)"),
}.items()}
# What a README runs: a block, or `node town.mjs`, but not a name alone
COMMAND = re.compile(r"(```.*?```|`[^`\s]+\s[^`]*`)|`[^`]*`", re.DOTALL)
SWITCHED_OFF = re.compile(r"[\w$]+['\"]?\s*[:=]\s*(?:[Ff]alse|null|None)\b")   # {rain: false}, scene.fog = null
# A heading over nothing we see: only words about sound, or a list of what not to do. Rain and sound is none.
SOUND = r"sounds?(?: effects?)?|sfx|music|songs?|audio|voices?|captions?|subtitles?|narration|ambien(?:ce|t)|foley"
NO_EFFECT = re.compile(
    rf"\b(?:not to do|to avoid)\b|^[\W\d]*(?:(?:approved )?adjustments|(?:avoid|do not|don['’]t|never|left out|not used)"
    rf"(?: (?:use|do|add|show|this|these|here|on purpose))*|(?=.*\b(?:{SOUND})\b)(?:(?:(?:room|place|background) (?=sounds?))?"
    rf"\b(?:{SOUND}|and|for|the|of|in|review|mix|plan|notes|cues|list|table|bed|per|by|shot|scene)\b[\W\d]*)+)\W*$",
    re.IGNORECASE)
WEATHER = r"(?:rain|raining|snow|snowing|snowfall|\w*storms?|drizzle|downpours?|showers?|hail|blizzard|sleet)"
STORM = re.compile(r"\b(?:thunder|hail)?storm(?:s|y)?\b|\bshowers?\b|\bhail\b", re.IGNORECASE)
# A no reaches to the next comma, or over a whole list: no sky, fog or smoke. No wind but rain, no coat in the snow stop it.
GO_ON = (r"(?!\s-\s|\b(?:but|then|while|when|until|because|just|only|instead"
         r"|(?:in|into|through|under|behind|at|from|with|out of) (?:the|a|an|this|his|her|their))\b)")
ITEM = rf"(?:\s+{GO_ON}\w[\w'’-]*){{1,7}}"
REST = rf"(?:{GO_ON}[^,:()–—])*"
LIST = rf"{ITEM}(?:,{ITEM})+,?\s+n?or\b{REST}"
# no fewer than 45 streaks, no matter how hard it rains, no snow before C20, it never stops raining
LIMIT = (r"(?!\s+(?:matter|stop(?:s|ped)?|let\b(?!\s+(?!(?:(?:the|any)\s+)?bloom\b)[^,]*\bbloom))\b"
         r"|(?:(?!\b(?:because|while|when|but)\b)[^,:()–—])*(?:\b(?:than|before|until)|[:(–—]\s*until)\b)")
WHOLE = r"(?:in|for|at|during) (?:this|any|every|each|all|either|both|the (?:whole|entire|film|video|movie|story))\b"
NOT_THERE = [re.compile(said, re.IGNORECASE) for said in (
    # bloom: off in every shot, fog: none needed, but not: dust stays off the faces, fog: none at home, red in the Nether
    r"\b(?:bloom|fog|haze|mist|[a-z]+(?:\s*:|\s+(?:is|are|stays?)))\s*"
    rf"(?:off\b(?!\s+(?!{WHOLE}|(?:as|so|since|because|throughout|everywhere|here|all|this)\b)\w)"
    rf"|none\b(?!\s+(?!{WHOLE})(?:in|on|over|near|before|until|after|of|at|from|during|inside|outside|under|behind|except|but"
    r"|for the|by (?:day|night))\b)|not used\b|no\b(?!\s+\w))",
    rf"\b(?:never|neither|nor|without|avoid|do(?:es)? not|\w+n['’]t)\b{LIMIT}(?:{LIST}|{REST})",
    rf"\b(?:no|not)\b{LIMIT}(?:{LIST}|(?:{GO_ON}(?!\b(?:and|with)\b)[^,:()–—])*)",
    # after the long rain, before the first snow, but not: after sunset rain falls, after the rain starts, before it stops
    r"\b(?:(after)|before)[\s-]+(?!(?:dark|dusk|dawn|sunset|sunrise|noon|midday|midnight|nightfall|night|school|lunch|dinner)\b)"
    r"(?:(?:the|a|an|that|this|last|\w+['’]s)\s+)*(?:(?!(?:the|a|an|it|he|she|they|we|when|there)\b)\w+\s+){0,2}"
    rf"{WEATHER}\b(?!\s+(?(1)(?:start|begin|fall|come|hit|set)s|(?:stop|end|let|clear)s))",
    rf"\b(?:{WEATHER}|fog|haze|mist)(?:(?:['’]s|\s+(?:is|was|are|were))\s+(?:(?:now|finally|almost|nearly|already|long)\s+)?"
    r"(?:over(?!\s+(?:the|a|an|his|her|their|our)\b)|gone|past)|\s+over(?=,|\W*$)"
    r"|\s+(?:(?:has|have|had)\s+(?:\w+\s+)?)?(?:passed|stopped|ended|cleared))\b",
    rf"\bstopped {WEATHER}\b",
    r"(?:(?<=dust|sand|fire)|(?<=dusty|sandy|magic)|(?<=meteor)|(?<=magical))[\s-]+(?:storms?|showers?)\b",
    r"\b(?:distant|faraway|far-off)\s+\w*storms?\b",
    rf"\b{WEATHER}[\s-]+(?:clouds?|capped|topped|caps?|globes?)\b")]
LEFT_OUT = re.compile(r"Left out:\s*(.+?)\W+Why\b[^\w\n]*\S+(?:[ \t]+\S+){2}", re.IGNORECASE)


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


def _asked(text: str) -> Iterator[str]:
    """The lines of a plan that ask for something: no comments, table headings or sections such as What NOT TO DO."""
    lines, skip, title = [line if active else "" for line, active in _visible_markdown(text)], 0, True
    for line, after in zip(lines, [*lines[1:], ""]):
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            if not skip or level <= skip:   # smaller headings below belong to the section
                skip = 0 if not NO_EFFECT.search(line) else 6 if title else level   # a title ends at the next heading
            title = False
        elif not skip and not TABLE_DIVIDER.fullmatch(after):
            yield line


def _parts(text: str) -> Iterator[tuple[str, str]]:
    """Its sentences and cells, each whole and without what it rules out, what is over and what only sounds like weather."""
    for part in re.split(r"""[|;]|<br\s*/?>|[.!?]["”’')*_]*\s""", text):
        left = part
        for gone in NOT_THERE:
            left = gone.sub(" ", left)
        yield part, left


def _effects_said(text: str) -> dict[str, str]:
    """Each effect word in a plan's own sentences, with the first sentence or cell that asks for it."""
    said = {}
    for line in _asked(text):
        for part, wanted in _parts(re.sub(r"`[^`]*`|\]\([^)]*\)", "", line)):
            for name, (words, _) in EFFECTS.items():
                if words.search(wanted):
                    said.setdefault(name, part.strip(" .-*"))
    return said


def _code(home: Path, kinds: set[str] = CODE) -> dict[Path, str]:
    """Every script under a folder, without its comments."""
    code = {}
    for here, inner, names in os.walk(home):
        inner[:] = [name for name in inner if name not in NOT_SCENE]
        for path in (Path(here) / name for name in names if Path(name).suffix in kinds):
            comment = JS_COMMENT if "js" in path.suffix else COMMENT
            code[path] = comment.sub(lambda found: found[1] or "", path.read_text(encoding="utf-8", errors="ignore"))
    return code


def _planned(folder: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Everything plans 06 and 07 promise, and of that what no code of the video has, both with the reason."""
    texts = {step: plan_text(folder, step) for step in (6, 7)}
    code = _code(folder / "04_three") | _code(folder / "11_finish")
    shared = _code(folder.parent / "shared")
    readme = {path: "\n".join(COMMAND.findall(text)) for path, text in _code(folder / "11_finish", {".md"}).items()}
    new = code | readme
    while new:   # of what a long film shares, only what this chapter names, itself or through another shared file
        said = "\n".join(new.values())
        new = {path: text for path, text in shared.items() if path not in code
               and re.search(rf"(?<![\w-]){re.escape(path.stem)}(?![\w-])", said)}
        code |= new
    own = "\n".join(text for path, text in code.items() if path.name not in LIBRARY)   # an unused copy makes nothing
    own = SWITCHED_OFF.sub("", own)

    def there(name: str) -> bool:
        if not name.endswith((".mjs", ".py")):   # the whole name, because start holds no star. A numbered copy counts
            return bool(re.search(rf"(?<![\w$]){re.escape(name)}(?!_?[^\W\d_])", own, re.IGNORECASE))
        used = re.compile(rf"(?<![\w-]){re.escape(name.removesuffix('.py'))}\b")
        return any(used.search(text) for path, text in (code | readme).items() if path.name != name)

    asked, gone, both = {}, {}, "\n".join(texts.values())
    for step, text in texts.items():
        for name in (name for line in _asked(text) for _, wanted in _parts(line) for name in SCRIPT.findall(wanted)):
            if (folder / "qa" / name).is_file():   # it checks the plan and makes no picture
                continue
            asked[name] = f"plan {step:02} names it and no code uses it"
            if not there(name):
                gone[name] = asked[name]
    listed = [row for row in table_rows(both, "Effect", "Look for") if _full(row["effect"])]
    for row in listed:
        look = [name for part in row["look for"].split(",") if _full(name := part.strip("`() "))]
        asked[row["effect"]] = ""
        if lost := [name for name in look if not there(name)]:
            gone[row["effect"]] = f"no code has {', '.join(lost)}"
        elif not look:
            gone[row["effect"]] = "its row does not say what to look for"
    said = {name: (step, part) for step, text in texts.items() for name, part in _effects_said(text).items()
            if (name, step) != ("dust", 6)}   # among props, dust is a surface
    for name, (step, part) in said.items():
        words, made = EFFECTS[name]
        asked[name] = f'plan {step:02} says "{part}" and no code has it'
        if not made.search(own) and not any(words.search(row["effect"]) for row in listed):
            gone[name] = asked[name]
    return asked, gone


def missing(folder: Path) -> list[str]:
    """What plans 06 and 07 promise and no code of the video has, unless the review log says why it was left out."""
    if lost := [PLAN_NAMES[step] for step in (6, 7) if not plan_text(folder, step)]:
        return [f"{name} is missing" for name in lost]
    log = folder / LOG
    excused = "\n".join(LEFT_OUT.findall(log.read_text(encoding="utf-8-sig") if log.is_file() else ""))
    return [f"{name} is planned but not there: {why}. Build it, or write in {LOG}: Left out: {name}. Why: ..."
            for name, why in _planned(folder)[1].items()
            if not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", excused, re.IGNORECASE)
            and not (name in EFFECTS and EFFECTS[name][0].search(excused))]


def _marks(folder: Path) -> list[tuple[str, str, str, bool]]:
    """The test frames that the plans promise: the check, its row, where that stands, and whether it must be that row."""
    world, light = plan_text(folder, 6), plan_text(folder, 7)
    want = [("shade", row["sunny place"], "plan 07") for row in table_rows(light, "Sunny place", "Sunny spot")
            if _full(row["sunny place"]) and not row["sunny spot"].lower().startswith("none")]
    magic = [row for row in table_rows(light, "Magic light") if _full(row["magic light"])]
    want += [("magic-light", row["magic light"], "plan 07") for row in magic]
    most = max(magic, key=lambda row: _number(row.get("sparks", "")), default={})
    if _number(most.get("sparks", "")):
        want.append(("magic-sparks", most["magic light"], "plan 07"))
    for row in magic:
        look = " ".join(left for _, left in _parts(row.get("glow or star", ""))).lower()
        want += [(check, row["magic light"], "plan 07") for check in ("glow", "star") if check in look or "both" in look]
    want += [("dust", row["effect"], where) for where, text in (("plan 06", world), ("plan 07", light))
             for row in table_rows(text, "Effect", "Look for")
             if EFFECTS["dust"][0].search(row["effect"]) or "roomdust" in row["look for"].lower()]
    some = [("shade-room", row["where"], "the story table")
            for row in table_rows(story(folder), "Where", "Wide and outdoors")
            if _full(row["where"]) and not row["wide and outdoors"].lower().startswith("yes")]
    for row in table_rows(light, "Light", "Kind"):
        kind = "; ".join(left for _, left in _parts(row["kind"]))
        white, wet = EFFECTS["snow"][0].search(kind), EFFECTS["rain"][0].search(kind) or STORM.search(kind)
        some += [(check, row["kind"], "plan 07") for check, there in (
            ("rain", wet), ("snow", white), ("wet-ground", wet or white)) if there]
    some += [("wear", row["star thing"], "plan 06") for row in table_rows(world, "Star thing")
             if _full(row["star thing"]) and row["star thing"].lower() != "far"]
    some += [(check, row["water"], "plan 06") for row in table_rows(world, "Water", "Mirror")
             if re.search(r"\d", row["mirror"]) for check in ("mirror", "edge")]
    # one frame in the whole film is enough for each kind in some
    once = {mark[0]: mark for mark in reversed(some)}.values()
    return [(*mark, True) for mark in want] + [(*mark, False) for mark in once]


def _new_video(folder: Path, hashes: dict[str, str]) -> list[str]:
    """What a new video also owes before its render: the world scan and the test frames."""
    owed, let, reports = [], let_off(folder), {}
    for tool in ("world_scan", "frame_checks"):
        path = folder / "qa" / f"{tool}.json"
        if not path.is_file():
            owed.append(f"qa/{tool}.json is missing: run {tool}.py")
            continue
        report = reports[tool] = read_json(path)
        owed += [f"{tool}: {' '.join(numbers([row]).split())}" for row in report["counts"]
                 if row["status"] in ("miss", "excused") and row["check"] not in let]
    if (scan := reports.get("world_scan")) and (
            scan["take_sha256"], scan["scene_sha256"]) != (hashes["take_sha256"], hashes["glb_sha256"]):
        owed.append("The world scan belongs to another take: run world_scan.py again")
    if frames := reports.get("frame_checks"):
        seen = {(check, spot["for"].strip().casefold()) for spot in frames["spots"]
                for check in (spot["check"], re.sub("^shade-.*", "shade", spot["check"]))}   # a sunset is a shade too
        owed += [f"The test frames have no {check} for {name} ({where}). Mark one in qa/marks.json and run "
                 f"frame_checks.py, or give the reason under {check} in an | Exception | Reason | table of {LOG}"
                 for check, name, where, same in _marks(folder) if check not in let
                 and ((check, name.casefold()) not in seen if same else check not in {done for done, _ in seen})]
        owed += [f"The test frame {name} is missing or changed: run frame_checks.py again"
                 for name, digest in frames["pictures"].items()
                 if not (folder / "qa" / name).is_file() or file_sha256(folder / "qa" / name) != digest]
    return owed


def _kept_blender(folder: Path) -> list[str]:
    """Approved plans that name a Blender finish keep it until the user says otherwise."""
    plan, log = plan_text(folder, 4), folder / LOG
    said = log.read_text(encoding="utf-8-sig") if log.is_file() else ""
    if (not re.search(r"blender|eevee", plan, re.IGNORECASE)
            or re.search(r"Three\.js from Step 4 to Step 13,? no Blender", plan, re.IGNORECASE)):
        return []
    answers = re.findall(r"^\W*(skip|keep) Blender:[ \t*_\"'“‘]*(\w[^\n]*)", said, re.IGNORECASE | re.MULTILINE)
    if answers and answers[-1][0].lower() == "skip" and not re.match(r"(?:no|not|don.?t|keep)\b", answers[-1][1], re.IGNORECASE):
        return []
    return [f"Plan 04 names Blender. Ask the user: Skip or Keep? Write the answer in {LOG}, as in: Skip Blender: \"Skip\""]


def _three_movie(base, review, plan, hashes):
    """The approved Three.js movie and its camera check, in the shape of a preview report."""
    movie, camera = base / review["movie"], read_json(base / review["camera"])
    cut, whole = read_json(movie), (plan["start"], plan["end"])
    same = all(record[k] == v for record in (cut, camera) for k, v in hashes.items())
    return dict(mode="preview", status="complete" if same and (camera["start"], camera["end"]) == whole else "another take",
                range_start=whole[0], range_end=whole[1], take_sha256=hashes["take_sha256"], findings=camera["findings"],
                video=movie.with_name("rough-cut.mp4"), video_sha256=cut["movie_sha256"])


def check(path, *, blend=None, take=None):
    """Return the judged rows of a review that may render, or raise FinishBlocked with everything still open.

    An export passes its own blend and take, so a review of another pair cannot open it.
    """
    path = Path(path).resolve()
    review, base = read_json(path), path.parent
    try:
        take_path = (base / review["take"]).resolve()
        plan, _, hashes = inputs(take_path)
        if drawn := "movie" in review:   # Three.js draws the finished film too, so there is no Blender evidence
            binding, motion = None, []
            preview = _three_movie(base, review, plan, hashes)
        else:
            binding, preview = (read_json(base / review[key]) for key in ("binding", "preview"))
            motion = [read_json(base / name) for name in review["motion"]]
        climax, notes, rows = base / review["climax"], review["shots"], list(review["findings"])
        finishing = None if drawn else Path(preview["blend"])
        saved = None if drawn else file_sha256(finishing)
        video = Path(preview["video"])
        reasons = []
        if drawn and (extra := [key for key in ("binding", "preview", "motion") if key in review]):
            reasons.append(f"Name either a Three.js movie or the Blender evidence, not both: take out {', '.join(extra)}")
        if blend not in (None, finishing) or take not in (None, take_path):
            reasons.append("This review is about another finishing file or take")
        if not drawn and (binding.get("type") != "Blender binding evidence" or any(binding[k] != v for k, v in hashes.items())
                          or binding["frames"] != plan["end"] - plan["start"] + 1):
            reasons.append("The binding does not prove this take: run three_handoff.py verify again")
        if (preview["mode"], preview["status"], preview["range_start"], preview["range_end"]) != (
                "preview", "complete", plan["start"], plan["end"]) or preview["take_sha256"] != hashes["take_sha256"]:
            reasons.append("The movie or the camera check belongs to another take: make both again" if drawn else
                           "The preview is not a complete run of this take: render --mode preview again")
        elif not video.is_file() or file_sha256(video) != preview["video_sha256"]:
            reasons.append("The preview movie is missing or changed")
        elif review["watched"] != preview["video_sha256"]:
            reasons.append("This review is about an earlier preview: watch the new one and judge it again")
        for name, record in () if drawn else (("binding", binding), ("preview", preview), *(("motion report", r) for r in motion)):
            if record["blend_sha256"] != saved:
                reasons.append(f"The {name} belongs to another version: the finishing file was saved again")
        if any(r["tool"] != "kreelux.motion_audit" or r["step"] != 1 for r in motion):
            reasons.append("Run the motion audit on every frame (step 1)")
        audited = {s["id"]: (s["start"], s["end"]) for r in motion for s in r["shots"]}
        shots = {s["id"]: (s["start"], s["end"]) for s in plan["shots"]}
        reasons += [f"The motion audit does not cover {i}" for i in shots if not drawn and audited.get(i) != shots[i]]
        reasons += [f"Write what the reviewer saw in {i}" for i in shots if not _filled(notes.get(i))]
        if not climax.is_file():
            reasons.append("The climax contact sheet is missing")
        if folder := episode(take_path):
            reasons += missing(folder) + (_kept_blender(folder) if drawn else [])
            if is_new(folder):
                reasons += _new_video(folder, hashes)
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
    parser.add_argument("episode", type=Path, nargs="?", help="after the word planned: the video's folder")
    args = parser.parse_args()
    if args.episode:
        folder = episode(args.episode)
        if str(args.review) != "planned" or not folder:
            parser.error(f"Use planned EPISODE. No video at {args.episode}")
        if gone := missing(folder):
            parser.exit(1, "".join(f"- {line}\n" for line in gone))
        print("No planned effect or tool is missing by name. The plans name:",
              ", ".join(sorted(_planned(folder)[0], key=str.lower)) or "none")
        if is_new(folder):
            print("Test frames they ask for:", ", ".join(f"{check} for {name}" for check, name, *_ in _marks(folder)) or "none")
        elif seen := table_rows(plan_text(folder, 7), "Effect", "Where"):
            print("This finds words, not pictures. Look for each of these in the film:",
                  *(f"- {row['effect']} ({row['where']})" for row in seen), sep="\n")
        return
    try:
        result = check(args.review)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    delegated = sum(row.get("approved_by") == "goal" for row in result["shipped"])
    print(f"READY: {result['logged']} logged, {len(result['shipped']) - delegated} accepted by the user, "
          f"{delegated} minor findings accepted by goal review")


if __name__ == "__main__":
    main()
