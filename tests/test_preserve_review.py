"""The independent copy keeps the review log from the project's own qa folder and from the one beside the take."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import production_review as review

with TemporaryDirectory() as temp:
    root = Path(temp).resolve()
    review.LIBRARY = root / "Records"
    project, saved = root / "Film", root / "Records/Film"
    for path, text in (("04_three/qa/note.md", "note"), ("04_three/qa/review_log.md", "beside the take"), ("qa/review_log.md", "main log")):
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_text(text)
    note = project / "04_three/qa/note.md"
    assert review.preserve_review(note) == saved / "04_three/qa/note.md"
    assert (saved / "04_three/qa/review_log.md").read_text() == "beside the take"
    assert (saved / "qa/review_log.md").is_file(), "the log in the project's own qa folder was not saved"
    (project / "qa/review_log.md").write_text("main log, longer")
    review.preserve_review(note)
    assert (saved / "qa/review_log.md").read_text() == "main log, longer"
    assert [p.read_text() for p in saved.glob("qa/.previous/*/review_log.md")] == ["main log"], "the earlier version was lost"

    plain = root / "Plain"
    (plain / "qa").mkdir(parents=True)
    (plain / "qa/note.md").write_text("only one qa folder")
    assert review.preserve_review(plain / "qa/note.md").read_text() == "only one qa folder"
print("Independent copy keeps both logs and their earlier versions.")
