"""The method index: every method of the game's classes, written by `mhforge live dump` from the running game."""
import os
import re
import sqlite3
import zlib

from .scan import home


def _path(game_id="wilds"):
    return os.path.join(home(), "methods-%s.sqlite" % game_id)


def _open(game_id="wilds"):
    p = _path(game_id)
    return sqlite3.connect(p) if os.path.isfile(p) else None


def build(files, game_id, build_id):
    tmp = _path(game_id) + ".new"
    if os.path.exists(tmp):
        os.remove(tmp)
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("CREATE TABLE types(name TEXT PRIMARY KEY, singleton INTEGER, methods BLOB); CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);")
    count = [0, 0]

    def put(name, flag, lines):
        db.execute("INSERT OR REPLACE INTO types VALUES(?,?,?)", (name, int(flag == "singleton"), zlib.compress("\n".join(lines).encode())))
        count[0] += 1
        count[1] += len(lines)

    for path in files:
        name = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if line.startswith("#"):
                    if name:
                        put(name, flag, lines)
                    (name, _, flag), lines = line[1:].partition("\t"), []
                elif line:
                    lines.append(line)
        if name:
            put(name, flag, lines)
    db.execute("INSERT INTO meta VALUES('build', ?)", (str(build_id),))
    db.commit()
    db.close()
    os.replace(tmp, _path(game_id))
    return {"types": count[0], "methods": count[1], "index": _path(game_id), "game_build": build_id}


def info(game_id="wilds"):
    db = _open(game_id)
    if not db:
        return None
    try:
        return {"game_build": db.execute("SELECT value FROM meta WHERE key='build'").fetchone()[0], "types": db.execute("SELECT COUNT(*) FROM types").fetchone()[0]}
    finally:
        db.close()


def methods(name, flt=None, limit=40):
    """{methods, count, singleton} of one class; None when the index has not been made."""
    db = _open()
    if not db:
        return None
    try:
        r = db.execute("SELECT singleton, methods FROM types WHERE name = ?", (name,)).fetchone()
    finally:
        db.close()
    rows = zlib.decompress(r[1]).decode().split("\n") if r else []
    rows = [m for m in rows if not flt or flt.lower() in m.lower()]
    return {"count": len(rows), "list": rows[:limit], **({"singleton": "sdk.get_managed_singleton(\"%s\")" % name} if r and r[0] else {})}


def search(word, limit=40, within=None):
    """(count, ["class: signature"]) of methods whose own name contains the word."""
    db = _open()
    if not db:
        return None
    rx = re.compile(r" ([^ (]*%s[^ (]*)\(" % re.escape(word), re.I)
    hits, n = [], 0
    try:
        for name, blob in db.execute("SELECT name, methods FROM types ORDER BY LENGTH(name), name"):
            if within and within.lower() not in name.lower():
                continue
            for m in zlib.decompress(blob).decode().split("\n"):
                if rx.search(m):
                    n += 1
                    if len(hits) < limit:
                        hits.append("%s: %s" % (name, m))
    finally:
        db.close()
    return n, hits
