"""Material files (.mdf2, version 45) to JSON and back. Layout follows REasy (MIT); see THIRD-PARTY.md.

JSON form of a material: "name", "shader" (the .mmtr it uses), "flags" (only the ones that are set), "textures"
{slot: path}, "params" {name: number or list}, "buffers" [[name, file]]. Which slots and parameters exist is decided
by the shader: change values freely, but take a material's full set from a game file that uses the same shader."""
import math
import struct

from .core import CliError, FAIL, USAGE
from .pak import murmur3_32
from .rsz import _wstr, f32

VERSION = 45
HEAD = struct.Struct("<qI7iQI6q")
TEX = struct.Struct("<qIIqii")
PAR = struct.Struct("<qIIiHH")
BUF = struct.Struct("<qII")
FLAGS = [(n, i, 1) for i, n in enumerate((
    "BaseTwoSideEnable", "BaseAlphaTestEnable", "ShadowCastDisable", "VertexShaderUsed", "EmissiveUsed", "TessellationEnable",
    "EnableIgnoreDepth", "AlphaMaskUsed", "ForcedTwoSideEnable", "TwoSideEnable", "TransparentZPostPassEnable"))]
FLAGS += [("TessFactor", 11, 5), ("PhongFactor", 16, 8)]
FLAGS += [(n, 24 + i, 1) for i, n in enumerate((
    "RoughTransparentEnable", "ForcedAlphaTestEnable", "AlphaTestEnable", "SSSProfileUsed", "EnableStencilPriority", "RequireDualQuaternion",
    "PixelDepthOffsetUsed", "NoRayTracing", "TransparentDistortionEnable", "AlphaUsed", "BakeTextureUseSecondaryUV", "ForwardPrepassEnabled",
    "ForcedAlphaTestEnableShadow", "TessellationZPrepassDisable", "DitheredLodTransitionEnable"))]
FLAGS += [("TransparentPriorityBias", 40, 8)]


def _flags_out(v):
    out = {}
    for name, bit, width in FLAGS:
        x = v >> bit & ((1 << width) - 1)
        v &= ~(((1 << width) - 1) << bit)
        if name == "TransparentPriorityBias" and x > 127:
            x -= 256
        if x:
            out[name] = True if width == 1 else x
    if v:
        out["other_bits"] = v
    return out


def _flags_in(d):
    v, known = d.get("other_bits", 0), {n: (b, w) for n, b, w in FLAGS}
    for name, x in d.items():
        if name == "other_bits":
            continue
        if name not in known:
            raise CliError("unknown material flag %s" % name, USAGE, fix="flags: " + ", ".join(known))
        bit, width = known[name]
        v |= (int(x) & ((1 << width) - 1)) << bit
    return v


def _decode(b):
    magic, _, count, options = struct.unpack_from("<Ihhq", b)
    if magic != 0x0046444D:
        raise CliError("not a material file", FAIL)
    s = lambda at: _wstr(b, at) if at else None
    mats = []
    for i in range(count):
        (name, _, psize, npar, ntex, nbuf, nbuf2, bake, shading, flags, nlod, o_par, o_tex, o_buf, o_val, o_shader, o_lod) = HEAD.unpack_from(b, 16 + i * HEAD.size)
        m = {"name": s(name), "shader": s(o_shader), "flags": _flags_out(flags), "shading_type": shading}
        if bake:
            m["bake_textures"] = bake
        tex = [TEX.unpack_from(b, o_tex + k * TEX.size) for k in range(ntex)]
        m["textures"] = {s(t[0]): s(t[3]) for t in tex}
        locked = {s(t[0]): t[4] for t in tex if t[4]}
        if locked:
            m["locked_textures"] = locked
        m["params"], at, layout = {}, 0, {}
        for k in range(npar):
            n, _, _, rel, comps, lock = PAR.unpack_from(b, o_par + k * PAR.size)
            v = struct.unpack_from("<%df" % comps, b, o_val + rel)
            if not all(map(math.isfinite, v)):
                raise CliError("material %s: parameter %s is not a finite number" % (m["name"], s(n)), FAIL)
            v = [f32(x) for x in v]
            m["params"][s(n)] = v[0] if comps == 1 else v
            if rel != at or lock:
                layout[s(n)] = [rel - at, lock]
            at = rel + 4 * comps
        if layout:
            m["param_layout"] = layout
        m["param_bytes"] = psize
        if nbuf or nbuf2:
            rows = [BUF.unpack_from(b, o_buf + k * BUF.size) for k in range(nbuf * 2)]
            m["buffers"] = [[s(rows[k][0]), s(rows[k + 1][0])] for k in range(0, len(rows), 2)]
        if nlod:
            pairs = []
            for o in struct.unpack_from("<%dq" % (2 * nlod), b, o_lod):
                pairs.append(list(struct.unpack_from("<%di" % struct.unpack_from("<i", b, o)[0], b, o + 4)) if o else [])
            m["lod_redirects"] = [pairs[k:k + 2] for k in range(0, len(pairs), 2)]
        if len(m["textures"]) != ntex or len(m["params"]) != npar:
            raise CliError("material %s names a slot twice" % m["name"], FAIL)
        mats.append(m)
    return {"$format": "mdf2.%d" % VERSION, "options": options, "materials": mats}


