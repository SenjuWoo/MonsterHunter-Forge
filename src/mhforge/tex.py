"""Textures: .tex to .dds / .png and back (version 241106027).

A .tex is a header, one 16-byte record per mip (offset, pitch, size, all unpacked), one 8-byte record per mip (stored
size, offset) and the mips themselves, each GDeflate packed or plain. The game's own files use both, so a texture can
always be written plain; packing (smaller files) and unpacking use the GDeflate library that ships inside RE Mesh
Editor. Images other than .dds go through texconv. Layout follows REasy (MIT); see THIRD-PARTY.md."""
import ctypes
import os
import struct
import subprocess
import tempfile

from . import toolbox
from .core import CliError, FAIL, USAGE
from .formats import DXGI

VERSION = 241106027
HEAD = struct.Struct("<4sIHHHHIiII8s")
BLOCK = {**{f: 8 for f in (70, 71, 72, 79, 80, 81)}, **{f: 16 for f in (73, 74, 75, 76, 77, 78, 82, 83, 84, 94, 95, 96, 97, 98, 99)}}
PIXEL = {2: 16, 6: 12, 10: 8, 11: 8, 13: 8, 16: 8, 24: 4, 26: 4, 28: 4, 29: 4, 31: 4, 34: 4, 35: 4, 41: 4, 49: 2, 54: 2, 56: 2, 61: 1, 67: 4, 87: 4, 91: 4}
NAMES = {**DXGI, 2: "R32G32B32A32_FLOAT", 10: "R16G16B16A16_FLOAT", 24: "R10G10B10A2_UNORM", 26: "R11G11B10_FLOAT", 34: "R16G16_FLOAT", 41: "R32_FLOAT",
         49: "R8G8_UNORM", 54: "R16_FLOAT", 56: "R16_UNORM", 61: "R8_UNORM", 74: "BC2_UNORM", 75: "BC2_UNORM_SRGB", 81: "BC4_SNORM", 84: "BC5_SNORM",
         96: "BC6H_SF16", 87: "B8G8R8A8_UNORM", 91: "B8G8R8A8_UNORM_SRGB"}
IDS = {v: k for k, v in NAMES.items()}
IMAGES = (".png", ".tga", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".hdr", ".dds")


def format_id(name):
    if str(name).isdigit():
        return int(name)
    n = str(name).upper()
    if n not in IDS:
        raise CliError("unknown texture format %s" % name, USAGE, fix="one of: " + ", ".join(sorted(v for k, v in NAMES.items() if k in BLOCK)))
    return IDS[n]


def _natural(fmt, w, h):
    """(bytes per row, rows) of a mip without padding."""
    if fmt in BLOCK:
        return (w + 3) // 4 * BLOCK[fmt], (h + 3) // 4
    if fmt not in PIXEL:
        raise CliError("texture format %d is not supported" % fmt, FAIL)
    return w * PIXEL[fmt], h


def _pitch(fmt, row):
    step = 256 if fmt in BLOCK or PIXEL[fmt] != 4 else 32
    return (row + step - 1) // step * step


class _GDeflate:
    def __init__(self):
        root = toolbox.need("re-mesh-editor", "packed texture data")
        name = "GDeflateWrapper.dll" if os.name == "nt" else "libGDeflateWrapper.so"
        try:
            self.lib = ctypes.CDLL(os.path.join(root, "modules", "gdeflate", name))
        except OSError as e:
            raise CliError("RE Mesh Editor's GDeflate library does not load: %s" % e, FAIL, fix="mhforge tools --install re-mesh-editor --force")
        u64, p = ctypes.c_uint64, ctypes.c_void_p
        for fn, args, res in (("gdeflate_get_uncompressed_size", [p, u64, ctypes.POINTER(u64)], ctypes.c_bool),
                              ("gdeflate_get_compress_bound", [u64], u64),
                              ("gdeflate_decompress", [p, u64, p, u64, ctypes.c_uint32], ctypes.c_bool),
                              ("gdeflate_compress", [p, ctypes.POINTER(u64), p, u64, ctypes.c_uint32, ctypes.c_uint32], ctypes.c_bool)):
            f = getattr(self.lib, fn)
            f.argtypes, f.restype = args, res

    def unpack(self, raw):
        size = ctypes.c_uint64()
        if not self.lib.gdeflate_get_uncompressed_size(raw, len(raw), ctypes.byref(size)) or size.value > 1 << 30:
            raise CliError("a mip's packed data is damaged", FAIL)
        out = ctypes.create_string_buffer(size.value)
        if not self.lib.gdeflate_decompress(out, size.value, raw, len(raw), 1):
            raise CliError("a mip's packed data is damaged", FAIL)
        return out.raw

    def pack(self, raw):
        size = ctypes.c_uint64(self.lib.gdeflate_get_compress_bound(len(raw)))
        out = ctypes.create_string_buffer(size.value)
        if not self.lib.gdeflate_compress(out, ctypes.byref(size), raw, len(raw), 12, 0):
            return raw
        return out.raw[:size.value]


