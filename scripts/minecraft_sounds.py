"""Index and cache original, non-musical Minecraft Wiki sound effects for Kreelux."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1] / "assets" / "minecraft-sounds"
HOST = "minecraft.wiki"
BASE = "https://" + HOST
SOURCE = BASE + "/w/Category:Sound_files"
# Only traverse these categories under Sound effects. Other branches include
# soundtrack recordings, dialogue, announcements, add-ons and unrelated games.
BRANCHES = ("Mob", "Block", "Item", "Entity", "Ambient", "Miscellaneous", "Enchantment", "UI")
EXCLUDE = re.compile(
    r"music|jukebox|soundtrack|record(?!er)|note[ _-]*block|(?:^|[ _-])disc(?:[ _.-]|$)|"
    r"song|melod|instrument|piano|guitar|flute|banjo|harp|chime[ _-]*tune|"
    r"trumpet|xylophone|fanfare|jingle|(?:^|[/ _-])sing(?:s|ing)?(?=[ _.\d-]|$)|anthem|goat[ _-]*horn|"
    r"challenge[ _-]*complete|levelup|raidhorn|horn[ _-]*celebrate|midi|ost\b|story[ _-]*mode|dungeons|legends|unused|copyrighted|"
    r"historical|minecraft[ _-]*earth|april[ _-]*fools|voice[ _-]*over", re.I)
THREAD = threading.local()
LOCK = threading.Lock()
NEXT = 0.0
PAUSED = threading.Event()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(f.name, path)


def get(path, *, audio=False):
    """Only same-host category pages and original Ogg/WAV resources, no redirects."""
    global NEXT
    prefix = "/images/" if audio else "/w/Category:"
    u = urlsplit(path)
    name = unquote(u.path[len(prefix):])
    if (u.scheme or u.netloc or not u.path.startswith(prefix) or not name or
            any(c in name for c in ("/", "\\", "..", "\0")) or
            (audio and (not name.lower().endswith((".ogg", ".wav")) or EXCLUDE.search(name)))):
        raise ValueError("Unsupported Wiki path")
    limit = 12_000_000 if audio else 4_000_000
    for attempt in range(3):
        with LOCK:
            if PAUSED.is_set():
                raise ValueError("Wiki requested a longer wait. Resume later.")
            time.sleep(max(0, NEXT - time.monotonic()))
            NEXT = time.monotonic() + .095
        conn = getattr(THREAD, "conn", None)
        if conn is None:
            conn = THREAD.conn = http.client.HTTPSConnection(HOST, timeout=20)
        try:
            conn.request("GET", path, headers={"User-Agent": "KreeluxSoundLibrary/1.0 (personal local SFX index)"})
            r = conn.getresponse()
            data = r.read(limit+1)
            if len(data) > limit:
                conn.close()
                raise ValueError("Over file size limit")
            if r.length:
                raise http.client.IncompleteRead(data, r.length)
            if r.status == 200:
                if audio:
                    valid = (data.startswith(b"OggS") if name.lower().endswith(".ogg")
                             else data.startswith(b"RIFF") and data[8:12] == b"WAVE")
                    if not valid:
                        raise ValueError("Invalid audio response")
                if not audio and b'mw-category-generated' not in data:
                    raise ValueError("Missing category")
                return data
            if r.status not in (429, 500, 502, 503, 504):
                raise ValueError("HTTP %d" % r.status)
            retry = r.getheader("Retry-After", "")
            delay = 4 * (attempt + 1)
            if retry:
                try:
                    delay = max(delay, int(retry) if retry.isdigit()
                                else parsedate_to_datetime(retry).timestamp() - time.time())
                except (ValueError, OverflowError, TypeError):
                    pass
            with LOCK:
                if delay > 90:
                    PAUSED.set()
                    raise ValueError("Wiki requested a longer wait. Resume later.")
                NEXT = max(NEXT, time.monotonic() + delay)
        except (OSError, http.client.HTTPException):
            conn.close()
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    raise ValueError("Wiki temporarily unavailable")


class Gallery(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cats = set()
        self.originals = set()
        self.titles = set()
        self.more = set()
        self.in_tree = False
        self.in_audio = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div" and a.get("class") == "CategoryTreeItem":
            self.in_tree = True
        if tag == "a":
            href = a.get("href", "")
            if self.in_tree and href.startswith("/w/Category:"):
                self.cats.add(unquote(href.split(":", 1)[1]).replace("_", " "))
                self.in_tree = False
            if href.startswith("/w/Category:") and ("filefrom=" in href or "subcatfrom=" in href):
                self.more.add(href)
        if tag == "audio":
            self.in_audio = a.get("data-mwprovider") == "local"
            if self.in_audio and a.get("data-mwtitle"):
                self.titles.add(a["data-mwtitle"].replace(" ", "_"))
        if tag == "source" and self.in_audio:
            src = a.get("src", "")
            if re.fullmatch(r"/images/[^/?#]+\.(?:ogg|wav)(?:\?[a-zA-Z0-9]+)?", src, re.I):
                self.originals.add(src)

    def handle_endtag(self, tag):
        if tag == "audio":
            self.in_audio = False


def category(title):
    path = "/w/Category:" + quote(title.replace(" ", "_"), safe=":(),'-")
    g = Gallery()
    todo, seen = {path}, set()
    while todo:
        current = todo.pop()
        seen.add(current)
        if len(seen) > 50:
            raise ValueError("Unexpected category pagination")
        g.feed(get(current).decode("utf8"))
        todo |= {u for u in g.more - seen if u.split("?")[0] == path}
    return g


def permitted(path, title):
    return not EXCLUDE.search(unquote(path.split("?")[0]) + " " + title)


def scan():
    if "Sound effects" not in category("Sound files").cats:
        raise ValueError("Sound effects category not found")
    choices = category("Sound effects").cats
    roots = {b + " sounds" for b in BRANCHES}
    if not roots <= choices:
        raise ValueError("Check Wiki category names: " + repr(roots - choices))
    todo, seen, errors, items, excluded = roots, set(), {}, {}, []
    titles = set()
    with ThreadPoolExecutor(max_workers=3) as pool:
        while todo:
            tasks = {pool.submit(category, c): c for c in sorted(todo)}
            seen.update(todo)
            todo = set()
            for task in as_completed(tasks):
                title = tasks[task]
                try:
                    g = task.result()
                except (OSError, ValueError, http.client.HTTPException) as e:
                    errors[title] = str(e)
                    continue
                for c in g.cats - seen:
                    if c.lower().endswith(" sounds") and not EXCLUDE.search(c):
                        todo.add(c)
                    else:
                        excluded.append(c)
                titles.update(g.titles)
                for path in sorted(g.originals):
                    filename = unquote(path.split("?")[0].split("/")[-1])
                    if not permitted(path, title):
                        excluded.append(filename)
                        continue
                    item = items.setdefault(filename, {"name": filename, "path": path, "groups": []})
                    item["groups"].append(title)
            print("Categories", len(seen), "effects", len(items), "pending", len(todo), flush=True)
            if len(seen) + len(todo) > 650:
                raise ValueError("Unexpected category expansion")
    if errors:
        save(ROOT/"scan-errors.json", {"scanned": stamp(), "errors": errors})
        raise RuntimeError("Incomplete scan. Previous catalog kept. See scan-errors.json.")
    # Keep IDs stable even when the site adds another case or punctuation variant.
    previous = ROOT/"catalog.json"
    old = read(previous)["entries"] if previous.exists() else []
    reserved = {v["name"]: v["id"] for v in old}
    reserved.update({v["name"]: v["id"] for v in local().values()})
    catalog, slugs = [], set(reserved.values())
    if len(slugs) != len(reserved):
        raise ValueError("Conflicting assignments in previous index and catalog")
    for name, item in sorted(items.items()):
        slug = reserved.get(name)
        if slug is None:
            slug = re.sub("[^a-z0-9]+", "_", name[:-4].lower()).strip("_")
            if not slug or slug in slugs:
                slug += "_" + hashlib.sha256(name.encode()).hexdigest()[:10]
            if slug in slugs:
                raise ValueError("Duplicate effect ID " + slug)
        slugs.add(slug)
        item.update(id=slug, groups=sorted(item["groups"]))
        catalog.append(item)
    if not catalog:
        raise RuntimeError("No sound effects found")
    save(ROOT/"catalog.json", {"source": SOURCE, "scanned": stamp(), "categories": sorted(seen),
         "errors": errors, "excluded": sorted(set(excluded)),
         "no_original": sorted(titles - items.keys() - set(excluded)), "entries": catalog})
    print(len(catalog), "cataloged,", len(errors), "failed categories:", errors)



def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe(path):
    fmt = path.suffix[1:].lower()
    args = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", fmt,
            "-show_entries", "stream=codec_name,channels,sample_rate,duration", "-of", "json", str(path)]
    streams = json.loads(subprocess.check_output(args, timeout=15))["streams"]
    if len(streams) != 1:
        raise ValueError("Expected one audio stream")
    stream = streams[0]
    codec = stream.get("codec_name", "")
    if not (codec.startswith("pcm_") if fmt == "wav" else codec in ("vorbis", "opus")):
        raise ValueError("Unexpected sound codec")
    duration = float(stream.get("duration", 0))
    if not 1 <= stream["channels"] <= 2:
        raise ValueError("Invalid channel count")
    if not 0 < duration <= 300:
        # A few short Ogg clips have a wrapped final granule timestamp.
        # Count decoded samples with a hard ceiling, keeping the original bytes.
        pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
              "-protocol_whitelist", "file", "-f", fmt, "-i", str(path), "-t", "301",
              "-ac", "1", "-ar", "48000", "-f", "s16le", "pipe:1"], timeout=20)
        duration = len(pcm) / 96000
        if not 0 < duration <= 300:
            raise ValueError("Invalid decoded duration")
    return dict(duration=duration, codec=codec, channels=stream["channels"],
                sample_rate=int(stream["sample_rate"]))


def file_for(slug, name):
    suffix = Path(name).suffix.lower()
    if suffix not in (".ogg", ".wav") or not re.fullmatch(r"[a-z0-9_]{1,180}", slug):
        raise ValueError("Invalid effect ID")
    result = ROOT / "files" / (slug + suffix)
    if result.resolve() != result:
        raise ValueError("Library links are not supported")
    return result


def fetch(item, expected=None):
    target = file_for(item["id"], item["name"])
    path = item["path"]
    if (not permitted(path, " ".join(item["groups"])) or
            unquote(urlsplit(path).path) != "/images/" + item["name"]):
        raise ValueError("Invalid or excluded entry")
    data = get(path, audio=True)
    sha = hashlib.sha256(data).hexdigest()
    if expected and expected != sha:
        raise ValueError("Wiki revision differs from the pinned original")
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        f = Path(tmp)/("original" + target.suffix)
        f.write_bytes(data)
        attrs = probe(f)
        if target.exists():
            if sha != digest(target):
                raise ValueError("Existing original differs, preserved")
        else:
            f.chmod(0o444)
            os.link(f, target)
    return dict(id=item["id"], name=item["name"], category=item["groups"][0],
                groups=item["groups"], source=BASE + path, file="files/" + target.name,
                page=BASE + "/w/File:" + quote(item["name"]), retrieved=stamp(),
                size=len(data), sha256=sha, **attrs)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def local():
    index = ROOT / "index.json"
    rows = read(index)["sounds"] if index.exists() else []
    table = {s["id"]: s for s in rows}
    if len(rows) != len(table):
        raise ValueError("Duplicate local ID")
    return table


def sync():
    catalog = read(ROOT/"catalog.json")
    if catalog.get("source") != SOURCE:
        raise ValueError("Unknown catalog")
    (ROOT/"files").mkdir(exist_ok=True)
    known = local()
    queue, failures = [], {}
    for item in catalog["entries"]:
        key = item["id"]
        saved = known.get(key)
        f = file_for(key, item["name"])
        if saved:
            if saved["name"] != item["name"] or saved["file"] != "files/" + f.name:
                raise ValueError("ID already reserved by another recording: " + key)
            if f.exists():
                if digest(f) != saved["sha256"]:
                    failures[key] = "Existing original differs, preserved"
                continue
        queue.append((item, saved["sha256"] if saved else None))

    def checkpoint():
        save(ROOT/"index.json", dict(source=SOURCE, updated=stamp(),
             sounds=[known[k] for k in sorted(known)]))
        save(ROOT/"pending.json", dict(failed=failures, category_errors=catalog["errors"]))
        print(stamp(), "Local", len(known), "failed", len(failures), flush=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {pool.submit(fetch, item, sha): item["id"] for item, sha in queue}
        for count, task in enumerate(as_completed(tasks), 1):
            key = tasks[task]
            try:
                known[key] = task.result()
            except (OSError, ValueError, KeyError, http.client.HTTPException, subprocess.SubprocessError) as e:
                failures[key] = str(e)
            if count in (5, 25) or count % 100 == 0:
                checkpoint()
    checkpoint()
    if failures or catalog["errors"]:
        raise SystemExit("Partial sync. See pending.json. Existing verified files kept.")


def verify():
    known = local()
    if not known:
        raise ValueError("No cached effects")
    catalog = read(ROOT/"catalog.json")
    expected = {item["id"]: item["name"] for item in catalog["entries"]}
    if (catalog.get("source") != SOURCE or catalog.get("errors") or not expected or
            len(expected) != len(catalog["entries"])):
        raise ValueError("Invalid or incomplete Wiki catalog")
    missing = expected.keys() - known.keys()
    if missing:
        raise ValueError(f"Partial library: {len(missing)} effects missing. Resume with sync.")
    for slug, item in known.items():
        if slug in expected and expected[slug] != item["name"]:
            raise ValueError("Effect ID no longer matches its Wiki filename: " + slug)
        f = file_for(slug, item["name"])
        if (item["file"] != "files/" + f.name or not item["source"].startswith(BASE+"/images/") or
                f.stat().st_size != item["size"] or digest(f) != item["sha256"]):
            raise ValueError("Changed or missing effect: " + slug)
    print(len(known), "verified files,", len({v["sha256"] for v in known.values()}),
          "unique recordings,", sum(v["size"] for v in known.values()), "bytes")


def search(terms):
    words = re.findall("[a-z0-9]+", " ".join(terms).lower())
    matches = []
    for item in local().values():
        text = (item["id"] + " " + " ".join(item["groups"])).lower()
        if all(w in text for w in words):
            matches.append(item)
    for item in matches[:40]:
        print("{id:40s} {duration:7.3f}s  {category}".format(**item))
    print(len(matches), "matches, first 40 shown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["scan", "sync", "verify", "search"])
    parser.add_argument("terms", nargs="*")
    args = parser.parse_args()
    if args.command == "search":
        search(args.terms)
        return
    if args.terms:
        parser.error("Only search accepts terms")
    if args.command == "verify":
        verify()
        return
    import fcntl
    ROOT.mkdir(exist_ok=True)
    with (ROOT/".sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        (scan if args.command == "scan" else sync)()


if __name__ == "__main__":
    main()
