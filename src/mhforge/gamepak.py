"""The game's own files: an index of every pak entry by path, search, and extraction. Read-only towards the game.

Paks store hashes, not names; a path list (mhforge tools --install path-list) gives the names back. When several
paks hold the same file the highest patch wins, as in the game. Extracted files are the game's: keep them on this
machine, ship only what a mod needs to replace."""
import contextlib
import json
import os
import re
import sqlite3
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from . import formats, msg, pak, toolbox
from .core import CliError, ENV, FAIL, USAGE, posix
from .scan import home

SCHEMA = 7
PAK_NAME = re.compile(r"re_chunk_(\d+)\.pak(?:\.sub_(\d+)\.pak)?(?:\.patch_(\d+)\.pak)?$|re_dlc.*\.pak$", re.I)


def pak_files(gdir):
    """Every game pak, lowest priority first: base chunks, then patches by number."""
    rows = []
    for folder in (gdir, os.path.join(gdir, "dlc")):
        for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            m = PAK_NAME.match(n)
            if m:
                rows.append(((int(m.group(3) or 0), int(m.group(1) or 0), int(m.group(2) or -1)), os.path.join(folder, n)))
    return [p for _, p in sorted(rows)]


def _hash_worker():
    """A helper process: paths on stdin, one per line; eight hash bytes per path on stdout."""
    out = bytearray()
    for p in sys.stdin.buffer.read().decode("utf-8").split("\n"):
        out += struct.pack("<II", *pak.path_hash(p))
    sys.stdout.buffer.write(out)


def _named(paths):
    """{(lower, upper): path}. Hashing 350,000 paths takes a while, so a long list is split over a few processes."""
    size = 12000 if len(paths) < 96000 else len(paths) // 8 + 1
    parts = [paths[i:i + size] for i in range(0, len(paths), size)]
    boot = "import sys; sys.path.insert(0, %r); from mhforge.gamepak import _hash_worker; _hash_worker()" % os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def run(part):
        if len(parts) > 3:
            try:
                r = subprocess.run([sys.executable, "-I", "-S", "-c", boot], input="\n".join(part).encode(), capture_output=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if r.returncode == 0 and len(r.stdout) == 8 * len(part):
                    return list(struct.iter_unpack("<II", r.stdout))
            except OSError:
                pass
        return [pak.path_hash(p) for p in part]

    with ThreadPoolExecutor(8) as ex:
        hashes = list(ex.map(run, parts))
    return {h: p for hs, part in zip(hashes, parts) for h, p in zip(hs, part)}


def _db_path(prof):
    return os.path.join(home(), "game-files-%s.sqlite" % prof["id"])


def _stamp(paks, plist):
    return json.dumps([SCHEMA, [[os.path.basename(p), os.path.getsize(p), int(os.path.getmtime(p))] for p in paks],
                       [os.path.getsize(plist), int(os.path.getmtime(plist))]])


def _versioned(path):
    """(path without its version, version) in lower case, or (path, None)."""
    m = re.match(r"(.+\.[a-z0-9]+)\.(\d+)$", (path or "").lower())
    return (m.group(1), int(m.group(2))) if m else (path, None)


def build(prof, gdir):
    plist = toolbox.need("path-list", "naming the game's files")
    paks = pak_files(gdir)
    if not paks:
        raise CliError("no game paks in %s" % gdir, ENV, fix="--game-dir <the folder with MonsterHunterWilds.exe>, or let Steam verify the game files")
    with open(plist, encoding="utf-8", errors="replace") as f:
        names = _named(sorted({pak.natives_relative(ln.strip()) or posix(ln.strip()) for ln in f if ln.strip()}))
    files, seen = {}, 0
    for i, p in enumerate(paks):
        for e in pak.read_toc(p, decrypt=True)["entries"]:
            seen += 1
            files[(e["lower"], e["upper"])] = (i, e)
    tmp = "%s.%d.tmp" % (_db_path(prof), os.getpid())
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);"
                     "CREATE TABLE files(path TEXT PRIMARY KEY, kind TEXT, pak INT, size INT, entry TEXT, old INT) WITHOUT ROWID;")
    named = 0
    # After a format change the paks hold a file twice, name.chain2.13 and name.chain2.14: the newest pak has the live one.
    newest, live = {}, {}
    for key, (i, _) in files.items():
        base, ver = _versioned(names.get(key))
        if ver is not None:
            newest[base] = max(newest.get(base, (-1, -1)), (i, ver))
            ext = base.rsplit(".", 1)[-1]
            live[ext] = max(live.get(ext, (-1, -1)), (i, ver))

    def rows():
        nonlocal named
        for key, (i, e) in files.items():
            path = names.get(key)
            named += path is not None
            base, ver = _versioned(path)
            path = (path or "_unnamed/%08x%08x" % (key[1], key[0])).lower()
            kind = formats.split_versioned(path)[0] or os.path.splitext(path)[1].lstrip(".")
            yield path, kind, i, e["stored"] if e["compression"] == "none" and not e["chunked"] else e["size"] or e["stored"], json.dumps([e["offset"], e["stored"], e["size"], e["compression"], e["encryption"], e["chunked"]]), int(ver is not None and newest[base] != (i, ver))

    db.executemany("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?)", rows())
    db.execute("CREATE INDEX kinds ON files(kind)")
    meta = {"stamp": _stamp(paks, plist), "paks": json.dumps([os.path.relpath(p, gdir) for p in paks]), "named": named, "entries": seen, "files": len(files),
            "suffixes": json.dumps({ext: v for ext, (_, v) in sorted(live.items())})}
    db.executemany("INSERT INTO meta VALUES(?,?)", [(k, str(v)) for k, v in meta.items()])
    db.commit()
    db.close()
    os.replace(tmp, _db_path(prof))


