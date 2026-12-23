"""Command line entry. Every command prints one JSON object on stdout and exits 0 ok / 1 failed / 2 usage /
3 environment (game, REFramework or a tool is missing). stderr stays empty unless Python itself breaks."""
import argparse
import json
import os
import sys

from . import __version__, datacmds, live, mesh
from .core import CliError, ENV, FAIL, OK, ROOT, USAGE, data, posix


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sub = self.prog.split(" ", 1)[1] if " " in self.prog else None
        if sub:
            raise CliError(message, USAGE, fix="see the command's options: mhforge capabilities %s" % sub, next="mhforge capabilities %s" % sub)
        raise CliError(message, USAGE, fix="mhforge capabilities (lists every command)", next="mhforge capabilities")


def _next_for(argv, subs):
    """The exact command to run after a usage error: that command's description, else the listing."""
    cmd = next((x for x in argv if not x.startswith("-")), None)
    return "mhforge capabilities %s" % cmd if cmd in subs else "mhforge capabilities"


def _skills():
    """Installed copies of the forge's skill compared with the source by content hash (line endings normalised).
    A skills folder that does not exist is skipped: that agent is not on this PC."""
    import hashlib
    src = os.path.join(ROOT, "skills", "monsterhunter-forge")

    def digest(folder):
        h = hashlib.sha256()
        for rel in sorted(posix(os.path.relpath(os.path.join(d, f), folder)) for d, _, fs in os.walk(folder) for f in fs
                          if "__pycache__" not in d):
            with open(os.path.join(folder, *rel.split("/")), "rb") as f:
                h.update(rel.encode() + b"\0" + f.read().replace(b"\r\n", b"\n") + b"\0")
        return h.hexdigest()

    if not os.path.isdir(src):
        return {"ok": True, "note": "no skill folder in this checkout"}
    want, copies = digest(src), []
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    for agent in (".claude", ".agents"):
        base = os.path.join(home, agent, "skills")
        if not os.path.isdir(base):
            continue
        dst = os.path.join(base, "monsterhunter-forge")
        state = "missing" if not os.path.isdir(dst) else ("current" if digest(dst) == want else "stale")
        copies.append({"agent": agent.lstrip("."), "state": state})
    out = {"ok": all(c["state"] == "current" for c in copies), "source_sha256": want[:16], "copies": copies}
    if not out["ok"]:
        out["warning"] = "an installed skill copy differs from this checkout's skills/monsterhunter-forge"
        out["fix"] = "powershell -NoProfile -ExecutionPolicy Bypass -File \"%s\" -SkipTests" % os.path.join(ROOT, "Install.ps1")
    return out


def _game(a, need=True):
    from . import game
    prof = game.profile(a.game)
    return prof, (game.require_game(prof, a.game_dir) if need else game.find_game(prof, a.game_dir))


def _guard(path, a):
    """Outputs never land inside a game folder; only install / uninstall write there, through deploy.py."""
    from . import game
    try:
        gdir = game.find_game(game.profile(a.game), a.game_dir)
    except CliError:
        gdir = None
    bases = [("the game folder", gdir)] if gdir else []
    appdata = os.environ.get("APPDATA")
    if appdata:
        bases.append(("the mod manager's staging folder", os.path.join(appdata, "Vortex", game.profile(a.game)["vortex_id"])))
    full = os.path.realpath(os.path.abspath(path))
    for what, base in bases:
        try:
            inside = os.path.commonpath([full, os.path.realpath(base)]) == os.path.realpath(base)
        except ValueError:
            inside = False
        if inside:
            raise CliError("refusing to write inside %s: %s" % (what, path), USAGE,
                           fix="write to a project or work folder; `mhforge install` is the command that deploys")
    return os.path.abspath(path)


# ---------------------------------------------------------------- commands

