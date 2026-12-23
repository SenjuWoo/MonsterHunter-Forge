"""Game data files (.user, .pfb, .scn) to JSON and back.

These files hold a list of class instances ("RSZ"). The class layouts are not in the file: they come from a type
dump (mhforge tools --install rsz-types). Layout knowledge follows REasy (MIT); see THIRD-PARTY.md.

JSON form: an instance is an object with "$type" and its fields; a reference to another instance is that object
written in place. An instance used twice carries "$id" where it is written and {"$ref": id} elsewhere. External
.user files are {"$user": path, "$type": class}. Enum fields read as their names; numbers are accepted too. A value
that has no exact decimal form is "hex:<bytes>". Fields left out when encoding get the class's zero value.

decode() rebuilds what it read and compares it with the input byte by byte, so an edit starts from a file that is
known to survive the round trip."""
import json
import math
import struct
import sys
import uuid

from .core import CliError, FAIL, USAGE

RSZ_MAGIC = 0x005A5352
KINDS = {b"USR\x00": "user", b"PFB\x00": "pfb", b"SCN\x00": "scn"}

# type name -> struct code of one element, element count
_NUM = {"S8": "b", "U8": "B", "C8": "B", "S16": "h", "U16": "H", "F16": "e", "S32": "i", "U32": "I", "S64": "q", "U64": "Q", "F32": "f", "F64": "d",
        "DateTime": "Q"}
_VEC = {"Vec2": "4f", "Vec3": "4f", "Vec4": "4f", "Float2": "2f", "Float3": "3f", "Float4": "4f", "Quaternion": "4f", "Range": "2f", "RangeI": "2i",
        "Size": "2f", "Point": "2f", "Rect": "4f", "Int2": "2i", "Int3": "3i", "Int4": "4i", "Uint2": "2I", "Uint3": "3I", "Uint4": "4I",
        "Position": "3d", "Mat4": "16f", "OBB": "20f", "AABB": "8f", "Sphere": "4f", "Capsule": "12f", "Cylinder": "12f", "Area": "12f",
        "Triangle": "12f", "Plane": "4f", "Frustum": "24f", "Half4": "4e"}
_SHORT = {"Vec2": 2, "Vec3": 3}  # stored as four floats, the rest is padding that is almost always zero
_TEXT = ("String", "Resource", "RuntimeType")
_REF = ("Object", "UserData")
_ON_DEMAND = {"via.Prefab": "Standby", "via.Folder": "Startup"}
_U32 = struct.Struct("<I")
_I32 = struct.Struct("<i")
_F32 = struct.Struct("<f")


def f32(v):
    """The shortest decimal that packs back to the same 32-bit float."""
    if v == 0 or not math.isfinite(v):
        return v
    raw = _F32.pack(v)
    for p in ("%.6g", "%.7g", "%.8g"):
        s = float(p % v)
        try:
            if _F32.pack(s) == raw:
                return s
        except OverflowError:
            pass
    return v


class Field:
    __slots__ = ("name", "kind", "size", "align", "array", "type", "st", "n", "enum")

    def __init__(self, f, name):
        self.name, self.kind, self.size = name, f["type"].strip(), f["size"]
        self.align, self.array, self.type = max(1, f["align"]), f["array"], f["original_type"].strip()
        code = _NUM.get(self.kind) or _VEC.get(self.kind)
        self.st = struct.Struct("<" + code) if code else None
        self.n = 1 if self.kind in _NUM else 0
        if self.st and self.st.size != self.size:  # the dump disagrees with the name: keep the bytes
            self.st, self.kind = None, "Data"
        self.enum = None


