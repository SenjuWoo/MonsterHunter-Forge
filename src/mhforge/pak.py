"""RE Engine PAK (KPKA) reader and stored-pak writer, plus the path hash.

Layout (little endian), measured on Monster Hunter Wilds mod paks and matching ree-pak-rs:
  header  16 bytes: "KPKA", major u8, minor u8, feature u16, file count u32, fingerprint u32
  entry   48 bytes: hash(lower) u32, hash(upper) u32, offset u64, stored size u64, real size u64,
                    attributes i64 (low nibble: 0 stored, 1 deflate, 2 zstd), checksum u64
  payloads at the absolute offsets the entries name.
The game's own paks add, by feature bit: 0x08 an encrypted entry table (128 byte key block after the table),
0x20 a chunk table (large entries stored as zstd blocks, addressed by block number), 0x04 nine extra bytes,
0x10 one extra u32, 0x40 a remap table. Read-only here: mod paks are always written plain. The table cipher and
the chunk layout follow ree-pak-rs (MIT); see THIRD-PARTY.md.
"""
import os
import struct
import zlib

from .core import CliError, ENV, FAIL, USAGE, posix

MAGIC = b"KPKA"
HEADER = struct.Struct("<4sBBHII")
ENTRY = struct.Struct("<IIQQQqQ")
F_ENCRYPTED_TOC = 0x08
F_EXTRA_DATA, F_EXTRA_U32, F_CHUNK_TABLE, F_REMAP = 0x04, 0x10, 0x20, 0x40
FEATURES = {0x04: "extra_data", 0x08: "encrypted_entry_table", 0x10: "extra_u32", 0x20: "chunk_table", 0x40: "entry_remap"}
A_CHUNKED = 1 << 24
_TABLE_MODULUS = int.from_bytes(bytes.fromhex(
    "7d0bf8c17c23fd3bd47516d23321d81071f97cd13493ba7726fcab2ceedad91c89e7297bdd8aae5039b6016d21895da5a13ea2c08c93"
    "133665ebe8df06176796062bac23ed8cb78b90adea71c440449d1c7bbac4b62dd6d24b62d626fc742007ece3599ae6afb9a8358be0e8"
    "d3cd4565b091c4951bf3231ec671cf3e352d6be300"), "little")
_TABLE_EXPONENT = 0x10001
_ENTRY_MODULUS = int.from_bytes(bytes.fromhex("13d79c8988914810d7aa78aef859df7d3c43a0d0bb3677b5f05c02af65d8770300"), "little")
_ENTRY_EXPONENT = int.from_bytes(bytes.fromhex("c0c2771f5b346a01c7d4d7852e422b3b163a171316ea833030df3ff42593200100"), "little")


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


def _table_key_stream(block):
    key = pow(int.from_bytes(block, "little"), _TABLE_EXPONENT, _TABLE_MODULUS).to_bytes(129, "little")
    # byte i is (i + key[i % 32] * key[i % 29]) mod 256, which repeats every lcm(256, 32 * 29) = 7424 bytes
    return bytes((i + key[i % 32] * key[i % 29]) & 0xFF for i in range(7424))