def cmd_doctor(a):
    from . import game, gamepak, scan
    groups, code = {}, OK
    forge = {"version": __version__, "root": ROOT, "python": sys.version.split()[0], "problems": []}
    for name in ("games", "facts", "routes", "presets", "tools", "lua-api"):
        try:
            data(name)
        except CliError as e:
            forge["problems"].append(e.message)
    for p in (data("presets")["presets"] if not forge["problems"] else []):
        if p.get("template") and not os.path.isfile(os.path.join(ROOT, "templates", *p["template"].split("/"))):
            forge["problems"].append("template missing: templates/%s" % p["template"])
    forge["ok"] = not forge["problems"]
    groups["forge"] = forge
    if not forge["ok"]:
        return {"ok": False, "groups": groups, "fix": "restore the checkout: git -C \"%s\" checkout -- data templates" % ROOT}, FAIL
    groups["skills"] = _skills()  # a stale installed skill is a warning with a fix, never a red forge
    prof = game.profile(a.game)
    try:
        gdir, configured = game.find_game(prof, a.game_dir), None
    except CliError as e:  # --game-dir or MHFORGE_GAME_DIR names a folder without the game: report it, keep going
        gdir, configured = None, e
    g = {"profile": prof["id"], "title": prof["title"], "support": prof["support"], "ok": bool(gdir), "dir": gdir}
    if configured:
        g["warning"], g["fix"] = configured.message, configured.fix
        code = ENV
    elif not gdir:
        g["fix"] = "install %s from Steam, or pass --game-dir \"<folder with %s>\" / set %s" % (prof["title"], prof["exe"], game.ENV_GAME)
        code = ENV
    else:
        g["steam_build"] = game.steam_build(gdir, prof)
        g["running"] = game.running(prof)
    groups["game"] = g
    if gdir and "reframework" in prof["loaders"]:
        rf = game.reframework(gdir, prof)
        rf["ok"] = rf["installed"]
        if not rf["installed"]:
            rf["fix"] = "put REFramework's dinput8.dll in the game folder (mhforge tools shows the download page); scripts and mod paks need it"
            code = ENV
        elif not rf["ran"]:
            rf["note"] = "installed, but no log yet: start the game once so the forge can read the build and TDB version"
        if rf.get("log"):
            from . import relog
            r = relog.analyze(rf["log"])
            rf["last_session"] = {"scripts_run": len(r["scripts_run"]), "mod_paks_loaded": len(r["mod_paks_loaded"]),
                                  "errors": r["errors"], "top_errors": r["error_groups"][:3]}
            if r.get("crashed"):  # reported, not fatal: the forge still works, the game does not
                rf["last_session"]["crashed"] = r["crashed"]["time"]
                rf["warning"] = "the game crashed in its last session" + (
                    " and REFramework is older than the game executable: install the latest REFramework nightly (mhforge tools)"
                    if rf.get("older_than_game") else ": mhforge log shows the errors before it")
        groups["reframework"] = rf
        groups["mod_managers"] = game.managers(gdir, prof) or {"note": "none found: mods can still be installed by hand"}
        slots = game.pak_slots(gdir)
        groups["paks"] = {"game_pak_families": slots["families"], "mod_paks": len(slots["pak_mods"])}
        with gamepak.if_ready(prof, a.game_dir) as gf:
            live = gf.suffixes() if gf else {}
        old = {k: {"forge_profile": v, "game_uses": live[k]} for k, v in prof["suffix"].items() if live.get(k, v) != v}
        groups["game_files"] = {"ok": not old, "indexed": bool(live), "drift": old} if live else {"note": "not indexed yet: mhforge game info"}
        if old:
            groups["game_files"]["fix"] = "the game moved to a new file version: update the forge, or edit data/games.json (suffix) to match"
        try:
            idx = scan.load_index(prof)
            drift = {}
            for key, n in idx["suffixes"].items():
                kind, ver = key.rsplit(".", 1)
                best = max((k for k in idx["suffixes"] if k.startswith(kind + ".")), key=lambda k: idx["suffixes"][k])
                if key == best and prof["suffix"].get(kind) not in (None, int(ver)):
                    drift[kind] = {"forge_profile": prof["suffix"][kind], "local_mods_use": int(ver), "files": n}
                    if live.get(kind) == prof["suffix"][kind]:
                        drift[kind]["note"] = "the forge matches the game: these mod files are out of date"
            real = [k for k in drift if "note" not in drift[k]]
            groups["suffixes"] = {"ok": not real, "index_built": idx["built"], "drift": drift}
            if real:
                groups["suffixes"]["fix"] = "local mods mostly use a different suffix than the forge profile: the game was updated. Edit data/games.json (suffix) to match, or update the forge"
        except CliError:
            groups["suffixes"] = {"note": "no path index yet: run `mhforge index` to compare local mods' suffixes with the forge profile"}
    from . import toolbox
    groups["tools"] = toolbox.status(gdir)["summary"]
    ok = code == OK
    return {"ok": ok, "exit": code, "groups": groups, "next": "mhforge plan \"<what you want to make>\""}, code


def cmd_tools(a):
    from . import toolbox
    if a.remove:
        return {"ok": True, **toolbox.remove(a.remove)}, OK
    if a.install:
        r = toolbox.install(a.install, a.source, a.dry_run, a.force)
        ok = not r["not_installed"]
        if not ok:
            r["fix"] = "run the same command without --from to download them, or point --from at the right folder"
        return {"ok": ok, **r}, OK if ok else FAIL
    prof, gdir = _game(a, need=False)
    return {"ok": True, "note": data("tools")["note"], **toolbox.status(gdir)}, OK


def cmd_plan(a):
    from . import routes
    return {"ok": True, **routes.plan(" ".join(a.request), a.game)}, OK


def cmd_facts(a):
    from . import game, routes
    r = routes.facts(" ".join(a.query) or None, game.profile(a.game)["id"] if a.game else None)
    if a.full:
        return {"ok": True, **r}, OK
    if not a.query:  # bounded catalog: one line per fact; the full text comes by words or --full
        r["facts"] = [{k: f[k] for k in ("id", "topic", "tier")} for f in r["facts"]]
        return {"ok": True, **r, "next": "mhforge facts <words>   (full text of the matching facts; --full for all)"}, OK
    r["truncated"] = max(0, len(r["facts"]) - a.limit)
    r["facts"] = r["facts"][:a.limit]
    return {"ok": True, **r}, OK


def cmd_api(a):
    api = data("lua-api")
    groups = {**api["tables"], **api["objects"], **api["enums"]}
    names = {n.lower(): n for n in groups}
    if a.find:
        want = a.find.lower()
        hits = [{"in": g, "name": m} for g, members in groups.items() for m in members if want in m.lower()]
        return {"ok": True, "find": a.find, "count": len(hits), "hits": hits[:a.limit], "truncated": max(0, len(hits) - a.limit)}, OK
    if a.name:
        g = names.get(a.name.lower())
        if g is None:
            near = [n for n in groups if a.name.lower() in n.lower()]
            raise CliError("REFramework's Lua API has no table, object or enum named %s" % a.name, USAGE,
                           fix="mhforge api %s" % near[0] if near else "mhforge api --find %s" % a.name)
        kind = "table" if g in api["tables"] else "object" if g in api["objects"] else "enum"
        return {"ok": True, "name": g, "kind": kind, "members": groups[g], "source": api["source"]["reframework-d2d" if g.startswith("d2d") else "reframework"]}, OK
    return {"ok": True, **{k: {g: len(m) for g, m in api[k].items()} for k in ("tables", "objects", "enums")},
            "constructors": api["constructors"], "removed": api["removed"], "source": api["source"],
            "next": "mhforge api <name>   (its members), or mhforge api --find <word>"}, OK


