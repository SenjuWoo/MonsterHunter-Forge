"""Commands over the game's own files: game, find, text, decode, encode, query, edit, types. Wired into the parser by cli.py."""
import os
import re

from . import convert, formats
from .core import CliError, ENV, FAIL, OK, USAGE, posix

EXAMPLES = {
    "game": "mhforge game find ch03 034 --kind mesh",
    "decode": "mhforge decode GameDesign/Text/Excel_Data/ArmorSeries.msg --out work",
    "encode": "mhforge encode skin.png --like ch03_034_0012_ALBD.tex --project . --option main",
    "query": "mhforge query GameDesign/Common/Item/ItemData.user --where \"_SellPrice>5000\" --fields _ItemId,_SellPrice",
    "edit": "mhforge edit GameDesign/Common/Item/ItemData.user --where _ItemId=ITEM_0001 --set _SellPrice=100 --project .",
    "find": "mhforge find Alma --kind character",
    "text": "mhforge text Mega Potion",
    "types": "mhforge types app.HunterCharacter",
}


def regex(text, flag):
    try:
        return re.compile(text, re.I) if text else None
    except re.error as e:
        raise CliError("%s is not a valid regular expression: %s" % (flag, e), USAGE)


class _Game:
    """The game's file index, opened only when a command needs it."""

    def __init__(self, a):
        self.a, self.gf = a, None

    def __call__(self):
        from . import game, gamepak
        if self.gf is None:
            prof = game.profile(self.a.game)
            self.gf = gamepak.GameFiles(prof, game.require_game(prof, self.a.game_dir))
        return self.gf

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.gf:
            self.gf.close()


def _option_dir(a):
    from . import project
    if not getattr(a, "project", None):
        return None
    proj = project.load(a.project)
    a.guard(proj["_dir"], a)
    return project.option_dir(proj, project.find_option(proj, a.option) if a.option else proj["options"][0])


def _destination(a, rel):
    """The full path of an output that keeps its place in the game's folder tree."""
    opt = _option_dir(a)
    root = opt or (a.guard(a.out, a) if a.out else None)
    if not root:
        raise CliError("where should the file go?", USAGE, fix="--project <project> [--option <option>], or --out <folder>")
    dest = os.path.join(root, *posix(rel).split("/"))
    inside, base = os.path.realpath(dest), os.path.realpath(root)
    if ":" in posix(rel) or not os.path.normcase(inside).startswith(os.path.normcase(os.path.join(base, ""))):
        raise CliError("the in-game path leads out of the folder: %s" % rel, USAGE, fix="a path such as natives/STM/Art/..., without ..")
    return dest


def _save(path, blob):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(blob)


# ---------------------------------------------------------------- commands

def cmd_game(a):
    from . import gamepak
    rx = regex(a.match, "--match")
    with _Game(a) as g:
        gf = g()
        if a.action == "info":
            return {"ok": True, **gf.info(), "next": "mhforge game find <words>"}, OK
        if not a.words and not rx and not a.kind:
            raise CliError("game %s needs words, --match or --kind" % a.action, USAGE, fix="mhforge game %s ch03 034 --kind mesh" % a.action)
        exact = [gf.resolve(w) for w in a.words] if a.words and all("/" in w for w in a.words) else []
        limit = a.limit if a.limit is not None else 25 if a.action == "find" else 200
        if exact and all(exact):
            total, rows = len(exact), [{"path": p} for p in exact]
        else:
            total, rows = gf.find(a.words, a.kind, rx, limit if a.action == "find" else None)
        if a.action == "find":
            return {"ok": True, "count": total, "files": rows, "truncated": max(0, total - len(rows)),
                    "next": "mhforge game extract <words or path> --out <folder>   |   mhforge decode <path> --out <folder>"}, OK
        dest = _option_dir(a) or (a.guard(a.out, a) if a.out else None)
        if not dest:
            raise CliError("where should the files go?", USAGE, fix="--out <folder>, or --project <project> [--option <option>]")
        if total > limit:
            raise CliError("%d files match, more than --limit %d" % (total, limit), USAGE, fix="narrow the words or --match, or raise --limit",
                           sample=[r["path"] for r in rows[:5]])
        r = gamepak.extract(gf, [x["path"] for x in rows], dest, a.refs, limit, a.force)
    r["truncated"], r["files"] = max(0, len(r["files"]) - 40), r["files"][:40]
    return {"ok": True, "out": dest, **r, "note": "these are the game's own files: change what your mod changes and ship only that"}, OK


