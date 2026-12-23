"""Models through a headless Blender with RE Mesh Editor: open a .mesh, look at it, run a script on it, write it back."""
import argparse
import json
import os
import re
import subprocess
import tempfile

from . import convert, formats, mdf, tex, toolbox
from .core import CliError, ENV, FAIL, OK, USAGE, read_json
from .datacmds import _destination, _Game, _option_dir, _save

EXAMPLES = {"mesh": "mhforge mesh preview Art/Model/Character/ch03/034/001/2/ch03_034_0012.mesh --out look.png"}
COLOR = ("BaseDielectricMap", "BaseMap", "BaseColorMap", "BaseMetalMap", "BaseDielectricMapBase", "BaseAlphaMap")
PHYSICS = ("chain2", "clsp")
ALPHA = ("AlphaTranslucentOcclusionSSSMap", "AlphaMap", "AlphaTranslucentOcclusionCavityMap")


def run(job, timeout=900):
    """One headless Blender run. The add-ons come from the forge's tool folder; the user's Blender setup is not used."""
    blender = toolbox.need("blender", "working with models")
    addons = [os.path.dirname(os.path.dirname(toolbox.need("re-mesh-editor", "working with models")))]
    chain, _ = toolbox.locate("re-chain-editor")
    if chain:
        addons.append(os.path.dirname(os.path.dirname(chain)))
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_job.py")
    with tempfile.TemporaryDirectory(prefix="mhforge-", ignore_cleanup_errors=True) as tmp:
        job = {**job, "addons": addons, "result": os.path.join(tmp, "result.json")}
        jp = os.path.join(tmp, "job.json")
        with open(jp, "w", encoding="utf-8") as f:
            json.dump(job, f)
        try:
            r = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "7", "--python", script, "--", jp], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise CliError("Blender did not finish within %d seconds" % timeout, FAIL, fix="raise --timeout, or split the script's work")
        log = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
        if not os.path.isfile(job["result"]):
            raise CliError("Blender stopped before the job ran", ENV, fix="the pinned copy works: mhforge tools --install blender re-mesh-editor", log=log[-1200:])
        res = read_json(job["result"])
    if not res.pop("ok"):
        raise CliError("the Blender job failed: %s" % res.get("error"), FAIL, log=log[-1500:], trace=res.get("trace"))
    said = [ln for ln in log.splitlines() if re.search(r"warning|error", ln, re.I) and not re.search("Color management|DeprecationWarning", ln)]
    if said:
        res["messages"] = said[-12:]
    if job.get("script"):
        res["output"] = log[-3000:]
    return res


def _stem(path):
    return re.sub(r"\.mesh(\.\d+)?$", "", path, flags=re.I)


def _suffix(a, kind):
    from . import game
    return game.profile(a.game)["suffix"][kind]


def _physics(a, stem, g, opt, work):
    """Copies of the physics files beside a model."""
    toolbox.need("re-chain-editor", "physics")
    out = []
    for kind in PHYSICS:
        try:
            p = convert.Source("%s.%s.%d" % (stem, kind, _suffix(a, kind)), g, opt)
        except CliError:
            continue
        out.append(os.path.join(work, p.base))
        _save(out[-1], p.blob)
    if not out:
        raise CliError("this model has no .chain2 or .clsp beside it", USAGE, fix="mhforge game find <id> --kind chain2")
    return out


def _textures(doc, folder, g, option_dir):
    """{material: {color, alpha}} as PNGs in `folder`; a texture that cannot be read is reported, not fatal."""
    out, failed, done = {}, [], {}
    for m in doc["materials"]:
        row = {}
        for use, slots in (("color", COLOR), ("alpha", ALPHA)):
            path = next((m["textures"][s] for s in slots if m["textures"].get(s)), None)
            if not path or (use == "alpha" and not (m["flags"].get("BaseAlphaTestEnable") or m["flags"].get("AlphaTestEnable"))) or "/null" in path.lower():
                continue
            if path not in done:
                png = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".png")
                try:
                    blob = None
                    if not (option_dir and os.path.isfile(os.path.join(option_dir, "natives", "STM", *("%s.%d" % (path, tex.VERSION)).split("/")))):
                        big = g().resolve("streaming/" + path)
                        blob = g().read(big) if big else None
                    tex.to_image(blob or convert.Source(path, g, option_dir).blob, png)
                    done[path] = png
                except CliError as e:
                    done[path] = None
                    failed.append({"texture": path, "why": e.message})
            if done[path]:
                row[use] = done[path]
        if row:
            out[m["name"]] = row
    return out, failed


