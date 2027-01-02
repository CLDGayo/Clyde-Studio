r"""Pack a finished episode into a few plain ZIPs, read them back, and compare a restored copy. The project is only read.

  python3 archive_project.py list PROJECT             what goes in, what stays out, and what needs a look
  python3 archive_project.py pack PROJECT             write "PROJECT - Drive archive" beside the project
  python3 archive_project.py compare FOLDER ARCHIVE   check the episode inside FOLDER against the manifest in ARCHIVE

PROJECT/qa/archive.json holds this episode's two lists. The rules are regular expressions matched from the start of the
path inside the project. End a folder with / or take-r1 also takes take-r10. The first matching ZIP takes a file, so put
the one that takes the rest last.

  {"zips": {"2 Final videos.zip": "05_output/", "3 Three.js animation.zip": "04_three/take-r9/",
            "1 Project, scripts and records.zip": ""},
   "leave_out": {"04_three/take-r[1-8]/": "older takes", "05_output/export/frames/": "final picture frames"}}
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile

SKILL = Path(__file__).resolve().parents[1]
SHARED = "Shared - Kreelux skill"
DRAG = "Drag these to Google Drive"
ALWAYS_OUT = {"node_modules": "installed again from package-lock.json", "__pycache__": "Python cache",
              ".pytest_cache": "Python cache", ".DS_Store": "Finder file", "Icon\r": "Finder file"}
PACKED_ALREADY = {".mp4", ".png", ".jpg", ".jpeg", ".blend", ".mp3", ".webp"}
KEY_NAME = re.compile(r"(^|/)(\.env[^/]*|id_rsa[^/]*|credentials\.json|[^/]+\.(pem|p12|pfx))$")
KEY_TEXT = re.compile(r"\bsk-[\w-]{20,}|\bAKIA[A-Z0-9]{16}\b|\bAIza[\w-]{35}|\bgh[pousr]_\w{30,}|\bgithub_pat_\w{30,}|\bxox[abprs]-[\w-]{20,}"
                      r"|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:api[_-]?key|access[_-]?token|bearer)\W{1,4}(?=\w*\d)[\w-]{24,}")
TEMPORARY = re.compile(r"/tmp/|/var/folders/")


def home(film: Path) -> Path:
    return film.parent / f"{film.name} - Drive archive"


def rules(film: Path) -> tuple[dict[str, str], dict[str, str]]:
    path = film / "qa/archive.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        zips, leave = dict(data["zips"].items()), dict(data["leave_out"].items())
        for rule in (*zips.values(), *leave):
            re.compile(rule)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, re.error) as error:
        raise SystemExit(f"Cannot use {path}: {error} {getattr(error, 'pattern', '')}\nThe format is at the top of {__file__}")
    for name in zips:
        if name != Path(name).name or not name.endswith(".zip"):
            raise SystemExit(f"{path}: {name} is not a plain ZIP name")
    return zips, leave


def every(folder: Path, *, skip_dirs: tuple[Path, ...] = ()):
    """Yield files, links and empty directories. Prune only explicitly excluded directory roots."""
    def stop(error: OSError) -> None:
        raise SystemExit(f"Cannot read {error.filename}")

    for root, dirs, files in os.walk(folder, onerror=stop):
        here = Path(root)
        if skip_dirs:
            dirs[:] = [name for name in dirs if here / name not in skip_dirs]
        yield from (path for path in (here / name for name in sorted(dirs + files)) if path.is_symlink() or not path.is_dir())
        if not dirs and not files:
            yield here


def walk(film: Path) -> tuple[dict[str, tuple[int, int]], dict[str, dict], list[str]]:
    """Size and time of every file that goes in, everything that stays out by reason, and rules that matched nothing."""
    leave, keep, skipped, inodes, used = rules(film)[1], {}, [], set(), set()
    for path in every(film):
        rel, why = path.relative_to(film).as_posix(), None
        hit = next((part for part in rel.split("/") if part in ALWAYS_OUT), None)
        rule = None if hit else next((rule for rule in leave if re.match(rule, rel)), None)
        if hit:
            why = ALWAYS_OUT[hit]
        elif rule is not None:
            why = leave[rule] or "no reason given"
            used.add(rule)
        elif path.is_dir():
            why = "linked folder, not followed" if path.is_symlink() else "empty folder"
        elif not path.is_file():
            why = "broken link" if path.is_symlink() else "not a normal file"
        if why:
            skipped.append((why, rel, path))
        else:
            info = path.stat()
            keep[rel] = info.st_size, info.st_mtime_ns
            inodes.add(info.st_ino)
    holds = {parent.as_posix() for rel in keep for parent in Path(rel).parents}  # folders with a kept file in them
    out: dict[str, dict] = {}
    for why, rel, path in skipped:
        row = out.setdefault(why, {"files": 0, "bytes": 0, "parts": Counter(), "inner": set(), "paths": {}})
        whole = [p.as_posix() for p in [*reversed(Path(rel).parents), Path(rel)] if p.as_posix() not in holds and p.as_posix() != "."]
        info = path.lstat()
        row["files"] += 1
        row["parts"][whole[0]] += 1  # the largest folder that stays out whole, or the file itself
        row["inner"].update(whole[1:-1])
        row["paths"][rel] = f"-> {os.readlink(path)}" if path.is_symlink() else info.st_size if path.is_file() else "empty"
        if path.is_file() and not path.is_symlink() and info.st_ino not in inodes:  # count a file with two names once
            row["bytes"] += info.st_size
            inodes.add(info.st_ino)
    return keep, out, [rule for rule in leave if rule not in used]


def chosen(out: dict[str, dict]) -> dict[str, dict]:
    """What stays out by a rule or because it is a link, without caches and Finder files."""
    return {why: row for why, row in out.items() if why not in ALWAYS_OUT.values()}


def sources(film: Path, keep: dict[str, tuple[int, int]]) -> list[tuple[str, Path]]:
    """Exclude reusable master libraries only from the shared skill snapshot."""
    libraries = (SKILL / "assets/actions-and-stuff", SKILL / "assets/actions-motion", SKILL / "assets/minecraft-sounds")
    skill = [p for p in every(SKILL, skip_dirs=libraries) if p.is_file()
             and not ALWAYS_OUT.keys() & set(p.parts)]
    return [(f"{film.name}/{rel}", film / rel) for rel in keep] + [(f"{SHARED}/{p.relative_to(SKILL).as_posix()}", p) for p in skill]


def look(film: Path, items: list[tuple[str, Path]], out: dict[str, dict]) -> tuple[dict[str, list[str]], list[str]]:
    """What kept text still names although it is not in the archive, and files that seem to hold a key."""
    last = lambda path: path.rsplit("/", 1)[-1]
    kept = {part for arc, _ in items for part in arc.split("/")}
    parts: dict[str, list[str]] = {}
    for part in sorted({p for row in chosen(out).values() for p in (*row["parts"], *(i for i in row["inner"] if last(i) not in kept))}):
        parts.setdefault(last(part), []).append(part)
    odd = [name for name in parts if not re.fullmatch(r"[\w@.-]+", name)]
    beside = {p.name: re.compile(rf"(?<![\w-]){re.escape(p.name)}/") for p in film.parent.iterdir()
              if p.is_dir() and p != film and not p.name.startswith((".", home(film).name))}
    named: dict[str, list[str]] = {}
    secret = [arc for arc, _ in items if KEY_NAME.search(arc)]
    for arc, src in items:
        if src.stat().st_size > 3_000_000:  # ponytail: larger text is not read, search it by hand if it could matter
            continue
        data = src.read_bytes()
        if b"\0" in data[:4096]:
            continue
        text = data.decode(errors="ignore")
        if arc not in secret and KEY_TEXT.search(text):
            secret.append(arc)
        if arc.startswith(f"{SHARED}/") or src == film / "qa/archive.json" or "/skill-backup" in arc:
            continue
        words = set(re.findall(r"[\w@.-]+", text))
        words |= {word.strip(".-") for word in words}
        found = [few(parts[name], 2) for name in sorted(words & parts.keys()) + [name for name in odd if name in text]]
        found += [name for name, rule in beside.items() if rule.search(text)] + ["a temporary folder"] * bool(TEMPORARY.search(text))
        for part in found:
            named.setdefault(part, []).append(arc.split("/", 1)[1])
    return named, sorted(secret)


def sort_files(film: Path, items: list[tuple[str, Path]]) -> dict[str, list[tuple[str, Path]]]:
    zips = rules(film)[0]
    todo: dict[str, list[tuple[str, Path]]] = {name: [] for name in zips}
    for arc, src in items:
        rel = arc if arc.startswith(f"{SHARED}/") else arc.split("/", 1)[1]
        name = next((name for name, rule in zips.items() if re.match(rule, rel)), None)
        if name is None:
            raise SystemExit(f"No ZIP takes {rel}. End the list in qa/archive.json with one whose rule is empty.")
        todo[name].append((arc, src))
    for name, files in todo.items():
        if not files:
            raise SystemExit(f"No file goes into {name}. Check its rule in qa/archive.json.")
    return todo


def digest(stream) -> str:
    h = hashlib.sha256()
    while block := stream.read(1 << 20):
        h.update(block)
    return h.hexdigest()


def file_digest(path: Path) -> str:
    with path.open("rb") as f:
        return digest(f)


def build(path: Path, items: list[tuple[str, Path]]) -> tuple[dict, list[dict]]:
    """Write one ZIP, then read every file back out of it."""
    rows = []
    with zipfile.ZipFile(path, "x", strict_timestamps=False) as z:
        for arc, src in items:
            z.write(src, arc, zipfile.ZIP_STORED if src.suffix.lower() in PACKED_ALREADY else zipfile.ZIP_DEFLATED, 1)
            rows.append({"path": arc, "bytes": z.getinfo(arc).file_size, "sha256": file_digest(src), "zip": path.name})
    with zipfile.ZipFile(path) as z:
        for row in rows:
            with z.open(row["path"]) as f:
                if digest(f) != row["sha256"]:
                    raise SystemExit(f"{path.name}: {row['path']} differs from the project. Did it change while packing?")
    return {"name": path.name, "files": len(rows), "bytes": path.stat().st_size, "sha256": file_digest(path)}, rows


def few(names: list[str], most: int = 8) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def show(film: Path) -> tuple[dict[str, tuple[int, int]], dict[str, dict], list[tuple[str, Path]], list[str]]:
    keep, out, idle = walk(film)
    print(f"GOES IN: {len(keep)} files, {sum(size for size, _ in keep.values()) / 1e9:.2f} GB")
    folders: Counter = Counter()
    for rel, (size, _) in keep.items():
        folders["/".join(rel.split("/")[:2])] += size
    for folder, size in folders.most_common():
        print(f"  {size / 1e6:8.1f} MB  {folder}")
    print("STAYS OUT")
    for why, row in sorted(out.items(), key=lambda kv: -kv[1]["bytes"]):
        names = [f"{part} ({n})" for part, n in row["parts"].most_common()]
        if "link" in why:
            names = [f"{rel} {to}" for rel, to in row["paths"].items()]
        print(f"  {row['bytes'] / 1e9:6.2f} GB  {row['files']:6d} files  {why}")
        print(f"        {few(names, 60)}")
    items = sources(film, keep)
    named, secret = look(film, items, out)
    print("NOT IN THE ARCHIVE, BUT KEPT TEXT NAMES IT")
    lines: dict[tuple, list[str]] = {}
    for part, where in sorted(named.items(), key=lambda kv: len(kv[1])):  # ordinary words such as "frames" come last
        lines.setdefault((few(where, 3), len(where), part.rpartition("/")[0] or part), []).append(part)
    for (where, _, _), group in lines.items():
        print(f"  {few(group, 60)}  <- {where}")
    for rule in idle:
        print(f"THIS RULE MATCHES NOTHING: {rule}")
    for arc in secret:
        print(f"MAY HOLD A KEY: {arc}")
    return keep, out, items, secret


def pack(film: Path) -> None:
    keep, out, items, secret = show(film)
    box = home(film)
    part = box.with_name(f"{box.name} (unfinished)")
    if not keep:
        raise SystemExit("Not packed. Nothing goes in.")
    if secret:
        raise SystemExit(f"Not packed. Clean or leave out: {', '.join(secret)}")
    if box.exists():
        raise SystemExit(f"Not packed. An archive is already there. Move it aside to pack again: {box}")
    if part.exists():
        raise SystemExit(f"Not packed. An unfinished pack is in the way. Move it aside first: {part}")
    if shutil.disk_usage(film).free < 2 * sum(size for size, _ in keep.values()):
        raise SystemExit("Not packed. The ZIPs and the test restore need free space for twice the files that go in.")
    todo = sort_files(film, items)
    (part / DRAG).mkdir(parents=True)
    with ThreadPoolExecutor(3) as pool:
        built = list(pool.map(lambda kv: build(part / DRAG / kv[0], kv[1]), todo.items()))
    before, now = ({**kept, **{rel: v for row in chosen(left).values() for rel, v in row["paths"].items()}} for kept, left, _ in ((keep, out, 0), walk(film)))
    changed = sorted(rel for rel in before.keys() | now.keys() if before.get(rel) != now.get(rel))
    if changed:
        raise SystemExit(f"Not finished. The project changed while packing: {few(changed)}")
    left = {why: {key: row[key] for key in ("files", "bytes", "paths")} for why, row in out.items()}
    (part / "Archive Manifest.json").write_text(json.dumps(
        {"project": film.name, "zips": [z for z, _ in built], "left_out": left, "files": [row for _, rows in built for row in rows]},
        indent=1, ensure_ascii=False), encoding="utf-8")
    part.rename(box)
    for z, _ in built:
        print(f"{z['bytes']:>13,}  {z['sha256']}  {z['name']}")


def compare(folder: Path, archive: Path) -> None:
    path = archive / "Archive Manifest.json"
    if not path.is_file():
        raise SystemExit(f"There is no {path}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    film, files, original = folder / manifest["project"], manifest["files"], folder == archive.parent
    if original:
        files = [row for row in files if not row["path"].startswith(f"{SHARED}/")]
        print("Checking the original project, without the skill copy.")
    with ThreadPoolExecutor(6) as pool:
        same = list(pool.map(lambda r: (folder / r["path"]).is_file() and file_digest(folder / r["path"]) == r["sha256"], files))
    bad = [row["path"] for row, ok in zip(files, same) if not ok]
    left = {rel: v for row in chosen(manifest["left_out"]).values() for rel, v in row.get("paths", {}).items()} if original else {}
    packed = {row["path"] for row in files}
    here = {p.relative_to(film).as_posix(): p for p in every(film)} if film.is_dir() else {}
    new = [f"{film.name}/{rel}" for rel in here if f"{film.name}/{rel}" not in packed and rel not in left and not ALWAYS_OUT.keys() & set(rel.split("/"))]
    moved = [rel for rel, v in left.items() if rel not in here or isinstance(v, int) and here[rel].lstat().st_size != v]
    if new:
        print(f"Not in the manifest: {few(new)}")
    if moved:
        print(f"Changed since packing, and never in the archive: {few(moved)}")
    if bad:
        raise SystemExit(f"{len(bad)} of {len(files)} files are missing or different: {few(bad)}")
    print(f"All {len(files)} files match.")


if __name__ == "__main__":
    calls = {("list", 3): show, ("pack", 3): pack, ("compare", 4): compare}
    call = calls.get((sys.argv[1] if len(sys.argv) > 1 else "", len(sys.argv)))
    if call is None:
        raise SystemExit(__doc__)
    try:
        call(*(Path(a).resolve() for a in sys.argv[2:]))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Stopped: {error}")
