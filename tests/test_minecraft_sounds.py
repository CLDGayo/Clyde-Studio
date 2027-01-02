"""Offline tests for frame-aligned Minecraft effects and preservation of source files."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import minecraft_sfx_mix as mixer
import minecraft_sounds as library


class Library(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        root = patch.object(library, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)

    def test_only_originals_and_safe_paths(self):
        gallery = library.Gallery()
        gallery.feed('<audio data-mwprovider="local" data-mwtitle="Splash.wav">'
                     '<source src="/images/transcoded/Splash.wav/Splash.wav.ogg">'
                     '<source src="/images/Splash.wav?f1234"></audio>'
                     '<audio data-mwprovider="local"><source src="/images/Bow.ogg"></audio>'
                     '<audio data-mwprovider="foreign"><source src="/images/Skip.ogg"></audio>')
        self.assertEqual(gallery.originals, {"/images/Splash.wav?f1234", "/images/Bow.ogg"})
        self.assertTrue(library.permitted("/images/Shelf_single_swap2.wav", "Shelf sounds"))
        self.assertFalse(library.permitted("/images/Singing1.ogg", "Mob sounds"))
        with patch.object(library.http.client, "HTTPSConnection") as conn:
            for path in ("https://example.org/images/Bow.ogg", "/images/%2e%2e%2fBow.ogg",
                         "/images/Music_disc.ogg", "/images/Note_block_chime.wav",
                         "/images/Challenge_complete.ogg", "/images/Random_levelup.ogg"):
                with self.assertRaises(ValueError):
                    library.get(path, audio=True)
            conn.assert_not_called()

    def test_rescan_preserves_pinned_and_pending_ids(self):
        library.save(self.root / "catalog.json", {"entries": [
            {"id": "sculk_place", "name": "Sculk_place.ogg"},
            {"id": "foo_variant", "name": "Foo.wav"}]})

        def gallery(title):
            result = library.Gallery()
            if title == "Sound files":
                result.cats.add("Sound effects")
            elif title == "Sound effects":
                result.cats.update(b + " sounds" for b in library.BRANCHES)
            elif title == "Block sounds":
                result.originals.update({"/images/Sculk_Place.ogg", "/images/Sculk_place.ogg",
                                         "/images/Foo.wav", "/images/Music_disc.ogg"})
            return result

        with patch.object(library, "category", gallery):
            library.scan()
        ids = {i["name"]: i["id"] for i in library.read(self.root/"catalog.json")["entries"]}
        self.assertEqual(ids["Sculk_place.ogg"], "sculk_place")
        self.assertNotEqual(ids["Sculk_Place.ogg"], "sculk_place")
        self.assertEqual(ids["Foo.wav"], "foo_variant")
        self.assertNotIn("Music_disc.ogg", ids)

    def test_sync_recovers_missing_and_preserves_altered_file(self):
        item = dict(id="click", name="Click.wav", path="/images/Click.wav", groups=["UI sounds"])
        library.save(self.root / "catalog.json", dict(source=library.SOURCE, entries=[item], errors={}))
        raw = b"RIFF\x00\x00\x00\x00WAVE"
        saved = dict(id="click", name="Click.wav", file="files/click.wav",
                     sha256=hashlib.sha256(raw).hexdigest())
        library.save(self.root / "index.json", {"sounds": [saved]})
        with patch.object(library, "get", return_value=raw) as remote, \
                patch.object(library, "probe", return_value={}):
            library.sync()
            library.verify()
            with patch.object(library, "local", return_value={"other": saved}):
                with self.assertRaisesRegex(ValueError, "Partial library"):
                    library.verify()
            library.sync()
            source = self.root / saved["file"]
            source.chmod(0o600)
            source.write_bytes(b"changed")
            with self.assertRaises(SystemExit):
                library.sync()
            self.assertEqual(source.read_bytes(), b"changed")
            remote.assert_called_once_with(item["path"], audio=True)


class MinecraftEffects(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.index = root / "library" / "index.json"
        self.output = root / "sfx.wav"
        self.receipt = root / "sfx.wav.sources.json"
        self.source = self.index.parent / "files" / "click.wav"
        self.source.parent.mkdir(parents=True)
        with wave.open(str(self.source), "wb") as wav:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            wav.writeframes(struct.pack("<hh", 8192, 8192) + bytes(119 * 4))
        self.entry = dict(id="click", source="fixture", file="files/click.wav",
                          sha256=hashlib.sha256(self.source.read_bytes()).hexdigest())
        self.index.write_text(json.dumps({"sounds": [self.entry]}), encoding="utf8")
        self.cue = dict(id="click", gain_db=0, frame=2, pan=-1)
        self.plan = dict(fps=24, frames=6, cues=[self.cue])

    def pack_fixture(self):
        directory = self.output.parent / "pack"
        source = directory / "files" / "kn.wav"
        source.parent.mkdir(parents=True)
        with wave.open(str(source), "wb") as wav:
            wav.setparams((2, 2, 24000, 0, "NONE", ""))
            wav.writeframes(bytes(120 * 4) + struct.pack("<hh", 4096, 4096) * 480)
        entry = dict(id="ans:kn", source="sounds/oreville/ans/kn.wav",
                     file="files/kn.wav", sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        (directory / "index.json").write_text(json.dumps({"sounds": [entry]}), encoding="utf8")
        root = patch.object(mixer, "PACK", directory)
        root.start()
        self.addCleanup(root.stop)
        return source

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires ffmpeg to render a WAV")
    def test_mixed_pack_and_wiki_trim_before_pitch(self):
        self.pack_fixture()
        origin = {"animation": "test", "local_seconds": .125}
        self.plan["cues"] += [
            dict(id="ans:kn", gain_db=0, frame=3, pitch=2, trim_samples=240, origin=origin),
            dict(id="ans:kn", gain_db=0, frame=4, pitch=.5, trim_samples=240),
        ]
        report = mixer.render(self.plan, self.output, self.index)
        self.assertEqual(json.loads(self.receipt.read_text()), report)
        self.assertEqual([(c["id"], c["sample"], c["samples"]) for c in report["cues"]],
                         [("click", 2000, 120), ("ans:kn", 4000, 480), ("ans:kn", 6000, 1920)])
        first = report["cues"][1]
        self.assertEqual((first["pitch"], first["trim_samples"], first["origin"]), (2, 240, origin))
        self.assertEqual(first["source"], "sounds/oreville/ans/kn.wav")
        with wave.open(str(self.output), "rb") as wav:
            pcm = wav.readframes(wav.getnframes())
        self.assertEqual(struct.unpack_from("<hh", pcm, 2000 * 4), (8192, 0))
        for start in (4000, 6000):
            self.assertEqual(struct.unpack_from("<hh", pcm, (start - 1) * 4), (0, 0))
            self.assertGreater(struct.unpack_from("<hh", pcm, start * 4)[0], 3000)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires ffmpeg to render a WAV")
    def test_pack_only_without_wiki(self):
        self.pack_fixture()
        self.cue.update(id="ans:kn", trim_samples=240)
        report = mixer.render(self.plan, self.output, self.index.with_name("missing.json"))
        self.assertEqual(report["cues"][0]["samples"], 960)

    def test_pack_errors_leave_no_output(self):
        source = self.pack_fixture()
        self.cue.update(id="ans:kn")
        with self.assertRaises(ValueError):
            mixer.render(self.plan, source.parent / "stem.wav", self.index)
        source.write_bytes(b"RIFF....WAVE")
        with self.assertRaisesRegex(ValueError, "Corrupt or changed"):
            mixer.render(self.plan, self.output, self.index)
        self.cue["id"] = "ans:missing"
        with self.assertRaisesRegex(ValueError, "Unknown effect"):
            mixer.render(self.plan, self.output, self.index)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt.exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires ffmpeg to render a WAV")
    def test_pcm_positions_pan_and_end_trim(self):
        self.plan["cues"].insert(0, dict(id="click", gain_db=0, time=.249, pan=1))
        report = mixer.render(self.plan, self.output, self.index)
        self.assertEqual(json.loads(self.receipt.read_text()), report)
        self.assertEqual([(c["sample"], c["samples"]) for c in report["cues"]],
                         [(2000, 120), (11952, 48)])
        self.assertTrue(all(c["sha256"] == self.entry["sha256"] for c in report["cues"]))
        with wave.open(str(self.output), "rb") as wav:
            self.assertEqual((wav.getnframes(), wav.getframerate(), wav.getnchannels()),
                             (12000, 48000, 2))
            pcm = wav.readframes(12000)
        self.assertEqual(pcm[:2000 * 4], bytes(2000 * 4))
        self.assertEqual(struct.unpack_from("<hh", pcm, 2000 * 4), (8192, 0))
        self.assertEqual(struct.unpack_from("<hh", pcm, 11952 * 4), (0, 8192))

    def test_preserve_stem_receipt_and_library(self):
        for existing in (self.output, self.receipt):
            existing.write_bytes(b"approved")
            with self.assertRaises(FileExistsError):
                mixer.render(self.plan, self.output, self.index)
            self.assertEqual(existing.read_bytes(), b"approved")
            existing.unlink()
        with self.assertRaises(ValueError):
            mixer.render(self.plan, self.source, self.index)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.entry["sha256"])

    def test_reject_invalid_sources_before_decode(self):
        root = self.index.parent
        self.source.with_name("link.wav").symlink_to(self.source)
        for change in (dict(sha256="0" * 64), dict(file="files/link.wav"),
                       dict(file="../click.wav"), dict(file=str(self.source))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                mixer.decode(root, {**self.entry, **change})

    def test_invalid_cues_leave_no_output(self):
        for change in (dict(frame=0), dict(frame=7), dict(time=.1), dict(id="missing"),
                       dict(pan=1.1), dict(gain_db=float("nan")), dict(pitch=0),
                       dict(pitch=float("inf")), dict(pitch=4.1), dict(trim_samples=-1),
                       dict(trim_samples=True), dict(trim_samples=.1), dict(origin="unverified")):
            plan = {**self.plan, "cues": [{**self.cue, **change}]}
            with self.subTest(change=change), self.assertRaises(ValueError):
                mixer.render(plan, self.output, self.index)
            self.assertFalse(self.output.exists())
            self.assertFalse(self.receipt.exists())


if __name__ == "__main__":
    unittest.main()
