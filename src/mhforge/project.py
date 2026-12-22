"""A mod project: mhforge.json plus one folder per installable option. Scaffolding from presets lives here."""
import os
import re
import shutil
import subprocess

from . import formats, game as gamemod
from .core import CliError, FAIL, TEMPLATES, USAGE, data, posix, read_json, slug, walk_files, write_json, write_text

FILE = "mhforge.json"
# Adult presets are for adult characters; the game's child characters are not accepted as their subject.
_NOT_ADULT_SUBJECTS = {"nata"}


def load(path):
    path = os.path.abspath(path)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    pf = os.path.join(path, FILE)
    if not os.path.isfile(pf):
        raise CliError("not a forge project (no %s): %s" % (FILE, path), USAGE,
                       fix="create one: mhforge new \"My Mod\" --preset lua-script   (or pass the project folder)")
    proj = read_json(pf)
    proj["_dir"] = path
    return proj


def save(proj):
    write_json(os.path.join(proj["_dir"], FILE), {k: v for k, v in proj.items() if not k.startswith("_")})


def option_dir(proj, opt):
    return os.path.join(proj["_dir"], "options", opt["dir"])


def presets():
    return data("presets")["presets"]


def preset(pid):
    for p in presets():
        if p["id"] == pid:
            return p
    raise CliError("unknown preset: %s" % pid, USAGE,
                   fix="one of: %s   (details: mhforge presets <id>)" % ", ".join(p["id"] for p in presets()))


def option_specs(p):
    return data("presets")["common_options"] + p.get("options", [])


def resolve_options(p, sets):
    """Typed option values: preset defaults, then the preset's own overrides of common defaults, then --set."""
    specs = {s["id"]: s for s in option_specs(p)}
    values = {k: s["default"] for k, s in specs.items()}
    values.update(p.get("defaults", {}))
    if values.get("category") is None:
        values["category"] = p.get("category", "")
    for raw in sets or []:
        if "=" not in raw:
            raise CliError("--set takes key=value, got: %s" % raw, USAGE, fix="example: --set parts=body,leg --set author=Me")
        k, v = raw.split("=", 1)
        k = k.strip()
        if k not in specs:
            raise CliError("preset %s has no option '%s'" % (p["id"], k), USAGE,
                           fix="options: %s   (mhforge presets %s)" % (", ".join(specs), p["id"]))
        s = specs[k]
        if s["type"] == "bool":
            if v.lower() not in ("true", "false", "1", "0", "yes", "no", "on", "off"):
                raise CliError("option %s is true or false, got: %s" % (k, v), USAGE, fix="--set %s=true" % k)
            values[k] = v.lower() in ("true", "1", "yes", "on")
        elif s["type"] == "int":
            try:
                values[k] = int(v)
            except ValueError:
                raise CliError("option %s is a whole number, got: %s" % (k, v), USAGE, fix="--set %s=60" % k)
        elif s["type"] == "list":
            items = [x.strip() for x in v.split(",") if x.strip()]
            bad = [x for x in items if s.get("choices") and x not in s["choices"]]
            if bad:
                raise CliError("option %s does not take %s" % (k, ", ".join(bad)), USAGE, fix="choices: " + ", ".join(s["choices"]))
            values[k] = items
        elif s["type"] == "choice":
            if v not in s["choices"]:
                raise CliError("option %s does not take '%s'" % (k, v), USAGE, fix="choices: " + ", ".join(s["choices"]))
            values[k] = v
        else:
            values[k] = v
    return values


