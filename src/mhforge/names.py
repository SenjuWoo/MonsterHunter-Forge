"""From a name in the game to the files behind it: armor sets, weapons, monsters, characters and items.

Read from the game's own tables once per game update and kept in the file index. Nothing here is a hand-made list."""
import json
import re

from . import convert
from .core import CliError

WEAPONS = ("LongSword", "ShortSword", "TwinSword", "Tachi", "Hammer", "Whistle", "Lance", "Gunlance", "SlashAxe", "ChargeAxe", "Rod", "Bow",
           "HeavyBowgun", "LightBowgun")  # in the order of app.WeaponDef.TYPE, which also numbers the model folders it00 to it13
LABELS = ("great sword", "sword and shield", "dual blades", "long sword", "hammer", "hunting horn", "lance", "gunlance", "switch axe", "charge blade",
          "insect glaive", "bow", "heavy bowgun", "light bowgun")
_ROOT = "natives/stm/"
_VERSION = "3"


def _rows(gf, table):
    """The rows of a data table; an update that moved or changed it leaves its kind out instead of failing the rest."""
    path = gf.resolve(table)
    if not path:
        return []
    doc, _ = convert.decode(gf.read(path), path)
    return doc["data"][0].get("_Values") or []


def _short(path):
    p = path[len(_ROOT):] if path.lower().startswith(_ROOT) else path
    return re.sub(r"\.\d+$", "", p)


def _meshes(gf, prefix):
    q = "SELECT path FROM files WHERE kind = 'mesh' AND path >= ? AND path < ? ORDER BY path"
    return [_short(p) for (p,) in gf.db.execute(q, (_ROOT + prefix, _ROOT + prefix + "~"))]


def _prefab_meshes(gf, path, below=()):
    """Character meshes a prefab names, through one further prefab when asked."""
    out = []
    try:
        refs = gf.references(path, gf.read(path))
    except CliError:
        return out
    for r in refs:
        if ".mesh." in r and "/character/" in r:
            out.append(_short(r))
        elif below and ".pfb." in r and any(b in r for b in below):
            out += _prefab_meshes(gf, r)
    return list(dict.fromkeys(out))


def _armor(gf, prof):
    parts = {str(k): v for k, v in prof.get("armor_parts", {}).items()}
    for v in _rows(gf, "GameDesign/Common/Equip/ArmorSeriesData.user"):
        models = {}
        for body in ("Female", "Male"):
            found = {}
            for group in ("ch03", "ch02"):  # a few sets are drawn as a whole body in ch02 instead
                root = "art/model/character/%s/%03d/%03d/" % (group, v["_ModId"], v["_ModSub%sId" % body])
                for m in _meshes(gf, root) if not found else []:
                    d = re.match(r"(\d)/ch0\d_\d+_\d+\.mesh$", m[len(root):])
                    if d:
                        found[parts.get(d.group(1), d.group(1))] = m
            if found:
                models[body.lower()] = found
        yield "ch03_%03d" % v["_ModId"], v["_Name"], models


def _weapons(gf, prof):
    for i, w in enumerate(WEAPONS):
        for v in _rows(gf, "GameDesign/Common/Weapon/%s.user" % w):
            yield "%s %s" % (LABELS[i], v.get("_" + w, v.get("_GunLance", ""))), v["_Name"], _meshes(
                gf, "art/model/item/it%02d/%02d/%04d/" % (i, v["_ModelId"] // 10000, v["_ModelId"] % 10000))


def _monsters(gf, prof):
    for v in _rows(gf, "GameDesign/Common/Enemy/EnemyData.user"):
        eid = v["_enemyId"]
        path = gf.resolve("GameDesign/Enemy/_Prefab/Character/%s.pfb" % eid) if isinstance(eid, str) else None
        if path:
            yield eid, v["_EnemyName"], _prefab_meshes(gf, path)


def _characters(gf, prof):
    folders = {}
    for (p,) in gf.db.execute("SELECT path FROM files WHERE kind = 'user' AND path LIKE '%\\_visualsetting.user.%' ESCAPE '\\'"):
        folders.setdefault(p.rsplit("/", 1)[1][:13], []).append(p)
    for v in _rows(gf, "GameDesign/Dialogue/CommonData/NpcNameData.user"):
        looks = {}
        for p in sorted(folders.get(str(v["_NpcID"]).lower(), [])):
            m = re.search(r"npc\d+_\d+_\d+_(\d+)_visualsetting", p)
            found = _prefab_meshes(gf, p, ("/npc/_prefab/model/",))
            if found:
                looks[m.group(1) if m else "00"] = found
        yield v["_NpcID"], v["_Name"], looks


def _items(gf, prof):
    for v in _rows(gf, "GameDesign/Common/Item/ItemData.user"):
        yield v["_ItemId"], v["_RawName"], []


KINDS = {"armor": _armor, "weapon": _weapons, "monster": _monsters, "character": _characters, "item": _items}


def build(gf):
    if gf.meta.get("names") == _VERSION:
        return
    gf.texts()
    gf.db.executescript("DROP TABLE IF EXISTS names; CREATE TABLE names(kind TEXT, id TEXT, name TEXT, models TEXT);")
    failed = []
    for kind, fn in KINDS.items():
        try:
            rows = [(kind, str(i), gf.text(g) or "", json.dumps(m)) for i, g, m in fn(gf, gf.prof)]
        except (CliError, KeyError, TypeError, IndexError) as e:  # a table changed shape: the other kinds still answer
            failed.append("%s: %s" % (kind, getattr(e, "message", e)))
            continue
        gf.db.executemany("INSERT INTO names VALUES(?,?,?,?)", [r for r in rows if r[2] and "#Rejected#" not in r[2]])
    gf.db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)", [("names", _VERSION), ("names_failed", json.dumps(failed))])
    gf.db.commit()
    gf.meta.update(names=_VERSION, names_failed=json.dumps(failed))


def find(gf, words, kind=None, limit=10):
    """(count, rows): entries whose name, or id, holds every word."""
    build(gf)
    where, args = ["(name LIKE ? OR id LIKE ?)"] * len(words), [x for w in words for x in ["%" + w + "%"] * 2]
    if kind:
        where.append("kind = ?")
        args.append(kind)
    where = " AND ".join(where) or "1"
    total = gf.db.execute("SELECT COUNT(*) FROM names WHERE " + where, args).fetchone()[0]
    rows = gf.db.execute("SELECT kind, id, name, models FROM names WHERE " + where + " ORDER BY LENGTH(name), kind, id LIMIT ?", args + [limit])
    return total, [{"kind": k, "name": n, "id": i, **({"models": json.loads(m)} if m not in ("[]", "{}") else {})} for k, i, n, m in rows]
