"""Read existing mods: one archive, folder or pak (inspect), everything installed (installed), and an index of
every path the local mod archives provide (index / ref / conflicts / ids). Nothing here writes into a mod."""
import collections
import json
import os
import re
import time
import zipfile

from . import formats, game as gamemod, modinfo, pak
from .core import CliError, FAIL, USAGE, posix, walk_files, write_json


def home():
    """Forge-owned cache folder. Under the user profile, which no app container redirects."""
    d = os.environ.get("MHFORGE_HOME") or os.path.join(os.path.expanduser("~"), ".mhforge")
    os.makedirs(d, exist_ok=True)
    return d


class Tree:
    """A zip or a folder behind one interface: names() and read(name, n)."""

    def __init__(self, path):
        self.path = path
        self.zip = None
        if os.path.isdir(path):
            self._names = walk_files(path)
        elif zipfile.is_zipfile(path):
            self.zip = zipfile.ZipFile(path)
            self._names = [posix(i.filename) for i in self.zip.infolist() if not i.is_dir()]
        else:
            raise CliError("not a folder or a zip archive: %s" % path, USAGE,
                           fix="7z and rar archives: extract first, then pass the folder")

    def names(self):
        return self._names

    def read(self, name, n=None):
        if self.zip:
            with self.zip.open(name) as f:
                return f.read() if n is None else f.read(n)
        with open(os.path.join(self.path, *name.split("/")), "rb") as f:
            return f.read() if n is None else f.read(n)

    def size(self, name):
        return self.zip.getinfo(name).file_size if self.zip else os.path.getsize(os.path.join(self.path, *name.split("/")))

    def close(self):
        if self.zip:
            self.zip.close()


def _cut(name):
    """(option folder, path from natives/ or reframework/ on) or (folder, None) for other files."""
    low = name.lower()
    for marker in ("natives/", "nativepc/", "reframework/"):
        at = 0 if low.startswith(marker) else low.find("/" + marker)
        if at == 0 and low.startswith(marker):
            return "", name
        if at > 0:
            return name[:at], name[at + 1:]
    return os.path.dirname(name), None


def inspect_pak(path, names=None):
    toc = pak.read_toc(path)
    out = {k: toc[k] for k in ("path", "size", "version", "features", "files", "encrypted")}
    if toc["encrypted"]:
        out["note"] = "entry table is encrypted (a game pak): mhforge game find and mhforge game extract read its files by name"
        return out
    known = pak.name_map(names or [])
    kinds = collections.Counter()
    listed = []
    with open(path, "rb") as f:
        for e in toc["entries"]:
            f.seek(e["offset"])
            kind = formats.sniff(f.read(16)) or "unknown"
            kinds[kind] += 1
            listed.append({"path": known.get(e["lower"]), "hash": "%08x%08x" % (e["upper"], e["lower"]), "size": e["size"],
                           "kind": kind, "compression": e["compression"]})
    out["kinds"] = dict(kinds)
    out["named"] = sum(1 for x in listed if x["path"])
    out["entries"] = listed
    if out["named"] < len(listed):
        out["note"] = "a pak stores hashes, not names: pass --names <list file or mod folder> to name the entries"
    return out


