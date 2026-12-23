"""The only code that writes into a game folder. Explicit commands, a receipt for every file, clean removal.

install --scripts  copies an option's reframework/ files into <game>/reframework (REFramework reads them as is).
install --fluffy   copies the built archive into Fluffy Mod Manager's Mods folder; the user enables it there.
install --loose    places an option's natives/ and reframework/ files for a test, without a mod manager.
A file that is already there is moved aside whole, never written through: mod managers deploy links, and writing
into a link would change the manager's own copy.

A live session (mhforge live start --project) keeps its own receipt in the forge's home folder, so ending it never
touches what `install` put there.
"""
import json
import os
import shutil
import time

from . import game as gamemod, project
from .core import CliError, ENV, FAIL, USAGE, sha256, walk_files, write_json
from .scan import home

NEW = ".mhforge-new"


def _receipt_path(proj):
    return os.path.join(proj["_dir"], ".mhforge", "install.json")


def live_receipt():
    return os.path.join(home(), "live-files.json")


def _load(rp):
    try:
        with open(rp, encoding="utf-8") as f:
            r = json.load(f)
        if all(f["dest"] and f["sha256"] for f in r["files"]):
            return r
    except (ValueError, KeyError, TypeError):
        pass
    raise CliError("the install receipt is damaged: %s" % rp, FAIL,
                   fix="in the game folder, files ending in .mhforge-aside are the ones moved out of the way: rename them back, then delete the receipt")


def _recorded(rp):
    return {f["dest"].lower(): f for f in _load(rp)["files"]} if os.path.isfile(rp) else {}


def _touched(entry):
    """Edited in the game folder, or replaced by another tool, since the forge put it there."""
    return os.path.islink(entry["dest"]) or sha256(entry["dest"]) not in (entry["sha256"], entry.get("was"))


def _not_in_a_live_session(dests):
    if {d.lower() for d in dests} & set(_recorded(live_receipt())):
        raise CliError("a live session has its test copy of these files in the game", FAIL, fix="mhforge live stop, then run this again")


def _config(dest):
    """The settings file a forge script template saves: <game>/reframework/data/<script>.json, or None for other files."""
    head, name = os.path.split(dest)
    if name.lower().endswith(".lua") and os.path.basename(head).lower() == "autorun":
        return os.path.join(os.path.dirname(head), "data", name[:-4] + ".json")
    return None


def _aside(dest):
    """A free name beside `dest`: a rename on the same drive keeps a link a link."""
    n, p = 1, dest + ".mhforge-aside"
    while os.path.lexists(p):
        n += 1
        p = "%s.mhforge-aside%d" % (dest, n)
    return p


def _progress(rp, receipt, entry, game_dir, proj):
    """The receipt before every file, so an interrupted install can still be undone."""
    receipt["files"] = [f for f in receipt["files"] if f["dest"].lower() != entry["dest"].lower()] + [entry]
    write_json(rp, {**receipt, "game_dir": game_dir, "installed": time.strftime("%Y-%m-%d %H:%M:%S"), "version": proj["version"]})


def _inside(base, path):
    base, path = os.path.realpath(base), os.path.realpath(path)
    return os.path.commonpath([base, path]) == base


