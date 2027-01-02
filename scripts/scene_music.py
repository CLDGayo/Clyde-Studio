# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Check a music plan's reasons, measure songs, and build the sound for master_audio.py --music and --room.

    uv run scene_music.py 03_audio/music.json 03_audio/take-words.json   # before the plan is approved
    uv run scene_music.py SONG [SONG ...]                                # after the download

The check proves the thinking was written down. It cannot tell whether a song is right.
Measurement places a song that the story already chose (references/scene-music.md).

The room plan holds one recorded sound for each place, from the first frame to the last. It may repeat, a song never:
[{"start": 0, "place": "beach", "file": "room/waves.ogg"}, {"start": 41.2, "place": "cave", "file": "room/cave.ogg"}]
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from master_audio import SR, db, load, speech_mask
from targets import episode, is_long, is_new, judge, reasons

UNDER, UNDER_OLD = 12.0, 16.0  # LU the music sits under the voice, cue by cue; older videos keep theirs
ROOM_UNDER = 24.0  # LU for a room sound: heard when the music stops, out of its way while it plays
CROSS = 0.5  # s in which the sound of one place turns into the next
EMPTY = 35.0  # dB under the voice where a phone plays next to nothing
HOLE = 1.5  # s
DEEP = "highpass=f=40:r=f32,highpass=f=40:r=f32"  # rumble nobody hears, but the limiter does
SWELL = 1.5  # s from the biggest moment in which the music may come closer to the words than FLOOR
FLOOR = 8.0  # dB RMS: never closer to the words than this
LICENCES = ("YouTube Audio Library License - Attribution not required", "Supplied by the user")
BASIS = ("heard by the user", "published", "measured", "guess")
BLOCK = SR // 20  # ponytail: 50 ms steps, about one frame; use 10 ms if hits look late
# Facts that place a song or shorten a list. As a reason they mean nobody chose.
NOT_A_REASON = re.compile(r"(?<![^\W\d_])(bpm|(?:up)?tempo|upbeat|beats?|dbs?|decibels?|lufs|popular|popularity|trending|tagged|mood tags?)\b"
                          r"|\d:\d\d|\d\s*(s|secs?|seconds?|%)(?!\w)", re.I)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def tokens(text):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", str(text or "").lower().replace("’", "'"))


def spoken_here(line, a, z, said):
    """Three or more consecutive spoken words, at least one of them inside the cue (or beside a wordless one)."""
    quote = tokens(line)
    here = [i for i, (_, s, e) in enumerate(said) if e > a and s < z]
    here = here or [i for i, (_, _, e) in enumerate(said) if e <= a][-1:] + [i for i, (_, s, _) in enumerate(said)
                                                                          if s >= z][:1]
    return len(quote) >= 3 and any(
        [w for w, _, _ in said[i:i + len(quote)]] == quote and any(i <= k < i + len(quote) for k in here)
        for i in range(len(said)))