def _full_size(src, g):
    """A game texture's pixels in full: the file at its own path is a small copy when streaming/ has a bigger one."""
    if src.origin == "game" and "/streaming/" not in src.rel.lower():
        big = g().resolve(src.rel.replace("natives/STM/", "natives/STM/streaming/", 1))
        if big:
            return g().read(big)
    return src.blob


def cmd_decode(a):
    from . import tex
    with _Game(a) as g:
        src = convert.Source(a.source, g, _option_dir(a))
        kind = formats.sniff(src.blob[:16])
        blob = _full_size(src, g) if kind == "tex" else src.blob
    default = re.sub(r"\.tex(\.\d+)?$", "", src.base, flags=re.I) + ".png" if kind == "tex" else src.base + ".json"
    if a.out:
        out = a.guard(a.out, a)
        if not os.path.splitext(out)[1] or os.path.isdir(out):
            out = os.path.join(out, default)
    else:
        out = a.guard(os.path.join(os.path.dirname(src.name), default) if src.origin == "file" else default, a)
    if kind == "tex":
        tex.to_image(blob, out)
        t = tex.info(blob)
        return {"ok": True, "source": src.rel or src.name, "from": src.origin, "out": out, "texture": t, "back": "mhforge encode \"%s\" --like %s --project <project>" % (
            out, src.rel or src.name)}, OK
    doc, exact = convert.decode(src.blob, src.base)
    doc = {"$format": doc["$format"], **({"$path": src.rel} if src.rel else {}), **({} if exact else {"$exact": False}), **doc}
    convert.write_doc(out, doc)
    r = {"ok": True, "source": src.rel or src.name, "from": src.origin, "out": out, "exact": exact, "outline": convert.outline({k: v for k, v in doc.items() if k != "tables"}),
         "back": "mhforge encode \"%s\" --project <project>" % out}
    if doc.get("$crc"):
        r["warning"] = "saved with an older version of: %s. The game may ignore the file, and these fields may be misread" % ", ".join(list(doc["$crc"])[:6])
    if not exact:
        r["warning"] = "decoding and encoding this file does not give the same bytes: read it, but do not ship an encoded copy"
    return r, OK


def _like(a, g):
    """(format id, flags, path in the game) taken from a reference texture."""
    from . import tex
    src = convert.Source(a.like, g)
    return tex.info(_full_size(src, g)), src.rel


def cmd_encode(a):
    from . import tex
    if a.source.lower().endswith(".json"):
        doc = convert.read_doc(a.source)
        blob = convert.encode(doc)
        rel = a.path or doc.get("$path")
        if a.out and re.search(r"\.\w+\.\d+$", a.out):
            dest = a.guard(a.out, a)
        else:
            dest = _destination(a, rel or os.path.basename(a.source)[:-5])
        _save(dest, blob)
        return {"ok": True, "out": dest, "bytes": len(blob), "checked": "reads back"}, OK
    with _Game(a) as g:
        t, rel = _like(a, g) if a.like else (None, None)
    fmt = tex.format_id(a.format) if a.format else t["format"] if t else None
    blob = tex.from_image(a.source, fmt, 1 if a.no_mips or (t and t["mips"] == 1) else 0)
    if a.out and a.out.lower().endswith(".tex.%d" % tex.VERSION):
        dest = a.guard(a.out, a)
    else:
        rel = a.path or rel
        if rel:
            from . import game, project
            rel = project.normalize_target(rel, game.profile(a.game))[0].replace("natives/STM/streaming/", "natives/STM/")
        dest = _destination(a, rel or os.path.splitext(os.path.basename(a.source))[0] + ".tex.%d" % tex.VERSION)
    _save(dest, blob)
    new = tex.info(blob)
    r = {"ok": True, "out": dest, "bytes": len(blob), "texture": new}
    if t and (t["width"] * new["height"] != t["height"] * new["width"]):
        r["warning"] = "the reference is %dx%d: a different aspect ratio stretches on the model" % (t["width"], t["height"])
    if new["mips"] == 1 and max(new["width"], new["height"]) > 64 and not a.no_mips and not (t and t["mips"] == 1):
        r["warning"] = "the image has no smaller mips: it will shimmer at a distance"
    return r, OK


