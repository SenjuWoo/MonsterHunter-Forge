"""Structural checks of a project folder or a built archive. A pass means 'well formed', never 'loads in game'."""
import json
import os
import zipfile

from . import formats, game as gamemod, lualint, modinfo, pak, project
from .core import CliError, FAIL, posix, walk_files

DEV_FILES = ("mhforge.json", "changelog.md", "state.md", "plan.md", ".gitignore", "workspace_ownership.md")


def _issue(level, where, message):
    return {"level": level, "file": where, "message": message}


def check_tree(files, read, prof, where=""):
    """Checks shared by projects and archives. files: relative posix paths; read(path, n) -> first n bytes."""
    issues, lows = [], {}
    for f in files:
        low = f.lower()
        if low in lows:
            issues.append(_issue("error", where + f, "same path as %s apart from letter case: the game sees one file" % lows[low]))
        lows[low] = f
        top = low.split("/", 1)[0]
        kind, version = formats.split_versioned(f)
        if top in ("natives", "nativepc"):
            root = prof["natives_root"].lower()
            if prof["pak"] and not low.startswith(root + "/"):
                issues.append(_issue("error", where + f, "game files live under %s/" % prof["natives_root"]))
            if kind and kind in prof.get("suffix", {}) and version != prof["suffix"][kind]:
                issues.append(_issue("error", where + f, "suffix .%s.%d is not the game's current .%s.%d: the file would never load"
                                     % (kind, version, kind, prof["suffix"][kind])))
            if kind:
                head = read(f, 16)
                got = formats.sniff(head)
                if not head:
                    issues.append(_issue("error", where + f, "empty file"))
                elif got and got != kind and not (got == "dds" and kind == "tex"):
                    issues.append(_issue("error", where + f, "named .%s but the content is a %s file" % (kind, got)))
                elif got == "dds" and kind == "tex":
                    issues.append(_issue("error", where + f, "a DDS renamed to .tex: convert it with a tex tool (mhforge tools)"))
            ch = formats.character_path(f)
            if ch and prof.get("armor_parts") and ch["group"] == "ch03" and str(ch["part"]) not in prof["armor_parts"]:
                issues.append(_issue("warning", where + f, "armor part folder %d is not one of %s" % (ch["part"], ", ".join(sorted(prof["armor_parts"])))))
        elif top == "reframework":
            if low.endswith(".lua"):
                if not low.startswith("reframework/autorun/"):
                    issues.append(_issue("warning", where + f, "scripts load from reframework/autorun/"))
                r = lualint.lint(read(f, None).decode("utf-8", "replace"), f)
                issues += [_issue("error", where + f, "line %d: %s" % (e["line"], e["message"])) for e in r["errors"]]
                issues += [_issue("warning", where + f, "line %d: %s" % (w["line"], w["message"])) for w in r["warnings"]]
            elif low.endswith(".json"):
                try:
                    json.loads(read(f, None).decode("utf-8-sig"))
                except (ValueError, UnicodeDecodeError) as e:
                    issues.append(_issue("error", where + f, "not valid JSON: %s" % e))
        elif low.endswith(".pak"):
            if read(f, 4) != pak.MAGIC:
                issues.append(_issue("error", where + f, "not a KPKA pak"))
    return issues


def validate_project(proj):
    prof = gamemod.profile(proj["game"])
    issues = []
    names = [o["name"] for o in proj["options"]]
    if len(set(n.lower() for n in names)) != len(names):
        issues.append(_issue("error", project.FILE, "two options share a name"))
    total = 0
    for o, st in zip(proj["options"], project.slot_status(proj)):
        root = project.option_dir(proj, o)
        files = walk_files(root) if os.path.isdir(root) else []
        total += len(files)

        def read(f, n, root=root):
            with open(os.path.join(root, *f.split("/")), "rb") as fh:
                return fh.read() if n is None else fh.read(n)

        issues += check_tree(files, read, prof, "options/%s/" % o["dir"])
        for m in st["missing"]:
            issues.append(_issue("warning", "options/%s/%s" % (o["dir"], m), "expected file not supplied yet"))
        if o.get("addon_for") and o["addon_for"] not in names:
            issues.append(_issue("error", project.FILE, "option '%s' is an add-on for '%s', which does not exist" % (o["name"], o["addon_for"])))
        if not files and not o.get("dummy"):
            issues.append(_issue("warning", "options/%s" % o["dir"], "option has no files: it is left out of the package"))
        for f in files:
            if f.split("/", 1)[0].lower() not in ("natives", "nativepc", "reframework") and not f.lower().endswith((".pak", ".png", ".jpg", ".jpeg", ".dll")):
                issues.append(_issue("warning", "options/%s/%s" % (o["dir"], f), "not under natives/ or reframework/: a mod manager ignores it"))
    if proj.get("screenshot") and not os.path.isfile(os.path.join(proj["_dir"], proj["screenshot"])):
        issues.append(_issue("error", project.FILE, "screenshot not found: %s" % proj["screenshot"]))
    if not total:
        issues.append(_issue("error", "options", "the project has no files to ship"))
    return _result(issues, "project")