def check(plan, words):
    """Every missing or lazy reason at once, or the cues as (start, end, cue) when the plan is complete."""
    bad, songs, cues, end = [], plan.get("songs") or {}, plan.get("cues") or [], float(plan.get("end") or 0)
    chosen = str(plan.get("user_choice") or "").strip()

    def said(item, key, where):
        text = str(item.get(key) or "").strip()
        if not text:
            bad.append(f"{where}: '{key}' is empty. Decide it from the story first.")
        return text

    def reason(item, key, where):
        text = said(item, key, where)
        if NOT_A_REASON.search(text):
            bad.append(f"{where}: '{key}' leans on “{NOT_A_REASON.search(text)[0]}”. Say what the song does for this "
                       "story; numbers and tags only place it or shorten the list.")
        return text

    said(plan, "point_of_view", "Music plan")
    said(plan, "least_sure", "Music plan")
    hole, swell = plan.get("hole"), plan.get("swell")
    if hole and not (isinstance(hole, list) and len(hole) == 2 and all(isinstance(t, (int, float)) for t in hole)
                     and 0 <= hole[0] < hole[1] <= min(end, hole[0] + HOLE + 1e-9)):
        bad.append(f"hole: the one planned moment without music or room is [start, end], at most {HOLE} s.")
    if swell and not (isinstance(swell, dict) and isinstance(swell.get("at"), (int, float))
                      and end * 2 / 3 <= swell["at"] < end):
        bad.append('swell: write {"at": 134.6}, the second in which the biggest thing first shows, in the last third.')
    try:
        float(plan.get("under", UNDER))
    except (TypeError, ValueError):
        bad.append(f"under: how far the music sits under the voice is a number, such as {UNDER:g}. Or leave it out.")
    starts = [c.get("start") for c in cues] + [end]
    if len(starts) < 2 or starts[0] != 0 or not all(isinstance(a, (int, float)) and a < z
                                                    for a, z in zip(starts, starts[1:])):
        raise ValueError("Cue starts must begin at 0 and rise, all before 'end' (the film's length in seconds).")
    used = list(dict.fromkeys(c.get("song") for c in cues if c.get("song")))
    if len(used) < 2 and not chosen:
        bad.append("One song for the whole video. Follow the story, or quote the user in user_choice.")
    for key in used:
        song = songs.get(key)
        if not song:
            bad.append(f"{key}: not listed in songs.")
            continue
        said(song, "title", key), said(song, "artist", key), said(song, "expect", key), reason(song, "why", key)
        basis = said(song, "basis", key).lower()
        if basis and (not basis.startswith(BASIS) or basis.startswith("published") and "http" not in basis):
            bad.append(f"{key}: start 'basis' with one of {BASIS}; 'published' needs its link. You cannot hear.")
        if song.get("licence") not in LICENCES:
            bad.append(f"{key}: licence must be one of {LICENCES}; uploads carry no credit.")
        lost = {(o.get("title") or "").strip().lower(): " ".join(tokens(o.get("why")))
                for o in song.get("turned_down") or []}
        lost = {t: w for t, w in lost.items() if t and w and t != str(song.get("title")).strip().lower()}
        if len(set(lost.values())) < 2 and not chosen:
            bad.append(f"{key}: name two real rivals in turned_down, each with its own reason for losing.")
    flat = [(t, w["start"], w["end"]) for w in words for t in tokens(w["word"])]
    rows, seen, says = [], set(), {}
    for cue, z in zip(cues, starts[1:]):
        a, key = cue["start"], cue.get("song")
        where = f"{key or 'silence'} at {a:g}-{z:g} s"
        said(cue, "scene", where)
        text = " ".join(tokens(reason(cue, "music_says", where)))
        if text and text in says:
            bad.append(f"{where}: says the same as {says[text]}. Two scenes, two reasons.")
        says[text] = where
        if not spoken_here(cue.get("line"), a, z, flat):
            bad.append(f"{where}: 'line' must quote three or more words spoken in this scene.")
        if not key:
            said(cue, "hear", where)
        elif key in seen:
            said(cue, "changed", where)
        seen.add(key)
        rows.append((a, z, cue))
    need(not bad, "The music plan is not ready:\n- " + "\n- ".join(bad))
    return rows


