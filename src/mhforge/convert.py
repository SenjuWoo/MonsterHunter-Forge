"""One door to the format modules: read a game file as JSON or an image, write it back, and query or edit values in
place. A file may come from the disk, from a mod project, or straight from the game's paks by its path."""
import copy
import json
import os
import re

from . import formats, mdf, msg, pak, rsz, toolbox
from .core import CliError, FAIL, USAGE, posix, read_json, write_text

DATA_KINDS = ("user", "pfb", "scn")
_types = None


def types():
    global _types
    if _types is None:
        _types = rsz.Types(toolbox.need("rsz-types", "reading the game's data files"), toolbox.locate("il2cpp-cache")[0])
    return _types


def decode(blob, name=""):
    """(document, exact) of a data, material or text file."""
    kind = formats.sniff(blob[:16])
    version = formats.split_versioned(name)[1] or {"user": 3, "pfb": 18, "scn": 21}.get(kind, 0)
    if kind in DATA_KINDS:
        return rsz.decode(blob, types(), version)
    if kind == "mdf2":
        return mdf.decode(blob)
    if kind == "msg":
        doc, exact, _ = msg.decode(blob)
        return doc, exact
    raise CliError("%s has no JSON form" % (kind or "this file type"), USAGE,
                   fix="data (.user .pfb .scn), materials (.mdf2) and text (.msg) decode to JSON; .tex to an image; .mesh: mhforge mesh")


def encode(doc):
    kind = str(doc.get("$format", "")).split(".")[0] if isinstance(doc, dict) else ""
    if kind in DATA_KINDS:
        out = rsz.encode(doc, types())
    elif kind in ("mdf2", "msg"):
        out = (mdf if kind == "mdf2" else msg).encode(doc)
    else:
        raise CliError("the JSON has no usable \"$format\"", USAGE, fix="edit the JSON that mhforge decode wrote")
    decode(out)  # what was written must read back
    return out


def outline(v, depth=0):
    """A short picture of a document: field names, list lengths, small values."""
    if isinstance(v, dict):
        if depth > 3:
            return "{%d fields}" % len(v)
        return {k: outline(x, depth + 1) for k, x in list(v.items())[:24]} | ({"...": len(v) - 24} if len(v) > 24 else {})
    if isinstance(v, list):
        if not v or not isinstance(v[0], (dict, list)):
            return v if len(v) <= 4 else "[%d values]" % len(v)
        return ["%d items, the first:" % len(v), outline(v[0], depth + 1)]
    return v if not isinstance(v, str) or len(v) < 100 else v[:97] + "..."


# ---------------------------------------------------------------- finding and changing values

_STEP = re.compile(r"([^.\[\]]+)|\[(-?\d+)\]")


def _steps(path):
    out = [int(m.group(2)) if m.group(2) else m.group(1) for m in _STEP.finditer(path)]
    if not out:
        raise CliError("empty field path", USAGE)
    return out


_MISSING = object()


def get(node, steps):
    for s in steps:
        try:
            node = node[s] if isinstance(s, int) or isinstance(node, dict) else _MISSING
        except (KeyError, IndexError, TypeError):
            return _MISSING
        if node is _MISSING:
            return node
    return node


def _value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def condition(text):
    m = re.match(r"(.+?)(!=|>=|<=|=|~|>|<)(.*)$", text, re.S)
    if not m:
        raise CliError("--where is field=value, got: %s" % text, USAGE, fix="operators: = != ~ (contains) > < >= <=")
    return _steps(m.group(1).strip()), m.group(2), m.group(3), _value(m.group(3))


def _holds(node, cond):
    steps, op, text, val = cond
    v = get(node, steps)
    if v is _MISSING:
        return False
    if op == "~":
        return isinstance(v, (str, int, float)) and text.lower() in str(v).lower()
    if op in ("=", "!="):
        return (v == val or isinstance(v, str) and v == text) == (op == "=")
    if not isinstance(v, (int, float)) or not isinstance(val, (int, float)):
        return False
    return {">": v > val, "<": v < val, ">=": v >= val, "<=": v <= val}[op]


def select(doc, conds, type_name=None, need=()):
    """[(path, node, list that holds it or None)]: every object that meets all conditions and has every needed field."""
    out = []
    skip = ("tables", "$crc")

    def walk(v, path, parent):
        if isinstance(v, dict):
            named = not type_name or type_name.lower() in str(v.get("$type", "")).lower()
            if path and (conds or type_name or need) and named and all(_holds(v, c) for c in conds) and all(get(v, s) is not _MISSING for s in need):
                out.append((path, v, parent))
            for k, x in v.items():
                if isinstance(x, (dict, list)) and k not in skip:
                    walk(x, "%s.%s" % (path, k) if path else k, None)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, "%s[%d]" % (path, i), v)

    walk(doc, "", None)
    return out