def encode(doc):
    mats = doc["materials"]
    o = bytearray(struct.pack("<Ihhq", 0x0046444D, 1, len(mats), doc.get("options", 0)))
    o += b"\0" * (HEAD.size * len(mats))
    heads = [[0] * 17 for _ in mats]
    strings, fix = [], []  # (place that holds the offset, text), in writing order

    def ref(at, text):
        if text is not None:
            strings.append((at, text))

    empty = {}

    def table(kind, items):
        return len(o) if items else empty.setdefault(kind, len(o))

    h16 = lambda t: murmur3_32(t.encode("utf-16-le"))
    h8 = lambda t: murmur3_32(t.encode("utf-8"))
    for i, m in enumerate(mats):
        base = 16 + i * HEAD.size
        ref(base, m["name"])
        ref(base + HEAD.size - 16, m["shader"])
        heads[i][1] = h16(m["name"])
        heads[i][7], heads[i][8] = m.get("bake_textures", 0), m.get("shading_type", 0)
        heads[i][9] = _flags_in(m.get("flags", {}))
    for i, m in enumerate(mats):
        heads[i][4], heads[i][12] = len(m["textures"]), table("tex", m["textures"])
        for slot, path in m["textures"].items():
            ref(len(o), slot)
            ref(len(o) + 16, path)
            o += TEX.pack(0, h16(slot), h8(slot), 0, m.get("locked_textures", {}).get(slot, 0), 0)
    places = []
    for i, m in enumerate(mats):
        heads[i][3], heads[i][11] = len(m["params"]), table("par", m["params"])
        for name, v in m["params"].items():
            n = len(v) if isinstance(v, list) else 1
            if not 1 <= n <= 4:
                raise CliError("material %s: %s takes 1 to 4 numbers" % (m["name"], name), USAGE)
            ref(len(o), name)
            places.append(len(o) + 16)
            o += PAR.pack(0, h16(name), h8(name), 0, n, m.get("param_layout", {}).get(name, [0, 0])[1])
    for i, m in enumerate(mats):
        bufs = m.get("buffers", [])
        heads[i][5] = heads[i][6] = len(bufs)
        heads[i][13] = table("buf", bufs)
        for name, path in bufs:
            ref(len(o), name)
            o += BUF.pack(0, h16(name), h8(name))
            ref(len(o), path)
            o += BUF.pack(0, 0, 1)
    first = {}
    for at, text in strings:  # the game's exporter writes a repeated string again but points at the first copy
        if text not in first or not doc.get("compact_strings"):
            first.setdefault(text, len(o))
            o += text.encode("utf-16-le") + b"\0\0"
        fix.append((at, first[text]))
    it = iter(places)
    for i, m in enumerate(mats):
        start = heads[i][14] = len(o)
        for name, v in m["params"].items():
            o += b"\0" * m.get("param_layout", {}).get(name, [0, 0])[0]
            struct.pack_into("<i", o, next(it), len(o) - start)
            v = v if isinstance(v, list) else [v]
            try:
                o += struct.pack("<%df" % len(v), *v)
            except struct.error:
                raise CliError("material %s: %s must be numbers, got %r" % (m["name"], name, v), USAGE)
        size = len(o) - start
        want = max(m.get("param_bytes", 0), (size + 15) // 16 * 16)
        o += b"\0" * (want - size)
        heads[i][2] = want
    for i, m in enumerate(mats):
        lods = m.get("lod_redirects", [])
        heads[i][10] = len(lods)
        if lods:
            at = heads[i][16] = len(o)
            o += b"\0" * (16 * len(lods))
            for row in [x for pair in lods for x in pair]:
                struct.pack_into("<q", o, at, len(o))
                at += 8
                o += struct.pack("<%di" % (len(row) + 1), len(row), *row)
    for i, h in enumerate(heads):
        HEAD.pack_into(o, 16 + i * HEAD.size, *h)
    for at, target in fix:
        struct.pack_into("<q", o, at, target)
    return bytes(o)


def decode(blob):
    doc = _decode(blob)
    if encode(doc) == bytes(blob):
        return doc, True
    doc["compact_strings"] = True
    if encode(doc) == bytes(blob):
        return doc, True
    del doc["compact_strings"]
    return doc, False