def _fields(node, names, gf=None):
    if names:
        out = {n: (None if (v := convert.get(node, convert._steps(n))) is convert._MISSING else convert.outline(v, 1)) for n in names}
    else:
        out = convert.outline(node, 1)
    return _with_text(out, gf) if gf else out


_GUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")


def _with_text(v, gf):
    """Text GUIDs with the words they stand for."""
    if isinstance(v, dict):
        return {k: _with_text(x, gf) for k, x in v.items()}
    if isinstance(v, list):
        return [_with_text(x, gf) for x in v]
    if isinstance(v, str) and _GUID.match(v) and v != "00000000-0000-0000-0000-000000000000":
        t = gf.text(v)
        return {"guid": v, "text": t} if t else v
    return v


def cmd_find(a):
    import json
    from . import names
    with _Game(a) as g:
        n, rows = names.find(g(), a.words, a.kind, a.limit)
        failed = json.loads(g().meta.get("names_failed", "[]"))
    out = {"ok": bool(n), "count": n, "found": rows, "truncated": max(0, n - len(rows))}
    if failed:
        out["warning"] = "tables that could not be read: " + "; ".join(failed)
    if n:
        out["next"] = "mhforge mesh preview <model>   |   mhforge query <its data table>   |   mhforge new <name> --preset <preset> --set targets=<model>"
    else:
        out["fix"] = "names are the English ones from the game; fewer words, or mhforge text <words> for everything written in the game"
    return out, OK if n else FAIL


def cmd_text(a):
    with _Game(a) as g:
        n, rows = g().find_text(a.words, a.limit)
    return {"ok": bool(n), "count": n, "texts": rows, "truncated": max(0, n - len(rows)),
            "next": "mhforge query <data file> --where <field>=<guid>   |   mhforge edit <file.msg> --where name=<name> --set text.English=\"...\" --project <project>",
            **({} if n else {"fix": "fewer or shorter words; the text is matched in English"})}, OK if n else FAIL


def cmd_query(a):
    with _Game(a) as g:
        return _query(a, g)


def _query(a, g):
    src = convert.Source(a.source, g, _option_dir(a))
    doc, exact = convert.decode(src.blob, src.base)
    conds = [convert.condition(w) for w in a.where or []]
    names = [n.strip() for n in a.fields.split(",") if n.strip()] if a.fields else []
    if not conds and not a.type and not names:
        return {"ok": True, "source": src.rel or src.name, "from": src.origin, "outline": convert.outline({k: v for k, v in doc.items() if k != "tables"}),
                "next": "narrow it: --where field=value, --type <class>, --fields a,b"}, OK
    hits = convert.select(doc, conds, a.type, [convert._steps(n) for n in names] if names and not conds else [])
    return {"ok": bool(hits), "source": src.rel or src.name, "from": src.origin, "count": len(hits),
            "matches": [{"at": p, "values": _fields(n, names, g() if a.text else None)} for p, n, _ in hits[:a.limit]], "truncated": max(0, len(hits) - a.limit),
            **({} if hits else {"fix": "nothing matches: run the query without --where to see the fields"})}, OK if hits else FAIL


def cmd_edit(a):
    if a.remove and (a.set or a.clone):
        raise CliError("--remove stands alone", USAGE)
    if not a.set and not a.remove:
        raise CliError("what should change?", USAGE, fix="--set field=value (repeat for more), or --remove")
    if not a.where and not a.type and (a.remove or a.clone):
        raise CliError("--%s needs --where or --type" % ("remove" if a.remove else "clone"), USAGE)
    with _Game(a) as g:
        src = convert.Source(a.source, g, _option_dir(a))
    doc, exact = convert.decode(src.blob, src.base)
    if not exact and not a.force:
        raise CliError("this file does not survive a decode and encode unchanged, so an edited copy may be wrong", FAIL,
                       fix="edit it with REE Content Editor (mhforge tools --install content-editor), or go on anyway with --force")
    log = convert.edit(doc, [convert.condition(w) for w in a.where or []], [convert.assignment(s) for s in a.set or []], a.type, a.clone, a.remove)
    if not log:
        raise CliError("nothing matches", FAIL, fix="look first: mhforge query \"%s\"" % a.source)
    blob = convert.encode(doc)
    out = {"ok": True, "source": src.rel or src.name, "from": src.origin, "changed": len(log),
           "changes": [{"at": p, "set": c} for p, c in log[:a.limit]], "truncated": max(0, len(log) - a.limit)}
    if a.dry_run:
        return {**out, "written": False}, OK
    dest = a.guard(src.name, a) if a.in_place and src.origin == "file" else _destination(a, src.rel or src.base)
    _save(dest, blob)
    return {**out, "written": dest, "bytes": len(blob), "note": "the whole file ships with the mod: it wins over other mods that change the same file"}, OK