def render_template(text, variables, opts):
    """{{NAME}} substitution plus line directives: a line starting `--@flag ` is kept (directive removed) when
    option flag is true, `--@!flag ` when it is not, and `--@opt=value ` / `--@!opt=value ` compare a value."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"^--@(!?)([a-z_]+)(?:=([\w-]+))? ?(.*)$", line)
        if m:
            neg, key, want, rest = m.groups()
            val = opts.get(key)
            hit = (str(val) == want) if want is not None else bool(val)
            if hit == bool(neg):
                continue
            line = rest
        out.append(line)
    for i, line in enumerate(out):  # values land in Lua string literals (escaped) or comments (as typed): keep them one inert line
        for k, v in variables.items():
            v = str(v).replace("\r", " ").replace("\n", " ")
            line = line.replace("{{%s}}" % k, v if line.startswith("--") else v.replace("\\", "\\\\").replace('"', '\\"'))
        out[i] = line
    text = "\n".join(out)
    left = re.search(r"\{\{[A-Z_]+\}\}", text)
    if left:
        raise CliError("template placeholder not filled: %s" % left.group(), FAIL)
    return text


def normalize_target(path, prof):
    """An in-game path as the game wants it: under the natives root, with the current version suffix."""
    p = posix(path).strip().lstrip("/")
    root = prof["natives_root"]
    low = p.lower()
    if low.startswith(root.lower() + "/"):
        p = root + p[len(root):]
    elif low.startswith("natives/") or low.startswith("nativepc/"):
        pass
    else:
        p = root + "/" + p
    kind, version = formats.split_versioned(p)
    if kind is None:
        ext = os.path.splitext(p)[1].lstrip(".").lower()
        if ext in prof.get("suffix", {}):
            p = "%s.%d" % (p, prof["suffix"][ext])
            kind = ext
        else:
            kind = ext or "file"
    return p, kind


def _opt(name, addon_for=None, description="", slots=None, dummy=False):
    return {"name": name, "dir": slug(name), "addon_for": addon_for, "description": description, "dummy": dummy,
            "slots": slots or []}


def _slot(path, kind, note=""):
    return {"path": path, "kind": kind, "note": note}


def _build_script(p, name, pid, vals, prof, dest, version):
    with open(os.path.join(TEMPLATES, *p["template"].split("/")), encoding="utf-8") as f:
        tpl = f.read()
    variables = {"TITLE": name, "ID": pid, "VERSION": version, "GAME": prof["title"],
                 "BY": (" by " + vals["author"]) if vals.get("author") else "",
                 "TYPE": vals.get("type", ""), "METHOD": vals.get("method", ""),
                 "SINGLETON": vals.get("singleton", ""), "INTERVAL": max(1, int(vals.get("interval", 60) or 60))}
    opt = _opt(name, description=vals.get("description") or p["summary"])
    opt["dir"] = "main"
    write_text(os.path.join(dest, "options", "main", "reframework", "autorun", pid + ".lua"),
               render_template(tpl, variables, vals))
    return [opt]


def _build_assets(p, name, pid, vals, prof, dest, version):
    slots = []
    for t in vals.get("targets", []):
        path, kind = normalize_target(t, prof)
        slots.append(_slot(path, kind))
    variants, addons = vals.get("variants") or [], vals.get("addons") or []
    opts = []
    if variants:
        for v in variants:
            opts.append(_opt("%s - %s" % (name, v), description="%s: %s" % (name, v), slots=[dict(s) for s in slots]))
    else:
        o = _opt(name, description=vals.get("description") or p["summary"], slots=slots)
        o["dir"] = "main"
        opts.append(o)
    for a in addons:
        opts.append(_opt("%s - %s" % (name, a), addon_for=opts[0]["name"], description="Add-on: %s" % a))
    return opts


def _build_armor(p, name, pid, vals, prof, dest, version):
    if not prof.get("armor_file"):
        raise CliError("the %s profile has no armor path convention recorded" % prof["id"], USAGE,
                       fix="use --preset generic with --set targets=<paths> for %s" % prof["title"])
    aid = str(vals["armor_id"]).zfill(3)
    if not re.fullmatch(r"\d{3}", aid):
        raise CliError("armor_id is three digits, got: %s" % vals["armor_id"], USAGE, fix="--set armor_id=034")
    base = str(vals.get("variant_base", "00"))
    if not re.fullmatch(r"\d{2}", base):
        raise CliError("variant_base is two digits, got: %s" % base, USAGE, fix="--set variant_base=00")
    part_digit = {v: k for k, v in prof["armor_parts"].items()}
    types = ["female", "male"] if vals["body_type"] == "both" else [vals["body_type"]]
    parts = vals["parts"] or list(part_digit)

    def files(part, kinds):
        out = []
        for t in types:
            variant = base + prof["armor_variants"][t][-1]
            for kind in kinds:
                out.append(_slot(prof["armor_file"].format(id=aid, variant=variant, part=part_digit[part], kind=kind,
                                                           suffix=prof["suffix"][kind]), kind,
                                 "%s, %s-type model" % (part, t)))
        return out

    styles = vals.get("styles") or []
    opts = []
    if styles:
        for n, part in enumerate(parts, 1):
            for st in styles:
                opts.append(_opt("%s - %d - %s - %s" % (name, n, part.capitalize(), st),
                                 description="%s %s: %s" % (name, part, st), slots=files(part, ("mesh", "mdf2"))))
    else:
        o = _opt(name, description=vals.get("description") or p["summary"],
                 slots=[s for part in parts for s in files(part, ("mesh", "mdf2"))])
        o["dir"] = "main"
        opts.append(o)
    for strength in vals.get("physics") or []:
        soft = [x for x in parts if x in ("body", "leg", "waist")] or parts
        opts.append(_opt("%s - Physics - %s" % (name, strength), addon_for=opts[0]["name"],
                         description="Physics strength: %s" % strength,
                         slots=[s for part in soft for s in files(part, ("chain2", "clsp"))]))
    return opts


def _build_fbs(p, name, pid, vals, prof, dest, version):
    base = vals.get("base")
    if not base or not os.path.isfile(base):
        raise CliError("fbs-body-preset needs --set base=<an installed preset .json>" + (": not found: %s" % base if base else ""),
                       USAGE, fix="list yours: mhforge fbs list   then: mhforge new \"%s\" --preset fbs-body-preset --set base=\"<path>\"" % name)
    preset_json = read_json(base)
    if not isinstance(preset_json, dict):
        raise CliError("base preset is not a JSON object: %s" % base, FAIL)
    folder = re.sub(r"[^A-Za-z0-9_]", "", vals.get("folder") or "FBSPresets") or "FBSPresets"
    safe = re.sub(r'[<>:"/\\|?*]', "", name).strip() or pid
    write_json(os.path.join(dest, "options", "main", "reframework", "data", folder, vals["slot"], safe + ".json"), preset_json)
    o = _opt(name, description=vals.get("description") or "Body shape preset for Female Body Sliders")
    o["dir"] = "main"
    return [o]


BUILDERS = {"script": _build_script, "assets": _build_assets, "armor": _build_armor, "fbs": _build_fbs}


def new_project(dest, name, preset_id, sets, game_id=None, version="1.0.0", git=True):
    p = preset(preset_id)
    prof = gamemod.profile(game_id)
    vals = resolve_options(p, sets)
    pid = slug(name)
    if not re.search(r"[A-Za-z0-9]", name) or len(name) > 80 or "\n" in name or "\r" in name:
        raise CliError("a project name is one line of 1 to 80 characters with at least one letter or digit", USAGE,
                       fix="mhforge new \"My Mod\" --preset %s" % preset_id)
    if not re.fullmatch(r"[0-9]+(\.[0-9]+){0,3}([-+][0-9A-Za-z.]+)?", version or ""):
        raise CliError("not a version: %s" % version, USAGE, fix="example: --version 1.0.0")
    for k, v in vals.items():
        if isinstance(v, str) and ("\n" in v or "\r" in v):
            raise CliError("option %s must be one line" % k, USAGE)
    adult = bool(vals.get("adult") or p.get("adult"))
    if adult and str(vals.get("subject", "")).strip().lower() in _NOT_ADULT_SUBJECTS:
        raise CliError("adult presets are for adult characters; '%s' is not accepted as the subject" % vals["subject"], USAGE,
                       fix="pick an adult subject, e.g. --set subject=Alma")
    dest = os.path.abspath(dest)
    if os.path.exists(dest) and os.listdir(dest):
        raise CliError("target folder is not empty: %s" % dest, USAGE, fix="choose a new folder: mhforge new \"%s\" --dir <new folder>" % name)
    os.makedirs(dest, exist_ok=True)
    try:
        options = BUILDERS[p["builder"]](p, name, pid, vals, prof, dest, version)
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    seen = set()
    for o in options:
        base_dir, n = o["dir"], 2
        while o["dir"] in seen:
            o["dir"] = "%s_%d" % (base_dir, n)
            n += 1
        seen.add(o["dir"])
        os.makedirs(os.path.join(dest, "options", o["dir"]), exist_ok=True)
    proj = {"schema": 1, "name": name, "id": pid, "version": version, "game": prof["id"], "preset": p["id"],
            "author": vals.get("author", ""), "description": vals.get("description") or p["summary"],
            "category": vals.get("category") or p.get("category", ""), "adult": adult,
            "packing": vals.get("packing", "auto"), "bundle": vals.get("bundle", ""), "homepage": vals.get("homepage", ""),
            "screenshot": "", "settings": {k: v for k, v in vals.items() if k in {s["id"] for s in p.get("options", [])}},
            "options": options, "_dir": dest}
    save(proj)
    write_text(os.path.join(dest, "README.md"), _readme(proj, p))
    write_text(os.path.join(dest, "CHANGELOG.md"), "# Changelog\n\n## %s\n\n- First version.\n" % version)
    write_text(os.path.join(dest, ".gitignore"), "dist/\n.mhforge/\n*.tmp\n")
    proj["_git"] = _git_init(dest) if git else False
    return proj


def _readme(proj, p):
    lines = ["# %s" % proj["name"], "", proj["description"], "",
             "- Game: %s" % gamemod.profile(proj["game"])["title"], "- Version: %s" % proj["version"],
             "- Made with the `%s` preset of Monster Hunter Forge." % p["id"]]
    if proj["adult"]:
        lines.append("- Adult content (18+).")
    lines += ["", "## Build", "", "```", "mhforge slots .      # what still has to be supplied", "mhforge validate .",
              "mhforge package .    # writes dist/", "```", "", "## Steps", ""]
    lines += ["%d. %s" % (i, s) for i, s in enumerate(p.get("steps", []), 1)]
    lines += ["", "## Layout", "", "`options/<folder>/` holds what one installable option ships: `natives/` (game files) and",
              "`reframework/` (scripts, data). `mhforge.json` lists the options and the files each one expects.", ""]
    return "\n".join(lines)


def _git_init(dest):
    try:
        for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                     ["-c", "user.name=mhforge", "-c", "user.email=mhforge@localhost", "commit", "-q", "-m", "Scaffold project"]):
            subprocess.run(["git"] + args, cwd=dest, check=True, capture_output=True, timeout=60, creationflags=0x08000000 if os.name == "nt" else 0)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def find_option(proj, key):
    for o in proj["options"]:
        if key in (o["name"], o["dir"]):
            return o
    raise CliError("no option '%s' in this project" % key, USAGE,
                   fix="options: %s" % ", ".join(o["dir"] for o in proj["options"]))


def add_option(proj, name, addon_for=None, description=""):
    if any(o["name"] == name for o in proj["options"]):
        raise CliError("option already exists: %s" % name, USAGE)
    o = _opt(name, addon_for=find_option(proj, addon_for)["name"] if addon_for else None, description=description)
    dirs = {x["dir"] for x in proj["options"]}
    base, n = o["dir"], 2
    while o["dir"] in dirs:
        o["dir"] = "%s_%d" % (base, n)
        n += 1
    proj["options"].append(o)
    os.makedirs(option_dir(proj, o), exist_ok=True)
    save(proj)
    return o


def add_slot(proj, option_key, target, note=""):
    o = find_option(proj, option_key)
    path, kind = normalize_target(target, gamemod.profile(proj["game"]))
    if any(s["path"].lower() == path.lower() for s in o["slots"]):
        raise CliError("slot already listed: %s" % path, USAGE)
    o["slots"].append(_slot(path, kind, note))
    save(proj)
    return o["slots"][-1]


def slot_status(proj):
    """Per option: which expected files are present, which are missing, and which files nobody listed."""
    out = []
    for o in proj["options"]:
        root = option_dir(proj, o)
        have = {f.lower(): f for f in walk_files(root)} if os.path.isdir(root) else {}
        filled, missing = [], []
        for s in o["slots"]:
            (filled if s["path"].lower() in have else missing).append(s["path"])
        listed = {s["path"].lower() for s in o["slots"]}
        extra = [f for low, f in have.items() if low not in listed]
        out.append({"option": o["name"], "dir": o["dir"], "filled": filled, "missing": missing, "other_files": extra})
    return out


def bump(proj, part=None, to=None):
    old = proj["version"]
    if to:
        if not re.fullmatch(r"\d+(\.\d+){0,3}[\w.-]*", to):
            raise CliError("not a version: %s" % to, USAGE, fix="example: mhforge bump . --to 1.2.0")
        new = to
    else:
        nums = [int(x) for x in re.findall(r"\d+", old)[:3]] or [1, 0, 0]
        nums += [0] * (3 - len(nums))
        i = {"major": 0, "minor": 1, "patch": 2}[part or "patch"]
        nums[i] += 1
        nums[i + 1:] = [0] * (2 - i)
        new = ".".join(str(n) for n in nums)
    proj["version"] = new
    save(proj)
    # The script header carries the version too: keep it in step.
    changed = []
    for o in proj["options"]:
        auto = os.path.join(option_dir(proj, o), "reframework", "autorun")
        for f in (walk_files(auto) if os.path.isdir(auto) else []):
            if f.endswith(".lua"):
                fp = os.path.join(auto, f)
                with open(fp, encoding="utf-8") as fh:
                    text = fh.read()
                first, _, rest = text.partition("\n")
                if first.startswith("-- ") and old in first:
                    write_text(fp, first.replace(old, new, 1) + "\n" + rest)
                    changed.append(posix(os.path.relpath(fp, proj["_dir"])))
    log = os.path.join(proj["_dir"], "CHANGELOG.md")
    if os.path.isfile(log):
        with open(log, encoding="utf-8") as fh:
            text = fh.read()
        if "## %s" % new not in text:
            head, sep, tail = text.partition("\n## ")
            write_text(log, head + "\n## %s\n\n- \n" % new + (sep + tail if sep else ""))
            changed.append("CHANGELOG.md")
    return {"from": old, "to": new, "updated": [FILE] + changed}
