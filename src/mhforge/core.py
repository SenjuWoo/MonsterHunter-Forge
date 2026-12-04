"""Shared plumbing: exit codes, the one error type, data loading, small file helpers."""
import hashlib
import json
import os
import re

OK, FAIL, USAGE, ENV = 0, 1, 2, 3

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "data")
TEMPLATES = os.path.join(ROOT, "templates")


class CliError(Exception):
    """A failure the caller can act on: what was wrong, a stable exit code and a working example."""

    def __init__(self, message, code=FAIL, fix=None, **extra):
        super().__init__(message)
        self.message, self.code, self.fix, self.extra = message, code, fix, extra


_cache = {}


def data(name):
    """Load data/<name>.json once."""
    if name not in _cache:
        path = os.path.join(DATA, name + ".json")
        try:
            with open(path, encoding="utf-8") as f:
                _cache[name] = json.load(f)
        except OSError:
            raise CliError("forge data file missing: data/%s.json" % name, ENV,
                           fix="restore the checkout: git -C \"%s\" checkout -- data" % ROOT)
    return _cache[name]


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise CliError("file not found: %s" % path, USAGE, fix="check the path; quote it when it has spaces")
    except json.JSONDecodeError as e:
        raise CliError("not valid JSON: %s (%s)" % (path, e), FAIL, fix="repair the file at the line and column named, or restore it from Git")


def write_text(path, text, newline="\n"):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)
    os.replace(tmp, path)


def write_json(path, obj):
    write_text(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def slug(name):
    """A file-system and Lua friendly id: lower case, digits, underscores."""
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return s or "mod"


def posix(path):
    return path.replace("\\", "/")


def walk_files(root):
    """Relative posix paths of every file under root, sorted."""
    out = []
    for d, dirs, files in os.walk(root):
        dirs.sort()
        for f in sorted(files):
            out.append(posix(os.path.relpath(os.path.join(d, f), root)))
    return out