def _open(a, g, work):
    """The import half of a job: the mesh, its material file and decoded textures, laid out in `work`."""
    if a.source.lower().endswith(".blend"):
        if not os.path.isfile(a.source):
            raise CliError("not found: %s" % a.source, USAGE)
        return {"blend": os.path.abspath(a.source)}, {}
    opt = _option_dir(a)
    src = convert.Source(a.source, g, opt)
    if formats.sniff(src.blob[:16]) != "mesh":
        raise CliError("not a .mesh file: %s" % a.source, USAGE, fix="mhforge game find <words> --kind mesh")
    if src.origin == "file":
        mesh = os.path.abspath(src.name)
    else:
        mesh = os.path.join(work, *src.rel.split("/"))
        _save(mesh, src.blob)
        try:  # the full detail of the game's own meshes sits in a second file of the same name under streaming/
            root, rest = src.rel[:len("natives/STM/")], src.rel[len("natives/STM/"):]
            big = convert.Source(root + "streaming/" + rest, g, opt)
            _save(os.path.join(work, *big.rel.split("/")), big.blob)
        except CliError:
            pass
    job, note = {"mesh": mesh}, {"mesh": src.rel or src.name, "from": src.origin}
    stem = _stem(src.rel or src.name)
    if a.physics:
        job["physics"] = _physics(a, stem, g, opt, work)
        note["physics"] = [os.path.basename(p) for p in job["physics"]]
    doc = None
    for name in [a.material] if a.material else [stem + ".mdf2.%d" % mdf.VERSION, stem + "_A.mdf2.%d" % mdf.VERSION]:
        try:
            m = convert.Source(name, g, opt)
        except CliError:
            if a.material:
                raise
            continue
        doc = mdf.decode(m.blob)[0]
        job["mdf"] = os.path.join(work, m.base)
        _save(job["mdf"], m.blob)
        note["materials"] = m.rel or m.name
        break
    if doc and not a.no_textures:
        folder = os.path.join(work, "textures")
        os.makedirs(folder, exist_ok=True)
        job["materials"], failed = _textures(doc, folder, g, opt)
        if failed:
            note["textures_missing"] = failed[:10]
    return job, note


