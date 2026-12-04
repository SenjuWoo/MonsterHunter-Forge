"""Build the installable archive: one folder per option, each with a modinfo.ini, natives loose or in a pak.

The zip is reproducible: sorted entries, fixed timestamps, fixed permissions. Building twice gives the same bytes.
Only runtime files go in: nothing from the project root (mhforge.json, README, CHANGELOG, git) is copied.
"""
import os
import re
import shutil
import tempfile
import zipfile

from . import formats, game as gamemod, modinfo, pak, project
from .core import CliError, FAIL, sha256, slug, walk_files

_EPOCH = (2020, 1, 1, 0, 0, 0)


def _safe_folder(name):
    return re.sub(r'[<>:"/\\|?*]', "", name).strip(" .") or "mod"


def _plan_option(proj, o, prof, packing):
    """(loose files, pak files) of one option as (archive-relative path, source path)."""
    root = project.option_dir(proj, o)
    loose, packed = [], []
    for f in (walk_files(root) if os.path.isdir(root) else []):
        src = os.path.join(root, *f.split("/"))
        top = f.split("/", 1)[0].lower()
        if top == "natives" and prof["pak"] and packing != "loose":
            kind, _ = formats.split_versioned(f)
            if packing == "pak" or kind == "tex":
                packed.append((f, src))
                continue
        loose.append((f, src))
    return loose, packed


def build(proj, out_dir=None, strict=False):
    prof = gamemod.profile(proj["game"])
    packing = proj.get("packing", "auto")
    multi = len(proj["options"]) > 1
    out_dir = os.path.abspath(out_dir or os.path.join(proj["_dir"], "dist"))
    top = _safe_folder(proj["name"])
    entries, report, skipped, shipped = [], [], [], []
    tmp = tempfile.mkdtemp(prefix="mhforge-pack-")
    try:
        shot = proj.get("screenshot") or ""
        shot_src = os.path.join(proj["_dir"], shot) if shot else None
        if shot_src and not os.path.isfile(shot_src):
            raise CliError("screenshot not found: %s" % shot, FAIL, fix="put the image in the project or clear it: mhforge set . screenshot=")
        folders = set()
        for o, st in zip(proj["options"], project.slot_status(proj)):
            if strict and st["missing"]:
                raise CliError("option '%s' is missing %d expected file(s), first: %s" % (o["name"], len(st["missing"]), st["missing"][0]),
                               FAIL, fix="supply them (mhforge slots .) or package without --strict")
            loose, packed = _plan_option(proj, o, prof, packing)
            if not loose and not packed and not o.get("dummy"):
                skipped.append(o["name"])
                continue
            folder = top + ("/" + _safe_folder(o["name"]) if multi else "")
            if folder.lower() in folders:
                raise CliError("two options would share the folder '%s'" % folder, FAIL, fix="rename one of them in mhforge.json")
            folders.add(folder.lower())
            fields = {"name": o["name"] if multi else proj["name"], "version": proj["version"],
                      "description": o.get("description") or proj.get("description", ""), "author": proj.get("author", ""),
                      "category": proj.get("category", ""), "homepage": proj.get("homepage", ""),
                      "NameAsBundle": (proj.get("bundle") or proj["name"]) if (multi or proj.get("bundle")) else "",
                      "AddonFor": o.get("addon_for") or "", "DummyMod": "True" if o.get("dummy") else ""}
            if shot_src:
                fields["screenshot"] = os.path.basename(shot)
                entries.append((folder + "/" + os.path.basename(shot), shot_src))
            info = os.path.join(tmp, "modinfo-%d.ini" % len(report))
            with open(info, "w", encoding="utf-8", newline="") as f:
                f.write(modinfo.render(fields))
            entries.append((folder + "/modinfo.ini", info))
            shipped.append((o["name"], o.get("addon_for")))
            pak_name = None
            if packed:
                pak_name = "%s%s.pak" % (proj["id"], "-" + slug(o["dir"]) if multi else "")
                pak_path = os.path.join(tmp, "%d-%s" % (len(report), pak_name))
                pak.write_pak(pak_path, sorted(packed, key=lambda x: x[0].lower()))
                entries.append((folder + "/" + pak_name, pak_path))
            for rel, src in loose:
                entries.append((folder + "/" + rel, src))
            report.append({"option": o["name"], "folder": folder, "loose_files": len(loose), "pak": pak_name,
                           "pak_files": len(packed), "missing": len(st["missing"])})
        if not report:
            raise CliError("nothing to package: no option has files", FAIL, fix="see what is expected: mhforge slots \"%s\"" % proj["_dir"])
        os.makedirs(out_dir, exist_ok=True)
        zip_path = os.path.join(out_dir, "%s-%s.zip" % (_safe_folder(proj["name"]).replace(" ", "_"), proj["version"]))
        tmp_zip = zip_path + ".tmp"
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for arc, src in sorted(entries, key=lambda e: e[0].lower()):
                zi = zipfile.ZipInfo(arc, _EPOCH)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = 0o644 << 16
                with open(src, "rb") as f:
                    z.writestr(zi, f.read())
        os.replace(tmp_zip, zip_path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    removed = _prune(out_dir, zip_path, _safe_folder(proj["name"]).replace(" ", "_"))
    names = {n for n, _ in shipped}
    orphans = ["%s is an add-on for '%s', which is empty and was left out" % (n, parent) for n, parent in shipped if parent and parent not in names]
    return {"archive": zip_path, "sha256": sha256(zip_path), "bytes": os.path.getsize(zip_path), "options": report,
            "skipped_empty_options": skipped, **({"warnings": orphans} if orphans else {}), "pruned": removed, "packing": packing,
            "install": "Fluffy Mod Manager: copy the zip into <game>/Games/%s/Mods (or: mhforge install <project> --fluffy)" % prof["fluffy_game"]}


def _prune(out_dir, keep, stem):
    """Keep the new archive and the one before it; older builds of the same mod go."""
    mine = sorted((f for f in os.listdir(out_dir) if f.startswith(stem + "-") and f.endswith(".zip")),
                  key=lambda f: os.path.getmtime(os.path.join(out_dir, f)), reverse=True)
    removed = []
    for f in mine[2:]:
        if os.path.join(out_dir, f) != keep:
            os.remove(os.path.join(out_dir, f))
            removed.append(f)
    return removed
