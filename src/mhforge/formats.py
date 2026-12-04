"""What a game file is, read from its name and its first bytes. Inspection only: no format is rewritten here."""
import re
import struct

from .core import posix

VERSIONED = re.compile(r"\.([A-Za-z0-9_]+)\.(\d+)(?:\.[A-Za-z0-9]+)*$")
CHARACTER = re.compile(r"natives/stm/art/model/character/(ch\d\d)/(\d{3})/(\d{3})/(\d)/", re.I)

# DXGI formats seen in texture mods; the full table lives in the DirectX documentation.
DXGI = {28: "R8G8B8A8_UNORM", 29: "R8G8B8A8_UNORM_SRGB", 71: "BC1_UNORM", 72: "BC1_UNORM_SRGB", 77: "BC3_UNORM",
        78: "BC3_UNORM_SRGB", 80: "BC4_UNORM", 83: "BC5_UNORM", 95: "BC6H_UF16", 98: "BC7_UNORM", 99: "BC7_UNORM_SRGB"}

# First four bytes, read from real Wilds mod files. chain2, jcns and msg start with their version number and
# carry the tag in bytes 4..8 instead.
MAGIC = {b"TEX\x00": "tex", b"MESH": "mesh", b"MDF\x00": "mdf2", b"KPKA": "pak", b"DDS ": "dds", b"USR\x00": "user",
         b"PFB\x00": "pfb", b"SCN\x00": "scn", b"CLSP": "clsp", b"\x89PNG": "png"}
MAGIC_AT_4 = {b"chn2": "chain2", b"jcns": "jcns", b"GMSG": "msg"}


def split_versioned(name):
    """('mesh', 241111606) for x.mesh.241111606; (None, None) for an ordinary file name."""
    m = VERSIONED.search(posix(name))
    return (m.group(1).lower(), int(m.group(2))) if m else (None, None)


def character_path(path):
    """Folder facts of a character model path: group, id, variant, part digit."""
    m = CHARACTER.search(posix(path))
    if not m:
        return None
    return {"group": m.group(1).lower(), "id": m.group(2), "variant": m.group(3), "part": int(m.group(4))}


def sniff(head):
    """File kind from the first bytes, or None."""
    return MAGIC.get(bytes(head[:4])) or (MAGIC_AT_4.get(bytes(head[4:8])) if len(head) >= 8 else None)


def tex_info(head):
    """Header facts of a .tex (Wilds layout, version 241106027). The mip payload may be compressed: the
    stored bytes are reported, never decoded here."""
    if len(head) < 40 or head[:4] != b"TEX\x00":
        return None
    version, width, height, depth = struct.unpack_from("<IHHH", head, 4)
    images, mip_byte = head[14], head[15]
    mips = mip_byte >> 4
    fmt = struct.unpack_from("<I", head, 16)[0]
    out = {"version": version, "width": width, "height": height, "depth": depth, "images": images, "mips": mips,
           "format": fmt, "format_name": DXGI.get(fmt, "DXGI_%d" % fmt), "header_bytes": 40 + 16 * mips * max(images, 1)}
    if len(head) >= 56 and mips:
        off, pitch, size = struct.unpack_from("<QII", head, 40)
        out["first_mip"] = {"offset": off, "pitch": pitch, "bytes": size}
    return out


def utf16_strings(blob, min_len=6):
    """ASCII text stored as UTF-16LE inside a binary file (resource paths in mdf2, pfb, user files)."""
    return [m.group().decode("utf-16-le") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){%d,}" % min_len, blob)]


def resource_refs(blob):
    """Resource paths a binary file names: strings with a folder separator and a known extension."""
    ext = re.compile(r"\.(tex|mesh|mdf2|chain2?|clsp|pfb|user|scn|efx|mot|motlist|jcns|gpuc|sdftex|mmtr|rtex|uvs)$", re.I)
    seen, out = set(), []
    for s in utf16_strings(blob):
        if "/" in s and ext.search(s) and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def sample(kind, version=0):
    """A few bytes that pass sniff() for a kind: placeholder content for the forge's own tests and gate."""
    at4 = {v: k for k, v in MAGIC_AT_4.items()}
    if kind in at4:
        return struct.pack("<I", version) + at4[kind] + b"\x00" * 24
    if kind == "tex":
        return b"TEX\x00" + struct.pack("<IHHHBBI", version, 4, 4, 1, 1, 0x10, 71) + b"\xff\xff\xff\xff" + b"\x00" * 16 + struct.pack("<QII", 56, 4, 8) + b"\x00" * 8
    for magic, name in MAGIC.items():
        if name == kind:
            return magic + b"\x00" * 28
    return b"\x00" * 32