def cmd_presets(a):
    from . import project
    if a.id:
        p = project.preset(a.id)
        return {"ok": True, "preset": {k: p[k] for k in ("id", "title", "summary", "category", "adult")},
                "options": project.option_specs(p), "steps": p.get("steps", []), "avoid": p.get("avoid", []), "tools": p.get("tools", []),
                "example": "mhforge new \"My Mod\" --preset %s%s" % (p["id"], "".join(" --set %s=..." % o["id"] for o in p.get("options", [])[:2]))}, OK
    rows = [{"id": p["id"], "title": p["title"], "adult": p.get("adult", False), "category": p.get("category"), "summary": p["summary"]}
            for p in project.presets() if not a.adult or p.get("adult")]
    return {"ok": True, "count": len(rows), "presets": rows, "next": "mhforge presets <id>   then   mhforge new \"<name>\" --preset <id> --set key=value"}, OK


def cmd_new(a):
    from . import project
    dest = _guard(a.dir or os.path.join(os.getcwd(), "".join(c for c in a.name if c not in '<>:"/\\|?*').strip() or "mod"), a)
    proj = project.new_project(dest, a.name, a.preset, a.set, a.game, a.version, git=not a.no_git)
    st = project.slot_status(proj)
    return {"ok": True, "project": dest, "id": proj["id"], "preset": proj["preset"], "game": proj["game"], "adult": proj["adult"],
            "git": proj["_git"], "options": [{"name": s["option"], "dir": s["dir"], "files_expected": len(s["missing"]) + len(s["filled"]),
                                               "files_present": len(s["other_files"]) + len(s["filled"])} for s in st],
            "next": ["mhforge slots \"%s\"" % dest, "mhforge validate \"%s\"" % dest, "mhforge package \"%s\"" % dest]}, OK


def cmd_slots(a):
    from . import project
    proj = project.load(a.project)
    st = project.slot_status(proj)
    missing = sum(len(s["missing"]) for s in st)
    return {"ok": True, "project": proj["_dir"], "missing": missing, "options": st,
            "how": "export each missing file to <project>/options/<dir>/<path>; file types and tools: mhforge tools"}, OK


def cmd_option(a):
    from . import project
    proj = project.load(a.project)
    o = project.add_option(proj, a.name, a.addon_for, a.description or "")
    return {"ok": True, "added": o, "folder": project.option_dir(proj, o)}, OK


def cmd_slot(a):
    from . import project
    proj = project.load(a.project)
    s = project.add_slot(proj, a.option, a.path, a.note or "")
    return {"ok": True, "added": s, "put_file_at": os.path.join(project.option_dir(proj, project.find_option(proj, a.option)), *s["path"].split("/"))}, OK


def cmd_set(a):
    from . import project
    proj = project.load(a.project)
    allowed = {"name": str, "author": str, "description": str, "category": str, "packing": str, "bundle": str, "homepage": str,
               "screenshot": str, "adult": bool}
    changed = {}
    for raw in a.pairs:
        k, _, v = raw.partition("=")
        if k not in allowed or "=" not in raw:
            raise CliError("cannot set '%s'" % raw, USAGE, fix="fields: %s   (version: mhforge bump)" % ", ".join(allowed))
        if k == "packing" and v not in ("auto", "loose", "pak"):
            raise CliError("packing is auto, loose or pak", USAGE, fix="mhforge set . packing=pak")
        if allowed[k] is bool and v.lower() not in ("true", "false", "1", "0", "yes", "no", "on", "off"):
            raise CliError("%s is true or false, got: %s" % (k, v), USAGE, fix="mhforge set . %s=true" % k)
        if k == "name" and not v.strip():
            raise CliError("name cannot be empty", USAGE, fix="mhforge set . name=\"My Mod\"")
        if "\n" in v or "\r" in v:
            raise CliError("%s must be one line" % k, USAGE)
        changed[k] = [proj.get(k), v.lower() in ("true", "1", "yes", "on") if allowed[k] is bool else v]
        proj[k] = changed[k][1]
    project.save(proj)
    return {"ok": True, "changed": changed}, OK


def cmd_lint(a):
    from . import lualint, project
    files = []
    if os.path.isfile(a.path) and a.path.lower().endswith(".lua"):
        files = [a.path]
    else:
        root = project.load(a.path)["_dir"] if os.path.isfile(os.path.join(a.path, project.FILE)) else a.path
        for d, _, names in os.walk(root):
            files += [os.path.join(d, n) for n in sorted(names) if n.lower().endswith(".lua")]
    if not files:
        raise CliError("no .lua file under %s" % a.path, USAGE, fix="mhforge lint <script.lua | project folder>")
    results = []
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            results.append(lualint.lint(fh.read(), f, use_parser=not a.no_parser))
    ok = all(r["ok"] for r in results)
    return {"ok": ok, "files": len(results), "errors": sum(len(r["errors"]) for r in results),
            "warnings": sum(len(r["warnings"]) for r in results), "results": results,
            "tier": "static: syntax and API names. It does not run the script; a wrong type or method name shows up in mhforge log",
            **({} if ok else {"fix": "correct the lines listed under results[].errors, then run mhforge lint again"})}, OK if ok else FAIL