def cmd_types(a):
    from . import tdb
    no_methods = "the method list comes from the running game: mhforge live start, mhforge live dump, mhforge live stop (once per game update)"
    if a.method:
        found = tdb.search(a.method, a.limit, a.name or a.find)
        if found is None:
            raise CliError("no method index yet", ENV, fix=no_methods)
        return {"ok": bool(found[0]), "count": found[0], "methods": found[1], "truncated": max(0, found[0] - len(found[1])),
                "next": "mhforge types <class> --filter <word>"}, OK if found[0] else FAIL
    T = convert.types()
    if a.find:
        want = a.find.lower()
        names = sorted((n for n in T.ids if want in n.lower()), key=lambda n: (len(n), n))
        enums = sorted((n for n in T.enum_table() if want in n.lower()), key=lambda n: (len(n), n))
        return {"ok": bool(names or enums), "classes": names[:a.limit], "enums": enums[:a.limit], "count": len(names), "enum_count": len(enums),
                "next": "mhforge types <name>"}, OK if names or enums else FAIL
    if not a.name:
        raise CliError("types needs a class or enum name, or --find", USAGE, fix="mhforge types --find Armor")
    out, limit = {"ok": True, "name": a.name}, a.limit
    e = T.enum(a.name)
    if e:
        items = [{"name": n, "value": v} for n, v in e[1].items() if not a.filter or a.filter.lower() in n.lower()]
        out["enum"], out["truncated"] = items[:limit], max(0, len(items) - limit)
    tid = T.ids.get(a.name)
    if tid is None and not e:
        near = sorted((n for n in T.ids if a.name.lower().split(".")[-1] in n.lower()), key=len)[:8]
        raise CliError("no class or enum named %s" % a.name, USAGE, fix="near: " + ", ".join(near) if near else "mhforge types --find <word>")
    if tid is not None and not e:
        parents, t = [], T.by_id[tid].get("parent")
        while t and t in T.ids and len(parents) < 12:
            parents.append(t)
            t = T.by_id[T.ids[t]].get("parent")
        rows = [{"name": f.name, "type": f.type or f.kind, "stored_as": f.kind + ("[]" if f.array else ""), **({"enum": True} if f.enum else {})}
                for f in T.fields(tid) if not a.filter or a.filter.lower() in f.name.lower()]
        out.update({"parents": parents, "fields": rows[:limit], "truncated": max(0, len(rows) - limit),
                    "note": "fields as the data files store them"})
    m = tdb.methods(a.name, a.filter, limit)
    if m is not None:
        out["methods"] = m
    else:
        out["methods_note"] = no_methods
    return out, OK