class Types:
    """The type dump, by id and by name; enum names from the il2cpp cache when it is installed."""

    def __init__(self, path, enums=None):
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        raw.pop("metadata", None)
        self.by_id = {int(k, 16): v for k, v in raw.items()}
        self.ids = {}
        for k, v in self.by_id.items():
            self.ids.setdefault(v["name"], k)
        self._fields = {}
        self._enums, self._enum_src, self._enum_path = {}, None, enums

    def name(self, tid):
        t = self.by_id.get(tid)
        return t["name"] if t else None

    def crc(self, tid):
        return int(self.by_id[tid]["crc"], 16)

    def fields(self, tid):
        out = self._fields.get(tid)
        if out is None:
            out, seen = [], {}
            for f in self.by_id[tid]["fields"]:
                n = f["name"] or "unnamed"
                seen[n] = seen.get(n, 0) + 1
                fd = Field(f, n if seen[n] == 1 else "%s#%d" % (n, seen[n]))
                if fd.kind in ("S32", "U32", "S16", "U16", "S8", "U8", "S64", "U64") and fd.type and not fd.type.startswith("System."):
                    fd.enum = self.enum(fd.type)
                out.append(fd)
            self._fields[tid] = out
        return out

    def enum_table(self):
        if self._enum_src is None:
            self._enum_src = {}
            if self._enum_path:
                with open(self._enum_path, encoding="utf-8") as f:
                    self._enum_src = json.load(f).get("Enums", {})
        return self._enum_src

    def enum(self, name):
        """(value -> name, name -> value) or None."""
        if name not in self._enums:
            e = self.enum_table().get(name)
            to_value = {i["name"]: i["value"] for i in e["Items"]} if e else {}
            to_name = {}
            for n, v in to_value.items():
                to_name.setdefault(v, n)
            self._enums[name] = (to_name, to_value) if to_value else None
        return self._enums[name]


class Ref(int):
    pass


# ---------------------------------------------------------------- reading instance data

class _Reader:
    def __init__(self, blob, start, types):
        self.b, self.p, self.base, self.types = blob, start, start, types

    def align(self, n):
        if n > 1:
            r = (self.p - self.base) % n
            if r:
                self.p += n - r

    def u32(self):
        self.align(4)
        v = _U32.unpack_from(self.b, self.p)[0]
        self.p += 4
        return v

    def raw(self, n):
        if self.p + n > len(self.b):
            raise CliError("the data ends early", FAIL)
        v = self.b[self.p:self.p + n]
        self.p += n
        return v

    def instance(self, tid):
        out = {}
        for f in self.types.fields(tid):
            if f.array:
                n = self.u32()
                if n > len(self.b):
                    raise CliError("field %s: impossible length %d" % (f.name, n), FAIL)
                if n and f.kind in ("U8", "C8"):
                    out[f.name] = list(self.raw(n)) if n < 64 else "hex:" + self.raw(n).hex()
                else:
                    out[f.name] = [self.value(f) for _ in range(n)]
            else:
                out[f.name] = self.value(f)
        return out

    def value(self, f):
        k = f.kind
        if k == "Struct":
            self.align(f.align)
            tid = self.types.ids.get(f.type)
            if tid is None:
                raise CliError("unknown struct %s" % f.type, FAIL)
            return self.instance(tid)
        if k in _TEXT:
            n = self.u32()
            raw = self.raw(n if k == "RuntimeType" else n * 2)
            if not n:
                return None
            try:
                s = raw.decode("utf-8" if k == "RuntimeType" else "utf-16-le")
            except UnicodeDecodeError:
                return "hex:" + raw.hex()
            return s[:-1] if s.endswith("\0") and "\0" not in s[:-1] and not s.startswith("hex:") else "hex:" + raw.hex()
        self.align(f.align)
        raw = self.raw(f.size)
        if k in _REF:
            return Ref(_I32.unpack(raw)[0])
        if k == "Bool":
            return raw[0] == 1 if raw[0] < 2 else raw[0]
        if k == "Color":
            return "#" + raw.hex()
        if k in ("Guid", "GameObjectRef"):
            return str(uuid.UUID(bytes_le=bytes(raw)))
        if f.st is None:
            return "hex:" + raw.hex()
        v = f.st.unpack(raw)
        if f.n:
            v = v[0]
            if k == "F32":
                return f32(v) if math.isfinite(v) else "hex:" + raw.hex()
            if k in ("F16", "F64"):
                return v if math.isfinite(v) else "hex:" + raw.hex()
            return f.enum[0].get(v, v) if f.enum else v
        if f.st.format.endswith(("f", "d", "e")):
            if not all(map(math.isfinite, v)):
                return "hex:" + raw.hex()
            v = [f32(x) for x in v] if f.st.format[-1] == "f" else list(v)
            short = _SHORT.get(k)
            if short and raw[4 * short:] == b"\0" * (16 - 4 * short):
                v = v[:short]
        return list(v)


