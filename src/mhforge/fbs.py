"""Body shape presets of the Female Body Sliders mod: flat JSON, one number per bone axis.

The forge never ships a preset of its own: the key set belongs to the installed mod version, so every operation
starts from a preset that is already on disk and changes numbers in it.
"""
import collections
import os
import re

from . import project
from .core import CliError, FAIL, USAGE, read_json, walk_files, write_json

_AXIS = re.compile(r"^(.*?)(Posvec|Scalevec|Eulervec|Eularvec)([XYZ])$")


def installed_presets(game_dir):
    root = os.path.join(game_dir, "reframework", "data")
    out = []
    if os.path.isdir(root):
        for f in walk_files(root):
            parts = f.split("/")
            if f.lower().endswith(".json") and any(p.lower().endswith("presets") for p in parts[:-1]):
                full = os.path.join(root, *parts)
                try:  # a body-shape preset is a flat object of bone vectors; face, hair and switch files are not listed
                    doc = read_json(full)
                except (CliError, OSError, ValueError):  # an empty or broken file in the game folder is not ours to report
                    continue
                if any("face" in p.lower() for p in parts[:-1]):
                    continue
                if isinstance(doc, dict) and any("vec" in k for k in doc):
                    out.append({"folder": "/".join(parts[:-1]), "name": parts[-1][:-5], "path": full})
    return out


def target_file(path):
    """The preset JSON a command works on: the file itself, or the one inside a forge project."""
    if os.path.isfile(path) and path.lower().endswith(".json") and os.path.basename(path) != project.FILE:
        return path
    proj = project.load(path)
    found = []
    for o in proj["options"]:
        root = os.path.join(project.option_dir(proj, o), "reframework", "data")
        found += [os.path.join(root, *f.split("/")) for f in (walk_files(root) if os.path.isdir(root) else []) if f.lower().endswith(".json")]
    if len(found) != 1:
        raise CliError("expected one preset .json in the project, found %d" % len(found), USAGE,
                       fix="pass the preset file itself: mhforge fbs info <file.json>")
    return found[0]


def _load(path):
    f = target_file(path)
    doc = read_json(f)
    if not isinstance(doc, dict):
        raise CliError("not a body-shape preset (a flat JSON object of bone values): %s" % f, FAIL, fix="mhforge fbs list shows the presets on this machine")
    return f, doc


def _numbers(preset):
    return {k: v for k, v in preset.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def info(path):
    _, preset = _load(path)
    nums = _numbers(preset)
    bones = collections.OrderedDict()
    for k, v in nums.items():
        m = _AXIS.match(k)
        if m and v != 0:
            bones.setdefault(m.group(1), {})["%s%s" % (m.group(2), m.group(3))] = v
    return {"file": target_file(path), "keys": len(preset), "numeric_keys": len(nums),
            "switches": {k: v for k, v in preset.items() if isinstance(v, bool)},
            "changed_bones": len(bones), "bones": bones,
            "other_nonzero": {k: v for k, v in nums.items() if v != 0 and not _AXIS.match(k)}}


def _match(preset, pattern):
    try:
        rx = re.compile(pattern, re.I)
    except re.error as e:
        raise CliError("--match is not a valid regular expression: %s" % e, USAGE, fix="example: --match \"Bust|Pec\"")
    keys = [k for k in _numbers(preset) if rx.search(k)]
    if not keys:
        raise CliError("no numeric key matches '%s'" % pattern, FAIL, fix="see the key names: mhforge fbs info <preset>")
    return keys


def scale(path, pattern, factor, only=None):
    """Multiply every matching number; --only Scalevec (or Posvec / Eulervec) narrows it to one kind of axis."""
    fp, preset = _load(path)
    if factor != factor or factor in (float("inf"), float("-inf")):
        raise CliError("--factor must be a finite number", USAGE, fix="mhforge fbs scale <preset> --match Bust --factor 1.3")
    changed = {}
    for k in _match(preset, pattern):
        if only and only.lower() not in k.lower():
            continue
        if preset[k] != 0:
            new = round(preset[k] * factor, 6)
            changed[k] = [preset[k], new]
            preset[k] = new
    write_json(fp, preset)
    return {"file": fp, "changed": len(changed), "values": changed,
            "note": None if changed else "every matching value is 0: scaling changes nothing; use fbs set"}


def set_values(path, pairs):
    fp, preset = _load(path)
    changed = {}
    for raw in pairs:
        if "=" not in raw:
            raise CliError("fbs set takes key=value, got: %s" % raw, USAGE, fix="mhforge fbs set <preset> L_Bust_HJ_00ScalevecX=0.3")
        k, v = raw.split("=", 1)
        if k not in preset:
            close = [c for c in preset if k.lower() in c.lower()][:6]
            raise CliError("the preset has no key '%s'" % k, FAIL, fix=("did you mean: " + ", ".join(close)) if close else "mhforge fbs info <preset> lists the bones; keys are <bone>Scalevec|Posvec|Eulervec X|Y|Z")
        old = preset[k]
        if isinstance(old, bool):
            new = v.lower() in ("true", "1", "yes", "on")
        elif isinstance(old, (int, float)):
            try:
                new = float(v)
                if new != new or abs(new) == float("inf"):
                    raise ValueError(v)
            except ValueError:
                raise CliError("%s is a number, got: %s" % (k, v), USAGE, fix="mhforge fbs set <preset> %s=0.3" % k)
        else:
            new = v
        changed[k] = [old, new]
        preset[k] = new
    write_json(fp, preset)
    return {"file": fp, "changed": len(changed), "values": changed}


def blend(path, other, t):
    """Move every number of the preset toward the other preset: t=0 keeps it, t=1 copies the other."""
    fp, a = _load(path)
    b = read_json(other)
    if not isinstance(b, dict):
        raise CliError("not a body-shape preset: %s" % other, FAIL)
    changed = 0
    for k, v in _numbers(a).items():
        w = b.get(k)
        if isinstance(w, (int, float)) and not isinstance(w, bool) and w != v:
            a[k] = round(v + (w - v) * t, 6)
            changed += 1
    write_json(fp, a)
    return {"file": fp, "blended_with": other, "t": t, "changed": changed,
            "keys_only_in_one": len(set(a) ^ set(b))}


def mirror(path):
    """Copy every L_ value onto its R_ twin (X position and Y/Z rotation flip sign), for a symmetric body."""
    fp, preset = _load(path)
    changed = 0
    for k, v in list(_numbers(preset).items()):
        if not k.startswith("L_"):
            continue
        twin = "R_" + k[2:]
        if twin not in preset:
            continue
        m = _AXIS.match(k)
        flip = bool(m) and ((m.group(2) == "Posvec" and m.group(3) == "X") or (m.group(2).startswith("Eul") and m.group(3) in "YZ"))
        new = -v if flip and v != 0 else v
        if preset[twin] != new:
            preset[twin] = new
            changed += 1
    write_json(fp, preset)
    return {"file": fp, "changed": changed,
            "note": "sign convention: X position and Y/Z rotation are negated on the right side; check the result in game"}