def inspect(path, prof):
    """What a mod archive or folder contains, the way a modder needs it summarised."""
    if os.path.isfile(path) and not zipfile.is_zipfile(path):
        with open(path, "rb") as f:
            head = f.read(16)
        if head[:4] == pak.MAGIC:
            return {"kind": "pak", **inspect_pak(path)}
        info = {"kind": formats.sniff(head) or "unknown", "path": path, "size": os.path.getsize(path)}
        if info["kind"] == "tex":
            with open(path, "rb") as f:
                info["tex"] = formats.tex_info(f.read(64))
        if info["kind"] in ("mdf2", "pfb", "user", "mesh"):
            with open(path, "rb") as f:
                info["references"] = formats.resource_refs(f.read())
        return info
    tree = Tree(path)
    try:
        options = collections.OrderedDict()
        types, stale, armor, scripts, paks, other = collections.Counter(), collections.Counter(), {}, [], [], collections.Counter()
        for n in tree.names():
            folder, rel = _cut(n)
            base = os.path.basename(n).lower()
            if base == "modinfo.ini":
                options.setdefault(os.path.dirname(n), {})["modinfo"] = modinfo.parse(tree.read(n).decode("utf-8", "replace"))
                continue
            if base.endswith(".pak"):
                paks.append({"file": n, "bytes": tree.size(n)})
                options.setdefault(os.path.dirname(n), {}).setdefault("files", 0)
                options[os.path.dirname(n)]["files"] += 1
                continue
            if rel is None:
                other[os.path.splitext(base)[1] or base] += 1
                continue
            options.setdefault(folder, {}).setdefault("files", 0)
            options[folder]["files"] += 1
            kind, version = formats.split_versioned(rel)
            if kind:
                types["%s.%d" % (kind, version)] += 1
                cur = prof.get("suffix", {}).get(kind)
                if cur and version != cur:
                    stale["%s.%d (game uses .%d)" % (kind, version, cur)] += 1
            elif rel.lower().endswith(".lua"):
                scripts.append(rel)
            else:
                types[os.path.splitext(rel)[1].lower() or "file"] += 1
            ch = formats.character_path(rel)
            if ch:
                a = armor.setdefault("%s/%s" % (ch["group"], ch["id"]), {"variants": set(), "parts": set(), "files": 0})
                a["variants"].add(ch["variant"])
                a["parts"].add(prof.get("armor_parts", {}).get(str(ch["part"]), str(ch["part"])))
                a["files"] += 1
        opts = [{"folder": k or ".", "name": v.get("modinfo", {}).get("name"), "files": v.get("files", 0),
                 "addon_for": v.get("modinfo", {}).get("AddonFor"), "bundle": v.get("modinfo", {}).get("NameAsBundle"),
                 "category": v.get("modinfo", {}).get("category")} for k, v in options.items()]
        return {"kind": "archive" if tree.zip else "folder", "path": path, "files": len(tree.names()),
                "options": len(opts), "option_list": opts[:60], "options_truncated": max(0, len(opts) - 60),
                "file_types": dict(types.most_common()), "stale_suffixes": dict(stale),
                "character_models": {k: {"variants": sorted(v["variants"]), "parts": sorted(v["parts"]), "files": v["files"]}
                                     for k, v in sorted(armor.items())},
                "scripts": scripts[:40], "paks": paks, "other_files": dict(other.most_common(8)),
                "installable": any(o["name"] for o in opts),
                "notes": (["%d file(s) carry a suffix the game no longer loads" % sum(stale.values())] if stale else [])
                + ([] if any(o["name"] for o in opts) else ["no modinfo.ini: Fluffy Mod Manager will not list it"])}
    finally:
        tree.close()


def mod_archives(game_dir, prof):
    """Every mod archive known at this install (Fluffy's Mods folder and Vortex staging), each real file once."""
    seen, out = set(), []
    m = gamemod.managers(game_dir, prof)
    roots = [m.get("fluffy", {}).get("mods_dir"), m.get("vortex", {}).get("staging")]
    for root in roots:
        if not root:
            continue
        for d, dirs, files in os.walk(root):
            if d[len(root):].count(os.sep) >= 2:
                dirs[:] = []
            for f in files:
                if f.lower().endswith(".zip"):
                    real = os.path.realpath(os.path.join(d, f))
                    if real.lower() not in seen:
                        seen.add(real.lower())
                        out.append(real)
    return sorted(out)


def installed(game_dir, prof):
    auto = os.path.join(game_dir, "reframework", "autorun")
    plugins = os.path.join(game_dir, "reframework", "plugins")
    natives = os.path.join(game_dir, "natives")
    slots = gamemod.pak_slots(game_dir)
    loose = collections.Counter()
    if os.path.isdir(natives):
        for f in walk_files(natives):
            kind, version = formats.split_versioned(f)
            loose["%s.%d" % (kind, version) if kind else "other"] += 1
    return {"game_dir": game_dir,
            "scripts": sorted(f for f in os.listdir(auto) if f.lower().endswith(".lua")) if os.path.isdir(auto) else [],
            "plugins": sorted(f for f in os.listdir(plugins) if f.lower().endswith(".dll")) if os.path.isdir(plugins) else [],
            "mod_paks": slots["pak_mods"], "game_pak_families": slots["families"],
            "loose_natives": {"files": sum(loose.values()), "types": dict(loose.most_common())},
            "managers": gamemod.managers(game_dir, prof), "mod_archives": len(mod_archives(game_dir, prof))}


def _index_path(prof):
    return os.path.join(home(), "index-%s.json" % prof["id"])