def assignment(text):
    m = re.match(r"(.+?)([*+-]?=)(.*)$", text, re.S)
    if not m:
        raise CliError("--set is field=value, got: %s" % text, USAGE, fix="operators: = *= += -=   e.g. --set \"_Price*=0.5\"")
    val = _value(m.group(3))
    if m.group(2) != "=" and (isinstance(val, bool) or not isinstance(val, (int, float))):
        raise CliError("%s needs a number, got: %s" % (m.group(2), m.group(3)), USAGE)
    return _steps(m.group(1).strip()), m.group(2), val, m.group(1).strip(), m.group(3)


def assign(node, change, as_text=False):
    steps, op, val, name, raw = change
    holder, last = get(node, steps[:-1]), steps[-1]
    old = get(node, steps)
    if holder is _MISSING or (old is _MISSING and not (isinstance(holder, dict) and "$type" in holder)):
        near = [k for k in holder if not k.startswith("$")] if isinstance(holder, dict) else []
        raise CliError("no field %s here" % name, USAGE, fix="fields: " + ", ".join(near[:40]) if near else "check the path with mhforge query")
    if op != "=":
        if isinstance(old, list) and all(isinstance(x, (int, float)) for x in old):
            new = [{"*=": x * val, "+=": x + val, "-=": x - val}[op] for x in old]
        elif isinstance(old, bool) or not isinstance(old, (int, float)):
            raise CliError("%s is %r, not a number" % (name, old), USAGE)
        else:
            new = {"*=": old * val, "+=": old + val, "-=": old - val}[op]
            new = round(new) if isinstance(old, int) else new
    else:
        new = copy.deepcopy(val)
        if as_text and (isinstance(old, str) or old is _MISSING) and not isinstance(new, str):
            new = raw  # a game text that reads 2024 or null; in data files a number can stand for an enum name
    holder[last] = new
    return None if old is _MISSING else old, new


def _strip_ids(v):
    if isinstance(v, dict):
        v.pop("$id", None)
        for x in v.values():
            _strip_ids(x)
    elif isinstance(v, list):
        for x in v:
            _strip_ids(x)


def edit(doc, conds, sets, type_name=None, clone=False, remove=False):
    """Changes the document; returns [(path, {field: [old, new]} or 'removed')]."""
    hits = select(doc, conds, type_name, [] if clone or remove else [s[0] for s in sets])
    log, as_text = [], doc["$format"].startswith("msg")
    if not hits and sets and not clone:
        close = select(doc, conds, type_name)
        if close:  # something meets the conditions, so it is the field that is wrong
            path, node, _ = close[0]
            bad = next(s for s in sets if get(node, s[0]) is _MISSING)
            near = get(node, bad[0][:-1])
            near = [k for k in near if not k.startswith("$")] if isinstance(near, dict) else [k for k in node if not k.startswith("$")]
            raise CliError("%s has no field %s" % (path, bad[3]), USAGE, fix="fields: " + ", ".join(near[:40]))
    if remove:
        for path, node, parent in hits:
            if parent is None:
                raise CliError("%s is not a list item, so it cannot be removed" % path, USAGE)
        for path, node, parent in hits:
            parent[:] = [x for x in parent if x is not node]
            log.append((path, "removed"))
        return log
    for path, node, parent in hits:
        if clone:
            if parent is None:
                raise CliError("%s is not a list item, so it cannot be cloned" % path, USAGE)
            node = copy.deepcopy(node)
            _strip_ids(node)
            parent.append(node)
            path += " (copy)"
        log.append((path, {s[3]: list(assign(node, s, as_text)) for s in sets}))
    return log


# ---------------------------------------------------------------- where files come from

class Source:
    """A file named by a disk path, by its place in a mod project, or by its game path."""

    def __init__(self, name, gf=None, option_dir=None):
        self.name, self.rel, self.origin = name, None, None
        if os.path.isfile(name):
            self.rel, self.origin = pak.natives_relative(name), "file"
            with open(name, "rb") as f:
                self.blob = f.read()
            return
        game_files = gf() if gf else None
        path = game_files.resolve(name) if game_files else None
        if not path:
            raise CliError("no such file on disk or in the game: %s" % name, USAGE, fix="mhforge game find <words>")
        from .gamepak import deployed
        self.rel = deployed(path)
        mine = os.path.join(option_dir, *self.rel.split("/")) if option_dir else None
        if mine and os.path.isfile(mine):
            self.origin = "project"
            with open(mine, "rb") as f:
                self.blob = f.read()
        else:
            self.origin, self.blob = "game", game_files.read(path)

    @property
    def base(self):
        return posix(self.rel or self.name).split("/")[-1]


def write_doc(path, doc):
    write_text(path, json.dumps(doc, indent=1, ensure_ascii=False, allow_nan=False) + "\n")


def read_doc(path):
    doc = read_json(path)
    if isinstance(doc, dict) and doc.get("$exact") is False:
        raise CliError("this file did not survive a decode and encode unchanged, so an encoded copy may be wrong", FAIL,
                       fix="edit it with REE Content Editor (mhforge tools), or delete \"$exact\" from the JSON to go on anyway")
    return doc