def lufs(x):
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                          "-af", "ebur128", "-f", "null", "-"], input=x.astype("<f4").tobytes(),
                         capture_output=True, check=True).stderr.decode()
    return float(re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", log.split("Summary:")[-1])[1])


def measure(x):
    """Level curve, stops (0.3 s or more, 15 dB under the median) and changes of 5 dB or more between seconds."""
    n = len(x) // BLOCK
    power = np.mean(np.square(x[:n * BLOCK]).reshape(n, -1), 1) + 1e-9
    level = 10 * np.log10(power)
    quiet = np.r_[False, level < np.median(level) - 15, False]
    stops = np.flatnonzero(np.diff(quiet.astype(int))).reshape(-1, 2)
    change = np.zeros(n)
    for i in range(20, n - 20):
        change[i] = 10 * np.log10(power[i:i + 20].mean() / power[i - 20:i].mean())
    size, changes = np.abs(change), []
    while n and size.max() >= 5:
        i = int(size.argmax())
        changes.append([round(i / 20, 2), round(float(change[i]), 1)])
        size[max(0, i - 60):i + 60] = 0
    return {"seconds": round(n / 20, 1),
            "level_db_every_4s": [round(float(10 * np.log10(power[i:i + 80].mean()))) for i in range(0, n, 80)],
            "stops": [[float(a) / 20, float(z) / 20] for a, z in stops if z - a >= 6],
            "changes": sorted(changes)}


def level(x: np.ndarray) -> np.ndarray:
    """dB of the average power in the second round every 10 ms."""
    total = np.r_[0, np.cumsum(np.mean(np.square(x), 1))]
    at = np.arange(0, len(x), SR // 100)
    a, z = np.maximum(at - SR // 2, 0), np.minimum(at + SR // 2, len(x))
    return 10 * np.log10(np.maximum(total[z] - total[a], 0) / (z - a) + 1e-20)


def empty(curve: np.ndarray, voice_db: float, hole: list[float] | None = None) -> list[list[float]]:
    """Each [start, end] of 0.3 s or more, outside the planned hole, with nothing to hear under the voice."""
    low = curve <= voice_db - EMPTY
    at = np.arange(len(low)) / 100
    if hole:
        low &= (at < hole[0]) | (at > hole[1])
    edges = np.flatnonzero(np.diff(np.r_[False, low, False].astype(int))).reshape(-1, 2)
    return [[float(a), float(z)] for a, z in edges / 100 if z - a >= 0.3]


def rise(curve: np.ndarray, at: float) -> float:
    """dB the first second of the moment stands above the usual level and above two to four seconds before it.
    The music may build up to the moment. What is over before it does not count, nor what was loud all along."""
    i = round(at * 100)
    before = curve[max(0, i - 400):i - 200]
    return round(float(curve[min(i + 50, len(curve) - 1)] - max(np.median(curve), np.median(before))), 1)


def judged(path: Path, seconds: float, found: dict[str, float | None]) -> list[dict]:
    """The numbers of a new video's sound against references/targets.md."""
    folder = episode(path)
    let = reasons(folder) if folder else {}
    return [judge(check, value, let, is_long(path, seconds)) for check, value in found.items()]


def lasting(x: np.ndarray, n: int) -> np.ndarray:
    """n samples of a recording. It repeats with its end melting into its start, so nobody hears the seam."""
    if len(x) >= n:
        return x[:n]
    k = min(SR, len(x) // 4)
    up = np.sin(np.linspace(0, np.pi / 2, k))[:, None]
    turn = x[:len(x) - k].copy()
    turn[:k] = turn[:k] * up + x[len(x) - k:] * up[::-1]
    return np.tile(turn, (-(-n // len(turn)), 1))[:n]


def room_sound(plan_file: Path, voice: np.ndarray, words: list[dict] | None, n: int,
               songs: set[Path]) -> tuple[np.ndarray, list[dict]]:
    """The sound of every place at mix level, from the first to the last of n samples, and one report row per place."""
    places = json.loads(Path(plan_file).read_text())
    need(isinstance(places, list) and places and all(isinstance(p, dict) for p in places),
         "The room plan is a list of places, each with start, place and file.")
    starts = [p.get("start") for p in places] + [n / SR]
    need(all(isinstance(a, (int, float)) for a in starts) and starts[0] == 0
         and all(a < z for a, z in zip(starts, starts[1:])),
         f"Room sounds must begin at 0 and rise, all before the film's end, here {n / SR:.2f} s.")
    mask = speech_mask(voice, words)
    heard = mask & speech_mask(voice)   # word times often begin a moment before the voice
    whole, air, rows = lufs(voice[mask]), np.zeros((n, 2)), []
    for p, a, z in zip(places, starts, starts[1:]):
        name = f"{p.get('place') or 'room'} at {a:g}-{z:g} s"
        path = Path(plan_file).parent / str(p.get("file") or "")
        need(path.is_file(), f"{name}: missing file {p.get('file')!r}.")
        folders = os.path.relpath(path.resolve(), Path(plan_file).resolve().parent).lower().split(os.sep)[:-1]
        need(path.resolve() not in songs and "music" not in folders,
             f"{name}: {path.name} is a song or lies in a folder named music, and music never repeats. "
             "Use a recording of the place, from another folder.")
        x = load(path, DEEP)
        x /= np.abs(x).max() + 1e-9  # many room recordings are too quiet for the loudness gate
        loud = lufs(x)
        need(loud > -70, f"{name}: {path.name} is silent or under 0.4 s.")
        under = p.get("under", ROOM_UNDER)
        need(isinstance(under, (int, float)) and under >= FLOOR,
             f"{name}: 'under' is a number, how far it sits below the voice, {FLOOR:g} or more, such as {ROOM_UNDER:g}. "
             "Or leave it out.")
        i, j = round(a * SR), min(round((z + CROSS) * SR), n)
        t = np.arange(j - i) / SR
        ramp = [np.sin(np.pi / 2 * np.clip(edge / fade, 0, 1))
                for edge, fade in ((t, CROSS if i else 0.01), (t[-1] - t, CROSS if z < n / SR else 0.01))]
        part = lasting(x, j - i) * (10 ** ((whole - under - loud) / 20) * ramp[0] * ramp[1])[:, None]
        spoken = np.flatnonzero(heard[i:round(z * SR)])   # judged by every 2 s of words, so a quiet scene counts for itself
        gap = round(min(float(db(voice[i:j][at]) - db(part[at])) for at in
                        np.array_split(spoken, -(-len(spoken) // (2 * SR)))), 1) if len(spoken) > SR // 4 else None
        need(gap is None or gap >= FLOOR, f"{name} is only {gap} dB under the words there. Raise its 'under'.")
        air[i:j] += part
        rows.append({"place": p.get("place"), "story": [a, round(z, 2)], "under_voice_lu": under, "under_voice_db": gap,
                     "times_played": round((j - i) / len(x), 1)})
    return air, rows


def build(plan_file, voice, words, n):
    """The finished music at mix level (at least n samples, to the film's end) and one report row per cue."""
    plan_file = Path(plan_file)
    plan = json.loads(plan_file.read_text())
    cues, songs = check(plan, words), plan.get("songs", {})
    need(n / SR <= plan["end"] + 0.1, f"The voice or SFX runs to {n / SR:.2f} s, past 'end' ({plan['end']} s).")
    n = max(n, round(plan["end"] * SR))
    voice = np.pad(voice, ((0, n - len(voice)), (0, 0)))
    mask = speech_mask(voice, words)
    whole = lufs(voice[mask])
    word_at = lambda t: next((w["word"] for w in words if w["end"] >= t), None)  # noqa: E731
    swell = plan.get("swell") or {}
    pcm, facts, bed, rows, last = {}, {}, np.zeros((n, 2)), [], None
    for a, z, cue in cues:
        key = cue.get("song")
        name = f"{key or 'silence'} at {a:g}-{z:g} s"
        row = {"song": key and songs[key]["title"], "story": [a, z]}
        rows.append(row)
        if not key:
            row["words_in_silence"] = " ".join(w["word"] for w in words if w["end"] > a and w["start"] < z)
            last = None
            continue
        if key not in pcm:
            path = plan_file.parent / str(songs[key].get("file") or "")
            need(path.is_file(), f"{key}: missing file {songs[key].get('file')!r}.")
            pcm[key] = load(path)
            facts[key] = measure(pcm[key])
        need(len(cue.get("hit") or []) == 2, f"{name}: 'hit' is [second in the song, second in the video].")
        at, lands = cue["hit"]
        i, j = round(a * SR), min(round(z * SR), n)
        shift = round((at - lands) * SR)
        need(a <= lands <= z and i + shift >= 0 and j + shift <= len(pcm[key]),
             f"{name}: the hit must be inside the cue and the song long enough to cover it.")
        need(not last or last[0] != key or i + shift >= last[2] or j + shift <= last[1],
             f"{name} repeats the passage just heard. Never loop; go on in the song or change it.")
        last = (key, i + shift, j + shift)
        x = pcm[key][i + shift:j + shift]
        move = shift / SR
        stops = [[max(s - move, a), min(e - move, z)] for s, e in facts[key]["stops"] if e - move > a and s - move < z]
        loud = lufs(x)
        need(loud > -70, f"{name}: under 0.4 s, or silent in the song. Lengthen the cue or move its hit.")
        # A stop is quiet against the whole song. A bare intro that is even within this passage is not one.
        need(all(e - s < 2 or db(x[round((s - a) * SR):round((e - a) * SR)]) > loud - 15 for s, e in stops),
             f"{name}: the song itself falls silent for 2 s or more at {stops}. "
             "Use another passage or plan a silence.")
        t = np.arange(i, j) / SR
        spoken = mask[i:j]
        scene = lufs(voice[i:j][spoken]) if spoken.sum() > SR else whole
        # Follow the voice down in a quiet scene, never up in a shouted one.
        gain = min(whole, scene) - float(plan.get("under", UNDER if is_new(plan_file) else UNDER_OLD)) - loud
        shape = np.array(sorted(cue.get("shape") or [[a, 0]]), float)
        fade_in, fade_out = (max(f, 0.005) for f in cue.get("fade") or (0.03, 0.5))
        ramp = np.clip(np.minimum((t - a) / fade_in, (z - t) / fade_out), 0, 1)
        part = x * (10 ** ((gain + np.interp(t, shape[:, 0], shape[:, 1])) / 20) * ramp)[:, None]
        if swell:
            spoken = spoken & ((t < swell["at"]) | (t > swell["at"] + SWELL))
        gap = round(float(db(voice[i:j][spoken]) - db(part[spoken])), 1) if spoken.any() else None
        need(gap is None or gap >= FLOOR, f"{name} is only {gap} dB under the words. Lower its shape.")
        bed[i:j] = part
        row.update(gain_db=round(gain, 1), under_voice_db=gap, word_at_hit=word_at(lands),
                   song_stops=[[round(s, 2), round(e, 2), word_at(s)] for s, e in stops],
                   song_changes=[[round(s - move, 2), d, word_at(s - move)] for s, d in facts[key]["changes"]
                                 if a < s - move < z])
    if swell.get("file"):
        path = plan_file.parent / str(swell["file"])
        need(path.is_file(), f"swell: missing file {swell['file']!r}.")
        need(path.resolve() not in {(plan_file.parent / str(s.get("file") or "")).resolve() for s in songs.values()},
             f"swell: {path.name} is a song of this plan, and music never repeats. Use one recorded low hit.")
        x = np.pad(load(path), ((0, SR), (0, 0)))
        size = np.abs(x).max(1)
        x = x[max(0, int(np.argmax(size > size.max() / 10)) - SR // 200):]  # its sound meets the frame, not its lead-in
        i = round(swell["at"] * SR)
        x = x[:n - i] * 10 ** ((db(voice[mask]) - db(x[:SR])) / 20)
        free = round(SWELL * SR)
        if (later := np.flatnonzero(mask[i + free:i + len(x)])).size:  # it is gone when somebody speaks again
            x = x[:free + later[0]]
            x *= np.clip(np.arange(len(x), 0, -1) / (SR / 2), 0, 1)[:, None]
        bed[i:i + len(x)] += x
    return bed, rows


def main(args):
    if not args or args[0].endswith(".json") and len(args) != 2:
        sys.exit(__doc__)
    if args[0].endswith(".json"):
        plan, words = (json.loads(Path(p).read_text()) for p in args)
        try:
            rows = check(plan, words)
        except ValueError as exc:
            sys.exit(str(exc))
        if (is_new(args[0]) and not plan.get("swell")
                and not judged(args[0], plan["end"], {"swell": None})[0]["reason"]):
            print("Note: the music plan names no 'swell': the first frame of the biggest thing in the last third, "
                  "where music and deep bass rise. Add it, or write a reason.")
        for a, z, cue in rows:
            song = plan["songs"][cue["song"]]["title"] if cue.get("song") else f"no music, only {cue['hear']}"
            print(f"{a:6.1f}-{z:6.1f}  {song}: {cue['music_says']}")
        print(f"Least sure: {plan['least_sure']}\nThe music plan is complete. Nobody has judged the taste yet.")
        return
    for path in args:
        print(json.dumps({"song": Path(path).name, **measure(load(path))}))


if __name__ == "__main__":
    main(sys.argv[1:])