def _xor(data, stream):
    n = len(data)
    whole = (stream * (n // len(stream) + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(whole, "little")).to_bytes(n, "little")


def zstd_decompress(raw):
    """Python 3.14 has zstd built in; older versions use the zstandard package or the zstd program when present."""
    try:
        from compression import zstd
        return zstd.decompress(raw)
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompressobj().decompress(raw)
    except ImportError:
        pass
    import shutil
    import subprocess
    exe = shutil.which("zstd")
    if not exe:
        raise CliError("this file is zstd compressed and this Python has no zstd", ENV,
                       fix="use Python 3.14 or newer, or: python -m pip install zstandard")
    r = subprocess.run([exe, "-dc"], input=raw, capture_output=True)
    if r.returncode:
        raise CliError("zstd could not decompress a pak entry: %s" % r.stderr.decode("utf-8", "replace")[:200], FAIL)
    return r.stdout


def read_toc(path, decrypt=False):
    """Header facts and entries of a pak. An encrypted table is only decoded when asked (decrypt=True): it is
    large, and most callers only need to know that this is a game pak."""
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
                "fingerprint": fingerprint, "encrypted": bool(feature & F_ENCRYPTED_TOC), "entries": [], "chunks": None}
        if major != 4 or (info["encrypted"] and not decrypt):
            return info
        if feature & ~sum(FEATURES):
            raise CliError("pak uses a feature this forge does not know (0x%x): %s" % (feature, path), FAIL,
                           fix="the game's pak format changed: update the forge")
        raw = f.read(ENTRY.size * count)
        if len(raw) < ENTRY.size * count:
            raise CliError("pak entry table is cut short: %s" % path, FAIL)
        if feature & F_EXTRA_U32:
            f.read(4)
        if feature & F_EXTRA_DATA:
            f.read(9)
        if feature & F_REMAP:
            f.seek(16 * struct.unpack("<Q", f.read(8))[0], 1)
        if info["encrypted"]:
            raw = _xor(raw, _table_key_stream(f.read(128)))
        if feature & F_CHUNK_TABLE:
            block, n = struct.unpack("<II", f.read(8))
            table = f.read(8 * n)
            if not block or len(table) < 8 * n:
                raise CliError("pak chunk table is cut short: %s" % path, FAIL)
            info["chunks"] = {"block": block, "table": table}
        for lo, up, off, stored, real, attr, checksum in ENTRY.iter_unpack(raw):
            info["entries"].append({"lower": lo, "upper": up, "offset": off, "stored": stored, "size": real,
                                    "compression": {0: "none", 1: "deflate", 2: "zstd"}.get(attr & 0xF, "unknown"),
                                    "encryption": (attr >> 16) & 0xFF, "chunked": bool(attr & A_CHUNKED), "checksum": checksum})
    return info


def name_map(names):
    """lower hash -> path, for every candidate path given (list files, project files, mod archives)."""
    out = {}
    for n in names:
        rel = natives_relative(n) or posix(n)
        out[path_hash(rel)[0]] = rel
    return out


def _decrypt_entry(raw):
    size = struct.unpack_from("<Q", raw)[0]
    out = bytearray()
    for at in range(8, len(raw) - 127, 128):
        key = int.from_bytes(raw[at:at + 64], "little")
        value = int.from_bytes(raw[at + 64:at + 128], "little")
        out += (value // pow(key, _ENTRY_EXPONENT, _ENTRY_MODULUS) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    return bytes(out[:size])


def _read_chunked(f, entry, chunks):
    block, table = chunks["block"], chunks["table"]
    left, at, out = entry["size"] or entry["stored"], entry["offset"], []  # stored counts the compressed bytes
    while left > 0:
        if 8 * at + 8 > len(table):
            raise CliError("pak chunk %d is outside the chunk table" % at, FAIL)
        low, meta = struct.unpack_from("<II", table, 8 * at)
        f.seek((meta & 0x3FF) << 32 | low)
        raw = f.read(meta >> 10)
        raw = raw if len(raw) == block else zstd_decompress(raw)
        out.append(raw[:left])
        left -= len(raw)
        at += 1
    return b"".join(out)


def read_entry(f, entry, chunks=None):
    if entry.get("chunked"):
        if not chunks:
            raise CliError("this entry needs the pak's chunk table", FAIL)
        raw = _read_chunked(f, entry, chunks)
    else:
        f.seek(entry["offset"])
        raw = f.read(entry["stored"])
    if entry["encryption"]:
        raw = _decrypt_entry(raw)
    if entry["compression"] == "deflate":
        raw = zlib.decompress(raw, -15)
    elif entry["compression"] == "zstd":
        raw = zstd_decompress(raw)
    elif entry["compression"] != "none":
        raise CliError("unknown compression in pak entry", FAIL)
    # a stored texture's real size counts its mips unpacked (GDeflate inside the .tex), so only compressed entries compare
    if (entry["compression"] != "none" or entry.get("chunked")) and entry["size"] and len(raw) != entry["size"]:
        raise CliError("pak entry decoded to %d bytes, its table says %d" % (len(raw), entry["size"]), FAIL)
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