def cmd_mesh(a):
    if a.action == "import" and not a.out:
        raise CliError("mesh import needs --out", USAGE, fix="--out work/model.blend   (.glb and .fbx work too)")
    if a.action == "run" and not a.script:
        raise CliError("mesh run needs --script <file.py>", USAGE, fix="a normal Blender Python script; the scene is already open when it starts")
    if a.script and not os.path.isfile(a.script):
        raise CliError("not found: %s" % a.script, USAGE)
    out = a.guard(a.out, a) if a.out else None
    ext = os.path.splitext(out)[1].lower() if out else ""
    if a.action in ("import", "run") and out and ext not in (".blend", ".glb", ".gltf", ".fbx"):
        raise CliError("--out is a .blend, .glb or .fbx file here", USAGE)
    if a.action == "preview" and out and ext != ".png":
        raise CliError("a preview is a .png", USAGE)
    keep = None
    if a.action in ("import", "run") and out and not a.source.lower().endswith(".blend"):  # the textures stay beside the .blend that shows them
        keep = os.path.splitext(out)[0] + "_files"
        os.makedirs(keep, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mhforge-", ignore_cleanup_errors=True) as tmp, _Game(a) as g:
        job, note = _open(a, g, keep or tmp)
        if a.script:
            job.update(script=os.path.abspath(a.script), args=a.args or [])
        if a.action == "preview":
            out = out or a.guard(os.path.splitext(_stem(os.path.basename(a.source)))[0] + ".png", a)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            job.update(preview=out, views=[int(v) for v in a.views.split(",")], size=a.size)
        elif out:
            job["save"] = [out]
        dest = None
        if a.action == "export":
            if "blend" not in job:
                raise CliError("mesh export takes a .blend", USAGE, fix="mhforge mesh import <mesh> --out work/model.blend first")
            if not a.path and not (out and re.search(r"\.mesh\.\d+$", out)):
                raise CliError("which in-game file does it replace?", USAGE, fix="--path Art/Model/.../name.mesh --project <project>")
            if a.path:
                from . import game, project
                dest = _destination(a, project.normalize_target(a.path, game.profile(a.game))[0])
            else:
                dest = out
            job.pop("save", None)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if a.physics:
                job["export_physics"] = {"folder": tmp, "versions": {k: _suffix(a, k) for k in PHYSICS}}
            if a.physics != "only":
                job["export"] = os.path.join(tmp, os.path.basename(dest))
            elif not a.path:
                raise CliError("--physics only needs --path, the model it belongs to", USAGE)
            job["export_options"] = {k: v for k, v in (("targetCollection", a.collection), ("exportAllLODs", not a.first_lod)) if v is not None}
        res = run(job, a.timeout)
        if dest:
            moved = [_stem(dest) + os.path.basename(p)[len("physics"):] for p in res.get("physics_files", [])]
            for src, to in [*zip(res.pop("physics_files", []), moved), *([(job["export"], dest)] if "export" in job else [])]:
                with open(src, "rb") as f:
                    _save(to, f.read())
            check = {"mesh": dest} if "export" in job else {"mesh": _open(argparse.Namespace(**{**vars(a), "source": a.path, "physics": None, "no_textures": True}), g, tmp)[0]["mesh"]}
            back = run({**check, "physics": moved})  # what was written must open again with the same contents
            if moved:
                res["physics_out"], res["physics_kept"] = moved, back.get("physics") == res.get("physics")
                dest = dest if "export" in job else None
            res["reads_back"] = {k: back.get(k) for k in ("triangles", "size_m")} | {"meshes": len(back["meshes"]), "bones": sum(x["bones"] for x in back["armatures"])}
    if len(res["meshes"]) > 30:
        res["meshes_truncated"], res["meshes"] = len(res["meshes"]) - 30, res["meshes"][:30]
    nxt = {"import": "edit it: mhforge mesh run %s --script edit.py --out edited.blend   then   mhforge mesh export edited.blend --path <in-game path> --project <project>" % (a.out or ""),
           "export": "mhforge validate <project>"}.get(a.action)
    return {"ok": True, "source": note or a.source, "out": dest or out, **res, **({"note": "nothing was saved: add --out new.blend to keep what the script changed"} if a.action == "run" and not out else {}), **({"next": nxt} if nxt else {})}, OK


def register(add):
    sp = add("mesh", cmd_mesh, "Models through a headless Blender: import a .mesh (with materials and textures), look at it, run a script on it, export it.")
    sp.add_argument("action", choices=["info", "import", "preview", "run", "export"], help="what to do")
    sp.add_argument("source", help="a .mesh file, a .mesh path in the game, or a .blend")
    sp.add_argument("--out", help="import, run: .blend, .glb or .fbx; preview: .png; export: a .mesh.<version> file")
    sp.add_argument("--script", help="run (import and export accept it too): a Blender Python script; it finds the scene open")
    sp.add_argument("--args", nargs="*", help="arguments for the script (sys.argv[1:])")
    sp.add_argument("--path", help="export: the in-game file it replaces")
    sp.add_argument("--project", help="mod project: its files are preferred when reading, and export writes into it")
    sp.add_argument("--option", help="with --project: which option (default: the first)")
    sp.add_argument("--physics", nargs="?", const="with", choices=["with", "only"],
                    help="take the model's .chain2 and .clsp along (import, info, export); export --physics only writes just those")
    sp.add_argument("--material", metavar="MDF2", help="use this material file instead of the one beside the mesh")
    sp.add_argument("--collection", help="export: the mesh collection, when the .blend holds several")
    sp.add_argument("--first-lod", action="store_true", help="export: only the most detailed level")
    sp.add_argument("--no-textures", action="store_true", help="skip decoding textures (faster)")
    sp.add_argument("--views", default="0,90,180", help="preview: camera angles in degrees; 0 is the front")
    sp.add_argument("--size", type=int, default=640, help="preview: pixels per view")
    sp.add_argument("--timeout", type=int, default=900, help="seconds before Blender is stopped")