class GameFiles:
    """The index, rebuilt by itself when a pak or the path list changed."""

    def __init__(self, prof, gdir):
        self.prof, self.gdir = prof, gdir
        self.rebuilt = False
        plist = toolbox.need("path-list", "naming the game's files")
        want = _stamp(pak_files(gdir), plist)
        if self._open() != want:
            if getattr(self, "db", None):
                self.db.close()
            build(prof, gdir)
            self.rebuilt = True
            self._open()
        self.paks = json.loads(self.meta["paks"])
        self._chunks = {}

    def _open(self):
        self.db, self.meta = None, {}
        if not os.path.isfile(_db_path(self.prof)):
            return None
        self.db = sqlite3.connect(_db_path(self.prof))
        try:
            self.meta = dict(self.db.execute("SELECT k, v FROM meta"))
        except sqlite3.DatabaseError:
            return None
        return self.meta.get("stamp")

    def close(self):
        if self.db:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def info(self):
        kinds = dict(self.db.execute("SELECT kind, COUNT(*) FROM files GROUP BY kind ORDER BY COUNT(*) DESC LIMIT 30"))
        return {"files": int(self.meta["files"]), "named": int(self.meta["named"]), "unnamed": int(self.meta["files"]) - int(self.meta["named"]),
                "paks": len(self.paks), "kinds": kinds, "index": _db_path(self.prof), "rebuilt": self.rebuilt}

    def suffixes(self):
        """{type: version} as the installed game uses them."""
        return json.loads(self.meta["suffixes"])

    def find(self, words=(), kind=None, regex=None, limit=None):
        """(total, rows): paths holding every word, shortest first, without the ones a newer format replaced."""
        where, args = ["old = 0"], []
        for w in words:
            where.append("path LIKE ? ESCAPE '!'")
            w = posix(w.lower())
            for c in "!%_":
                w = w.replace(c, "!" + c)
            args.append("%" + w + "%")
        if kind:
            where.append("kind = ?")
            args.append(kind.lower().lstrip("."))
        rows = self.db.execute("SELECT path, kind, size, pak FROM files WHERE " + " AND ".join(where)
                               + " ORDER BY LENGTH(path), path", args).fetchall()
        if regex:
            rows = [r for r in rows if regex.search(r[0])]
        return len(rows), [{"path": r[0], "kind": r[1], "bytes": r[2], "pak": self.paks[r[3]]} for r in rows[:limit]]

    def resolve(self, name):
        """The indexed path of a file given with or without natives/STM/ and the version suffix, or None."""
        name = posix(name).lower().lstrip("/")
        for cand in (name, "natives/stm/" + name):
            if self.db.execute("SELECT 1 FROM files WHERE path = ?", (cand,)).fetchone():
                return cand
            r = self.db.execute("SELECT path FROM files WHERE path >= ? AND path < ? ORDER BY old, LENGTH(path) LIMIT 1", (cand + ".", cand + "/")).fetchone()
            if r:
                return r[0]
        return None

    def read(self, path):
        r = self.db.execute("SELECT pak, entry FROM files WHERE path = ?", (path,)).fetchone()
        if not r:
            raise CliError("not a game file: %s" % path, USAGE, fix="mhforge game find <words>")
        pak_path = os.path.join(self.gdir, self.paks[r[0]])
        off, stored, size, comp, enc, chunked = json.loads(r[1])
        if chunked and r[0] not in self._chunks:
            self._chunks[r[0]] = pak.read_toc(pak_path, decrypt=True)["chunks"]
        with open(pak_path, "rb") as f:
            return pak.read_entry(f, {"offset": off, "stored": stored, "size": size, "compression": comp, "encryption": enc, "chunked": chunked},
                                  self._chunks.get(r[0]))

    def texts(self, language="English"):
        """The game's text by GUID, in the table `texts`; read from every .msg once per game update."""
        if self.meta.get("texts") == language:
            return
        self.db.executescript("DROP TABLE IF EXISTS texts; CREATE TABLE texts(guid TEXT, name TEXT, text TEXT, path TEXT);")
        rows = []
        for (path,) in self.db.execute("SELECT path FROM files WHERE kind = 'msg'").fetchall():
            rows += [(guid, name, text, path) for guid, name, text in msg.entries(self.read(path), language) if text]
        self.db.executemany("INSERT INTO texts VALUES(?,?,?,?)", rows)
        self.db.execute("CREATE INDEX text_guid ON texts(guid)")
        self.db.execute("INSERT OR REPLACE INTO meta VALUES('texts', ?)", (language,))
        self.db.commit()
        self.meta["texts"] = language

    def text(self, guid):
        self.texts()
        r = self.db.execute("SELECT text FROM texts WHERE guid = ?", (guid,)).fetchone()
        return r[0] if r else None

    def find_text(self, words, limit):
        self.texts()
        where, args = " AND ".join(["(text LIKE ? OR name LIKE ?)"] * len(words)), [x for w in words for x in ["%" + w + "%"] * 2]
        total = self.db.execute("SELECT COUNT(*) FROM texts WHERE " + where, args).fetchone()[0]
        rows = self.db.execute("SELECT guid, name, text, path FROM texts WHERE " + where + " ORDER BY LENGTH(text), path LIMIT ?", args + [limit])
        return total, [{"text": t if len(t) < 160 else t[:157] + "...", "name": n, "guid": g, "file": deployed(p)} for g, n, t, p in rows]

    def references(self, path, blob):
        """Game files this file names: textures of a material, meshes of a prefab, and the full-size streaming copy."""
        out = []
        refs = formats.resource_refs(blob)
        if ".mesh." in path:
            refs.append(path.split(".mesh.")[0] + ".mdf2")
        for ref in refs:
            hit = self.resolve(ref.lstrip("@"))
            if hit:
                out.append(hit)
        if path.startswith("natives/stm/") and not path.startswith("natives/stm/streaming/"):
            hit = "natives/stm/streaming/" + path[12:]
            if self.db.execute("SELECT 1 FROM files WHERE path = ?", (hit,)).fetchone():
                out.append(hit)
        return out