# ---------------------------------------------------------------- writing instance data

class _Writer:
    def __init__(self, types):
        self.o, self.types = bytearray(), types
        self.resources = {}  # every resource the engine loads with the file, in first-use order

    def align(self, n):
        r = len(self.o) % n
        if r:
            self.o += b"\0" * (n - r)

    def u32(self, v):
        self.align(4)
        self.o += _U32.pack(v)

    def instance(self, tid, obj, ids, where):
        fields = self.types.fields(tid)
        extra = [k for k in obj if not k.startswith("$")]
        if len(extra) > len(fields) or any(k not in {f.name for f in fields} for k in extra):
            names = [f.name for f in fields]
            bad = next(k for k in extra if k not in names)
            raise CliError("%s: %s has no field %s" % (where, self.types.name(tid), bad), USAGE, fix="its fields: " + ", ".join(names[:40]))
        # a prefab on standby and a folder that does not start loaded are not preloaded: the game leaves them out
        lazy = _ON_DEMAND.get(self.types.name(tid))
        lazy = lazy and not obj.get(lazy)
        for f in fields:
            v = obj.get(f.name)
            at = "%s.%s" % (where, f.name)
            if f.kind == "Resource" and not lazy:
                self.resources.update(dict.fromkeys(x for x in (v or [] if f.array else [v]) if x))
            if f.array:
                if isinstance(v, str) and v.startswith("hex:") and f.kind in ("U8", "C8"):
                    raw = bytes.fromhex(v[4:])
                    self.u32(len(raw))
                    self.o += raw
                    continue
                if v is None:
                    v = []
                if not isinstance(v, list):
                    raise CliError("%s is a list" % at, USAGE)
                self.u32(len(v))
                for i, x in enumerate(v):
                    self.value(f, x, ids, "%s[%d]" % (at, i))
            else:
                self.value(f, v, ids, at, f.name in obj)

    def value(self, f, v, ids, at, given=True):
        k = f.kind
        try:
            if k == "Struct":
                self.align(f.align)
                return self.instance(self.types.ids[f.type], v or {}, ids, at)
            if k in _TEXT:
                if v is None and given:
                    return self.u32(0)
                if isinstance(v, str) and v.startswith("hex:"):
                    raw = bytes.fromhex(v[4:])
                else:
                    if v is not None and not isinstance(v, str):
                        raise ValueError("text expected")
                    raw = ((v or "") + "\0").encode("utf-8" if k == "RuntimeType" else "utf-16-le")
                self.u32(len(raw) if k == "RuntimeType" else len(raw) // 2)
                self.o += raw
                return None
            self.align(f.align)
            if isinstance(v, str) and v.startswith("hex:"):
                raw = bytes.fromhex(v[4:])
            elif k in _REF:
                raw = _I32.pack(0 if v is None else ids(v, at))
            elif k == "Bool":
                raw = bytes([int(v or 0)])
            elif k == "Color":
                raw = bytes.fromhex((v or "#00000000").lstrip("#"))
            elif k in ("Guid", "GameObjectRef"):
                raw = uuid.UUID(v).bytes_le if v else b"\0" * 16
            elif f.st is None:
                raw = b"\0" * f.size if v is None else None
            elif f.n:
                raw = f.st.pack(self.number(f, v))
            else:
                v = [0] * len(f.st.unpack(b"\0" * f.size)) if v is None else list(v)
                if len(v) == _SHORT.get(k):
                    v += [0.0] * (4 - len(v))
                raw = f.st.pack(*v)
            if raw is None or len(raw) != f.size:
                raise ValueError("%d bytes expected" % f.size)
        except CliError:
            raise
        except (ValueError, TypeError, struct.error, OverflowError) as e:
            raise CliError("%s (%s%s): %r does not fit: %s" % (at, k, ", " + f.type if f.type else "", v, e), USAGE)
        self.o += raw

    @staticmethod
    def number(f, v):
        if v is None:
            return 0
        if isinstance(v, str):
            if not f.enum or v not in f.enum[1]:
                near = [n for n in (f.enum[1] if f.enum else ()) if v.lower() in n.lower()][:8]
                raise ValueError("no such name in %s%s" % (f.type or f.kind, "; near: " + ", ".join(near) if near else ""))
            return f.enum[1][v]
        return v


# ---------------------------------------------------------------- the file around the instances

def _wstr(b, at):
    end = at
    while b[end:end + 2] != b"\0\0":
        if end >= len(b):
            raise CliError("a string runs past the end of the file", FAIL)
        end += 2
    return b[at:end].decode("utf-16-le")


def _pad(o, n=16):
    r = len(o) % n
    if r:
        o += b"\0" * (n - r)


_TABLES = {  # header after the magic, then the tables in file order: (json key, count name, offset name, row struct, columns)
    "user": ("<3I3QQ", ("resources", "userdata", "info", "o_resources", "o_userdata", "o_rsz", "reserved")),
    "pfb": ("<5I4Q", ("objects", "resources", "links", "userdata", "reserved", "o_links", "o_resources", "o_userdata", "o_rsz")),
    "scn": ("<5I5Q", ("objects", "resources", "folders", "prefabs", "userdata", "o_folders", "o_resources", "o_prefabs", "o_userdata", "o_rsz")),
}


def _read_container(b, kind):
    fmt, names = _TABLES[kind]
    h = dict(zip(names, struct.unpack_from(fmt, b, 4)))
    at = 4 + struct.calcsize(fmt)
    c = {}
    if kind == "user":
        c["info"], c["reserved"] = h["info"], h["reserved"]
    elif kind == "pfb":
        c["reserved"] = h["reserved"]
        c["objects"] = [dict(zip(("object", "parent", "components"), r)) for r in struct.iter_unpack("<3i", b[at:at + 12 * h["objects"]])]
        c["links"] = [list(r) for r in struct.iter_unpack("<4i", b[h["o_links"]:h["o_links"] + 16 * h["links"]])]
    else:
        c["objects"] = [{"guid": str(uuid.UUID(bytes_le=bytes(g))), "object": o, "parent": p, "components": n, "flag": u, "prefab": x}
                        for g, o, p, n, u, x in struct.iter_unpack("<16siiHhi", b[at:at + 32 * h["objects"]])]
        c["folders"] = [dict(zip(("object", "parent"), r)) for r in struct.iter_unpack("<2i", b[h["o_folders"]:h["o_folders"] + 8 * h["folders"]])]
        c["prefabs"] = [{"path": _wstr(b, o), "parent": p} for o, p in struct.iter_unpack("<2I", b[h["o_prefabs"]:h["o_prefabs"] + 8 * h["prefabs"]])]
    c["resources"] = [_wstr(b, o) for (o,) in struct.iter_unpack("<Q", b[h["o_resources"]:h["o_resources"] + 8 * h["resources"]])]
    c["userdata"] = [{"hash": x, "crc": y, "path": _wstr(b, o)}
                     for x, y, o in struct.iter_unpack("<IIQ", b[h["o_userdata"]:h["o_userdata"] + 16 * h["userdata"]])]
    return c, h["o_rsz"]


def _write_container(kind, c):
    fmt, names = _TABLES[kind]
    magic = next(m for m, k in KINDS.items() if k == kind)
    o = bytearray(4 + struct.calcsize(fmt))
    h = {n: 0 for n in names}
    fix = []  # (where the offset goes, struct code, text)
    if kind == "user":
        h["info"], h["reserved"] = c["info"], c["reserved"]
    elif kind == "pfb":
        h["objects"], h["links"], h["reserved"] = len(c["objects"]), len(c["links"]), c["reserved"]
        for x in c["objects"]:
            o += struct.pack("<3i", x["object"], x["parent"], x["components"])
        h["o_links"] = len(o)
        for x in c["links"]:
            o += struct.pack("<4i", *x)
    else:
        h["objects"], h["folders"], h["prefabs"] = len(c["objects"]), len(c["folders"]), len(c["prefabs"])
        for x in c["objects"]:
            o += struct.pack("<16siiHhi", uuid.UUID(x["guid"]).bytes_le, x["object"], x["parent"], x["components"], x["flag"], x["prefab"])
        _pad(o)
        h["o_folders"] = len(o)
        for x in c["folders"]:
            o += struct.pack("<2i", x["object"], x["parent"])
    _pad(o)
    h["o_resources"], h["resources"] = len(o), len(c["resources"])
    for r in c["resources"]:
        fix.append((len(o), "<Q", r))
        o += b"\0" * 8
    if kind == "scn":
        _pad(o)
        h["o_prefabs"] = len(o)
        for x in c["prefabs"]:
            fix.append((len(o), "<I", x["path"]))
            o += struct.pack("<2I", 0, x["parent"])
    _pad(o)
    h["o_userdata"], h["userdata"] = len(o), len(c["userdata"])
    for x in c["userdata"]:
        fix.append((len(o) + 8, "<Q", x["path"]))
        o += struct.pack("<IIQ", x["hash"], x["crc"], 0)
    for at, code, text in fix:
        struct.pack_into(code, o, at, len(o))
        o += text.encode("utf-16-le") + b"\0\0"
    h["o_rsz"] = len(o)  # not aligned: only the parts inside the data block are
    o[:4] = magic
    struct.pack_into(fmt, o, 4, *(h[n] for n in names))
    return o


# ---------------------------------------------------------------- decode / encode

def _children(types, tid, fields):
    """Every reference in an instance's fields, in field order."""
    for f in types.fields(tid):
        v = fields[f.name]
        if f.kind in _REF:
            yield from (v if f.array else (v,))
        elif f.kind == "Struct":
            for x in v if f.array else (v,):
                yield from _children(types, types.ids[f.type], x)


def _decode(b, types, version):
    kind = KINDS.get(bytes(b[:4]))
    if not kind:
        raise CliError("not a .user, .pfb or .scn file", FAIL)
    c, base = _read_container(b, kind)
    magic, ver, n_obj, n_inst, n_user, reserved, o_inst, o_data, o_user = struct.unpack_from("<6I3Q", b, base)
    if magic != RSZ_MAGIC or ver != 16:
        raise CliError("unsupported data block (RSZ version %d)" % ver, FAIL, fix="the game's format changed: update the forge")
    table = struct.unpack_from("<%di" % n_obj, b, base + 48)
    infos = list(struct.iter_unpack("<II", b[base + o_inst:base + o_inst + 8 * n_inst]))
    users = {}
    for i, h, off in struct.iter_unpack("<IIQ", b[base + o_user:base + o_user + 16 * n_user]):
        users[i] = (h, _wstr(b, base + off))
    r = _Reader(b, base + o_data, types)
    rows, crcs = [None] * n_inst, {}
    for i, (tid, crc) in enumerate(infos):
        if i == 0 or tid == 0:
            continue
        name = types.name(tid)
        if name is None:
            raise CliError("class %08x is not in the type dump" % tid, FAIL,
                           fix="the game is newer than the type dump: mhforge tools --install rsz-types after updating the forge")
        if crc != types.crc(tid):
            crcs[name] = "%08x" % crc
        if i in users:
            h, path = users[i]
            rows[i] = {"$user": path, "$type": name}
            if h != tid:
                rows[i]["$hash"] = h
            continue
        try:
            rows[i] = r.instance(tid)
        except (CliError, struct.error) as e:
            raise CliError("instance %d (%s): %s" % (i, name, getattr(e, "message", e)), FAIL,
                           fix="this class differs from the type dump: " + (", ".join(crcs) or "layout unknown"))
    # natural order: every instance after the ones it refers to, starting from the object table
    uses, order, state = [0] * n_inst, [], bytearray(n_inst)
    for t in table:
        uses[t] += 1
    kids = [[] if x is None or i in users else [int(k) for k in _children(types, infos[i][0], x) if k] for i, x in enumerate(rows)]
    for k in kids:
        for x in k:
            uses[x] += 1

    def visit(root):
        stack = [(root, iter(kids[root]))]
        state[root] = 1
        while stack:
            node, it = stack[-1]
            nxt = next((k for k in it if not state[k]), None)
            if nxt is None:
                order.append(node)
                stack.pop()
            else:
                state[nxt] = 1
                stack.append((nxt, iter(kids[nxt])))

    for t in table:
        if t and not state[t]:
            visit(t)
    lost = [i for i in range(1, n_inst) if not state[i]]
    for i in lost:
        if not state[i] and rows[i] is not None:
            visit(i)
    natural = order == list(range(1, n_inst))
    done = set()

    def build(i):
        if not i:
            return None
        if i in done:
            return {"$ref": int(i)}
        done.add(i)
        head = {}
        if uses[i] > 1 or not natural:
            head["$id"] = int(i)
        if i in users:
            return {**head, **rows[i]}
        if rows[i] is None:
            return {**head, "$null": True}
        tid = infos[i][0]
        return {"$type": types.name(tid), **head, **nest(tid, rows[i])}

    def nest(tid, fields):
        for f in types.fields(tid):
            v = fields[f.name]
            if f.kind in _REF:
                fields[f.name] = [build(x) for x in v] if f.array else build(v)
            elif f.kind == "Struct":
                sid = types.ids[f.type]
                fields[f.name] = [nest(sid, x) for x in v] if f.array else nest(sid, v)
        return fields

    doc = {"$format": "%s.%d" % (kind, version)}
    if crcs:
        doc["$crc"] = crcs
    if not natural:
        doc["$order"] = "ids"
    tables = {k: v for k, v in c.items() if v or k == "info"}
    doc["data"] = [build(t) for t in table]
    if lost:
        doc["unreferenced"] = [x for x in (build(i) for i in lost if i not in done) if x]
    doc["tables"] = tables
    if reserved:
        doc["tables"]["rsz_reserved"] = reserved
    return doc


def encode(doc, types):
    """The file's bytes. Instances keep their "$id" order; new ones go right before the object that uses them."""
    try:
        kind = doc["$format"].split(".")[0]
        data, tables = doc["data"], doc.get("tables", {})  # a .user file can do without tables
        blank = {"objects": [], "links": [], "folders": [], "prefabs": [], "resources": [], "userdata": [], "reserved": 0, "info": 0}
        c = {**blank, **tables}
    except (KeyError, AttributeError, TypeError) as e:
        raise CliError("not a decoded game data file: missing %s" % e, USAGE, fix="edit the JSON that mhforge decode wrote")
    crcs = doc.get("$crc", {})
    order, by_id, number = [], {}, {}

    def collect(v):
        if isinstance(v, list):
            for x in v:
                collect(x)
        elif isinstance(v, dict):
            if "$ref" in v:
                return
            for k, x in v.items():
                if not k.startswith("$"):
                    collect(x)
            if "$type" in v or "$null" in v:
                if id(v) not in number:
                    number[id(v)] = 0
                    order.append(v)
                    if "$id" in v:
                        if v["$id"] in by_id:
                            raise CliError("two objects share $id %s" % v["$id"], USAGE, fix="leave $id out of an object you add")
                        by_id[v["$id"]] = v

    collect(data)
    collect(doc.get("unreferenced", []))
    if doc.get("$order") == "ids":
        ranked, pending = [], []
        olds = sorted((v for v in order if "$id" in v), key=lambda v: v["$id"])
        rank = {id(v): i for i, v in enumerate(olds)}
        for v in order:  # collection order is children first: a new object precedes the next old one, its user
            if "$id" in v:
                ranked += [((rank[id(v)], j), n) for j, n in enumerate(pending)] + [((rank[id(v)], len(pending)), v)]
                pending = []
            else:
                pending.append(v)
        ranked += [((len(olds), j), n) for j, n in enumerate(pending)]
        order = [v for _, v in sorted(ranked, key=lambda r: r[0])]
    for i, v in enumerate(order, 1):
        number[id(v)] = i

    def ids(v, at):
        if not isinstance(v, dict):
            raise CliError("%s: an object or null is expected, got %r" % (at, v), USAGE)
        if "$ref" in v:
            if v["$ref"] not in by_id:
                raise CliError("%s: $ref %s points at nothing" % (at, v["$ref"]), USAGE)
            v = by_id[v["$ref"]]
        if id(v) not in number:
            raise CliError("%s: the object has no $type" % at, USAGE)
        return number[id(v)]

    table = [0 if v is None else ids(v, "data[%d]" % i) for i, v in enumerate(data)]
    infos, users, w = [(0, 0)], [], _Writer(types)
    for i, v in enumerate(order, 1):
        if "$null" in v:
            infos.append((0, 0))
            continue
        tid = types.ids.get(v["$type"])
        if tid is None:
            raise CliError("unknown class: %s" % v["$type"], USAGE, fix="mhforge types --find <part of the name>")
        infos.append((tid, int(crcs[v["$type"]], 16) if v["$type"] in crcs else types.crc(tid)))
        if "$user" in v:
            users.append((i, v.get("$hash", tid), v["$user"]))
        else:
            w.instance(tid, v, ids, v["$type"])
    external = [{"hash": x[1], "crc": 0, "path": x[2]} for x in users]
    c["resources"] = c["resources"] + [x for x in w.resources if x not in c["resources"]]
    c["userdata"] = c["userdata"] + [x for x in external if x["path"] not in {u["path"] for u in tables.get("userdata", [])}]
    try:
        out = _write_container(kind, c)
    except (KeyError, TypeError, ValueError, struct.error) as e:
        raise CliError("the document's tables are damaged: %s" % e, USAGE)
    base = len(out)
    out += b"\0" * 48 + struct.pack("<%di" % len(table), *table)
    o_inst = len(out) - base
    for x in infos:
        out += struct.pack("<II", *x)
    _pad(out)
    o_user = len(out) - base
    at = len(out)
    out += b"\0" * (16 * len(users))
    for i, h, path in users:
        struct.pack_into("<IIQ", out, at, i, h, len(out) - base)
        at += 16
        out += path.encode("utf-16-le") + b"\0\0"
    _pad(out)
    o_data = len(out) - base
    out += w.o
    struct.pack_into("<6I3Q", out, base, RSZ_MAGIC, 16, len(table), len(infos), len(users), tables.get("rsz_reserved", 0), o_inst, o_data, o_user)
    return bytes(out)


def _same(doc, types, blob):
    try:
        return encode(doc, types) == bytes(blob)
    except CliError:
        return False


def decode(blob, types, version=0):
    """(document, exact): exact is True when encoding the document gives the input back byte for byte."""
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limit, 20000))
    try:
        doc = _decode(blob, types, version)
        lists = {k: doc["tables"].pop(k) for k in ("resources", "userdata") if k in doc["tables"]}
        exact = _same(doc, types, blob)  # both lists normally follow from the objects: then the document leaves them out
        if not exact and lists:
            doc["tables"].update(lists)
            exact = _same(doc, types, blob)
        return doc, exact
    finally:
        sys.setrecursionlimit(limit)
