# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Check a music plan's reasons, measure songs, and build the music for master_audio.py --music.

    uv run scene_music.py 03_audio/music.json 03_audio/take-words.json   # before the plan is approved
    uv run scene_music.py SONG [SONG ...]                                # after the download

The check proves the thinking was written down. It cannot tell whether a song is right.
Measurement places a song that the story already chose (references/scene-music.md).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from master_audio import SR, db, load, speech_mask

UNDER = 16.0  # LU the music sits under the voice, cue by cue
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
        gain = min(whole, scene) - float(plan.get("under", UNDER)) - loud
        shape = np.array(sorted(cue.get("shape") or [[a, 0]]), float)
        fade_in, fade_out = (max(f, 0.005) for f in cue.get("fade") or (0.03, 0.5))
        ramp = np.clip(np.minimum((t - a) / fade_in, (z - t) / fade_out), 0, 1)
        part = x * (10 ** ((gain + np.interp(t, shape[:, 0], shape[:, 1])) / 20) * ramp)[:, None]
        gap = round(float(db(voice[i:j][spoken]) - db(part[spoken])), 1) if spoken.any() else None
        need(gap is None or gap >= FLOOR, f"{name} is only {gap} dB under the words. Lower its shape.")
        bed[i:j] = part
        row.update(gain_db=round(gain, 1), under_voice_db=gap, word_at_hit=word_at(lands),
                   song_stops=[[round(s, 2), round(e, 2), word_at(s)] for s, e in stops],
                   song_changes=[[round(s - move, 2), d, word_at(s - move)] for s, d in facts[key]["changes"]
                                 if a < s - move < z])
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
        for a, z, cue in rows:
            song = plan["songs"][cue["song"]]["title"] if cue.get("song") else f"no music, only {cue['hear']}"
            print(f"{a:6.1f}-{z:6.1f}  {song}: {cue['music_says']}")
        print(f"Least sure: {plan['least_sure']}\nThe music plan is complete. Nobody has judged the taste yet.")
        return
    for path in args:
        print(json.dumps({"song": Path(path).name, **measure(load(path))}))


if __name__ == "__main__":
    main(sys.argv[1:])