def install(proj, game_dir, prof, scripts=False, fluffy=False, option=None, archive=None, force=False, loose=False, live=False):
    if scripts + fluffy + loose != 1:
        raise CliError("choose one target: --scripts, --loose or --fluffy", USAGE,
                       fix="mhforge install <project> --scripts   (Lua, presets, data)   |   --loose   (every file, to test)   |   --fluffy   (the built zip)")
    rp = live_receipt() if live else _receipt_path(proj)
    receipt = _load(rp) if os.path.isfile(rp) else {"files": []}
    known = {f["dest"].lower(): f for f in receipt["files"]}
    own = _recorded(_receipt_path(proj)) if live else {}  # this project's installed files step aside for the session
    todo = []
    if scripts or loose:
        opts = [project.find_option(proj, option)] if option else [o for o in proj["options"] if not o.get("addon_for")][:1]
        if len(proj["options"]) > 1 and not option:
            raise CliError("this project has %d options: name the one to install" % len(proj["options"]), USAGE,
                           fix=("mhforge live start --project <project> --option %s" if live else "mhforge install <project> --" + ("loose" if loose else "scripts") + " --option %s")
                           % proj["options"][0]["dir"], options=[o["dir"] for o in proj["options"]][:40])
        for o in opts:
            for part in ("reframework", prof["natives_root"].split("/")[0]) if loose else ("reframework",):
                src_root = os.path.join(project.option_dir(proj, o), part)
                for f in (walk_files(src_root) if os.path.isdir(src_root) else []):
                    todo.append((os.path.join(src_root, *f.split("/")), os.path.join(game_dir, part, *f.split("/"))))
        if not todo and loose:
            raise CliError("nothing to install: the option has no files yet", FAIL, fix="mhforge slots \"%s\" lists what it needs" % proj["_dir"])
        if not todo:
            raise CliError("nothing to install: the option has no reframework/ files", FAIL,
                           fix="game files and paks go through the mod manager: mhforge package, then mhforge install <project> --fluffy")
    else:
        mods_dir = gamemod.managers(game_dir, prof).get("fluffy", {}).get("mods_dir")
        if not mods_dir:
            raise CliError("Fluffy Mod Manager's Mods folder was not found in the game folder", ENV,
                           fix="install Fluffy Mod Manager and start it once, or install the zip by hand from dist/")
        if not archive or not os.path.isfile(archive):
            raise CliError("no built archive to install", FAIL, fix="build it first: mhforge package \"%s\"" % proj["_dir"])
        todo.append((archive, os.path.join(mods_dir, os.path.basename(archive))))
    if not live:
        _not_in_a_live_session(d for _, d in todo)

    there = [d for _, d in todo if os.path.lexists(d)]
    edited = [d for d in there if d.lower() in known and _touched(known[d.lower()])]
    if edited and not force:
        raise CliError("an installed file was changed in the game folder since: %s" % edited[0], FAIL, files=edited[:20], count=len(edited),
                       fix="copy the change into the project if you want it, then go on with --force: the changed file is kept beside it")
    taken = [d for d in there if d.lower() not in known and d.lower() not in own]
    if taken and not force:  # say so before the first file is written
        raise CliError("a file the forge did not install is already there: %s" % taken[0], FAIL, files=taken[:20], count=len(taken),
                       fix="keep it (rename your mod) or go on with --force: the old file is moved aside and put back on uninstall")
    written = []
    for src, dest in todo:
        if not _inside(game_dir, os.path.dirname(dest)):
            raise CliError("refusing to write outside the game folder: %s" % dest, FAIL)
        mine = known.get(dest.lower())
        prior, kept = (mine.get("backup"), mine.get("kept", [])) if mine else (None, [])
        move = _aside(dest) if os.path.lexists(dest) and (not mine or _touched(mine)) else None
        if move and prior and os.path.lexists(prior):
            kept = kept + [move]  # the file from before the install goes back on uninstall; this one stays beside it
        elif move:
            prior = move
        cfg = _config(dest)
        made, d = [], os.path.dirname(dest)
        while not os.path.isdir(d):  # remember the folders this install creates: uninstall removes only those
            made.append(d)
            d = os.path.dirname(d)
        _progress(rp, receipt, {"dest": dest, "sha256": sha256(src), "backup": prior, "created_dirs": made or (mine or {}).get("created_dirs", []),
                                 **({"kept": kept} if kept else {}),
                                 **({"was": sha256(dest)} if mine and not move and os.path.lexists(dest) else {}),  # until the swap, the last version is ours too
                                 **({"had_config": mine.get("had_config", True) if mine else os.path.isfile(cfg)} if cfg else {})}, game_dir, proj)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if move:
            os.replace(dest, move)
        try:  # beside the target first: a copy that breaks off never looks like the file itself
            shutil.copyfile(src, dest + NEW)
            os.replace(dest + NEW, dest)
        finally:
            if os.path.lexists(dest + NEW):
                os.remove(dest + NEW)
        written.append(dest)
    out = {"installed": written[:60], "files": len(written), "receipt": rp, "game_running": gamemod.running(prof)}
    out["next"] = ("REFramework menu > ScriptRunner > Reset Scripts, or restart the game; then: mhforge log --script %s" % proj["id"]
                   if scripts else "start the game (mhforge live start), look at the mod, then: mhforge uninstall <project>" if loose else "open Fluffy Mod Manager, refresh the mod list and enable the mod, then start the game")
    return out


def uninstall(proj, live=False):
    """Takes out what the receipt lists. live: the files of the live session, whichever project they came from."""
    rp = live_receipt() if live else _receipt_path(proj)
    if not os.path.isfile(rp):
        raise CliError("nothing recorded as installed for this project", FAIL, fix="the receipt is written by mhforge install")
    receipt = _load(rp)
    if not live:
        _not_in_a_live_session(f["dest"] for f in receipt["files"])
    removed, restored, kept, saved = [], [], [], []
    for f in receipt["files"]:
        dest = f["dest"]
        if os.path.lexists(dest + NEW):
            os.remove(dest + NEW)
        saved += [p for p in f.get("kept", []) if os.path.lexists(p)]
        aside = f.get("backup") if f.get("backup") and os.path.lexists(f["backup"]) and os.path.dirname(f["backup"]) == os.path.dirname(dest) else None
        if not os.path.lexists(dest):
            if aside:
                os.replace(aside, dest)
                restored.append(dest)
            continue
        if _touched(f):
            if not live:
                kept.append({"file": dest, "why": "changed since install"})
                continue
            # a session always ends clean: the edit moves to the forge's home and the game folder gets its own file back
            edits = os.path.join(home(), "live-edits", time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(edits, exist_ok=True)
            to = os.path.join(edits, "%d-%s" % (len(saved), os.path.basename(dest)))
            shutil.move(dest, to)
            saved.append(to)
        else:
            os.remove(dest)
        removed.append(dest)
        if f.get("backup") and os.path.lexists(f["backup"]):
            if aside:
                os.replace(aside, dest)
            else:  # receipts written before 0.4.0 kept a copy in the project
                shutil.copy2(f["backup"], dest)
            restored.append(dest)
        elif f.get("had_config") is False and os.path.isfile(_config(dest)):  # written by the script since; an older one is the user's
            os.remove(_config(dest))
            removed.append(_config(dest))
    for d in sorted({d for f in receipt["files"] for d in f.get("created_dirs", [])}, key=len, reverse=True):
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
    if kept:
        write_json(rp, {**receipt, "files": [f for f in receipt["files"] if f["dest"] in {k["file"] for k in kept}]})
    else:
        os.remove(rp)
    kept += [{"file": p, "why": "your changed copy, kept here"} for p in saved]
    return {"removed": removed, "restored": restored, "left_in_place": kept}