def build_index(game_dir, prof, extra=()):
    """Path index of every local mod archive: which archive provides which game file."""
    archives = mod_archives(game_dir, prof) + [os.path.abspath(p) for p in extra]
    paths, mods, suffixes, bad = {}, [], collections.Counter(), []
    for a in archives:
        try:
            tree = Tree(a)
        except (CliError, OSError, zipfile.BadZipFile):
            bad.append(a)
            continue
        mi = len(mods)
        mods.append({"file": a, "name": re.sub(r"[ -]\d{2,6}[ -].*$", "", os.path.splitext(os.path.basename(a))[0])})
        seen = set()
        for n in tree.names():
            _, rel = _cut(n)
            if rel is None or rel.lower() in seen or not rel.lower().startswith(("natives/", "nativepc/")):
                continue
            seen.add(rel.lower())
            paths.setdefault(rel, []).append(mi)
            kind, version = formats.split_versioned(rel)
            if kind:
                suffixes["%s.%d" % (kind, version)] += 1
        tree.close()
    idx = {"schema": 1, "game": prof["id"], "built": time.strftime("%Y-%m-%d %H:%M:%S"), "mods": mods, "paths": paths,
           "suffixes": dict(suffixes.most_common()), "unreadable": bad}
    write_json(_index_path(prof), idx)
    return idx


def load_index(prof):
    p = _index_path(prof)
    if not os.path.isfile(p):
        raise CliError("no path index yet for %s" % prof["title"], FAIL, fix="build it once: mhforge index")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def ref(prof, words, limit=40):
    idx = load_index(prof)
    ws = [w.lower() for w in words]
    hits = []
    for path, owners in idx["paths"].items():
        hay = path.lower() + " " + " ".join(idx["mods"][i]["name"].lower() for i in owners)
        if all(w in hay for w in ws):
            hits.append({"path": path, "mods": sorted({idx["mods"][i]["name"] for i in owners})[:4], "providers": len(owners)})
    hits.sort(key=lambda h: (-h["providers"], h["path"].lower()))
    limit = len(hits) if limit is None else limit
    return {"query": words, "matches": len(hits), "results": hits[:limit], "truncated": max(0, len(hits) - limit),
            "source": "paths provided by %d local mod archives (index built %s)" % (len(idx["mods"]), idx["built"]),
            "note": "copy a provider's file into a project with: mhforge import <project> <archive> --filter <regex>"}


def conflicts(prof, limit=30):
    idx = load_index(prof)
    pairs, files = collections.Counter(), 0
    for path, owners in idx["paths"].items():
        names = sorted({idx["mods"][i]["name"] for i in owners})
        if len(names) > 1:
            files += 1
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    pairs[(names[i], names[j])] += 1
    limit = len(pairs) if limit is None else limit
    return {"files_provided_by_more_than_one_mod": files,
            "pairs": [{"a": a, "b": b, "shared_files": n} for (a, b), n in pairs.most_common(limit)],
            "truncated": max(0, len(pairs) - limit),
            "note": "possible conflicts: two archives ship the same game file, so whichever the mod manager installs last wins. "
                    "Options of one mod that replace each other on purpose are not listed."}


def project_conflicts(prof, proj, limit=30):
    """Installed mods that ship a file this project ships too."""
    from . import project
    idx = load_index(prof)
    where = {p.lower(): owners for p, owners in idx["paths"].items()}
    mods, files = {}, 0
    for o in proj["options"]:
        root = project.option_dir(proj, o)
        for f in walk_files(root) if os.path.isdir(root) else []:
            names = {idx["mods"][i]["name"] for i in where.get(f.lower(), [])} - {o["name"], proj["name"]}
            files += bool(names)
            for n in names:
                mods.setdefault(n, []).append(f)
    rows = sorted(mods.items(), key=lambda x: (-len(x[1]), x[0]))
    limit = len(rows) if limit is None else limit
    return {"project": proj["name"], "files_other_mods_provide_too": files,
            "mods": [{"mod": n, "shared_files": len(fs), "files": fs[:5]} for n, fs in rows[:limit]], "truncated": max(0, len(rows) - limit),
            "note": "whichever the mod manager installs last wins the shared files; the index knows the mods found by mhforge index"}


def ids(prof, what="armor"):
    idx = load_index(prof)
    if what != "armor":
        raise CliError("unknown id table: %s" % what, USAGE, fix="mhforge ids armor")
    table = {}
    for path, owners in idx["paths"].items():
        ch = formats.character_path(path)
        if ch and ch["group"] == "ch03":
            row = table.setdefault(ch["id"], {"variants": set(), "parts": set(), "mods": collections.Counter()})
            row["variants"].add(ch["variant"])
            row["parts"].add(prof.get("armor_parts", {}).get(str(ch["part"]), str(ch["part"])))
            for i in owners:
                row["mods"][idx["mods"][i]["name"]] += 1
    return {"table": "armor", "tier": "observed: armor folders that local mods replace, named by the mods that do; not the game's own id list",
            "ids": [{"id": k, "variants": sorted(v["variants"]), "parts": sorted(v["parts"]), "mods": [m for m, _ in v["mods"].most_common(3)]}
                    for k, v in sorted(table.items())]}