def cmd_validate(a):
    from . import game, project, validate
    if os.path.isfile(a.path) and a.path.lower().endswith(".zip"):
        r = validate.validate_archive(a.path, game.profile(a.game))
    else:
        from . import content, gamepak
        proj = project.load(a.path)
        r = validate.validate_project(proj)
        with gamepak.if_ready(game.profile(proj["game"]), a.game_dir) as gf:
            found = content.check(proj, game.profile(proj["game"]), gf)
            r["compared_with_the_game"] = gf is not None
        r["issues"], r["warnings"] = r["issues"] + found, r["warnings"] + len(found)
    if a.strict and r["warnings"]:
        r["ok"] = False
    if not r["ok"]:
        r["fix"] = "each entry under issues names the file and what is wrong with it; correct those and validate again"
    return r, OK if r["ok"] else FAIL


def cmd_package(a):
    from . import game, package, project, validate
    proj = project.load(a.project)
    pre = validate.validate_project(proj)
    if not pre["ok"] and not a.force:
        errs = [i for i in pre["issues"] if i["level"] == "error"]
        empty = any("no files to ship" in i["message"] for i in errs)
        return {"ok": False, "stage": "validate", "errors": errs,
                "fix": ("the project has nothing in it yet: mhforge slots \"%s\" lists the files each option needs" % proj["_dir"]) if empty
                else "fix the errors (mhforge validate) or package anyway with --force"}, FAIL
    r = package.build(proj, _guard(a.out, a) if a.out else None, a.strict)
    post = validate.validate_archive(r["archive"], game.profile(proj["game"]))
    r["archive_check"] = {"ok": post["ok"], "errors": [i for i in post["issues"] if i["level"] == "error"], "warnings": post["warnings"]}
    r["ok"] = post["ok"] or a.force
    if not r["ok"]:
        r["fix"] = "archive_check.errors lists what a mod manager would trip on; correct the project and package again"
    r["tier"] = "packaged and structurally checked. Not shown: that the game loads it (run it, then mhforge log)"
    return r, OK if r["ok"] else FAIL


def cmd_bump(a):
    from . import project
    return {"ok": True, **project.bump(project.load(a.project), a.part, a.to), "next": "fill in CHANGELOG.md, then mhforge package"}, OK


def cmd_install(a):
    from . import deploy, project
    proj = project.load(a.project)
    prof, gdir = _game(a)
    archive = None
    if a.fluffy:
        dist = os.path.join(proj["_dir"], "dist")
        zips = sorted((os.path.join(dist, f) for f in os.listdir(dist) if f.endswith("-%s.zip" % proj["version"])), key=os.path.getmtime) if os.path.isdir(dist) else []
        archive = zips[-1] if zips else None
    return {"ok": True, **deploy.install(proj, gdir, prof, a.scripts, a.fluffy, a.option, archive, a.force, a.loose)}, OK


def cmd_uninstall(a):
    from . import deploy, project
    return {"ok": True, **deploy.uninstall(project.load(a.project))}, OK


def cmd_log(a):
    from . import game, relog
    prof, gdir = _game(a)
    r = relog.analyze(a.file or game.reframework(gdir, prof).get("log"), a.script, a.tail)
    ok = not (a.script and (not r["script"]["ran"] or r["script"]["errors"]))
    if not ok:
        r["fix"] = ("the script was not loaded in the last session: check it is in reframework/autorun (mhforge install <project> --scripts) and start the game"
                    if not r["script"]["ran"] else "script.lines shows the error lines with their file and line number")
    return {"ok": ok, **r, "tier": "runtime evidence from the last game session: loaded and error-free is shown, behaviour in play is not"}, OK if ok else FAIL


def cmd_scan(a):
    from . import scan
    prof, gdir = _game(a)
    return {"ok": True, **scan.installed(gdir, prof)}, OK


def cmd_inspect(a):
    from . import game, scan
    prof = game.profile(a.game)
    if not os.path.exists(a.path):
        raise CliError("not found: %s" % a.path, USAGE, fix="mhforge inspect <mod.zip | folder | file.pak | file.tex | file.mdf2>")
    if a.names and os.path.isfile(a.path) and not a.path.lower().endswith(".zip"):
        return {"ok": True, "kind": "pak", **scan.inspect_pak(a.path, _names(a.names))}, OK
    return {"ok": True, **scan.inspect(a.path, prof)}, OK


def _names(source):
    """Candidate paths for naming pak entries: a list file (one path per line), a folder or a zip."""
    from . import scan
    if os.path.isfile(source) and not source.lower().endswith(".zip"):
        with open(source, encoding="utf-8", errors="replace") as f:
            return [ln.strip() for ln in f if ln.strip()]
    if not os.path.exists(source):
        raise CliError("--names not found: %s" % source, USAGE, fix="a path list file, a mod folder or a mod zip")
    t = scan.Tree(source)
    names = list(t.names())
    # mdf2 files name the textures they use: add those, with the game's tex suffix, as candidates too.
    from . import formats, game
    prof = game.profile(None)
    for n in t.names():
        if ".mdf2." in n.lower() and t.size(n) < 8_000_000:
            for ref in formats.resource_refs(t.read(n)):
                if ref.lower().endswith(".tex") and "tex" in prof["suffix"]:
                    names.append("%s/%s.%d" % (prof["natives_root"], ref, prof["suffix"]["tex"]))
    t.close()
    return names


def cmd_index(a):
    from . import scan
    prof, gdir = _game(a)
    idx = scan.build_index(gdir, prof, a.add or [])
    return {"ok": True, "archives": len(idx["mods"]), "paths": len(idx["paths"]), "suffixes": idx["suffixes"],
            "unreadable": idx["unreadable"], "next": "mhforge ref <words>   |   mhforge ids armor   |   mhforge conflicts"}, OK


