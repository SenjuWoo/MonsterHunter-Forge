"""Game text files (.msg, version 23) to JSON and back. Layout follows REMSG_Converter (MIT); see THIRD-PARTY.md.

JSON form of an entry: "name", "guid", "text" {language: string}, and "attributes" when the file defines any. Line
breaks are "\\r\\n"; tags such as <COLOR ...> and <REF ...> are the game's own markup and stay as they are."""
import struct
import uuid

from .core import CliError, FAIL, USAGE
from .pak import murmur3_32

VERSION = 23
LANGUAGES = ("Japanese", "English", "French", "Italian", "German", "Spanish", "Russian", "Polish", "Dutch", "Portuguese", "PortugueseBr", "Korean",
             "TraditionalChinese", "SimplifiedChinese", "Finnish", "Swedish", "Danish", "Norwegian", "Czech", "Hungarian", "Slovak", "Arabic", "Turkish",
             "Bulgarian", "Greek", "Romanian", "Thai", "Ukrainian", "Vietnamese", "Indonesian", "Fiction", "Hindi", "LatinAmericanSpanish")
_KEY = bytes.fromhex("cfcefbf8ec0a336693a91d9350395f09")


def _decrypt(data):
    """Each byte is the stored one xor the stored one before it xor the key: three long numbers, one xor."""
    n = len(data)
    v = int.from_bytes(data, "little")
    return ((v ^ (v << 8) ^ int.from_bytes((_KEY * (n // 16 + 1))[:n], "little")) & ((1 << 8 * n) - 1)).to_bytes(n, "little")


def _encrypt(data):
    out, prev = bytearray(len(data)), 0
    for i, x in enumerate(data):
        prev = out[i] = x ^ prev ^ _KEY[i & 15]
    return bytes(out)


def _language(i):
    return LANGUAGES[i] if i < len(LANGUAGES) else "Language%d" % i


def _pad8(o):
    o += b"\0" * (-len(o) % 8)


def _decode(b):
    version, magic, _, n, n_attr, n_lang = struct.unpack_from("<I4sQ3I", b)
    if magic != b"GMSG" or version != VERSION:
        raise CliError("not a version %d message file" % VERSION, FAIL)
    o_data, o_zero, o_lang, o_attr, o_attr_name = struct.unpack_from("<5Q", b, 32)
    heads = struct.unpack_from("<%dQ" % n, b, 72)
    langs = struct.unpack_from("<%di" % n_lang, b, o_lang)
    types = struct.unpack_from("<%di" % n_attr, b, o_attr)
    names = struct.unpack_from("<%dQ" % n_attr, b, o_attr_name)
    pool = _decrypt(b[o_data:]).decode("utf-16-le", "surrogatepass")
    ends = {}

    def s(off):
        at = (off - o_data) // 2
        if not 0 <= at < len(pool):
            raise CliError("a text offset points outside the file", FAIL)
        if at not in ends:
            ends[at] = pool[at:pool.index("\0", at)]
        return ends[at]

    order = [x for x in pool.split("\0")[:-1]]
    doc = {"$format": "msg.%d" % version, "languages": list(langs), "attributes": [{"name": s(o), "type": t} for o, t in zip(names, types)], "entries": []}
    for at in heads:
        guid, sound, _, o_name, o_at = struct.unpack_from("<16sIIQQ", b, at)
        text = struct.unpack_from("<%dQ" % n_lang, b, at + 40)
        e = {"name": s(o_name), "guid": str(uuid.UUID(bytes_le=bytes(guid)))}
        if sound:
            e["sound"] = sound
        vals = []
        for k, t in enumerate(types):
            v = struct.unpack_from("<d" if t == 1 else "<q", b, o_at + 8 * k)[0]
            vals.append(v if t in (0, 1) else s(v))
        if vals:
            e["attributes"] = vals
        e["text"] = {}
        for k, off in enumerate(text):
            if langs[k] != -1 or s(off):
                e["text"][_language(k)] = s(off)
        doc["entries"].append(e)
    return doc, order


def entries(b, language="English"):
    """(guid, name, text in one language) of every entry: the quick way through many files."""
    version, magic, _, n, _, n_lang = struct.unpack_from("<I4sQ3I", b)
    k = LANGUAGES.index(language)
    if magic != b"GMSG" or version != VERSION or k >= n_lang:
        return
    o_data = struct.unpack_from("<Q", b, 32)[0]
    pool = _decrypt(b[o_data:]).decode("utf-16-le", "surrogatepass")
    for at in struct.unpack_from("<%dQ" % n, b, 72):
        name, text = ((struct.unpack_from("<Q", b, x)[0] - o_data) // 2 for x in (at + 24, at + 40 + 8 * k))
        yield str(uuid.UUID(bytes_le=bytes(b[at:at + 16]))), pool[name:pool.index("\0", name)], pool[text:pool.index("\0", text)]


def encode(doc, order=()):
    """`order` is the original file's string order: known strings keep it, new ones follow."""
    try:
        langs, attrs, entries = doc["languages"], doc.get("attributes", []), doc["entries"]
        names = [_language(i) for i in range(len(langs))]
        o = bytearray(struct.pack("<I4sQ3I", VERSION, b"GMSG", 16, len(entries), len(attrs), len(langs)))
        o += b"\0" * (4 + 40 + 8 * len(entries))
        o_zero = len(o)
        o += b"\0" * 8
        o_lang = len(o)
        o += struct.pack("<%di" % len(langs), *langs)
        _pad8(o)
        o_attr = len(o)
        o += struct.pack("<%di" % len(attrs), *(a["type"] for a in attrs))
        _pad8(o)
        o_attr_name, fix = len(o), []

        def ref(text):
            fix.append((len(o), text))
            o.extend(b"\0" * 8)

        for a in attrs:
            ref(a["name"])
        spots = []
        for i, e in enumerate(entries):
            unknown = [k for k in e["text"] if k not in names]
            if unknown:
                raise CliError("%s: unknown language %s" % (e["name"], unknown[0]), USAGE, fix="languages: " + ", ".join(names))
            struct.pack_into("<Q", o, 72 + 8 * i, len(o))
            o += struct.pack("<16sII", uuid.UUID(e["guid"]).bytes_le if e.get("guid") else uuid.uuid4().bytes_le, e.get("sound", 0),
                             murmur3_32(e["name"].encode("utf-16-le")))
            ref(e["name"])
            spots.append(len(o))
            o += b"\0" * 8
            for k in names:
                ref(e["text"].get(k, ""))
        for at, e in zip(spots, entries):
            struct.pack_into("<Q", o, at, len(o))
            vals = e.get("attributes") or [0 if a["type"] in (0, 1) else "" for a in attrs]
            for a, v in zip(attrs, vals, strict=True):
                if a["type"] in (0, 1):
                    o += struct.pack("<d" if a["type"] else "<q", v)
                else:
                    ref(v)
    except (KeyError, TypeError, ValueError, struct.error) as e:
        raise CliError("not a usable message document: %s" % e, USAGE, fix="edit the JSON that mhforge decode wrote")
    used = {t for _, t in fix} | ({""} if fix else set())  # the empty text is always there
    where, pool, at = {}, [], 0
    for t in [x for x in order if x in used] + sorted(used - set(order)):
        if t not in where:
            where[t] = at
            pool.append(t + "\0")
            at += len(t.encode("utf-16-le", "surrogatepass")) + 2
    o_data = len(o)
    for p, t in fix:
        struct.pack_into("<Q", o, p, o_data + where[t])
    struct.pack_into("<5Q", o, 32, o_data, o_zero, o_lang, o_attr, o_attr_name)
    return bytes(o + _encrypt("".join(pool).encode("utf-16-le", "surrogatepass")))


def decode(blob):
    doc, order = _decode(blob)
    return doc, encode(doc, order) == bytes(blob), order