_gdeflate = None


def _codec():
    global _gdeflate
    _gdeflate = _gdeflate or _GDeflate()
    return _gdeflate


def info(b):
    if len(b) < HEAD.size or b[:4] != b"TEX\0":
        raise CliError("not a .tex file", FAIL)
    _, version, w, h, depth, packed, fmt, _, cube, flags, _ = HEAD.unpack_from(b)
    if version != VERSION:
        raise CliError("texture version %d is not supported (Wilds uses %d)" % (version, VERSION), FAIL)
    return {"width": w, "height": h, "depth": depth, "images": packed & 0xFFF, "mips": packed >> 12, "format": fmt,
            "format_name": NAMES.get(fmt, "DXGI_%d" % fmt), "cube": bool(cube), "flags": flags}


def mips(b):
    """(info, [bytes of each mip without row padding]), image by image."""
    t = info(b)
    n, out = t["images"] * t["mips"], []
    table = HEAD.size + 16 * n
    payload = table + 8 * n
    for i in range(n):
        level = i % t["mips"]
        w, h, d = (max(1, t[k] >> level) for k in ("width", "height", "depth"))
        row, rows = _natural(t["format"], w, h)
        _, pitch, size = struct.unpack_from("<qii", b, HEAD.size + 16 * i)
        stored, off = struct.unpack_from("<ii", b, table + 8 * i)
        raw = bytes(b[payload + off:payload + off + stored])
        if stored != size * d or raw[:2] == b"\x04\xfb" and len(raw) < size * d:
            raw = _codec().unpack(raw)
        if len(raw) < pitch * rows * d:
            raise CliError("mip %d holds %d bytes, %d expected" % (i, len(raw), pitch * rows * d), FAIL)
        out.append(raw[:row * rows * d] if pitch == row else b"".join(raw[k * pitch:k * pitch + row] for k in range(rows * d)))
    return t, out


def to_dds(b):
    t, data = mips(b)
    row, rows = _natural(t["format"], t["width"], t["height"])
    block = t["format"] in BLOCK
    flags = 0x1007 | (0x80000 if block else 0x8) | (0x20000 if t["mips"] > 1 else 0) | (0x800000 if t["depth"] > 1 else 0)
    caps = 0x1000 | (0x400008 if t["mips"] > 1 or t["cube"] else 0)
    images = t["images"] // 6 if t["cube"] else t["images"]
    head = struct.pack("<4s7I44x", b"DDS ", 124, flags, t["height"], t["width"], row * rows if block else row, t["depth"] if t["depth"] > 1 else 0, t["mips"])
    head += struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<5I", caps, 0xFE00 if t["cube"] else 0x200000 if t["depth"] > 1 else 0, 0, 0, 0)
    head += struct.pack("<5I", t["format"], 4 if t["depth"] > 1 else 3, 4 if t["cube"] else 0, images, 0)
    return head + b"".join(data)


