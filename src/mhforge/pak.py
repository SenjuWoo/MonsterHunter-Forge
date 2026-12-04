"""RE Engine PAK (KPKA) reader and stored-pak writer, plus the path hash.

Layout (little endian), measured on Monster Hunter Wilds mod paks and matching ree-pak-rs:
  header  16 bytes: "KPKA", major u8, minor u8, feature u16, file count u32, fingerprint u32
  entry   48 bytes: hash(lower) u32, hash(upper) u32, offset u64, stored size u64, real size u64,
                    attributes i64 (low nibble: 0 stored, 1 deflate, 2 zstd), checksum u64
  payloads at the absolute offsets the entries name.
A pak whose feature word has 0x08 set carries an encrypted entry table (every vanilla pak): this module
reports it and stops; unpacking those is a job for the tools `mhforge tools` lists.
"""
import os
import struct
import zlib

from .core import CliError, FAIL, USAGE, posix

MAGIC = b"KPKA"
HEADER = struct.Struct("<4sBBHII")
ENTRY = struct.Struct("<IIQQQqQ")
F_ENCRYPTED_TOC = 0x08
FEATURES = {0x04: "extra_data", 0x08: "encrypted_entry_table", 0x10: "extra_u32", 0x20: "chunk_table"}


def murmur3_32(data, seed=0xFFFFFFFF):
    c1, c2, mask = 0xCC9E2D51, 0x1B873593, 0xFFFFFFFF
    h, n = seed, len(data)
    tail_at = n & ~3
    for (k,) in struct.iter_unpack("<I", data[:tail_at]):
        k = (k * c1) & mask
        k = ((k << 15) | (k >> 17)) & mask
        h ^= (k * c2) & mask
        h = ((h << 13) | (h >> 19)) & mask
        h = (h * 5 + 0xE6546B64) & mask
    k, tail = 0, n & 3
    if tail == 3:
        k ^= data[tail_at + 2] << 16
    if tail >= 2:
        k ^= data[tail_at + 1] << 8
    if tail >= 1:
        k ^= data[tail_at]
        k = (k * c1) & mask
        k = ((k << 15) | (k >> 17)) & mask
        h ^= (k * c2) & mask
    h ^= n
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & mask
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & mask
    return h ^ (h >> 16)


def _fold(path, upper):
    # ASCII-only case folding, as the engine does: other characters pass through unchanged.
    table = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    if not upper:
        table = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    return path.translate(table)


def path_hash(path):
    """(lower, upper) hashes of an in-pak path such as natives/STM/Art/.../x.tex.241106027."""
    p = posix(path)
    return (murmur3_32(_fold(p, False).encode("utf-16-le")), murmur3_32(_fold(p, True).encode("utf-16-le")))


def natives_relative(path):
    """Cut everything before the natives/ folder; None when the path has none."""
    p = posix(path)
    low = p.lower()
    at = 0 if low.startswith("natives/") else low.find("/natives/") + 1
    if at == 0 and not low.startswith("natives/"):
        return None
    return p[at:]


def read_toc(path):
    """Header facts and entries of a pak. Entries are empty when the table is encrypted."""
    try:
        f = open(path, "rb")
    except OSError as e:
        raise CliError("cannot open pak: %s (%s)" % (path, e.strerror), USAGE)
    with f:
        head = f.read(HEADER.size)
        if len(head) < HEADER.size or head[:4] != MAGIC:
            raise CliError("not a KPKA pak: %s" % path, FAIL, fix="a pak starts with the bytes KPKA")
        _, major, minor, feature, count, fingerprint = HEADER.unpack(head)
        info = {"path": path, "size": os.path.getsize(path), "version": "%d.%d" % (major, minor), "feature": feature,
                "features": [n for bit, n in FEATURES.items() if feature & bit], "files": count,
                "fingerprint": fingerprint, "encrypted": bool(feature & F_ENCRYPTED_TOC), "entries": []}
        if info["encrypted"] or major != 4:
            return info
        raw = f.read(ENTRY.size * count)
        if len(raw) < ENTRY.size * count:
            raise CliError("pak entry table is cut short: %s" % path, FAIL)
        for lo, up, off, stored, real, attr, checksum in ENTRY.iter_unpack(raw):
            info["entries"].append({"lower": lo, "upper": up, "offset": off, "stored": stored, "size": real,
                                    "compression": {0: "none", 1: "deflate", 2: "zstd"}.get(attr & 0xF, "unknown"),
                                    "encryption": (attr >> 16) & 0xFF, "checksum": checksum})
    return info


def name_map(names):
    """lower hash -> path, for every candidate path given (list files, project files, mod archives)."""
    out = {}
    for n in names:
        rel = natives_relative(n) or posix(n)
        out[path_hash(rel)[0]] = rel
    return out


def read_entry(f, entry):
    f.seek(entry["offset"])
    raw = f.read(entry["stored"])
    if entry["encryption"]:
        raise CliError("entry is encrypted (type %d); use the external tools in `mhforge tools`" % entry["encryption"], FAIL)
    if entry["compression"] == "deflate":
        return zlib.decompress(raw, -15)
    if entry["compression"] == "zstd":
        try:
            from compression import zstd
        except ImportError:
            raise CliError("zstd entries need Python 3.14+ (compression.zstd)", FAIL)
        return zstd.decompress(raw)
    if entry["compression"] != "none":
        raise CliError("unknown compression in pak entry", FAIL)
    return raw


def write_pak(out_path, files):
    """Write a stored (uncompressed) version 4.0 pak. files: iterable of (in-pak path, source file path).

    Entry order is the order given; payloads follow the entry table back to back, in the same order.
    That is the layout of the mod paks the game is observed loading, reproduced byte for byte.
    """
    items = []
    seen = {}
    for name, src in files:
        rel = natives_relative(name)
        if rel is None:
            raise CliError("pak paths must sit under natives/: %s" % name, USAGE,
                           fix="example in-pak path: natives/STM/Art/Model/Character/ch03/001/001/2/x.mesh.241111606")
        lo, up = path_hash(rel)
        if lo in seen:
            raise CliError("two files hash to the same pak slot: %s and %s" % (seen[lo], rel), FAIL,
                           fix="paths differing only in letter case are the same file to the game")
        seen[lo] = rel
        items.append((rel, src, lo, up, os.path.getsize(src)))
    offset = HEADER.size + ENTRY.size * len(items)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(HEADER.pack(MAGIC, 4, 0, 0, len(items), 0))
        for rel, src, lo, up, size in items:
            f.write(ENTRY.pack(lo, up, offset, size, size, 0, 0))
            offset += size
        for rel, src, lo, up, size in items:
            with open(src, "rb") as s:
                while True:
                    block = s.read(1 << 20)
                    if not block:
                        break
                    f.write(block)
    os.replace(tmp, out_path)
    return [{"path": rel, "size": size} for rel, src, lo, up, size in items]


def collect_natives(folder):
    """(in-pak path, file path) for every file under a folder's natives/ tree, sorted by in-pak path."""
    base = None
    for cand in os.listdir(folder) if os.path.isdir(folder) else []:
        if cand.lower() == "natives" and os.path.isdir(os.path.join(folder, cand)):
            base = os.path.join(folder, cand)
    if base is None and os.path.basename(os.path.normpath(folder)).lower() == "natives":
        base = folder
    if base is None:
        return []
    out = []
    for d, dirs, names in os.walk(base):
        dirs.sort()
        for n in sorted(names):
            full = os.path.join(d, n)
            out.append(("natives/" + posix(os.path.relpath(full, base)), full))
    return sorted(out, key=lambda x: x[0].lower())