def cmd_ref(a):
    from . import game, scan
    return {"ok": True, **scan.ref(game.profile(a.game), a.words, None if a.full else a.limit)}, OK


def cmd_conflicts(a):
    from . import game, project, scan
    if a.project:
        return {"ok": True, **scan.project_conflicts(game.profile(a.game), project.load(a.project), None if a.full else a.limit)}, OK
    return {"ok": True, **scan.conflicts(game.profile(a.game), None if a.full else a.limit)}, OK


def cmd_ids(a):
    from . import game, scan
    r = scan.ids(game.profile(a.game), a.table)
    if not a.full:
        r["truncated"] = max(0, len(r["ids"]) - a.limit)
        r["ids"] = r["ids"][:a.limit]
    return {"ok": True, **r}, OK


def cmd_import(a):
    import re
    from . import project, scan
    proj = project.load(a.project)
    _guard(proj["_dir"], a)
    o = project.find_option(proj, a.option) if a.option else proj["options"][0]
    try:
        rx = re.compile(a.filter, re.I) if a.filter else None
    except re.error as e:
        raise CliError("--filter is not a valid regular expression: %s" % e, USAGE)
    if not os.path.exists(a.source):
        raise CliError("not found: %s" % a.source, USAGE, fix="mhforge import <project> <mod.zip | folder>")
    tree = scan.Tree(a.source)
    copied, skipped, folders = [], 0, set()
    dest_root = project.option_dir(proj, o)
    try:
        for n in tree.names():
            folder, rel = scan._cut(n)
            if rel is None:
                continue
            folders.add(folder)
            if (a.from_option and a.from_option.lower() not in folder.lower()) or (rx and not rx.search(rel)):
                skipped += 1
                continue
            dest = os.path.join(dest_root, *rel.split("/"))
            if os.path.exists(dest) and not a.force:
                skipped += 1
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(tree.read(n))
            copied.append(rel)
    finally:
        tree.close()
    if len(folders) > 1 and not a.from_option:
        note = "the source has %d option folders and all were merged into one; narrow it with --from-option <text>" % len(folders)
    else:
        note = None
    out = {"ok": bool(copied), "option": o["dir"], "copied": len(copied), "skipped": skipped, "files": copied[:50], "note": note,
           "source_options": sorted(folders)[:30]}
    if not copied:
        out["fix"] = ("nothing matched: check --from-option / --filter, or use --force to overwrite files already in the project" if skipped
                      else "the source has no natives/ or reframework/ files the forge can place: mhforge inspect \"%s\"" % a.source)
    return out, OK if copied else FAIL


