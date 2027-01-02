"""scene_music regression on synthetic sound, no Blender needed.

uv run --with numpy python tests/test_scene_music.py
"""

import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from master_audio import SR, db, load, mix  # noqa: E402
from scene_music import build, check, empty, judged, lasting, level, lufs, measure, rise, room_sound  # noqa: E402

rng = np.random.default_rng(7)
END, WORDS = 24.0, [{"word": f"W{k},", "start": float(k), "end": k + 0.6} for k in range(20)]


def write(path, x):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_f32le", str(path)], input=x.astype("<f4").tobytes(), check=True)


def noise(seconds, level):
    return np.repeat(rng.normal(0, level, (round(seconds * SR), 1)), 2, 1)


def at(x, a, z):
    return x[round(a * SR):round(z * SR)]


def song(title, name):
    return {"title": title, "artist": "Example Artist", "file": name, "basis": "guess: from the title",
            "licence": "YouTube Audio Library License - Attribution not required",
            "why": f"{title} is small and stubborn, like a boy insisting he is fine", "expect": "steady throughout",
            "turned_down": [{"title": "Rival One", "why": "treats his problem as a joke"},
                            {"title": "Rival Two", "why": "gives the ending away"}]}


def cue(start, key, hit=None, **more):
    k = int(start)
    return {"start": start, "song": key, "line": f"w{k} w{k + 1} w{k + 2}", "scene": f"scene {k}",
            "music_says": f"he will not admit thing {'abcdefghijklmnopqrstuvwxyz'[k]}", "hit": hit, **more}


PLAN = {"point_of_view": "The music is the only one that knows he misses it.", "least_sure": "The return at the end.",
        "end": END, "songs": {"home": song("Home Song", "home.wav"), "away": song("Away Song", "away.wav")},
        "cues": [cue(0, "home", [1, 0]), cue(6, None, hear="the wind"), cue(9, "away", [2, 9]),
                 cue(12, "home", [20, 13], changed="he is alone now"),
                 cue(15, "away", [12, 15], changed="he shouts back"),
                 {**cue(18, "home", [22, 18], changed="the shadow is back", shape=[[20, 0], [20.2, 6]], fade=[0.01, 0.01]),
                  "line": "w17 w18 w19"}]}


def episode(folder, rules):
    (folder / "01_formula").mkdir(parents=True)
    (folder / "01_formula/beat-table.md").write_text(f"Rules: {rules}\n")
    return folder


