"""External tools: where each one is on this machine, and a pinned installer for the ones that can be fetched.

Every pin in data/tools.json names one version, one address on the project's own page and what the download must
hash to. An installed copy lives in <home>/tools/<id>/<version>/ and never in a game folder. Nothing is fetched
unless `mhforge tools --install` is run."""
import hashlib
import os
import shutil
import tempfile
import urllib.request
import zipfile

from . import __version__
from .core import CliError, ENV, FAIL, USAGE, data, posix, read_json, sha256, write_json
from .scan import home

RECEIPT = "installed.json"


def tool(tid):
    for t in data("tools")["tools"]:
        if t["id"] == tid:
            return t
    raise CliError("unknown tool: %s" % tid, USAGE, fix="mhforge tools (lists every id)")


def _folder(t):
    return os.path.join(home(), "tools", t["id"], t["install"]["version"])


def managed(t):
    """The entry file or folder of a copy this forge installed, or None."""
    if "install" not in t or not os.path.isfile(os.path.join(_folder(t), RECEIPT)):
        return None
    p = os.path.join(_folder(t), *t["install"]["entry"].split("/"))
    return p if os.path.exists(p) else None


def _blender_addons():
    out = []
    root = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    if os.environ.get("APPDATA") and os.path.isdir(root):
        for ver in os.listdir(root):
            for tail in (("scripts", "addons"), ("extensions", "user_default"), ("extensions", "blender_org")):
                d = os.path.join(root, ver, *tail)
                if os.path.isdir(d):
                    out += [os.path.join(d, n) for n in os.listdir(d)]
    return out


def locate(tid, gdir=None):
    """(path, how) of a tool: the variable that overrides it, the copy the forge installed, then the machine's own."""
    t = tool(tid)
    d = t.get("detect", {})
    env = os.environ.get(d["env"]) if d.get("env") else None
    if env and os.path.exists(env):
        return env, "env"
    p = managed(t)
    if p:
        return p, "forge"
    names = d.get("command") or []
    for name in [names] if isinstance(names, str) else names:  # a list: the program was renamed
        p = shutil.which(name)
        if p:
            return p, "path"
    if d.get("game_file") and gdir:
        p = os.path.join(gdir, *d["game_file"].split("/"))
        if os.path.exists(p):
            return p, "game"
    if d.get("blender_addon"):
        want = d["blender_addon"].lower().replace("-", "").replace("_", "")
        for p in _blender_addons():
            if want in os.path.basename(p).lower().replace("-", "").replace("_", ""):
                return p, "blender"
    return None, None


def need(tid, why, gdir=None):
    p, _ = locate(tid, gdir)
    if not p:
        t = tool(tid)
        raise CliError("%s needs %s" % (why, t["name"]), ENV,
                       fix="mhforge tools --install %s" % tid if "install" in t else "install it from %s" % t["url"],
                       next="mhforge tools --install %s --dry-run" % tid if "install" in t else "mhforge tools")
    return p


def status(gdir=None):
    rows, missing = [], []
    for t in data("tools")["tools"]:
        found, how = locate(t["id"], gdir)
        rows.append({"id": t["id"], "name": t["name"], "for": t["for"], "found": found, "from": how, "url": t["url"], "license": t["license"],
                     "version_seen_online": t["version"], "needed_for": t.get("required_for", []),
                     "install": "mhforge tools --install %s" % t["id"] if "install" in t and how != "forge" else None})
        if not found and (t.get("detect") or "install" in t):
            missing.append(t["id"])
    return {"tools": rows, "summary": {"found": [r["id"] for r in rows if r["found"]], "not_found": missing,
                                       "note": "a tool is only needed for the routes that name it: mhforge tools"}}


def _members(z, strip):
    """(info, relative path) of each file, minus `strip` leading folders; a name that leaves the folder is refused."""
    for i in z.infolist():
        name = posix(i.filename)
        if i.is_dir():
            continue
        parts = name.split("/")
        if name.startswith("/") or ":" in name or ".." in parts or (i.external_attr >> 16) & 0o170000 == 0o120000:
            raise CliError("the archive holds an unsafe path: %s" % name, FAIL)
        if len(parts) > strip:
            yield i, "/".join(parts[strip:])


def tree_sha256(path, strip):
    """One hash over a zip's files (path and content), so a repacked archive of the same commit still matches."""
    h = hashlib.sha256()
    with zipfile.ZipFile(path) as z:
        for i, rel in sorted(_members(z, strip), key=lambda m: m[1]):
            with z.open(i) as f:
                h.update(rel.encode() + b"\0" + hashlib.sha256(f.read()).hexdigest().encode() + b"\n")
    return h.hexdigest()


def _matches(path, pin):
    if pin.get("tree_sha256"):
        return zipfile.is_zipfile(path) and tree_sha256(path, pin.get("strip", 0)) == pin["tree_sha256"]
    return os.path.getsize(path) == pin["bytes"] and sha256(path) == pin["sha256"]