def cmd_pak(a):
    from . import pak, scan
    if a.action == "hash":
        lo, up = pak.path_hash(pak.natives_relative(a.target) or a.target)
        return {"ok": True, "path": pak.natives_relative(a.target) or posix(a.target), "lower": "%08x" % lo, "upper": "%08x" % up}, OK
    if a.action == "list":
        return {"ok": True, **scan.inspect_pak(a.target, _names(a.names) if a.names else None)}, OK
    if a.action == "pack":
        if not a.out:
            raise CliError("pak pack needs --out <file.pak>", USAGE, fix="mhforge pak pack <folder with natives/> --out my_mod.pak")
        files = pak.collect_natives(a.target)
        if not files:
            raise CliError("no natives/ folder with files in %s" % a.target, USAGE, fix="the folder must contain natives/STM/...")
        out = _guard(a.out, a)
        written = pak.write_pak(out, files)
        return {"ok": True, "pak": out, "files": len(written), "bytes": os.path.getsize(out), "format": "KPKA 4.0, stored, sorted by path",
                "entries": written[:40]}, OK
    if a.action == "unpack":
        if not a.out:
            raise CliError("pak unpack needs --out <folder>", USAGE, fix="mhforge pak unpack mod.pak --out extracted --names <mod folder or list>")
        out = _guard(a.out, a)
        toc = pak.read_toc(a.target)
        if toc["encrypted"]:
            raise CliError("this pak has an encrypted entry table (a game pak)", FAIL,
                           fix="the game's own files come out by name: mhforge game find <words>, then mhforge game extract <words> --out <folder>")
        from . import formats
        known = pak.name_map(_names(a.names)) if a.names else {}
        named = 0
        with open(a.target, "rb") as f:
            for e in toc["entries"]:
                blob = pak.read_entry(f, e)
                rel = known.get(e["lower"])
                named += bool(rel)
                rel = rel or "_unnamed/%08x%08x.%s" % (e["upper"], e["lower"], formats.sniff(blob[:16]) or "bin")
                dest = os.path.join(out, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as w:
                    w.write(blob)
        return {"ok": True, "out": out, "files": toc["files"], "named": named, "unnamed": toc["files"] - named,
                "note": None if named == toc["files"] else "unnamed entries are in _unnamed/: pass --names <list or mod folder> to restore paths"}, OK
    raise CliError("unknown pak action", USAGE)


def cmd_fbs(a):
    from . import fbs
    if a.action == "list":
        prof, gdir = _game(a)
        rows = fbs.installed_presets(gdir)
        return {"ok": True, "count": len(rows), "presets": rows,
                "next": "mhforge new \"<name>\" --preset fbs-body-preset --set base=\"<path>\""}, OK
    if not a.target:
        raise CliError("fbs %s needs a preset file or project" % a.action, USAGE, fix="mhforge fbs %s <preset.json | project>" % a.action)
    if a.action == "info":
        return {"ok": True, **fbs.info(a.target)}, OK
    try:  # the edits below rewrite the preset in place: never an installed one
        _guard(fbs.target_file(a.target), a)
    except CliError as e:
        if "refusing" in e.message:
            e.fix = "work on a copy: mhforge new \"<name>\" --preset fbs-body-preset --set base=\"<that preset>\", then mhforge fbs %s <project>" % a.action
        raise
    if a.action == "scale":
        if not a.match or a.factor is None:
            raise CliError("fbs scale needs --match and --factor", USAGE, fix="mhforge fbs scale <preset> --match Bust --factor 1.3")
        return {"ok": True, **fbs.scale(a.target, a.match, a.factor, a.only)}, OK
    if a.action == "set":
        return {"ok": True, **fbs.set_values(a.target, a.values)}, OK
    if a.action == "blend":
        if not a.other:
            raise CliError("fbs blend needs --with <other preset.json>", USAGE, fix="mhforge fbs blend <preset> --with other.json --t 0.5")
        return {"ok": True, **fbs.blend(a.target, a.other, a.t)}, OK
    if a.action == "mirror":
        return {"ok": True, **fbs.mirror(a.target)}, OK
    raise CliError("unknown fbs action", USAGE)


def cmd_verify(a):
    from . import verify
    r = verify.run(quick=a.quick)
    return r, OK if r["ok"] else FAIL


def cmd_capabilities(a):
    parser, subs = build_parser()
    if a.command:
        if a.command not in subs:
            raise CliError("unknown command: %s" % a.command, USAGE, fix="commands: " + ", ".join(sorted(subs)), next="mhforge capabilities")
        sp = subs[a.command]
        return {"ok": True, "command": a.command, "help": sp.description, "usage": " ".join(sp.format_usage().split()[1:]),
                "options": [{"flags": ", ".join(x.option_strings) or x.dest, "help": x.help, "choices": list(x.choices) if x.choices else None,
                             "default": None if x.default in (None, False, argparse.SUPPRESS) else x.default}
                            for x in sp._actions if x.dest != "help"], "example": EXAMPLES.get(a.command)}, OK
    full = getattr(a, "full", False)
    examples = full or getattr(a, "examples", False)
    return {"ok": True, "version": __version__, "commands": [{"command": n, "help": sp.description,
                                                              **({"usage": " ".join(sp.format_usage().split()[1:])} if full else {}),
                                                              **({"example": EXAMPLES.get(n)} if examples else {})}
                                                             for n, sp in subs.items()],
            "more": "mhforge capabilities <command> (its options and an example); --examples or --full for every command",
            "global_options": "--game <wilds|rise|world>  --game-dir <folder>  (every command)",
            "exit_codes": {"0": "ok", "1": "failed", "2": "usage", "3": "environment: game, REFramework or a tool missing"}}, OK


EXAMPLES = {
    "doctor": "mhforge doctor", "plan": "mhforge plan \"revealing version of the Bale armor with jiggle physics\"",
    "capabilities": "mhforge capabilities package", "facts": "mhforge facts pak", "api": "mhforge api REManagedObject", "tools": "mhforge tools --install rsz-types path-list",
    "presets": "mhforge presets armor-replace", "new": "mhforge new \"Quick Carve\" --preset lua-hook --set type=app.GUIManager --set method=lateUpdateApp",
    "slots": "mhforge slots .", "option": "mhforge option . \"My Mod - Red\" --addon-for main", "slot": "mhforge slot . main Art/Model/Character/ch03/034/001/2/tex/a_ALBD.tex",
    "set": "mhforge set . author=Me packing=pak", "lint": "mhforge lint .", "validate": "mhforge validate .", "package": "mhforge package .",
    "bump": "mhforge bump . --part minor", "install": "mhforge install . --scripts", "uninstall": "mhforge uninstall .",
    "log": "mhforge log --script quick_carve", "scan": "mhforge scan", "inspect": "mhforge inspect \"Some Mod.zip\"", "index": "mhforge index",
    "ref": "mhforge ref ch03 034 mesh", "conflicts": "mhforge conflicts", "ids": "mhforge ids armor",
    "import": "mhforge import . \"Some Mod.zip\" --from-option \"Body 1\" --filter \"\\.mdf2\\.\"",
    "pak": "mhforge pak pack options/main --out my_mod.pak", "fbs": "mhforge fbs scale . --match Bust --factor 1.3 --only Scalevec",
    "verify": "mhforge verify --quick", **datacmds.EXAMPLES, **mesh.EXAMPLES, **live.EXAMPLES,
}


def build_parser():
    p = _Parser(prog="mhforge", description="Monster Hunter Forge: scaffold, check, pack and ship Monster Hunter mods.")
    p.add_argument("--version", action="version", version=__version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--game", help="game profile: wilds (default), rise, world")
    common.add_argument("--game-dir", help="game folder, when it is not in a Steam library")
    sub = p.add_subparsers(dest="cmd", parser_class=_Parser)
    subs = {}

    def add(name, fn, desc):
        sp = sub.add_parser(name, parents=[common], description=desc, help=desc)
        sp.set_defaults(fn=fn, guard=_guard)
        subs[name] = sp
        return sp

    add("doctor", cmd_doctor, "Health of the forge, the game install, REFramework, mod managers and tools, each reported on its own.")
    sp = add("plan", cmd_plan, "Route a request in plain words: preset, options, steps, facts that matter, what to avoid.")
    sp.add_argument("request", nargs="+", help="what you want to make")
    sp = add("capabilities", cmd_capabilities, "Every command; with a command name, its options and an example. --examples adds one working call per command.")
    sp.add_argument("command", nargs="?", help="command to describe")
    sp.add_argument("--examples", action="store_true", help="add one working call per command (off by default: worked toy calls in default context anchor the next task)")
    sp.add_argument("--full", action="store_true", help="everything: each command's usage line and example")
    sp = add("facts", cmd_facts, "Verified facts about the game's files and loaders, each with its evidence tier.")
    sp.add_argument("query", nargs="*", help="words to search for (without words: one line per fact)")
    sp.add_argument("--limit", type=int, default=12, help="most matching facts to print in full")
    sp.add_argument("--full", action="store_true", help="every fact in full")
    sp = add("api", cmd_api, "REFramework's Lua API, read from its source: which members a table, object or enum really has.")
    sp.add_argument("name", nargs="?", help="table, object or enum, e.g. sdk, imgui, REManagedObject, RETypeDefinition, imgui.ImGuiKey")
    sp.add_argument("--find", help="search every member name for this text")
    sp.add_argument("--limit", type=int, default=40, help="most --find hits to print")
    sp = add("tools", cmd_tools, "External tools the routes use: what each is for, which are on this machine, and a pinned installer.")
    sp.add_argument("--install", nargs="+", metavar="ID", help="fetch these tools (or: all) at the pinned version, hash checked, into the forge's home folder")
    sp.add_argument("--from", dest="source", metavar="PATH", help="with --install: take the files from here instead of downloading; the hash must match")
    sp.add_argument("--dry-run", action="store_true", help="with --install: show address, size and folder, fetch nothing")
    sp.add_argument("--force", action="store_true", help="with --install: replace a copy that is already there")
    sp.add_argument("--remove", metavar="ID", help="delete a copy the forge installed")
    sp = add("presets", cmd_presets, "List the mod presets, or show one preset's options and steps.")
    sp.add_argument("id", nargs="?", help="preset id")
    sp.add_argument("--adult", action="store_true", help="list only the adult presets")
    sp = add("new", cmd_new, "Create a mod project from a preset (its own folder and Git repository).")
    sp.add_argument("name", help="the mod's name, as players will see it")
    sp.add_argument("--preset", required=True, help="preset id (mhforge presets)")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE", help="set a preset option; repeat for more (lists: a,b,c)")
    sp.add_argument("--dir", help="project folder (default: ./<name>)")
    sp.add_argument("--version", default="1.0.0", help="first version")
    sp.add_argument("--no-git", action="store_true", help="do not create a Git repository")
    sp = add("slots", cmd_slots, "Which expected files each option has and which are still missing.")
    sp.add_argument("project", help="project folder")
    sp = add("option", cmd_option, "Add an installable option (a variant or an add-on) to a project.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("name", help="option name, as shown in the mod manager")
    sp.add_argument("--addon-for", help="name or folder of the option this one extends")
    sp.add_argument("--description", help="one line for modinfo.ini")
    sp = add("slot", cmd_slot, "Add an expected game file to an option; the current version suffix is appended.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("option", help="option name or folder")
    sp.add_argument("path", help="in-game path, with or without natives/STM/ and the suffix")
    sp.add_argument("--note", help="what goes here")
    sp = add("set", cmd_set, "Change project fields: name, author, description, category, packing, bundle, homepage, screenshot, adult.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("pairs", nargs="+", metavar="KEY=VALUE", help="field=value")
    sp = add("lint", cmd_lint, "Check Lua scripts: syntax (a real parser when StyLua is installed) and REFramework API names.")
    sp.add_argument("path", help="script or project folder")
    sp.add_argument("--no-parser", action="store_true", help="skip StyLua even when present")
    sp = add("validate", cmd_validate, "Structural check of a project or a built zip: paths, suffixes, file contents, scripts, packaging.")
    sp.add_argument("path", help="project folder or .zip")
    sp.add_argument("--strict", action="store_true", help="warnings fail too")
    sp = add("package", cmd_package, "Build the installable zip into dist/ (reproducible; runtime files only) and check it.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("--out", help="output folder (default: <project>/dist)")
    sp.add_argument("--strict", action="store_true", help="fail when an expected file is missing")
    sp.add_argument("--force", action="store_true", help="package even with validation errors")
    sp = add("bump", cmd_bump, "Raise the version everywhere it is written (mhforge.json, script header, CHANGELOG).")
    sp.add_argument("project", help="project folder")
    sp.add_argument("--part", choices=["major", "minor", "patch"], help="which number to raise (default: patch)")
    sp.add_argument("--to", help="set an exact version")
    sp = add("install", cmd_install, "Deploy on request: --scripts copies reframework/ files into the game, --loose every file for a test, --fluffy hands the zip to Fluffy Mod Manager.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("--scripts", action="store_true", help="copy the option's reframework/ files into <game>/reframework")
    sp.add_argument("--loose", action="store_true", help="place the option's natives/ and reframework/ files directly, to test without a mod manager (uninstall removes them)")
    sp.add_argument("--fluffy", action="store_true", help="copy the built zip into Fluffy Mod Manager's Mods folder")
    sp.add_argument("--option", help="which option (needed when the project has several)")
    sp.add_argument("--force", action="store_true", help="replace a file the forge did not install (it is moved aside and put back on uninstall)")
    sp = add("uninstall", cmd_uninstall, "Remove exactly what install wrote, restoring anything it replaced.")
    sp.add_argument("project", help="project folder")
    sp = add("log", cmd_log, "Read REFramework's log of the last session: build, scripts and paks loaded, errors by source.")
    sp.add_argument("--script", help="report on one script (part of its file name)")
    sp.add_argument("--file", help="a log file other than the game's")
    sp.add_argument("--tail", type=int, default=15, help="how many recent lines to include")
    add("scan", cmd_scan, "What is installed in the game folder: scripts, plugins, mod paks, loose files, mod managers.")
    sp = add("inspect", cmd_inspect, "Study a mod zip, folder, pak or single game file: options, file types, stale suffixes, models, references.")
    sp.add_argument("path", help="zip, folder, .pak or game file")
    sp.add_argument("--names", help="for a pak: list file, folder or zip whose paths name the entries")
    sp = add("index", cmd_index, "Index every local mod archive: which mod provides which game file. Feeds ref, ids and conflicts.")
    sp.add_argument("--add", action="append", metavar="PATH", help="extra archive or folder to include; repeatable")
    sp = add("ref", cmd_ref, "Find game file paths in the index by words (all must match the path or the mod name).")
    sp.add_argument("words", nargs="+", help="words to match")
    sp.add_argument("--limit", type=int, default=25, help="most results to print")
    sp.add_argument("--full", action="store_true", help="every match")
    sp = add("conflicts", cmd_conflicts, "Mods that ship the same game file.")
    sp.add_argument("--project", help="only what overlaps with this mod project")
    sp.add_argument("--limit", type=int, default=30, help="most pairs to print")
    sp.add_argument("--full", action="store_true", help="every pair")
    sp = add("ids", cmd_ids, "Id tables read from local mods (armor folders and the mods that replace them).")
    sp.add_argument("table", nargs="?", default="armor", help="armor")
    sp.add_argument("--limit", type=int, default=40, help="most ids to print")
    sp.add_argument("--full", action="store_true", help="every id")
    sp = add("import", cmd_import, "Copy natives/ and reframework/ files from a mod zip or folder into a project option.")
    sp.add_argument("project", help="project folder")
    sp.add_argument("source", help="mod zip or folder")
    sp.add_argument("--option", help="project option to copy into (default: the first)")
    sp.add_argument("--from-option", help="only source folders whose name contains this text")
    sp.add_argument("--filter", help="only paths matching this regular expression")
    sp.add_argument("--force", action="store_true", help="overwrite files already in the project")
    sp = add("pak", cmd_pak, "Mod pak files: list, pack a natives/ folder, unpack, or hash a path.")
    sp.add_argument("action", choices=["list", "pack", "unpack", "hash"], help="what to do")
    sp.add_argument("target", help="pak file, folder to pack, or path to hash")
    sp.add_argument("--out", help="output pak (pack) or folder (unpack)")
    sp.add_argument("--names", help="list file, folder or zip whose paths name the pak's entries")
    sp = add("fbs", cmd_fbs, "Female Body Sliders presets: list installed ones, show, scale, set, blend or mirror values.")
    sp.add_argument("action", choices=["list", "info", "scale", "set", "blend", "mirror"], help="what to do")
    sp.add_argument("target", nargs="?", help="preset .json or project folder")
    sp.add_argument("values", nargs="*", metavar="KEY=VALUE", help="for set")
    sp.add_argument("--match", help="scale: regular expression over key names, e.g. Bust|Pec")
    sp.add_argument("--factor", type=float, help="scale: multiplier")
    sp.add_argument("--only", help="scale: only keys containing this text, e.g. Scalevec")
    sp.add_argument("--with", dest="other", help="blend: the other preset")
    sp.add_argument("--t", type=float, default=0.5, help="blend: 0 keeps this preset, 1 copies the other")
    datacmds.register(add)
    mesh.register(add)
    live.register(add)
    sp = add("verify", cmd_verify, "The forge's own gate: data, version mirrors, command reference, every preset scaffolded and packaged twice, tests.")
    sp.add_argument("--quick", action="store_true", help="skip the test suite and the real-install checks")
    return p, subs


def main(argv=None):
    argv = [x for x in (sys.argv[1:] if argv is None else argv) if x != "--json"]  # output is always JSON: accept the --json agents pass to every forge
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    subs = {}
    try:
        parser, subs = build_parser()
        if argv and argv[0] == "--version":
            out, code = {"ok": True, "version": __version__}, OK
        elif not argv or argv[0] in ("-h", "--help", "help"):
            out, code = cmd_capabilities(argparse.Namespace(command=None))
        elif argv[0] in subs and any(x in ("-h", "--help") for x in argv[1:]):  # `<command> --help` is that command's JSON description
            out, code = cmd_capabilities(argparse.Namespace(command=argv[0]))
        else:
            args = parser.parse_args(argv)
            out, code = args.fn(args)
    except CliError as e:
        out, code = {"ok": False, "error": e.message}, e.code
        if e.fix:
            out["fix"] = e.fix
        out.update(e.extra)
    except SystemExit as e:  # argparse printing on its own; every path above answers before this can happen
        return e.code or 0
    except Exception as e:  # one JSON object on stdout, whatever went wrong
        out, code = {"ok": False, "error": "%s: %s" % (type(e).__name__, e),
                     "fix": "check the input named in the error; `mhforge capabilities <command>` shows what the command takes"}, FAIL
    if code == USAGE:
        out.setdefault("next", _next_for(argv, subs))
        out.setdefault("fix", "check the arguments against: %s" % out["next"])
    out.setdefault("ok", code == OK)
    tty = getattr(sys.stdout, "isatty", lambda: False)()  # compact for pipes and agents, indented for a person
    print(json.dumps(out, indent=1 if tty else None, separators=None if tty else (",", ":"), ensure_ascii=False,
                     default=lambda o: sorted(o) if isinstance(o, (set, frozenset)) else str(o)))
    return code
