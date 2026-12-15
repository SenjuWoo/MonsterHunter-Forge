"""The forge's own gate. One table of checks; the result ends with a `failures` list (empty means pass)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import __version__, docgen, formats, game as gamemod, lualint, package, pak, project, validate
from .core import ROOT, data, read_json, sha256, write_json, write_text


def _data_checks():
    out = []
    presets = {p["id"]: p for p in data("presets")["presets"]}
    fact_ids = [f["id"] for f in data("facts")["facts"]]
    tools = {t["id"] for t in data("tools")["tools"]}
    tiers = set(data("facts")["tiers"])
    if len(set(fact_ids)) != len(fact_ids):
        out.append(("data/facts.json", "duplicate fact id"))
    for f in data("facts")["facts"]:
        if f["tier"] not in tiers or not f.get("evidence"):
            out.append(("data/facts.json", "fact %s needs a known tier and an evidence line" % f["id"]))
    for r in data("routes")["routes"]:
        if r.get("preset") and r["preset"] not in presets:
            out.append(("data/routes.json", "route %s names unknown preset %s" % (r["id"], r["preset"])))
        for i in r.get("facts", []):
            if i not in fact_ids:
                out.append(("data/routes.json", "route %s names unknown fact %s" % (r["id"], i)))
        if not r.get("preset") and not r.get("commands"):
            out.append(("data/routes.json", "route %s has neither a preset nor commands" % r["id"]))
    for p in presets.values():
        if p["builder"] not in project.BUILDERS:
            out.append(("data/presets.json", "preset %s: unknown builder %s" % (p["id"], p["builder"])))
        for t in p.get("tools", []):
            if t not in tools:
                out.append(("data/presets.json", "preset %s names unknown tool %s" % (p["id"], t)))
        for o in p.get("options", []):
            if o["type"] not in ("text", "bool", "int", "list", "choice") or "default" not in o or not o.get("help"):
                out.append(("data/presets.json", "preset %s option %s is malformed" % (p["id"], o.get("id"))))
        if not any(r.get("preset") == p["id"] for r in data("routes")["routes"]):
            out.append(("data/routes.json", "preset %s is reachable from no route" % p["id"]))
    for g in data("games")["games"]:
        for key in ("id", "title", "support", "exe", "steam_folder", "natives_root", "suffix"):
            if key not in g:
                out.append(("data/games.json", "game %s lacks %s" % (g.get("id"), key)))
    return out


def _version_mirrors():
    out = []
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as f:
        m = re.search(r'^version = "([^"]+)"', f.read(), re.M)
    if not m or m.group(1) != __version__:
        out.append(("pyproject.toml", "version %s is not %s" % (m.group(1) if m else None, __version__)))
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        m = re.search(r"^## \[?v?([0-9][^\]\s]*)", f.read(), re.M)
    if not m or m.group(1) != __version__:
        out.append(("CHANGELOG.md", "top entry %s is not %s" % (m.group(1) if m else None, __version__)))
    state = os.path.join(ROOT, "STATE.md")
    if os.path.isfile(state) or os.path.isdir(os.path.join(ROOT, ".git")):  # a release zip ships without maintainer records
        try:
            with open(state, encoding="utf-8") as f:
                named = re.search(r"version[^\n]*\b%s\b" % re.escape(__version__), f.read(), re.I)
        except OSError:
            named = None
        if not named:
            out.append(("STATE.md", "does not name version %s" % __version__))
    return out


def _docs():
    path = os.path.join(ROOT, "docs", "COMMANDS.md")
    want = docgen.render()
    try:
        with open(path, encoding="utf-8") as f:
            have = f.read()
    except OSError:
        have = None
    return [] if have == want else [("docs/COMMANDS.md", "out of date: regenerate with python -I tools/gen_docs.py")]


def _option_sets(p):
    """Option combinations worth scaffolding: the defaults, then each bool flipped and each choice value."""
    sets = [[]]
    for o in p.get("options", []):
        if o["type"] == "bool":
            sets.append(["%s=%s" % (o["id"], str(not o["default"]).lower())])
        elif o["type"] == "choice":
            sets += [["%s=%s" % (o["id"], c)] for c in o["choices"] if c != o["default"]]
    return sets


def scaffold_checks(tmp):
    """Every preset, in every option combination: scaffold, fill the expected files with placeholder content,
    validate with no errors, package twice with identical bytes."""
    out, built = [], 0
    prof = gamemod.profile("wilds")
    base = os.path.join(tmp, "base-preset.json")
    write_json(base, {"L_Bust_HJ_00ScalevecX": 0.25, "R_Bust_HJ_00ScalevecX": 0.25, "L_Bust_HJ_00PosvecX": 0.04,
                      "R_Bust_HJ_00PosvecX": -0.04, "AutoSwitchThisBodyPreset": False})
    for p in project.presets():
        for n, sets in enumerate(_option_sets(p)):
            where = "preset %s %s" % (p["id"], " ".join(sets) or "(defaults)")
            dest = os.path.join(tmp, "%s-%d" % (p["id"], n))
            extra = list(sets)
            if p["builder"] == "fbs":
                extra.append("base=" + base)
            if p["builder"] == "assets":
                extra.append("targets=Art/Model/Character/ch03/900/001/2/tex/t_ALBD.tex,Art/Model/Character/ch03/900/001/2/t.mesh,GameDesign/Test/Data.user")
            try:
                proj = project.new_project(dest, "Gate %s %d" % (p["id"], n), p["id"], extra, "wilds", git=False)
                for o in proj["options"]:
                    for s in o["slots"]:
                        kind, version = formats.split_versioned(s["path"])
                        fp = os.path.join(project.option_dir(proj, o), *s["path"].split("/"))
                        os.makedirs(os.path.dirname(fp), exist_ok=True)
                        with open(fp, "wb") as f:
                            f.write(formats.sample(kind, version))
                    if not o["slots"] and o.get("addon_for"):
                        write_text(os.path.join(project.option_dir(proj, o), "reframework", "data", "gate.json"), "{}\n")
                v = validate.validate_project(proj)
                problems = [i for i in v["issues"] if i["level"] == "error" or (p["builder"] == "script" and i["level"] == "warning")]
                if problems:
                    out.append((where, "%s: %s" % (problems[0]["file"], problems[0]["message"])))
                    continue
                a = package.build(proj, os.path.join(dest, "dist-a"))
                b = package.build(proj, os.path.join(dest, "dist-b"))
                if a["sha256"] != b["sha256"]:
                    out.append((where, "two builds of the same project differ"))
                va = validate.validate_archive(a["archive"], prof)
                if not va["ok"]:
                    bad = [i for i in va["issues"] if i["level"] == "error"][0]
                    out.append((where, "built archive: %s: %s" % (bad["file"], bad["message"])))
                built += 1
            except Exception as e:  # a gate reports, it does not stop at the first broken preset
                out.append((where, "%s: %s" % (type(e).__name__, getattr(e, "message", e))))
    return out, built


def _pak_checks(tmp):
    out = []
    # Measured vector: this path's two hashes as stored in a mod pak the game loaded.
    lo, up = pak.path_hash("natives/STM/Art/Model/Character/ch03/CommonTextures/skin/f_body_base_ALBD.tex.241106027")
    if (lo, up) != (0x120E088F, 0x5FC02FF1):
        out.append(("pak hash", "known path hashes to %08x/%08x, expected 120e088f/5fc02ff1" % (lo, up)))
    src = os.path.join(tmp, "pakcheck")
    names = ["natives/STM/b/Two.mesh.241111606", "natives/STM/a/one.tex.241106027", "natives/STM/a/Three.mdf2.45"]
    for i, n in enumerate(names):
        fp = os.path.join(src, *n.split("/"))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(bytes([i]) * (100 + i))
    p1, p2 = os.path.join(tmp, "a.pak"), os.path.join(tmp, "b.pak")
    pak.write_pak(p1, pak.collect_natives(src))
    pak.write_pak(p2, pak.collect_natives(src))
    if sha256(p1) != sha256(p2):
        out.append(("pak pack", "two packs of the same folder differ"))
    toc = pak.read_toc(p1)
    known = pak.name_map(names)
    order = [known.get(e["lower"]) for e in toc["entries"]]
    if order != sorted(names, key=str.lower):
        out.append(("pak pack", "entries are not in lower-case path order: %s" % order))
    with open(p1, "rb") as f:
        for e in toc["entries"]:
            with open(os.path.join(src, *known[e["lower"]].split("/")), "rb") as s:
                if pak.read_entry(f, e) != s.read():
                    out.append(("pak pack", "payload of %s does not round-trip" % known[e["lower"]]))
    return out


def _lua_templates():
    out = []
    tdir = os.path.join(ROOT, "templates", "lua")
    used = {p["template"].split("/")[-1] for p in project.presets() if p.get("template")}
    for f in sorted(os.listdir(tdir)):
        if f not in used:
            out.append(("templates/lua/" + f, "no preset uses this template"))
    return out


def run(quick=False):
    failures, checks = [], []

    def check(name, rows, detail=None):
        checks.append({"check": name, "ok": not rows, "detail": detail})
        failures.extend({"check": name, "file": w, "cause": c} for w, c in rows)

    check("data files", _data_checks())
    check("version mirrors", _version_mirrors())
    check("command reference", _docs())
    check("templates", _lua_templates())
    tmp = tempfile.mkdtemp(prefix="mhforge-verify-")
    try:
        check("pak writer", _pak_checks(tmp))
        rows, built = scaffold_checks(tmp)
        check("presets scaffold, validate, package twice", rows, "%d preset/option combinations built" % built)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    parser = lualint.lint("local x = 1\n")["syntax_check"]
    skipped = []
    if parser != "stylua":
        skipped.append("Lua syntax by a real parser (StyLua not on PATH): templates were checked for block balance only")
    if quick:
        skipped.append("test suite and real-install checks (--quick)")
    else:
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "run_tests.py")], capture_output=True, text=True,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        tail = (r.stdout + r.stderr).strip().splitlines()[-12:]
        check("test suite", [] if r.returncode == 0 else [("tests", " | ".join(tail)[-600:])], tail[-1] if tail else None)
    return {"ok": not failures, "version": __version__, "checks": checks, "failures": failures, "skipped": skipped,
            "not_covered": ["whether a built mod loads and looks right in the game: install it, run the game, then mhforge log"]}