def deployed(path):
    """natives/stm/... as mods write it: natives/STM/..."""
    return "natives/STM/" + path[12:] if path.startswith("natives/stm/") else path


def extract(gf, paths, out_dir, refs=0, limit=200, force=False):
    todo, done, written, skipped, total = [(p, refs) for p in paths], set(), [], 0, 0
    while todo:
        path, depth = todo.pop(0)
        if path in done:
            continue
        done.add(path)
        if len(done) > limit:
            raise CliError("more than %d files match" % limit, USAGE, fix="narrow the words, or raise --limit; %d files were written" % len(written))
        blob = gf.read(path)
        if depth:
            todo += [(r, depth - 1 if not r.startswith("natives/stm/streaming/") else 0) for r in gf.references(path, blob)]
        dest = os.path.join(out_dir, *deployed(path).split("/"))
        if os.path.exists(dest) and not force:
            skipped += 1
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(blob)
        total += len(blob)
        written.append(deployed(path))
    if not done:
        raise CliError("nothing matches", FAIL, fix="mhforge game find <words>")
    return {"written": len(written), "already_there": skipped, "bytes": total, "files": written}


@contextlib.contextmanager
def if_ready(prof, game_dir=None):
    """The file index when the game, the path list and a built index are all there; else None. Never builds one."""
    from . import game
    gf = None
    try:
        if os.path.isfile(_db_path(prof)) and toolbox.locate("path-list")[0]:
            gf = GameFiles(prof, game.require_game(prof, game_dir))
    except CliError:
        gf = None
    try:
        yield gf
    finally:
        if gf:
            gf.close()