def validate_archive(path, prof):
    """A built zip as a mod manager sees it: every folder with files needs a modinfo.ini at its top."""
    issues = []
    if not zipfile.is_zipfile(path):
        raise CliError("not a readable zip archive: %s" % path, FAIL, fix="rebuild it: mhforge package <project>")
    with zipfile.ZipFile(path) as z:
        names = [posix(i.filename) for i in z.infolist() if not i.is_dir()]
        for n in names:
            if n.startswith("/") or ".." in n.split("/"):
                issues.append(_issue("error", n, "entry path leaves the archive folder: a mod manager may refuse or misplace it"))
        roots = sorted({os.path.dirname(n) for n in names if os.path.basename(n).lower() == "modinfo.ini"}, key=len)
        if not roots:
            issues.append(_issue("error", os.path.basename(path), "no modinfo.ini: Fluffy Mod Manager will not list the mod"))
        payload_seen = False
        for n in names:
            if os.path.basename(n).lower() in DEV_FILES:
                issues.append(_issue("error", n, "development file inside the package"))
        for r in roots:
            pre = r + "/" if r else ""
            inside = [n[len(pre):] for n in names if n.startswith(pre) and not any(
                n.startswith(o + "/") for o in roots if o != r and o.startswith(pre) and o)]
            info = modinfo.parse(z.read(pre + [n for n in inside if n.lower() == "modinfo.ini"][0]).decode("utf-8", "replace"))
            if not info.get("name"):
                issues.append(_issue("error", pre + "modinfo.ini", "missing name="))
            if info.get("screenshot") and info["screenshot"] not in inside:
                issues.append(_issue("warning", pre + "modinfo.ini", "screenshot %s is not in the folder" % info["screenshot"]))
            content = [n for n in inside if n.lower() != "modinfo.ini" and n != info.get("screenshot")]
            payload_seen = payload_seen or bool(content)
            if not content and info.get("DummyMod", "").lower() != "true":
                issues.append(_issue("warning", pre or ".", "option installs nothing"))

            def read(f, n, pre=pre):
                with z.open(pre + f) as fh:
                    return fh.read() if n is None else fh.read(n)

            issues += check_tree(content, read, prof, pre)
            for f in content:
                if f.lower().endswith(".pak"):
                    with z.open(pre + f) as fh:
                        head = fh.read(pak.HEADER.size)
                    if len(head) == pak.HEADER.size and head[:4] == pak.MAGIC:
                        _, major, minor, feature, count, _ = pak.HEADER.unpack(head)
                        if feature & pak.F_ENCRYPTED_TOC:
                            issues.append(_issue("error", pre + f, "pak has an encrypted entry table: a mod pak must not"))
                        if count == 0:
                            issues.append(_issue("error", pre + f, "pak is empty"))
        if roots and not payload_seen:
            issues.append(_issue("error", os.path.basename(path), "the archive installs no files"))
    return _result(issues, "archive")


def _result(issues, what):
    errors = [i for i in issues if i["level"] == "error"]
    return {"checked": what, "ok": not errors, "errors": len(errors), "warnings": len(issues) - len(errors), "issues": issues,
            "tier": "structural: names, suffixes, file magic, Lua syntax, JSON, packaging. Whether the game loads it is a separate check (mhforge log after a run)."}
