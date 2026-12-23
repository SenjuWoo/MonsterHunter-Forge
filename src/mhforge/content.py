"""Opens the game files a project ships and reports what the game would trip over: unreadable content, resources nobody
provides, textures without mips, tables older than the installed game. Findings are warnings: the game has the last word."""
import os
import re

from . import convert, formats, mdf, msg, project, rsz, tex, toolbox
from .core import CliError, walk_files

_KNOWN = re.compile(r"\.(tex|mesh|mdf2|pfb|user|scn|chain2|clsp|jcns|msg)$", re.I)


def _warn(where, message):
    return {"level": "warning", "file": where, "message": message}


def _table_rows(doc):
    """{class of a list's items: how many} for the lists right under the root object."""
    root = (doc.get("data") or [None])[0]
    if not isinstance(root, dict):
        return {}
    return {k: len(v) for k, v in root.items() if isinstance(v, list) and v and isinstance(v[0], dict)}


def _resources(kind, doc):
    if kind == "mdf2":
        return [(p, "material %s" % m["name"]) for m in doc["materials"] for p in m["textures"].values() if p]
    out = []

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and "/" in v and _KNOWN.search(v):
            out.append((v, "the file"))

    walk(doc.get("data"))
    return out


def check(proj, prof, gf=None):
    """Warnings for every option's natives/ files. `gf` is the game's file index, when there is one to compare with."""
    if prof["id"] != "wilds":
        return []
    issues, shipped, todo = [], set(), []
    prefix = prof["natives_root"].lower() + "/"
    for o in proj["options"]:
        root = project.option_dir(proj, o)
        for f in walk_files(root) if os.path.isdir(root) else []:
            if f.lower().startswith(prefix):
                shipped.add(re.sub(r"\.\d+$", "", f.lower()[len(prefix):]))
                todo.append(("options/%s/%s" % (o["dir"], f), os.path.join(root, *f.split("/")), f))
    have_types = bool(toolbox.locate("rsz-types")[0])
    known = {}

    def provided(path):
        low = path.lower().lstrip("@")
        if low not in known:
            known[low] = low in shipped or gf is None or bool(gf.resolve(low))
        return known[low]

    for where, path, rel in todo:
        kind = formats.split_versioned(rel)[0]
        if kind not in ("mdf2", "msg", "tex") + convert.DATA_KINDS or (kind in convert.DATA_KINDS and not have_types):
            continue
        with open(path, "rb") as f:
            blob = f.read()
        if formats.sniff(blob[:16]) != kind:
            continue  # validate reports that itself
        try:
            if kind == "tex":
                t = tex.info(blob)
                tex.mips(blob)
                if t["mips"] == 1 and max(t["width"], t["height"]) > 64 and "/gui/" not in rel.lower():
                    issues.append(_warn(where, "no smaller mips: the texture will shimmer at a distance (mhforge encode writes them)"))
                continue
            doc = mdf.decode(blob)[0] if kind == "mdf2" else msg.decode(blob)[0] if kind == "msg" else rsz.decode(blob, convert.types())[0]
        except (CliError, ValueError, KeyError, IndexError) as e:
            issues.append(_warn(where, "the content cannot be read: %s" % getattr(e, "message", e)))
            continue
        if doc.get("$crc"):
            issues.append(_warn(where, "saved with an older version of %s: remake it from the current game file" % ", ".join(list(doc["$crc"])[:3])))
        missing = {}
        for p, who in _resources(kind, doc):
            if not provided(p):
                missing.setdefault(p, who)
        for p, who in list(missing.items())[:12]:
            issues.append(_warn(where, "%s names %s, which neither this project nor the game has" % (who, p)))
        if gf is not None and kind in convert.DATA_KINDS + ("msg",):
            original = gf.resolve(rel)
            if original:
                base = msg.decode(gf.read(original))[0] if kind == "msg" else convert.decode(gf.read(original), original)[0]
                now, mine = ({"entries": len(d["entries"])} if kind == "msg" else _table_rows(d) for d in (base, doc))
                for k, n in now.items():
                    if mine.get(k, 0) < n:
                        issues.append(_warn(where, "%s has %d rows, the game's own file %d: rows the game added are lost unless that is the point"
                                            % (k, mine.get(k, 0), n)))
    return issues
