"""The only code that writes into a game folder. Explicit commands, a receipt for every file, clean removal.

install --scripts  copies an option's reframework/ files into <game>/reframework (REFramework reads them as is).
install --fluffy   copies the built archive into Fluffy Mod Manager's Mods folder; the user enables it there.
Game files under natives/ and pak files are never placed directly: the mod manager owns that step.
"""
import os
import shutil
import time

from . import game as gamemod, project
from .core import CliError, ENV, FAIL, USAGE, posix, read_json, sha256, walk_files, write_json


def _receipt_path(proj):
    return os.path.join(proj["_dir"], ".mhforge", "install.json")


def _inside(base, path):
    base, path = os.path.realpath(base), os.path.realpath(path)
    return os.path.commonpath([base, path]) == base


def install(proj, game_dir, prof, scripts=False, fluffy=False, option=None, archive=None, force=False):
    if scripts == fluffy:
        raise CliError("choose one target: --scripts or --fluffy", USAGE,
                       fix="mhforge install <project> --scripts   (Lua, presets, data)   |   mhforge install <project> --fluffy   (the built zip)")
    rp = _receipt_path(proj)
    receipt = read_json(rp) if os.path.isfile(rp) else {"files": []}
    known = {f["dest"].lower(): f for f in receipt["files"]}
    todo = []
    if scripts:
        opts = [project.find_option(proj, option)] if option else [o for o in proj["options"] if not o.get("addon_for")][:1]
        if len(proj["options"]) > 1 and not option:
            raise CliError("this project has %d options: name the one to install" % len(proj["options"]), USAGE,
                           fix="mhforge install <project> --scripts --option %s" % proj["options"][0]["dir"])
        for o in opts:
            src_root = os.path.join(project.option_dir(proj, o), "reframework")
            for f in (walk_files(src_root) if os.path.isdir(src_root) else []):
                todo.append((os.path.join(src_root, *f.split("/")), os.path.join(game_dir, "reframework", *f.split("/"))))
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
    backup_dir = os.path.join(proj["_dir"], ".mhforge", "backup-" + time.strftime("%Y%m%d-%H%M%S"))
    written = []
    for src, dest in todo:
        if not _inside(game_dir, os.path.dirname(dest)):
            raise CliError("refusing to write outside the game folder: %s" % dest, FAIL)
        prior = None
        if os.path.exists(dest):
            mine = known.get(dest.lower())
            if not mine and not force:
                raise CliError("a file the forge did not install is already there: %s" % dest, FAIL,
                               fix="keep it (rename your mod) or overwrite with --force: the old file is backed up and restored on uninstall")
            if not mine or (mine.get("backup") is None and force and sha256(dest) != mine["sha256"]):
                prior = os.path.join(backup_dir, posix(os.path.relpath(dest, game_dir)).replace("/", os.sep))
                os.makedirs(os.path.dirname(prior), exist_ok=True)
                shutil.copy2(dest, prior)
            elif mine:
                prior = mine.get("backup")
        made, d = [], os.path.dirname(dest)
        while not os.path.isdir(d):  # remember the folders this install creates: uninstall removes only those
            made.append(d)
            d = os.path.dirname(d)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(src, dest)
        old_made = (known.get(dest.lower()) or {}).get("created_dirs", [])
        written.append({"dest": dest, "sha256": sha256(dest), "backup": prior, "created_dirs": made or old_made})
    keep = [f for f in receipt["files"] if f["dest"].lower() not in {w["dest"].lower() for w in written}]
    write_json(rp, {"game_dir": game_dir, "installed": time.strftime("%Y-%m-%d %H:%M:%S"), "version": proj["version"],
                    "files": keep + written})
    out = {"installed": [w["dest"] for w in written], "receipt": rp, "game_running": gamemod.running(prof)}
    out["next"] = ("REFramework menu > ScriptRunner > Reset Scripts, or restart the game; then: mhforge log --script %s" % proj["id"]
                   if scripts else "open Fluffy Mod Manager, refresh the mod list and enable the mod, then start the game")
    return out


def uninstall(proj):
    rp = _receipt_path(proj)
    if not os.path.isfile(rp):
        raise CliError("nothing recorded as installed for this project", FAIL, fix="the receipt is written by mhforge install")
    receipt = read_json(rp)
    removed, restored, kept = [], [], []
    for f in receipt["files"]:
        dest = f["dest"]
        if not os.path.isfile(dest):
            continue
        if sha256(dest) != f["sha256"]:
            kept.append({"file": dest, "why": "changed since install"})
            continue
        os.remove(dest)
        removed.append(dest)
        if f.get("backup") and os.path.isfile(f["backup"]):
            shutil.copy2(f["backup"], dest)
            restored.append(dest)
        else:
            # the settings file a forge script template saves beside REFramework's data: <game>/reframework/data/<script>.json
            head, name = os.path.split(dest)
            if name.lower().endswith(".lua") and os.path.basename(head).lower() == "autorun":
                cfg = os.path.join(os.path.dirname(head), "data", name[:-4] + ".json")
                if os.path.isfile(cfg):
                    os.remove(cfg)
                    removed.append(cfg)
            for d in f.get("created_dirs", []):  # deepest first, as recorded
                if os.path.isdir(d) and not os.listdir(d):
                    os.rmdir(d)
    if kept:
        write_json(rp, {**receipt, "files": [f for f in receipt["files"] if f["dest"] in {k["file"] for k in kept}]})
    else:
        os.remove(rp)
    return {"removed": removed, "restored": restored, "left_in_place": kept}