def from_dds(b, flags=0, pack=None):
    """A .tex from a .dds that has a DX10 header. pack: True, False, or None to pack when the library is there."""
    if b[:4] != b"DDS " or b[84:88] != b"DX10":
        raise CliError("the .dds has no DX10 header", FAIL)
    h, w = struct.unpack_from("<II", b, 12)
    depth, count = struct.unpack_from("<II", b, 24)
    fmt, _, misc, images, _ = struct.unpack_from("<5I", b, 128)
    depth, count, cube = max(1, depth), max(1, count), bool(misc & 4)
    images = max(1, images) * (6 if cube else 1)
    if count > 15:
        raise CliError("%d mips; a .tex holds up to 15" % count, USAGE)
    codec = None
    if pack is not False:
        try:
            codec = _codec()
        except CliError:
            if pack:
                raise
    at, unpacked, records, stored, payload = 148, HEAD.size + 16 * images * count, [], [], bytearray()
    for i in range(images * count):
        level = i % count
        mw, mh, md = (max(1, x >> level) for x in (w, h, depth))
        row, rows = _natural(fmt, mw, mh)
        pitch = _pitch(fmt, row)
        raw = b[at:at + row * rows * md]
        if len(raw) != row * rows * md:
            raise CliError("the .dds ends early", FAIL)
        at += len(raw)
        if pitch != row:
            fill = b"\0" * (pitch - row)
            raw = b"".join(raw[k * row:(k + 1) * row] + fill for k in range(rows * md))
        small = codec.pack(bytes(raw)) if codec and mw * mh >= 64 else raw
        small = small if len(small) < len(raw) else raw
        records.append(struct.pack("<qii", unpacked, pitch, pitch * rows))
        stored.append(struct.pack("<ii", len(small), len(payload)))
        unpacked += len(raw)
        payload += small
    head = HEAD.pack(b"TEX\0", VERSION, w, h, depth, images | count << 12, fmt, -1, 4 if cube else 0, flags, b"\0" * 8)
    return head + b"".join(records) + b"".join(stored) + bytes(payload)


def _texconv(src, out_dir, args):
    exe = toolbox.need("texconv", "converting images")
    r = subprocess.run([exe, "-nologo", "-y", *args, "-o", out_dir, "--", src], capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise CliError("texconv failed on %s: %s" % (os.path.basename(src), (r.stdout + r.stderr).strip()[-300:]), FAIL)


def to_image(b, dest):
    """Write a .tex as .dds, or its first image as .png / .tga."""
    dds = to_dds(b)
    ext = os.path.splitext(dest)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    if ext == ".dds":
        with open(dest, "wb") as f:
            f.write(dds)
        return
    if ext not in (".png", ".tga"):
        raise CliError("a texture decodes to .dds, .png or .tga, not %s" % ext, USAGE)
    srgb = info(b)["format_name"].endswith("SRGB")
    with tempfile.TemporaryDirectory(prefix="mhforge-") as tmp:
        src = os.path.join(tmp, "in.dds")
        with open(src, "wb") as f:
            f.write(dds)
        _texconv(src, tmp, ["-ft", ext[1:], "-m", "1", "-f", "R8G8B8A8_UNORM_SRGB" if srgb else "R8G8B8A8_UNORM"])
        os.replace(os.path.join(tmp, "in" + ext), dest) if os.path.splitdrive(tmp)[0] == os.path.splitdrive(os.path.abspath(dest))[0] else _copy(os.path.join(tmp, "in" + ext), dest)


def _copy(a, b):
    import shutil
    shutil.copyfile(a, b)


def from_image(path, fmt=None, mip_count=0, pack=None, flags=0):
    """A .tex from an image. fmt: DXGI id; needed unless the source is a .dds that already has the wanted one."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in IMAGES:
        raise CliError("cannot read %s images" % (ext or "extensionless"), USAGE, fix="one of: " + ", ".join(IMAGES))
    if not os.path.isfile(path):
        raise CliError("image not found: %s" % path, USAGE)
    if ext == ".dds":
        with open(path, "rb") as f:
            b = f.read()
        if b[84:88] == b"DX10" and (fmt is None or struct.unpack_from("<I", b, 128)[0] == fmt) and not mip_count:
            return from_dds(b, flags, pack)
    if fmt is None:
        raise CliError("which texture format?", USAGE, fix="--format BC7_UNORM_SRGB (colour), BC7_UNORM (normals, masks), or --like <the game's texture>")
    name = NAMES.get(fmt)
    if name is None:
        raise CliError("texture format %d cannot be written" % fmt, FAIL)
    with tempfile.TemporaryDirectory(prefix="mhforge-") as tmp:
        # colour values go through unchanged: no gamma curve between the image and the block-compressed copy
        colour = ["-srgb"] if name.endswith("SRGB") else ["--ignore-srgb"] if ext == ".png" else []
        _texconv(os.path.abspath(path), tmp, ["-ft", "dds", "-dx10", "-m", str(mip_count), "-sepalpha", "-f", name, *colour])
        with open(os.path.join(tmp, os.path.splitext(os.path.basename(path))[0] + ".dds"), "rb") as f:
            return from_dds(f.read(), flags, pack)