def _local_copy(source, t):
    """A file the user already has, accepted only when it hashes to the pin."""
    pin, want = t["install"], os.path.basename(t["install"]["url"]).lower()
    files = [source] if os.path.isfile(source) else [os.path.join(d, f) for d, _, fs in os.walk(source) for f in fs] if os.path.isdir(source) else []
    if not files:
        raise CliError("nothing to install from: %s" % source, USAGE, fix="--from <file or folder with the downloaded file>")
    words = t["id"].replace("-", "")
    for f in files:
        name = os.path.basename(f).lower()
        if pin.get("tree_sha256"):
            if not name.endswith(".zip") or words not in name.replace("-", "").replace("_", ""):
                continue
        elif name != want and os.path.getsize(f) != pin["bytes"]:
            continue
        if _matches(f, pin):
            return f
    return None


def _download(pin, dest):
    req = urllib.request.Request(pin["url"], headers={"User-Agent": "mhforge"})
    limit, got = pin["bytes"] * 2 if pin.get("tree_sha256") else pin["bytes"], 0
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
            for block in iter(lambda: r.read(1 << 20), b""):
                got += len(block)
                if got > limit:
                    raise CliError("the download is larger than the pinned file: %s" % pin["url"], FAIL)
                f.write(block)
    except OSError as e:
        raise CliError("download failed: %s (%s)" % (pin["url"], e), ENV, fix="check the connection, or download it yourself and pass --from <file>")


def install(ids, source=None, dry_run=False, force=False):
    pinned = [t for t in data("tools")["tools"] if "install" in t]
    if ids == ["all"]:
        todo = pinned
    else:
        todo = [tool(i) for i in ids]
        for t in todo:
            if "install" not in t:
                raise CliError("%s has no pinned download" % t["id"], USAGE, fix="get it from %s" % t["url"],
                               installable=[p["id"] for p in pinned])
    rows = []
    for t in todo:
        pin, dest = t["install"], _folder(t)
        row = {"id": t["id"], "version": pin["version"], "url": pin["url"], "bytes": pin["bytes"], "license": t["license"], "to": dest}
        rows.append(row)
        if managed(t) and not force:
            row["state"] = "already installed"
            continue
        if dry_run:
            row["state"] = "would install"
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        work = tempfile.mkdtemp(prefix=".new-", dir=os.path.dirname(dest))
        try:
            got = _local_copy(source, t) if source else None
            if source and not got:
                row["state"] = "not in --from: no file there matches the pinned hash"
                continue
            if not got:
                got = os.path.join(work, "download")
                _download(pin, got)
                if not _matches(got, pin):
                    raise CliError("%s does not match its pinned hash; nothing was installed" % t["id"], FAIL,
                                   fix="the project may have replaced the file: tell the forge's maintainer", url=pin["url"])
                row["state"] = "downloaded"
            else:
                row["state"] = "copied from --from"
            out = os.path.join(work, "files")
            into = os.path.join(out, *pin.get("into", "").split("/"))  # Blender finds an add-on as addons/<name>
            os.makedirs(into)
            if pin["type"] == "zip":
                with zipfile.ZipFile(got) as z:
                    for i, rel in _members(z, pin.get("strip", 0)):
                        p = os.path.join(into, *rel.split("/"))
                        os.makedirs(os.path.dirname(p), exist_ok=True)
                        with z.open(i) as a, open(p, "wb") as b:
                            shutil.copyfileobj(a, b, 1 << 20)
            else:
                p = os.path.join(out, *pin["entry"].split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                shutil.copyfile(got, p)
            if not os.path.exists(os.path.join(out, *pin["entry"].split("/"))):
                raise CliError("%s: the archive has no %s" % (t["id"], pin["entry"]), FAIL)
            write_json(os.path.join(out, RECEIPT), {"id": t["id"], "version": pin["version"], "url": pin["url"], "license": t["license"],
                                                    "hash": pin.get("sha256") or "tree:" + pin["tree_sha256"], "forge": __version__})
            if os.path.isdir(dest):
                shutil.rmtree(dest)
            os.replace(out, dest)
            row["path"] = managed(t)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    failed = [r["id"] for r in rows if r["state"].startswith("not in")]
    return {"installed": rows, "total_bytes": sum(r["bytes"] for r in rows if r["state"] == "would install") or None, "not_installed": failed}


def remove(tid):
    t = tool(tid)
    if "install" not in t:
        raise CliError("%s is not installed by the forge" % tid, USAGE)
    d = _folder(t)
    if not os.path.isfile(os.path.join(d, RECEIPT)):
        raise CliError("%s has no copy installed by the forge" % tid, USAGE)
    receipt = read_json(os.path.join(d, RECEIPT))
    shutil.rmtree(d)
    return {"removed": tid, "version": receipt["version"], "folder": d}