with TemporaryDirectory() as tmp:
    tmp = episode(Path(tmp).resolve(), "old")  # an older video: everything down to NEW VIDEOS keeps its rules
    # Home: a 1 s stop at 10 s and a 12 dB rise at 20 s. Away: 12 dB louder, with a 2.5 s stop at 30 s.
    home, away = noise(45, 0.02), noise(45, 0.08)
    home[10 * SR:11 * SR] = 0
    home[20 * SR:] *= 4
    away[30 * SR:round(32.5 * SR)] = 0
    write(tmp / "home.wav", home), write(tmp / "away.wav", away)
    facts = measure(home)
    assert facts["seconds"] == 45 and np.allclose(facts["stops"], [[10, 11]], atol=0.1), facts
    assert any(abs(t - 20) <= 0.1 and abs(d - 12) < 1 for t, d in facts["changes"]), facts

    # Voice: 0.6 s bursts each second to 20 s, 12 dB quieter in 12-15 s and 6 dB louder in 15-18 s.
    t = np.arange(20 * SR) / SR
    size = np.where((t >= 12) & (t < 15), 0.05, np.where((t >= 15) & (t < 18), 0.4, 0.2))
    voice = np.repeat((size * np.sin(2 * np.pi * 300 * t) * (t % 1 < 0.6))[:, None], 2, 1)
    write(tmp / "voice.wav", voice)
    (tmp / "words.json").write_text(json.dumps(WORDS))

    def run(plan):
        (tmp / "music.json").write_text(json.dumps(plan))
        return build(tmp / "music.json", voice, WORDS, len(voice))

    bed, rows = run(PLAN)
    assert len(bed) == END * SR and not at(bed, 6, 9).any()  # to the film's end; a planned silence is exactly nothing
    assert rows[1]["words_in_silence"] == "W6, W7, W8,"
    normal = db(at(bed, 1, 5))
    assert abs(normal - db(at(bed, 10, 11))) < 1  # a 12 dB louder file does not play louder
    assert abs(normal - 12 - db(at(bed, 12.1, 14.4))) < 2  # the music follows a quiet voice down
    assert db(at(bed, 15.5, 17)) - normal < 4  # and does not follow a shout up
    assert db(at(bed, 13.1, 14)) - db(at(bed, 12.2, 12.9)) > 10  # the song's rise lands on its hit
    assert abs(db(at(bed, 21, 23)) - db(at(bed, 18.5, 19.9)) - 6) < 0.5  # the lift after the last word
    assert all(r["under_voice_db"] >= 8 for r in rows if r["song"]), rows
    out, _ = mix(np.pad(voice, ((0, len(bed) - len(voice)), (0, 0))), bed, words=WORDS, bed_under=None)
    assert np.allclose(at(out, 21, 23), at(bed, 21, 23))  # no second gain on levelled cues

    def refused(message, change):
        plan = copy.deepcopy(PLAN)
        change(plan)
        try:
            run(plan)
        except ValueError as exc:
            assert message in str(exc), (message, str(exc))
            return
        raise AssertionError(f"accepted a plan that should fail with: {message}")

    refused("'point_of_view' is empty", lambda p: p.update(point_of_view=" "))
    refused("'least_sure' is empty", lambda p: p.pop("least_sure"))
    refused("'music_says' is empty", lambda p: p["cues"][0].update(music_says=""))
    refused("'hear' is empty", lambda p: p["cues"][1].pop("hear"))
    refused("'changed' is empty", lambda p: p["cues"][3].pop("changed"))
    for lazy in ("It has the right tempo", "The beat matches the scene", "Popular and upbeat", "Tagged Dramatic",
                 "128 BPM", "128bpm", "Uptempo and fun", "It swells at 0:56", "The drop at 25.7 s fits"):
        refused("leans on", lambda p: p["songs"]["home"].update(why=lazy))
        refused("leans on", lambda p: p["cues"][0].update(music_says=lazy))
    refused("says the same as", lambda p: p["cues"][2].update(music_says=p["cues"][0]["music_says"].upper() + "."))
    refused("'line' must quote", lambda p: p["cues"][0].update(line="w9 w10 w11"))
    refused("'line' must quote", lambda p: p["cues"][0].update(line="w0 w1"))
    refused("two real rivals", lambda p: p["songs"]["home"]["turned_down"].pop())
    refused("two real rivals", lambda p: p["songs"]["home"]["turned_down"][1].update(why="Treats his problem as a joke!"))
    refused("two real rivals", lambda p: p["songs"]["home"]["turned_down"][1].update(title="home song"))
    refused("start 'basis'", lambda p: p["songs"]["home"].update(basis="it sounds tender"))
    refused("needs its link", lambda p: p["songs"]["home"].update(basis="published: a review"))
    refused("licence must be", lambda p: p["songs"]["home"].update(licence="Creative Commons Attribution 4.0"))
    refused("One song for the whole video", lambda p: [c.update(song="home") for c in p["cues"] if c["song"]])
    refused("not listed", lambda p: p["songs"].pop("away"))
    refused("begin at 0 and rise", lambda p: p["cues"][0].update(start=0.5))
    refused("begin at 0 and rise", lambda p: p["cues"].reverse())
    refused("begin at 0 and rise", lambda p: p.update(end=17))
    refused("under: how far", lambda p: p.update(under=None))
    refused("past 'end'", lambda p: p.update(end=19))
    refused("missing file", lambda p: p["songs"]["home"].update(file="gone.wav"))
    refused("long enough to cover it", lambda p: p["cues"][0].update(hit=[41, 0]))
    refused("long enough to cover it", lambda p: p["cues"][0].update(hit=[9, 8]))
    refused("falls silent for 2 s", lambda p: p["cues"][2].update(hit=[29.8, 9]))
    refused("under 0.4 s, or silent", lambda p: p["cues"][2].update(hit=[30.0, 9], start=9) or p["cues"][3].update(start=11))
    refused("dB under the words", lambda p: p["cues"][0].update(shape=[[0, 14]]))
    refused("repeats the passage", lambda p: p["cues"][2].update(song="home", hit=[17, 9], changed="x"))
    try:  # every problem in one message, so one rewrite can fix them all
        check({**PLAN, "point_of_view": "", "least_sure": ""}, WORDS)
        raise AssertionError("accepted an empty plan")
    except ValueError as exc:
        assert "point_of_view" in str(exc) and "least_sure" in str(exc)
    # A story word is not a lazy reason. A quiet, even opening is not a stop. Shape points may come in any order.
    fair = copy.deepcopy(PLAN)
    fair["songs"]["home"]["why"] = "His heartbeat is the only thing he hears"
    bare = noise(45, 0.08)
    bare[:20 * SR] /= 10
    write(tmp / "bare.wav", bare)
    fair["songs"]["away"]["file"] = "bare.wav"
    fair["cues"][5]["shape"].reverse()
    assert np.allclose(at(run(fair)[0], 18, 24), at(bed, 18, 24))
    # The user's own pick needs no rivals and may run the whole film. A wordless cue quotes the line beside it.
    own = copy.deepcopy(PLAN)
    own["user_choice"] = "use Home Song"
    own["songs"]["home"].update(turned_down=[], licence="Supplied by the user")
    own["cues"] = [cue(0, "home", [21, 0]), {**cue(20, None, hear="wind"), "line": "w17 w18 w19"}]
    assert len(check(own, WORDS)) == 2

    # The guide's own example passes: speak each quoted line at its cue.
    guide = (SCRIPTS.parent / "references" / "scene-music.md").read_text()
    example = json.loads(guide.split("```json\n")[1].split("```")[0])
    lines = [{"word": w, "start": c["start"] + k / 5, "end": c["start"] + k / 5 + 0.1}
             for c in example["cues"] for k, w in enumerate(c["line"].split())]
    assert len(check(example, lines)) == len(example["cues"])

    # Command lines: the plan check, the mix, and one clear line for a refused plan or a wrong pair of options.
    def cli(script, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)

    (tmp / "music.json").write_text(json.dumps(PLAN))
    good = cli("scene_music.py", tmp / "music.json", tmp / "words.json")
    assert good.returncode == 0 and "Nobody has judged the taste yet." in good.stdout and "only the wind" in good.stdout
    assert json.loads(cli("scene_music.py", tmp / "home.wav").stdout)["song"] == "home.wav"
    base = ("--voice", tmp / "voice.wav", "--words", tmp / "words.json", "--music", tmp / "music.json")
    mixed = cli("master_audio.py", *base, "--output", tmp / "mix.wav")
    report = json.loads((tmp / "mix.wav.master.json").read_text())
    assert mixed.returncode == 0, mixed.stderr
    assert len(report["mix"]["music"]) == 6 and len(load(tmp / "mix.wav")) == END * SR
    assert db(at(load(tmp / "mix.wav"), 8.7, 8.9)) < -70  # silence survives mastering
    assert cli("master_audio.py", *base, "--bed", tmp / "home.wav", "--output", tmp / "a.wav").returncode == 2
    assert cli("master_audio.py", *base[:2], *base[4:], "--output", tmp / "a.wav").returncode == 2
    (tmp / "music.json").write_text(json.dumps({**PLAN, "least_sure": ""}))
    lazy = cli("master_audio.py", *base, "--output", tmp / "a.wav")
    assert lazy.returncode == 2 and "least_sure" in lazy.stderr and "Traceback" not in lazy.stderr
    assert cli("scene_music.py", tmp / "music.json", tmp / "words.json").returncode == 1
    assert not (tmp / "a.wav").exists()
    old = cli("master_audio.py", "--voice", tmp / "voice.wav", "--bed", tmp / "home.wav", "--output", tmp / "old.wav")
    assert old.returncode == 0 and "approved existing mix" in old.stderr, old.stderr

    # NEW VIDEOS. The music sits 12 LU under the voice, not 16. A number in the plan still wins.
    new = episode(tmp / "new", "new")
    for name in ("home", "away"):
        (new / f"{name}.wav").symlink_to(tmp / f"{name}.wav")

    def plan(**more):
        (new / "music.json").write_text(json.dumps({**PLAN, **more}))
        return new / "music.json"

    louder, _ = build(plan(), voice, WORDS, len(voice))
    assert abs(db(at(louder, 1, 5)) - normal - 4) < 0.1
    assert np.allclose(build(plan(under=16), voice, WORDS, len(voice))[0], bed)

    # A short recording lasts as long as its place, without a click where it starts again.
    tone = np.repeat(np.sin(2 * np.pi * 50 * np.arange(3 * SR) / SR)[:, None], 2, 1)
    long = lasting(tone, 10 * SR)
    assert len(long) == 10 * SR and np.abs(np.diff(long[:, 0])).max() < 0.02
    assert np.array_equal(lasting(tone, SR), tone[:SR])

    # One recorded sound for each place, from the first to the last sample. The next one starts where the place changes.
    write(new / "beach.wav", noise(5, 0.0001))  # 5 s for 10 s, and so quiet that its raw loudness is under the gate
    cricket = np.repeat(np.sin(2 * np.pi * 4000 * np.arange(6 * SR) / SR)[:, None], 2, 1)
    write(new / "night.wav", cricket)
    PLACES = [{"start": 0, "place": "beach", "file": "beach.wav"},
              {"start": 10, "place": "night", "file": "night.wav", "under": 28}]

    def places(rows):
        (new / "room.json").write_text(json.dumps(rows))
        return new / "room.json"

    air, rows = room_sound(places(PLACES), voice, WORDS, len(bed), {(new / "home.wav").resolve()})
    assert len(air) == len(bed) and [r["story"] for r in rows] == [[0, 10], [10, END]]
    assert level(air).min() > db(voice[:12 * SR]) - 35 and np.abs(at(air, 0.01, 0.02)).max() > 0
    whole = lufs(np.concatenate([at(voice, w["start"], w["end"]) for w in WORDS]))
    # A pure tone adds up in its seams, by 0.4 to 0.5 LU here, and ffmpeg prints steps of 0.1.
    assert abs(whole - 24 - lufs(at(air, 1, 9))) < 0.5 and abs(whole - 28 - lufs(at(air, 11, 23))) < 0.65
    assert abs(db(at(air, 10.2, 10.3)) - db(at(air, 9, 9.9))) < 3  # no hole while one turns into the other

    def no_room(message, rows, spoken=voice):
        try:
            room_sound(places(rows), spoken, WORDS, len(bed), {(new / "home.wav").resolve()})
        except ValueError as exc:
            assert message in str(exc), (message, str(exc))
            return
        raise AssertionError(f"accepted a room that should fail with: {message}")

    write(new / "still.wav", np.zeros((SR, 2)))
    no_room("a list of places", [])
    no_room("begin at 0 and rise", [{**PLACES[0], "start": 1}])
    no_room("begin at 0 and rise", [PLACES[0], {**PLACES[1], "start": END}])
    no_room("missing file", [{**PLACES[0], "file": "gone.wav"}])
    no_room("is silent", [{**PLACES[0], "file": "still.wav"}])
    no_room("is a song", [{**PLACES[0], "file": "home.wav"}])
    (new / "music").mkdir()
    write(new / "music/other.wav", noise(2, 0.01))  # no plan names it, but only songs lie there
    no_room("is a song", [{**PLACES[0], "file": "music/other.wav"}])
    # A wrong value gives the reason, not a traceback.
    no_room("a list of places", ["wind"])
    no_room("begin at 0 and rise", [PLACES[0], {**PLACES[1], "start": "10"}])
    for under in (None, 7, -3):   # a room is never closer to the words than music
        no_room("'under' is a number", [{**PLACES[0], "under": under}])
    # The voice is 12 dB quieter from 12 to 15 s, and the floor counts for the words that are spoken there.
    quiet = [PLACES[0], {**PLACES[0], "start": 12, "place": "bed"}, {**PLACES[1], "start": 15}]
    beach, bed_room, _ = (row["under_voice_db"] for row in room_sound(places(quiet), voice, WORDS, len(bed), set())[1])
    assert 11 < beach - bed_room < 13, (beach, bed_room)
    no_room("bed at 12-15 s is only", [quiet[0], {**quiet[1], "under": 14}, quiet[2]])
    one, soft = [{**PLACES[0], "under": 14}], voice.copy()   # one place for the whole film
    assert room_sound(places(one), voice, WORDS, len(bed), set())[1][0]["under_voice_db"] >= 8
    soft[4 * SR:10 * SR] /= 4
    no_room("dB under the words there", one, soft)
    # A soft line of 1.8 s counts, also when a loud one follows it in the same place.
    cave = [PLACES[0], {**PLACES[0], "start": 4, "place": "cave", "under": 16}, {**PLACES[0], "start": 10}]
    assert room_sound(places(cave), voice, WORDS, len(bed), set())[1][1]["under_voice_db"] >= 8
    soft = voice.copy()
    soft[4 * SR:7 * SR] /= 4
    no_room("cave at 4-10 s is only", cave, soft)
    # A silent look has no words to hide, also when the next word is timed 0.35 s too early or the last one dies away in it.
    early, soft = [{**w, "start": w["start"] - 0.35 * (k == 6)} for k, w in enumerate(WORDS)], voice.copy()
    soft[round(5.4 * SR):6 * SR] /= 10
    for a, words, spoken in ((5.62, early, voice), (5.4, WORDS, soft)):
        look = [PLACES[0], {**PLACES[1], "start": a, "place": "sea"}, {**PLACES[0], "start": 5.95}]
        assert room_sound(places(look), spoken, words, len(bed), set())[1][1]["under_voice_db"] is None

    # Rumble that nobody hears does not count: the wind below plays as loud as it would without it.
    t = np.arange(6 * SR) / SR
    wind = noise(6, 0.002)
    write(new / "rumble.wav", wind + 0.5 * np.sin(2 * np.pi * 10 * t)[:, None])
    air, _ = room_sound(places([{**PLACES[0], "file": "rumble.wav"}]), voice, WORDS, len(bed), set())
    assert db(voice[:12 * SR]) - db(air) > 15, db(voice[:12 * SR]) - db(air)

    # Empty: a second round the moment 35 dB or more under the voice, for 0.3 s or more, outside the one planned hole.
    steady = noise(24, 0.01)
    assert empty(level(steady), db(steady) + 34) == [] and empty(level(steady), db(steady) + 36) == [[0, 24]]
    gap = steady.copy()
    gap[10 * SR:round(11.5 * SR)] = 0
    (a, z), = empty(level(gap), db(steady) + 25)
    assert abs(a - 10.4) < 0.05 and abs(z - 11.1) < 0.05 and empty(level(gap), db(steady) + 25, (10, 11.5)) == []

    # The swell: the first second of the moment stands above the usual level and above two to four seconds before.
    big = steady.copy()
    big[18 * SR:20 * SR] *= 10 ** (12 / 20)
    assert abs(rise(level(big), 18) - 12) < 0.3 and rise(level(steady), 18) < 1
    assert rise(level(big), 18.4) > 10 > rise(level(big), 19.5)
    big[14 * SR:18 * SR] *= 10 ** (12 / 20)
    assert rise(level(big), 18) < 1  # loud long before the moment is no swell
    for early, counts in ((0, True), (0.5, True), (0.8, False), (1, False)):  # it starts at most half a second early
        short = steady.copy()
        short[round((18 - early) * SR):round((19 - early) * SR)] *= 10 ** (14 / 20)
        assert (rise(level(short), 18) >= 10) == counts, (early, rise(level(short), 18))
    slow = steady * 10 ** (np.interp(np.arange(24 * SR) / SR, [16, 18, 19.5, 20], [0, 14, 14, 0]) / 20)[:, None]
    assert rise(level(slow), 18) > 13  # it may build up to the moment, as in String To The Sea

    refused("at most 1.5 s", lambda p: p.update(hole=[6, 8]))
    refused("at most 1.5 s", lambda p: p.update(hole=[[6, 7], [8, 9]]))
    refused("in the last third", lambda p: p.update(swell={"at": 12}))
    refused("in the last third", lambda p: p.update(swell={"at": 24}))
    for wrong in (18.0, {"at": "18"}, {"at": "0:18"}, ["18"]):
        refused("in the last third", lambda p: p.update(swell=wrong))
    for wrong in (["7", "8"], 7, [7, None], [[7], [8, 9]]):
        refused("at most 1.5 s", lambda p: p.update(hole=wrong))
    refused("missing file", lambda p: p.update(swell={"at": 18, "file": "gone.wav"}))

    # A recorded low hit lands on the moment, however long it waits in its file, as loud as the voice.
    t = np.arange(2 * SR) / SR
    thump = np.repeat((np.sin(2 * np.pi * 45 * t) * np.exp(-2 * t))[:, None], 2, 1)
    write(new / "boom.wav", np.concatenate([np.zeros((SR, 2)), thump / 50]))
    swell = {"at": 21, "file": "boom.wav"}
    hit = build(plan(swell=swell), voice, WORDS, len(voice))[0] - louder
    assert not at(hit, 0, 20.98).any() and np.abs(at(hit, 21, 21.02)).max() > 0
    assert abs(db(at(hit, 21, 22)) - db(np.concatenate([at(voice, w["start"], w["end"]) for w in WORDS]))) < 0.3

    # A long one rings until somebody speaks again, 1.5 s after the moment at the earliest. A song is no hit.
    write(new / "roll.wav", noise(10, 0.05))
    for start, gone in ((16.5, 18), (17.7, 19.2), (21, END)):   # words from 16 to 19.6, then nobody speaks
        hit = build(plan(swell={"at": start, "file": "roll.wav"}), voice, WORDS, len(voice))[0] - louder
        assert at(hit, start, gone - 0.6).any(1).all(), start
        assert not at(hit, gone + 0.01, END).any(), f"the hit from {start} s is still there after {gone} s"
    refused("is a song", lambda p: p.update(swell={"at": 21, "file": "away.wav"}))

    # The music may rise by itself: 1.5 s from the moment may come closer to the words than 8 dB, and no longer.
    def lifted(until, **more):
        last = {**PLAN["cues"][5], "shape": [[18.5, 0], [18.51, 11], [until, 11], [until + 0.01, 0]]}
        return build(plan(cues=PLAN["cues"][:5] + [last], **more), voice, WORDS, len(voice))[1][5]["under_voice_db"]

    assert lifted(20, swell={"at": 18.5}) > 8
    for until, more in ((20, {}), (24, {"swell": {"at": 16}})):
        try:
            lifted(until, **more)
            raise AssertionError("accepted music over the words")
        except ValueError as exc:
            assert "dB under the words" in str(exc), exc

    # The whole mix. Each check has a mix that meets the number and one that misses it, and the miss stops the work.
    calm = {**PLAN, "cues": PLAN["cues"][:5] + [{**PLAN["cues"][5], "shape": [[18, 0]]}]}
    write(new / "room.wav", noise(5, 0.01)), places([{"start": 0, "place": "beach", "file": "room.wav"}])
    base = ("--voice", tmp / "voice.wav", "--words", tmp / "words.json", "--music", new / "music.json")

    def sound(name, *more, **changes):
        (new / "music.json").write_text(json.dumps({**calm, **changes}))
        done = cli("master_audio.py", *base, *more, "--output", new / f"{name}.wav")
        return done, {r["check"]: r for r in json.loads((new / f"{name}.wav.master.json").read_text())["checks"]}

    done, found = sound("bare", swell={"at": 21})
    assert done.returncode == 1 and (found["sound-empty"]["status"], found["swell"]["status"]) == ("miss", "note"), done.stderr
    assert found["sound-empty"]["value"] > 1, found
    assert "[sound-empty]" in done.stderr and "Empty at 6.2" in done.stderr, done.stderr
    done, found = sound("full", "--room", new / "room.json", swell=swell)
    assert done.returncode == 0 and found["sound-empty"]["value"] == 0 and found["swell"]["value"] >= 10, done.stderr
    assert {r["status"] for r in found.values()} == {"pass"} and db(at(load(new / "full.wav"), 8.7, 8.9)) > -50
    done, found = sound("hole", "--room", new / "room.json", swell=swell, hole=[7, 8.5])
    assert done.returncode == 0 and found["sound-empty"]["value"] == 0, done.stderr
    holed = load(new / "hole.wav")
    assert db(at(holed, 7.7, 7.9)) < -70 < -50 < db(at(holed, 8.7, 8.9))  # the room stops too
    done, found = sound("none", "--room", new / "room.json")
    assert done.returncode == 0 and found["swell"]["value"] is None and "nothing found" in done.stderr
    # The plan check says it before anything is downloaded. A written reason lets a number pass; over 240 s it is a note.
    early = cli("scene_music.py", new / "music.json", tmp / "words.json")
    assert early.returncode == 0 and "names no 'swell'" in early.stdout, early.stderr
    (new / "qa").mkdir()
    (new / "qa/review_log.md").write_text(
        "| Exception | Reason |\n| --- | --- |\n| swell | The story ends on a whisper |\n")
    assert "swell" not in cli("scene_music.py", new / "music.json", tmp / "words.json").stdout
    done, found = sound("let", "--room", new / "room.json")
    assert done.returncode == 0 and found["swell"]["status"] == "excused", done.stderr
    assert [judged(new / "x.wav", s, {"sound-empty": 3})[0]["status"] for s in (240, 241)] == ["miss", "note"]
    # A room without music fills the film too. It never goes with an old bed.
    write(new / "voice.wav", voice)
    room = ("--voice", new / "voice.wav", "--room", new / "room.json")
    alone = cli("master_audio.py", *room, "--output", new / "alone.wav")
    numbers = json.loads((new / "alone.wav.master.json").read_text())["checks"]
    assert alone.returncode == 0 and [r["check"] for r in numbers] == ["sound-empty"], alone.stderr
    assert cli("master_audio.py", *room, "--bed", tmp / "home.wav", "--output", new / "a.wav").returncode == 2
    # It says how far it runs. With the video it runs to the last frame, and a music plan that ends sooner is refused.
    assert "runs to 20 s" in alone.stderr, alone.stderr
    film = new / "film.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=64x64:r=24:d=26", "-c:v", "libx264",
                    str(film)], check=True)
    whole_film = cli("master_audio.py", *room, "--video", film, "--output", new / "filled.wav")
    assert whole_film.returncode == 0, whole_film.stderr
    assert len(load(new / "filled.wav")) == 26 * SR and db(at(load(new / "filled.mp4"), 25.5, 25.9)) > -50
    (new / "music.json").write_text(json.dumps(calm))
    for place in (("--room", new / "room.json"), ()):
        short = cli("master_audio.py", *base, *place, "--video", film, "--output", new / "a.wav")
        assert short.returncode == 2 and "'end' (24 s) comes before the video's end (26.00 s)" in short.stderr, short.stderr
        assert not (new / "a.wav").exists()
    (tmp / "music.json").write_text(json.dumps(PLAN))  # an older video may still end before its picture
    short = cli("master_audio.py", *base[:4], "--music", tmp / "music.json", "--video", film, "--output", tmp / "s.wav")
    assert short.returncode == 0 and (tmp / "s.mp4").is_file(), short.stderr
    # A new video says which rules it follows and how to change them, before anything else. An older one says nothing.
    assert alone.stderr.startswith("Rules for new videos, because 01_formula/beat-table.md says so."), alone.stderr
    assert '"Rules: old"' in alone.stderr and "Rules" not in mixed.stderr + old.stderr
    # An older video keeps its report as it was, and may use a room as well.
    assert "checks" not in report and "room" not in report["inputs"] and "room" not in report["mix"]
print("scene_music tests passed")
