"""Reserve one Step 10 round for a whole video after full-cut review."""

from contextlib import closing
import json
import sqlite3


MAX_REPAIR_ATTEMPTS = 2


class RepairLimitReached(RuntimeError):
    """Both automated rounds for this video have been spent."""

    def __init__(self, shot_ids):
        self.shot_ids = tuple(shot_ids)
        super().__init__("Two automated rounds used. Stop edits and apply this run's fix-or-ship policy.")


def rounds_exhausted(ledger_file):
    """Read the original ledger without creating or reserving a round."""
    if not ledger_file.is_file():
        return False
    try:
        with closing(sqlite3.connect(ledger_file.as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT round_no FROM repair_rounds ORDER BY round_no").fetchall()
    except sqlite3.Error as error:
        raise ValueError(f"Cannot verify repair ledger {ledger_file}: {error}") from error
    return rows == [(n,) for n in range(1, MAX_REPAIR_ATTEMPTS + 1)]


def is_bookkeeping(code):
    """Manifest, receipt and draft fixes never count against the repair cap."""
    code = code.strip().upper()
    return code.endswith("_INPUT") or code == "DRAFT"


def reserve_round(ledger_file, findings, *, review):
    """Reserve once before editing, with every affected shot and its list of codes.

    review identifies the logged personal or delegated full-cut review. Only the
    coordinator reserves. Keep the project ledger across all revisions and takes.
    Old per-shot tables remain historical because they did not track cut rounds.
    """
    if not isinstance(findings, dict) or not findings:
        raise ValueError("Supply shot IDs mapped to lists of repair codes")
    batch = {}
    for shot, codes in findings.items():
        if not isinstance(shot, str) or not shot.strip():
            raise ValueError("Supply the failing shot IDs")
        if (not isinstance(codes, (list, tuple)) or not codes or
                any(not isinstance(code, str) or not code.strip() for code in codes)):
            raise ValueError("Supply a nonempty list of codes per shot")
        issues = sorted({code.strip().upper() for code in codes if not is_bookkeeping(code)})
        if issues:
            batch[shot] = issues
    if not batch:
        return 0
    if not isinstance(review, str) or not review.strip():
        raise ValueError("Record the Step 9 full-cut review before starting repairs")
    with closing(sqlite3.connect(ledger_file, isolation_level=None)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS repair_rounds (round_no INTEGER PRIMARY KEY, "
            "review TEXT NOT NULL, findings TEXT NOT NULL, reserved_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        number = db.execute("SELECT COALESCE(MAX(round_no), 0) FROM repair_rounds").fetchone()[0] + 1
        if number > MAX_REPAIR_ATTEMPTS:
            raise RepairLimitReached(batch)
        db.execute(
            "INSERT INTO repair_rounds(round_no, review, findings) VALUES (?, ?, ?)",
            (number, review.strip(), json.dumps(batch, sort_keys=True)),
        )
    return number


def reserve_repair(ledger_file, shot_ids, *, code=None, user_directed=False, review=None):
    """Single-code compatibility entry point. User direction never resets the cap."""
    if isinstance(shot_ids, str):
        raise ValueError("Pass shot IDs as a sequence, such as ['S01']")
    codes = ["UNSPECIFIED" if code is None else code]
    findings = {shot: codes for shot in shot_ids}
    number = reserve_round(ledger_file, findings, review=review)
    return dict.fromkeys(findings, number)
