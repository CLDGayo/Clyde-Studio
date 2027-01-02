"""The archive tool never drops a file silently, names what needs a look, and catches a damaged restore."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import archive_project as tool


def said(call, *args):
    """What a call printed, and its message if it stopped."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            call(*args)
        except SystemExit as stop:
            return out.getvalue(), str(stop.code)
    return out.getvalue(), None


with TemporaryDirectory() as temp:
    root = Path(temp).resolve()
    film, tool.SKILL = root / "Film", root / "skill"
    for path, text in {"Film/qa/log.md": "log", "Film/05_output/final.mp4": "film" * 500, "Film/04_three/take-r1/old.json": "old",
                       "Film/04_three/take-r10/new.json": "new", "Film/04_three/snd-r2/table.json": "sounds",
                       "Film/11_finish/README.md": "The final sound was built from snd-r2. Look: ../Other Film/look.json, /private/tmp/x/run.sh",
                       "Film/04_three/numbers.json": json.dumps([i / 1000 for i in range(200_000)]), "Film/node_modules/x.js": "x",
                       "Film/03_audio/sfx.wav": "episode stem", "Film/03_audio/sfx.json": "episode cues",
                       "Film/04_three/assets/actions-motion/1.13/animations/luw.json": "episode motion",
                       "Other Film/look.json": "{}", "skill/SKILL.md": "skill",
                       "skill/assets/actions-motion/1.13/animations/luw.json": "master motion",
                       "skill/assets/minecraft-sounds/index.json": "master index",
                       "skill/assets/minecraft-sounds/files/creeper_hurt1.ogg": "master effect",
                       "skill/assets/actions-and-stuff/1.13-x64/models/fox.glb": "library master"}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (film / "05_output/upload").mkdir()
    (film / "04_three/empty").mkdir()
    os.link(film / "05_output/final.mp4", film / "05_output/upload/Film.mp4")
    os.link(film / "04_three/take-r1/old.json", film / "04_three/take-r1/same.json")
    (film / "shared").symlink_to(root / "skill")
    (film / "gone.blend").symlink_to(root / "nowhere.blend")
    good = {"zips": {"2 Final videos.zip": "05_output/", "1 Project.zip": ""},
            "leave_out": {"04_three/take-r1/": "older take", "04_three/snd-r2/": "", "05_output/upload/": "second name", "typo/": "old"}}

    def use(**change):
        (film / "qa/archive.json").write_text(json.dumps({**good, **change}))

    use()
    keep, out, idle = tool.walk(film)
    shared = {name for name, _ in tool.sources(film, keep) if name.startswith(tool.SHARED + "/")}
    assert shared == {f"{tool.SHARED}/SKILL.md"}, shared
    assert (tool.SKILL / "assets/actions-and-stuff/1.13-x64/models/fox.glb").read_text() == "library master"
    assert sorted(keep) == ["03_audio/sfx.json", "03_audio/sfx.wav", "04_three/assets/actions-motion/1.13/animations/luw.json",
                            "04_three/numbers.json", "04_three/take-r10/new.json",
                            "05_output/final.mp4", "11_finish/README.md",
                            "qa/archive.json", "qa/log.md"], keep
    assert (out["older take"]["files"], out["older take"]["bytes"]) == (2, 3), "one file with two names was counted twice"
    assert out["second name"]["bytes"] == 0, "a second name of a kept file frees nothing"
    assert out["linked folder, not followed"]["paths"] == {"shared": f"-> {root / 'skill'}"}
    assert out["broken link"]["paths"] == {"gone.blend": f"-> {root / 'nowhere.blend'}"}
    assert list(out["empty folder"]["paths"]) == ["04_three/empty"] and "no reason given" in out and idle == ["typo/"]
    begun = time.monotonic()
    text, _ = said(tool.show, film)
    assert time.monotonic() - begun < 5, "a long list of numbers froze the search"
    for line in ("04_three/snd-r2  <- 11_finish/README.md", "Other Film  <- 11_finish/README.md", "temporary folder  <- 11_finish/README.md",
                 "typo/", "04_three/take-r1 (2)", f"shared -> {root / 'skill'}"):
        assert line in text, (line, text)

    for rule in ("04_three/snd-r2/.*", "04_three/(?!take|numbers)", "04_three/snd-r2/table"):  # however the rule is written
        use(leave_out={rule: "test"})
        assert "04_three/snd-r2  <- 11_finish/README.md" in said(tool.show, film)[0], rule
    (film / "11_finish/more.md").write_text("made with mix-3.txt and .cache-r2, see ../Film 2/x")
    (root / "Film 2").mkdir()
    (film / "11_finish/.cache-r2").mkdir()
    (film / "11_finish/.cache-r2/a.txt").write_text("a")
    for i in range(12):
        (film / f"11_finish/mix-{i}.txt").write_text(str(i))
    use(leave_out={r"11_finish/(mix-|\.cache)": "tests"})
    text = said(tool.show, film)[0]
    for name in ("11_finish/mix-3.txt", "11_finish/.cache-r2", "Film 2"):
        assert any(name in line and line.endswith("<- 11_finish/more.md") for line in text.splitlines()), (name, text)
    assert all(f"mix-{i}.txt (1)" in text for i in range(12)), "a left-out file was hidden behind 'and more'"
    for path in [*(film / "11_finish").glob("mix-*"), film / "11_finish/more.md", film / "11_finish/.cache-r2/a.txt"]:
        path.unlink()
    (film / "11_finish/.cache-r2").rmdir()

    use(leave_out={"04_three/take-r1": "older take"})
    assert "04_three/take-r10 (1)" in said(tool.show, film)[0], "a rule without its last slash took another folder unseen"
    for change, words in (({"leave_out": {"": "all"}}, "Nothing goes in"), ({"zips": {"a.zip": "nowhere/", "b.zip": ""}}, "No file goes into a.zip"),
                          ({"zips": {"a.zip": "05_output/"}}, "No ZIP takes"), ({"zips": {"../a.zip": ""}}, "../a.zip"),
                          ({"leave_out": {"take [1": "x"}}, "take [1"), ({"leave_out": []}, "archive.json")):
        use(**change)
        assert words in str(said(tool.pack, film)[1]), (change, said(tool.pack, film)[1])
    use()
    (film / "04_three/call.toml").write_text("xi-api-key: " + "a1" * 16)
    (film / "04_three/.env").write_text("x")
    assert all(name in said(tool.pack, film)[1] for name in ("04_three/.env", "04_three/call.toml"))
    (film / "04_three/.env").unlink()
    (film / "04_three/call.toml").unlink()
    (film / "04_three/take-r10").chmod(0)
    assert "Cannot read" in said(tool.pack, film)[1], "a locked folder vanished without a word"
    (film / "04_three/take-r10").chmod(0o755)
    assert not [p for p in root.iterdir() if "archive" in p.name], "packing began although something was wrong"

    build = tool.build
    for i, late in enumerate(("qa/late.md", "04_three/take-r1/late.md")):
        tool.build = lambda *a: ((film / late).write_text("late"), build(*a))[1]
        assert late in said(tool.pack, film)[1], "a file added while packing was lost"
        tool.build = build
        assert not tool.home(film).exists() and "unfinished" in said(tool.pack, film)[1]
        (root / "Film - Drive archive (unfinished)").rename(root / f"aside {i}")

    assert said(tool.pack, film)[1] is None
    archive, restored = tool.home(film), root / "restored"
    manifest = (archive / "Archive Manifest.json").read_bytes()
    assert "04_three/snd-r2/table.json" in json.loads(manifest)["left_out"]["no reason given"]["paths"]
    assert "already there" in said(tool.pack, film)[1] and (archive / "Archive Manifest.json").read_bytes() == manifest
    zips = sorted((archive / tool.DRAG).iterdir())
    assert [z.name for z in zips] == ["1 Project.zip", "2 Final videos.zip"]
    for z in zips:
        zipfile.ZipFile(z).extractall(restored)
    assert (restored / tool.SHARED / "SKILL.md").read_text() == "skill"
    assert not (restored / tool.SHARED / "assets/minecraft-sounds").exists()
    assert not (restored / tool.SHARED / "assets/actions-motion").exists()
    assert (tool.SKILL / "assets/actions-motion/1.13/animations/luw.json").read_text() == "master motion"
    assert (restored / "Film/04_three/assets/actions-motion/1.13/animations/luw.json").read_text() == "episode motion"
    assert (tool.SKILL / "assets/minecraft-sounds/files/creeper_hurt1.ogg").read_text() == "master effect"
    assert (restored / "Film/03_audio/sfx.wav").read_text() == "episode stem"
    assert (restored / "Film/03_audio/sfx.json").read_text() == "episode cues"
    assert said(tool.compare, restored, archive) == ("All 11 files match.\n", None)
    text, stop = said(tool.compare, root, archive)
    assert stop is None and "original project" in text and "Changed" not in text, text
    (film / "04_three/take-r1/same.json").write_text("newer")
    text, stop = said(tool.compare, root, archive)
    assert "04_three/take-r1/old.json" in text, "a left-out file changed unseen, and it has no other copy"
    (restored / tool.SHARED).rename(root / "no skill")
    assert "SKILL.md" in said(tool.compare, restored, archive)[1], "a copy without the skill passed"
    (root / "no skill").rename(restored / tool.SHARED)
    (restored / "Film/extra.txt").write_text("x")
    assert "Film/extra.txt" in said(tool.compare, restored, archive)[0]
    (restored / "Film/qa/log.md").write_text("lag")
    assert "Film/qa/log.md" in said(tool.compare, restored, archive)[1]
    (restored / "Film/qa/log.md").unlink()
    assert "Film/qa/log.md" in said(tool.compare, restored, archive)[1]
    assert "Archive Manifest.json" in said(tool.compare, archive, restored)[1]
print("Archive tool keeps, names, packs and compares.")