def register(add):
    def place(sp, project_only=False):
        sp.add_argument("--project", help="mod project to write into (its copy of the file is used when it has one)")
        sp.add_argument("--option", help="with --project: which option (default: the first)")
        if not project_only:
            sp.add_argument("--out", help="folder to write into instead")

    sp = add("game", cmd_game, "The game's own files: search all of them by path, and extract originals to work from.")
    sp.add_argument("action", choices=["info", "find", "extract"], help="what to do")
    sp.add_argument("words", nargs="*", help="words the path must hold, or exact paths (natives/STM/ and the version suffix may be left out)")
    sp.add_argument("--kind", help="only this file type: mesh, tex, mdf2, user, pfb, scn, msg ...")
    sp.add_argument("--match", help="only paths matching this regular expression")
    sp.add_argument("--limit", type=int, help="find: most results to print (25); extract: most files to write (200)")
    sp.add_argument("--refs", type=int, default=0, metavar="N", help="extract: follow references N steps (1: a mesh brings its material; 2: the textures too)")
    place(sp)
    sp.add_argument("--force", action="store_true", help="extract: overwrite files that are already there")

    sp = add("decode", cmd_decode, "A game file as something editable: data, material and text files as JSON, textures as .png, .tga or .dds.")
    sp.add_argument("source", help="a file, or a path in the game (natives/STM/ and the version suffix may be left out)")
    sp.add_argument("--project", help="read this mod project's copy when it has one")
    sp.add_argument("--option", help="with --project: which option (default: the first)")
    sp.add_argument("--out", help="output file or folder (default: beside the file, or here for a game path)")

    sp = add("encode", cmd_encode, "The way back: JSON from decode to its game file, or an image to a .tex.")
    sp.add_argument("source", help=".json from mhforge decode, or an image (.png .tga .jpg .bmp .tif .hdr .dds)")
    place(sp)
    sp.add_argument("--path", help="in-game path of the result (default: where the JSON or --like came from)")
    sp.add_argument("--like", metavar="TEX", help="image: take format and in-game path from this texture (a file or a path in the game)")
    sp.add_argument("--format", help="image: BC7_UNORM_SRGB, BC7_UNORM, BC1_UNORM_SRGB, BC5_UNORM, BC4_UNORM, R8G8B8A8_UNORM ...")
    sp.add_argument("--no-mips", action="store_true", help="image: store the full size only (the default when --like has no smaller ones, as UI images do)")

    for name, fn, desc in (("query", cmd_query, "Look inside a data, material or text file: find objects by their values and print chosen fields."),
                           ("edit", cmd_edit, "Change values in a data, material or text file and write the result into a mod project.")):
        sp = add(name, fn, desc)
        sp.add_argument("source", help="a file, or a path in the game")
        sp.add_argument("--where", action="append", metavar="FIELD=VALUE", help="only objects where this holds; repeat to narrow; also != ~ > < >= <=, and a.b[0] paths")
        sp.add_argument("--type", help="only objects whose class name contains this")
        if name == "query":
            sp.add_argument("--fields", help="comma-separated fields to print (default: all, shortened)")
            sp.add_argument("--text", action="store_true", help="show the English text behind each text GUID")
        else:
            sp.add_argument("--set", action="append", metavar="FIELD=VALUE", help="new value (JSON or text); *= += -= change a number; repeat for more")
            sp.add_argument("--clone", action="store_true", help="copy each match to the end of its list and apply --set to the copy")
            sp.add_argument("--remove", action="store_true", help="delete each match from its list")
            sp.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")
            sp.add_argument("--in-place", action="store_true", help="write a file on disk back to itself")
            sp.add_argument("--force", action="store_true", help="edit even when the file does not survive a decode and encode unchanged")
        place(sp, name == "query")
        sp.add_argument("--limit", type=int, default=20, help="most matches to print")

    sp = add("find", cmd_find, "From a name to its files: armor sets, weapons, monsters, characters and items, with the models that show them.")
    sp.add_argument("words", nargs="+", help="part of the English name, or an id such as EM0002 or ch03_034")
    sp.add_argument("--kind", choices=["armor", "weapon", "monster", "character", "item"], help="only this kind")
    sp.add_argument("--limit", type=int, default=6, help="most results to print")

    sp = add("text", cmd_text, "Search the game's text: names of items, monsters, skills, armor, with the GUID the data files use for them.")
    sp.add_argument("words", nargs="+", help="words the text or its entry name must hold")
    sp.add_argument("--limit", type=int, default=15, help="most results to print")

    sp = add("types", cmd_types, "The game's classes and enums: fields, parents, values, and methods to hook.")
    sp.add_argument("name", nargs="?", help="full name, e.g. app.HunterCharacter or app.ItemDef.ID")
    sp.add_argument("--find", help="list class and enum names containing this")
    sp.add_argument("--method", help="search method names in every class (a name or --find narrows the classes)")
    sp.add_argument("--filter", help="only members whose name contains this")
    sp.add_argument("--limit", type=int, default=40, help="most entries to print per list")
