"""Offline tests of the file formats, the game index, the data commands, the live link and the tool installer.

A tiny made-up game (one pak, a path list, a type list) stands in for the real one; every byte is synthetic."""
import json
import os
import struct
import threading
import time
import unittest
import zipfile
from unittest import mock

from mhforge import content, convert, deploy, gamepak, live, mdf, mesh, msg, pak, project, rsz, tdb, tex, toolbox
from mhforge import game as gamemod
from mhforge.core import CliError
from test_forge import Base, run

GUID = "11111111-2222-3333-4444-555555555555"


def field(name, kind, size, align=None, array=False, original=""):
    return {"name": name, "type": kind, "size": size, "align": align or size, "array": array, "native": False, "original_type": original}


# two classes are enough for every field shape the tests touch
TYPES = {
    "metadata": {},
    "0000000a": {"name": "app.Table", "crc": "11", "parent": "", "fields": [field("_Values", "Object", 4, 4, True, "app.Table.Row")]},
    "0000000b": {"name": "app.Table.Row", "crc": "12", "parent": "", "fields": [
        field("_Id", "S32", 4, original="app.Kind"), field("_Price", "S32", 4), field("_Rate", "F32", 4), field("_On", "Bool", 1),
        field("_Name", "Guid", 16, 8), field("_Pos", "Vec3", 16, 16), field("_Label", "String", 4, 4), field("_Icon", "Resource", 4, 4),
        field("_Levels", "U8", 1, 1, True)]},
}
ENUMS = {"Enums": {"app.Kind": {"BackingType": "System.Int32", "Items": [{"name": n, "value": i} for i, n in enumerate(("NONE", "POTION", "BOMB"))]}}}


def row(i, **kw):
    return {"$type": "app.Table.Row", "_Id": "POTION" if i == 1 else "BOMB", "_Price": 10 * i, "_Rate": 0.1, "_On": bool(i % 2), "_Name": GUID,
            "_Pos": [1.0, 2.5, -3.0], "_Label": "row %d" % i, "_Icon": "Art/icon_%d.tex" % i, "_Levels": [1, 2, 3], **kw}


def table(n=3):
    return {"$format": "user.3", "data": [{"$type": "app.Table", "_Values": [row(i) for i in range(1, n + 1)]}]}


def material(texture="Art/skin.tex"):
    return {"$format": "mdf2.45", "options": 1, "materials": [{
        "name": "body", "shader": "MasterMaterial/Base.mmtr", "flags": {"NoRayTracing": True}, "shading_type": 0,
        "textures": {"BaseMap": texture, "NormalMap": "Art/normal.tex"}, "params": {"Roughness": 0.5, "Tint": [1.0, 0.5, 0.25, 1.0]}, "param_bytes": 32}]}


def message(text="Potion"):
    return {"$format": "msg.23", "languages": [0, 1], "attributes": [], "entries": [
        {"name": "Item_1", "guid": GUID, "text": {"Japanese": "\u85ac", "English": text}}, {"name": "Item_2", "guid": GUID.replace("1", "2"), "text": {"Japanese": "", "English": ""}}]}


def dds(w=8, h=8, count=4, fmt=28):
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x1007, h, w, 4 * w, 0, count) + struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<5I", 0x1000, 0, 0, 0, 0) + struct.pack("<5I", fmt, 3, 0, 1, 0)
    return head + b"".join(bytes(range(k, k + 4)) * (max(1, w >> k) * max(1, h >> k)) for k in range(count))


class GameBase(Base):
    """A game folder with one pak, plus the path, type and enum lists."""

    def setUp(self):
        super().setUp()
        for name, value, env in (("types.json", TYPES, "MHFORGE_RSZ_TYPES"), ("enums.json", ENUMS, "MHFORGE_IL2CPP_CACHE")):
            p = self.path(name)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(value, f)
            os.environ[env] = p
        convert._types = None
        self.addCleanup(setattr, convert, "_types", None)
        self.types = rsz.Types(self.path("types.json"), self.path("enums.json"))
        self.game = self.path("game")
        os.makedirs(os.path.join(self.game, "reframework", "autorun"))
        open(os.path.join(self.game, "MonsterHunterWilds.exe"), "wb").close()
        self.files = {
            "natives/STM/GameDesign/Item/ItemData.user.3": rsz.encode(table(), self.types),
            "natives/STM/GameDesign/Text/Item.msg.23": msg.encode(message()),
            "natives/STM/Art/Body.mdf2.45": mdf.encode(material()),
            "natives/STM/Art/skin.tex.241106027": tex.from_dds(dds(), pack=False),
            "natives/STM/Art/normal.tex.241106027": tex.from_dds(dds(), pack=False),
        }
        src, items = self.path("src"), []
        for name, blob in self.files.items():
            p = os.path.join(src, *name.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(blob)
            items.append((name, p))
        pak.write_pak(os.path.join(self.game, "re_chunk_000.pak"), items)
        with open(self.path("paths.list"), "w", encoding="utf-8") as f:
            f.write("\n".join(self.files) + "\nnatives/STM/not/there.tex.1\n")
        os.environ["MHFORGE_PATH_LIST"] = self.path("paths.list")
        os.environ["MHFORGE_GAME_DIR"] = self.game
        for k in ("MHFORGE_PATH_LIST", "MHFORGE_RSZ_TYPES", "MHFORGE_IL2CPP_CACHE", "MHFORGE_GAME_DIR"):
            self.addCleanup(os.environ.pop, k, None)
        self.prof = gamemod.profile("wilds")

    def project(self, preset="generic", *extra):
        code, r = run("new", "Trip", "--preset", preset, "--dir", self.path("trip"), "--no-git", *extra)
        self.assertEqual(code, 0, r)
        return self.path("trip")


class Formats(GameBase):
    def test_data_file_survives_the_round_trip_and_reads_as_names(self):
        blob = self.files["natives/STM/GameDesign/Item/ItemData.user.3"]
        doc, exact = rsz.decode(blob, self.types)
        self.assertTrue(exact)
        first = doc["data"][0]["_Values"][0]
        self.assertEqual((first["_Id"], first["_Rate"], first["_Label"], first["_Name"], first["_Levels"]), ("POTION", 0.1, "row 1", GUID, [1, 2, 3]))
        self.assertNotIn("resources", doc["tables"])  # the list follows from the objects
        self.assertEqual(rsz.encode(json.loads(json.dumps(doc)), self.types), blob)

    def test_a_new_resource_reaches_the_file_list(self):
        doc = table(1)
        doc["data"][0]["_Values"][0]["_Icon"] = "Art/new_icon.tex"
        blob = rsz.encode(doc, self.types)
        self.assertEqual(blob.count("Art/new_icon.tex".encode("utf-16-le")), 2)  # once for loading, once in the object
        self.assertEqual(rsz.decode(blob, self.types)[0]["data"], rsz.decode(rsz.encode(doc, self.types), self.types)[0]["data"])

    def test_bad_values_are_named(self):
        for change, word in (({"_Id": "NOPE"}, "_Id"), ({"_Price": "ten"}, "_Price"), ({"_Pos": [1]}, "_Pos")):
            doc = table(1)
            doc["data"][0]["_Values"][0].update(change)
            with self.assertRaises(CliError) as c:
                rsz.encode(doc, self.types)
            self.assertIn(word, c.exception.message)

    def test_unknown_class_is_an_error_not_a_guess(self):
        blob = bytearray(self.files["natives/STM/GameDesign/Item/ItemData.user.3"])
        at = blob.index(struct.pack("<II", 0x0b, 0x12))
        blob[at:at + 4] = struct.pack("<I", 0x0c)
        with self.assertRaises(CliError):
            rsz.decode(bytes(blob), self.types)

    def test_material_round_trip(self):
        doc, exact = mdf.decode(mdf.encode(material()))
        self.assertTrue(exact)
        self.assertEqual(doc["materials"][0]["params"], {"Roughness": 0.5, "Tint": [1.0, 0.5, 0.25, 1.0]})
        self.assertEqual(doc["materials"][0]["flags"], {"NoRayTracing": True})

    def test_message_round_trip_and_quick_reader(self):
        blob = msg.encode(message())
        doc, exact, _ = msg.decode(blob)
        self.assertTrue(exact)
        self.assertEqual(doc["entries"][0]["text"], {"Japanese": "\u85ac", "English": "Potion"})
        self.assertEqual(list(msg.entries(blob))[0], (GUID, "Item_1", "Potion"))

    def test_texture_round_trip_keeps_pixels_and_pads_rows(self):
        src = dds()
        blob = tex.from_dds(src, pack=False)
        self.assertEqual(tex.info(blob)["mips"], 4)
        self.assertEqual(struct.unpack_from("<qii", blob, 40)[1], 32)  # a 32-bit row is stored on 32 bytes, a block row on 256
        bc7 = dds(fmt=98)[:148] + bytes(range(64)) + b"\1" * 16 + b"\2" * 16 + b"\3" * 16
        self.assertEqual(struct.unpack_from("<qii", tex.from_dds(bc7, pack=False), 40)[1], 256)
        self.assertEqual(tex.to_dds(tex.from_dds(bc7, pack=False))[148:], bc7[148:])
        self.assertEqual(tex.to_dds(blob)[148:], src[148:])
        with self.assertRaises(CliError):
            tex.from_dds(src[:-1], pack=False)

    def test_encrypted_pak_table_reads_only_when_asked(self):
        plain = open(os.path.join(self.game, "re_chunk_000.pak"), "rb").read()
        n = len(self.files)
        table_bytes, body = plain[16:16 + 48 * n], plain[16 + 48 * n:]
        block = b"\x03" * 100 + b"\0" * 28
        shifted = b"".join(pak.ENTRY.pack(*(v + 128 if k == 2 else v for k, v in enumerate(e))) for e in pak.ENTRY.iter_unpack(table_bytes))
        p = self.path("enc.pak")
        with open(p, "wb") as f:
            f.write(pak.HEADER.pack(b"KPKA", 4, 1, pak.F_ENCRYPTED_TOC, n, 0) + pak._xor(shifted, pak._table_key_stream(block)) + block + body)
        self.assertEqual(pak.read_toc(p)["entries"], [])
        toc = pak.read_toc(p, decrypt=True)
        with open(p, "rb") as f:
            got = {pak.read_entry(f, e, toc["chunks"]) for e in toc["entries"]}
        self.assertEqual(got, set(self.files.values()))

    def test_chunked_and_deflated_entries(self):
        import io
        import zlib
        data = os.urandom(70)
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        small = c.compress(data) + c.flush()
        e = {"offset": 0, "stored": len(small), "size": 70, "compression": "deflate", "encryption": 0, "chunked": False}
        self.assertEqual(pak.read_entry(io.BytesIO(small), e), data)
        with self.assertRaises(CliError):
            pak.read_entry(io.BytesIO(small), {**e, "size": 71})
        chunks = {"block": 32, "table": b"".join(struct.pack("<II", 32 * k, 32 << 10) for k in range(2)) + struct.pack("<II", 64, 32 << 10)}
        e = {"offset": 0, "stored": 70, "size": 70, "compression": "none", "encryption": 0, "chunked": True}
        self.assertEqual(pak.read_entry(io.BytesIO(data + b"\0" * 26), e, chunks), data)


class DataCommands(GameBase):
    def test_find_extract_and_references(self):
        code, r = run("game", "find", "art", "--kind", "tex")
        self.assertEqual((code, r["count"]), (0, 2))
        code, r = run("game", "extract", "Art/Body.mdf2", "--refs", "1", "--out", self.path("got"))
        self.assertEqual(code, 0, r)
        for name in ("Body.mdf2.45", "skin.tex.241106027", "normal.tex.241106027"):
            with open(os.path.join(self.path("got"), "natives", "STM", "art", name.lower()), "rb") as f:
                self.assertEqual(f.read(), self.files["natives/STM/Art/" + name])
        code, r = run("game", "extract", "nothing_like_this", "--out", self.path("got"))
        self.assertNotEqual(code, 0)

    def test_index_follows_the_paks(self):
        with gamepak.GameFiles(self.prof, self.game) as gf:
            self.assertTrue(gf.rebuilt)
            self.assertEqual(gf.info()["unnamed"], 0)
        with gamepak.GameFiles(self.prof, self.game) as gf:
            self.assertFalse(gf.rebuilt)
        patch = {"natives/STM/GameDesign/Text/Item.msg.23": msg.encode(message("Mega Potion"))}
        p = self.path("patch.msg")
        with open(p, "wb") as f:
            f.write(list(patch.values())[0])
        pak.write_pak(os.path.join(self.game, "re_chunk_000.pak.patch_001.pak"), [(list(patch)[0], p)])
        code, r = run("text", "Mega")  # the patch wins over the base pak
        self.assertEqual((code, r["texts"][0]["guid"]), (0, GUID))

    def test_the_newest_pak_decides_which_version_is_current(self):
        def add(name, files):
            items = []
            for i, (path, blob) in enumerate(files):
                p = self.path("%s_%d.bin" % (name, i))
                with open(p, "wb") as f:
                    f.write(blob)
                items.append((path, p))
            pak.write_pak(os.path.join(self.game, name), items)
        chain, shader = "natives/STM/Art/Body.chain2.", "natives/STM/Art/Base.mmtr."
        add("re_chunk_000.pak.patch_001.pak", [(chain + "13", b"old"), (shader + "250", b"tried")])
        add("re_chunk_000.pak.patch_002.pak", [(chain + "14", b"new"), (shader + "240", b"went back")])
        with open(self.path("paths.list"), "a", encoding="utf-8") as f:
            f.write("".join(p + "\n" for p in (chain + "13", chain + "14", shader + "250", shader + "240")))
        with gamepak.GameFiles(self.prof, self.game) as gf:
            self.assertEqual(gf.read(gf.resolve("Art/Body.chain2")), b"new")
            self.assertEqual(gf.read(gf.resolve("Art/Base.mmtr")), b"went back")
            self.assertEqual(gf.read(gf.resolve(chain + "13")), b"old")  # by its exact name the old one is still there
            self.assertEqual([r["path"][-9:] for r in gf.find(["art"], "chain2")[1]], ["chain2.14"])
            self.assertEqual((gf.suffixes()["chain2"], gf.suffixes()["mmtr"]), (14, 240))
        prof = {**self.prof, "suffix": {**self.prof["suffix"], "chain2": 13}}
        with mock.patch("mhforge.game.profile", return_value=prof):
            r = run("doctor")[1]["groups"]["game_files"]
        self.assertEqual((r["ok"], r["drift"]), (False, {"chain2": {"forge_profile": 13, "game_uses": 14}}))

    def test_query_with_text_and_operators(self):
        code, r = run("query", "GameDesign/Item/ItemData.user", "--where", "_Price>=20", "--fields", "_Price,_Name", "--text")
        self.assertEqual((code, r["count"]), (0, 2))
        self.assertEqual(r["matches"][0]["values"], {"_Price": 20, "_Name": {"guid": GUID, "text": "Potion"}})
        self.assertEqual(run("query", "GameDesign/Item/ItemData.user", "--where", "_Label~ROW 3")[1]["count"], 1)
        self.assertEqual(run("query", "GameDesign/Item/ItemData.user", "--where", "_Price=999")[0], 1)
        self.assertEqual(run("query", "GameDesign/Item/ItemData.user", "--where", "nonsense")[0], 2)

    def test_edit_writes_into_the_project_and_builds_on_its_own_copy(self):
        p = self.project()
        src = "GameDesign/Item/ItemData.user"
        code, r = run("edit", src, "--where", "_Id=POTION", "--set", "_Price*=3", "--project", p, "--dry-run")
        self.assertEqual((code, r["written"], r["changes"][0]["set"]), (0, False, {"_Price": [10, 30]}))
        code, r = run("edit", src, "--where", "_Id=POTION", "--set", "_Price=77", "--project", p)
        self.assertEqual(code, 0, r)
        code, r = run("edit", src, "--where", "_Price=77", "--set", "_Price=78", "--set", "_Label=copy", "--clone", "--project", p)
        self.assertEqual((code, r["from"]), (0, "project"), r)
        code, r = run("edit", src, "--where", "_Label=row 2", "--remove", "--project", p)
        self.assertEqual(code, 0, r)
        with open(r["written"], "rb") as f:
            rows = rsz.decode(f.read(), self.types)[0]["data"][0]["_Values"]
        self.assertEqual([(x["_Price"], x["_Label"]) for x in rows], [(77, "row 1"), (30, "row 3"), (78, "copy")])
        code, r = run("edit", src, "--where", "_Id=POTION", "--set", "_Prize=1", "--project", p)
        self.assertNotEqual(code, 0)
        self.assertEqual(run("edit", src, "--where", "_Id=POTION", "--set", "_Price=1")[0], 2)  # nowhere to write
        self.assertIn("_Prize", r["error"])
        self.assertIn("_Price", r["fix"])

    def test_edit_text_and_material(self):
        p = self.project()
        code, r = run("edit", "GameDesign/Text/Item.msg", "--where", "guid=" + GUID, "--set", "text.English=Forge Potion", "--project", p)
        self.assertEqual(code, 0, r)
        with open(r["written"], "rb") as f:
            self.assertEqual(msg.decode(f.read())[0]["entries"][0]["text"]["English"], "Forge Potion")
        for text in ("2024", "null", "1.10"):  # a text may look like a number
            r = run("edit", "GameDesign/Text/Item.msg", "--where", "guid=" + GUID, "--set", "text.English=" + text, "--project", p)[1]
            with open(r["written"], "rb") as f:
                self.assertEqual(msg.decode(f.read())[0]["entries"][0]["text"]["English"], text)
        code, r = run("edit", "Art/Body.mdf2", "--where", "name=body", "--set", "params.Roughness=0.25", "--set", "params.Tint*=0.5", "--project", p)
        self.assertEqual((code, r["changes"][0]["set"]["params.Tint"][1]), (0, [0.5, 0.25, 0.125, 0.5]), r)

    def test_decode_edit_encode(self):
        out = self.path("work")
        code, r = run("decode", "GameDesign/Item/ItemData.user", "--out", out)
        self.assertEqual((code, r["exact"]), (0, True), r)
        with open(r["out"], encoding="utf-8") as f:
            doc = json.load(f)
        doc["data"][0]["_Values"][1]["_On"] = True
        with open(r["out"], "w", encoding="utf-8") as f:
            json.dump(doc, f)
        code, r = run("encode", r["out"], "--project", self.project())
        self.assertEqual(code, 0, r)
        self.assertTrue(r["out"].lower().replace("\\", "/").endswith("natives/stm/gamedesign/item/itemdata.user.3"))
        doc["$exact"] = False
        with open(self.path("bad.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        self.assertEqual(run("encode", self.path("bad.json"), "--out", out)[0], 1)

    def test_types_lists_fields_enums_and_methods(self):
        code, r = run("types", "app.Table.Row", "--filter", "price")
        self.assertEqual((code, [f["name"] for f in r["fields"]]), (0, ["_Price"]))
        self.assertIn("methods_note", r)
        self.assertEqual(run("types", "app.Kind")[1]["enum"][1], {"name": "POTION", "value": 1})
        self.assertEqual(run("types", "app.Nope")[0], 2)
        p = self.path("m.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("#app.Table\tsingleton\nstatic System.Int32 countRows(System.Int32 min)\nSystem.Void clear()\n#app.Other\nSystem.Void countAll()\n")
        self.assertEqual(tdb.build([p], "wilds", 5)["methods"], 3)
        self.assertEqual(run("types", "app.Table")[1]["methods"]["count"], 2)
        self.assertIn("singleton", run("types", "app.Table")[1]["methods"])
        self.assertEqual(run("types", "--method", "count")[1]["count"], 2)

    def test_validate_opens_the_files(self):
        p = self.project()
        proj = project.load(p)
        run("edit", "Art/Body.mdf2", "--where", "name=body", "--set", "textures.BaseMap=Art/lost.tex", "--project", p)
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--remove", "--project", p)
        with gamepak.GameFiles(self.prof, self.game) as gf:
            found = " | ".join(i["message"] for i in content.check(proj, self.prof, gf))
        self.assertIn("Art/lost.tex", found)
        self.assertNotIn("Art/normal.tex", found)
        self.assertIn("_Values has 2 rows, the game's own file 3", found)
        code, r = run("validate", p)
        self.assertEqual((code, r["compared_with_the_game"]), (0, True))
        self.assertGreaterEqual(r["warnings"], 2)

    def test_project_conflicts_names_the_other_mod(self):
        p = self.project()
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--set", "_Price=1", "--project", p)
        with mock.patch("mhforge.scan.load_index", return_value={"mods": [{"name": "Cheap Shop"}], "paths": {"natives/STM/GameDesign/Item/ItemData.user.3": [0]}}):
            code, r = run("conflicts", "--project", p)
        self.assertEqual((code, r["mods"][0]["mod"]), (0, "Cheap Shop"))


class Deploying(GameBase):
    def test_loose_install_moves_a_linked_file_aside_and_puts_it_back(self):
        p = self.project()
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--set", "_Price=1", "--project", p)
        dest = os.path.join(self.game, "natives", "STM", "gamedesign", "item", "itemdata.user.3")
        staged = self.path("staging.bin")  # a mod manager's own copy, hard linked into the game folder
        with open(staged, "wb") as f:
            f.write(b"theirs")
        os.makedirs(os.path.dirname(dest))
        os.link(staged, dest)
        code, r = run("install", p, "--loose")
        self.assertEqual((code, r["count"]), (1, 1))
        self.assertEqual(run("install", p, "--loose", "--force")[0], 0)
        self.assertEqual(open(staged, "rb").read(), b"theirs")
        self.assertNotEqual(open(dest, "rb").read(), b"theirs")
        self.assertEqual(run("install", p, "--loose")[0], 0)  # again, over our own copy
        code, r = run("uninstall", p)
        self.assertEqual((code, len(r["restored"])), (0, 1), r)
        self.assertTrue(os.path.samefile(staged, dest))
        self.assertEqual(os.listdir(os.path.dirname(dest)), ["itemdata.user.3"])

    def test_uninstall_leaves_no_folders_behind(self):
        p = self.project()
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--set", "_Price=1", "--project", p)
        run("edit", "Art/Body.mdf2", "--where", "name=body", "--set", "params.Roughness=1.0", "--project", p)
        self.assertEqual(run("install", p, "--loose")[1]["files"], 2)
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.game, "natives")))

    def test_an_interrupted_install_can_be_undone(self):
        p = self.project()
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--set", "_Price=1", "--project", p)
        dest = os.path.join(self.game, "natives", "STM", "gamedesign", "item", "itemdata.user.3")
        os.makedirs(os.path.dirname(dest))
        with open(dest, "wb") as f:
            f.write(b"theirs")
        with mock.patch("mhforge.deploy.shutil.copyfile", side_effect=OSError("disk full")), self.assertRaises(OSError):
            deploy.install(project.load(p), self.game, self.prof, force=True, loose=True)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertEqual(open(dest, "rb").read(), b"theirs")


    def script(self):
        code, r = run("new", "Hello", "--preset", "lua-script", "--dir", self.path("hello"), "--no-git")
        self.assertEqual(code, 0, r)
        p = self.path("hello")
        self.assertEqual(run("install", p, "--scripts", "--force")[0], 0)
        lua = next(f["dest"] for f in json.load(open(os.path.join(p, ".mhforge", "install.json"), encoding="utf-8"))["files"] if f["dest"].endswith(".lua"))
        return p, lua, os.path.join(self.game, "reframework", "data", os.path.basename(lua)[:-4] + ".json")

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_an_edited_installed_file_is_never_lost(self):
        theirs = os.path.join(self.game, "reframework", "autorun", "hello.lua")
        self.put(theirs, "-- theirs")
        p, lua, _ = self.script()
        self.assertEqual(lua.lower(), theirs.lower())
        self.put(lua, "-- my edit in the game folder")
        code, r = run("install", p, "--scripts")
        self.assertEqual((code, "changed" in r["error"]), (1, True), r)
        self.assertEqual(self.read(lua), "-- my edit in the game folder")
        self.assertEqual(run("install", p, "--scripts", "--force")[0], 0)
        code, r = run("uninstall", p)
        self.assertEqual(self.read(lua), "-- theirs")
        self.assertEqual(self.read(r["left_in_place"][0]["file"]), "-- my edit in the game folder")

    def test_uninstall_keeps_settings_that_were_there_before(self):
        cfg = os.path.join(self.game, "reframework", "data", "hello.json")
        self.put(cfg, "{}")
        p, _, same = self.script()
        self.assertEqual(cfg, same)
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertTrue(os.path.exists(cfg))
        os.remove(cfg)
        p2 = run("install", p, "--scripts")
        self.put(cfg, "{}")  # this time the script itself wrote it
        self.assertEqual((p2[0], run("install", p, "--scripts")[0], run("uninstall", p)[0]), (0, 0, 0))
        self.assertFalse(os.path.exists(cfg))

    def test_a_live_session_leaves_installed_mods_alone(self):
        p, lua, cfg = self.script()
        self.put(cfg, "{\"mine\": 1}")
        before = self.read(lua)
        with mock.patch("mhforge.live.pids", return_value=[]):
            code, r = run("live", "start", "--project", p, "--no-launch")
            self.assertEqual(code, 0, r)
            self.assertEqual(run("uninstall", p)[0], 1)  # not while the session has its copy there
            self.assertEqual(run("install", p, "--scripts")[0], 1)
            self.assertEqual(run("live", "stop")[0], 0)
        self.assertEqual((self.read(lua), self.read(cfg)), (before, "{\"mine\": 1}"))
        self.assertEqual([n for n in os.listdir(os.path.dirname(lua)) if "mhforge" in n], [])
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertFalse(os.path.exists(lua))

    def test_an_edit_made_during_a_live_session_is_kept_and_the_session_ends(self):
        p, lua, _ = self.script()
        before = self.read(lua)
        with mock.patch("mhforge.live.pids", return_value=[]):
            self.assertEqual(run("live", "start", "--project", p, "--no-launch")[0], 0)
            self.put(lua, "-- tried in game")
            code, r = run("live", "stop")
        self.assertEqual((code, self.read(lua)), (0, before))
        self.assertEqual(self.read(r["left_in_place"][0]["file"]), "-- tried in game")
        self.assertFalse(os.path.exists(deploy.live_receipt()))
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertEqual(os.listdir(os.path.dirname(lua)), [])

    def test_a_failed_update_is_not_taken_for_an_edit(self):
        p, lua, _ = self.script()
        src = os.path.join(p, "options", "main", "reframework", "autorun", os.path.basename(lua))
        self.put(src, self.read(src) + "\n-- version two\n")
        with mock.patch("mhforge.deploy.shutil.copyfile", side_effect=OSError("disk full")), self.assertRaises(OSError):
            deploy.install(project.load(p), self.game, self.prof, scripts=True)
        self.assertEqual(run("install", p, "--scripts")[0], 0)
        self.assertIn("version two", self.read(lua))
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertFalse(os.path.exists(lua))

    def test_a_damaged_receipt_is_explained(self):
        p, _, _ = self.script()
        for text in ("", "{}", "[]"):
            self.put(deploy.live_receipt(), text)
            code, r = run("install", p, "--scripts")
            self.assertEqual((code, ".mhforge-aside" in r["fix"]), (1, True), r)

    def test_a_second_live_session_takes_the_first_one_out(self):
        for name in ("One", "Two"):
            self.assertEqual(run("new", name, "--preset", "lua-script", "--dir", self.path(name), "--no-git")[0], 0)
            with mock.patch("mhforge.live.pids", return_value=[]):
                self.assertEqual(run("live", "start", "--project", self.path(name), "--no-launch")[0], 0)
        auto = os.path.join(self.game, "reframework", "autorun")
        self.assertFalse(os.path.exists(os.path.join(auto, "one.lua")))
        self.assertTrue(os.path.exists(os.path.join(auto, "two.lua")))
        with mock.patch("mhforge.live.pids", return_value=[]):
            self.assertEqual(run("live", "stop")[0], 0)
        self.assertEqual(os.listdir(auto), [])

    def test_a_copy_that_breaks_off_gives_the_old_file_back(self):
        p = self.project()
        run("edit", "GameDesign/Item/ItemData.user", "--where", "_Id=POTION", "--set", "_Price=1", "--project", p)
        dest = os.path.join(self.game, "natives", "STM", "gamedesign", "item", "itemdata.user.3")
        self.put(dest, "theirs")

        def half(src, to):
            with open(to, "wb") as f:
                f.write(b"US")
            raise OSError("disk full")
        with mock.patch("mhforge.deploy.shutil.copyfile", side_effect=half), self.assertRaises(OSError):
            deploy.install(project.load(p), self.game, self.prof, force=True, loose=True)
        self.assertEqual(run("uninstall", p)[0], 0)
        self.assertEqual((self.read(dest), os.listdir(os.path.dirname(dest))), ("theirs", ["itemdata.user.3"]))

    def test_an_in_game_path_cannot_leave_the_project(self):
        p, out = self.project(), self.path("work")
        doc = run("decode", "GameDesign/Item/ItemData.user", "--out", out)[1]["out"]
        for bad in ("../../../../escaped.user.3", "C:/escaped.user.3", "natives/STM/../../../../x.user.3"):
            code, r = run("encode", doc, "--path", bad, "--project", p)
            self.assertEqual(code, 2, r)
            self.assertIn("fix", r)


class Live(GameBase):
    def answer(self, reply):
        """Plays the game's side of the bridge once."""
        _, data = live._paths(self.game)

        def loop():
            end = time.monotonic() + 10
            while time.monotonic() < end:
                try:
                    with open(os.path.join(data, "request.json"), encoding="utf-8") as f:
                        req = json.load(f)
                except (OSError, ValueError):
                    time.sleep(0.02)
                    continue
                with open(os.path.join(data, "response_%s.json" % req["id"]), "w", encoding="utf-8") as f:
                    json.dump({"id": req["id"], **reply(req)}, f)
                return
        t = threading.Thread(target=loop, daemon=True)
        t.start()
        self.addCleanup(t.join, 10)

    def test_run_sends_lua_and_returns_values(self):
        live._place_bridge(self.game)
        self.answer(lambda q: {"ok": True, "values": [q["code"], q["depth"]]})
        with mock.patch("mhforge.live.pids", return_value=[1]):
            code, r = run("live", "run", "--code", "return 1", "--depth", "2")
        self.assertEqual((code, r["values"]), (0, ["return 1", 2]), r)
        self.assertEqual(os.listdir(live._paths(self.game)[1]), [])

    def test_a_lua_error_is_a_failure(self):
        live._place_bridge(self.game)
        self.answer(lambda q: {"ok": False, "error": "live:1: attempt to index a nil value"})
        with mock.patch("mhforge.live.pids", return_value=[1]):
            self.assertEqual(run("live", "run", "--code", "x.y()")[0], 1)

    def test_no_game_and_no_answer_are_explained(self):
        with mock.patch("mhforge.live.pids", return_value=[]):
            self.assertEqual(run("live", "run", "--code", "return 1")[0], 3)
        live._place_bridge(self.game)
        with mock.patch("mhforge.live.pids", return_value=[1]):
            code, r = run("live", "run", "--code", "return 1", "--timeout", "1")
        self.assertEqual(code, 1)
        self.assertIn("no answer", r["error"])

    def test_stop_removes_only_the_bridge_and_never_closes_a_game_it_did_not_start(self):
        live._place_bridge(self.game)
        script, data = live._paths(self.game)
        other = os.path.join(os.path.dirname(script), "other_mod.lua")
        open(other, "w").close()
        with mock.patch("mhforge.live.pids", return_value=[77]), mock.patch("mhforge.live.subprocess.run") as kill:
            code, r = run("live", "stop")
        self.assertEqual(code, 0)
        kill.assert_not_called()
        self.assertFalse(os.path.exists(script) or os.path.exists(data))
        self.assertTrue(os.path.exists(other))

    def test_start_refuses_to_place_files_under_a_running_game(self):
        p = self.project()
        with mock.patch("mhforge.live.pids", return_value=[77]):
            self.assertEqual(run("live", "start", "--project", p)[0], 3)
        self.assertFalse(os.path.exists(os.path.join(p, ".mhforge", "install.json")))

    def test_bridge_script_passes_the_forge_lint(self):
        from mhforge import lualint
        with open(os.path.join(os.path.dirname(live.__file__), "bridge.lua"), encoding="utf-8") as f:
            r = lualint.lint(f.read(), "bridge.lua")
        self.assertEqual((r["errors"], r["warnings"]), ([], []))


    def test_picture_writer(self):
        import zlib
        from mhforge import shot
        b = shot.png(2, 1, bytes([1, 2, 3, 0, 4, 5, 6, 0]))  # blue, green, red order in
        self.assertEqual(b[16:24], struct.pack(">2I", 2, 1))
        at = b.index(b"IDAT")
        self.assertEqual(zlib.decompress(b[at + 4:at + 4 + struct.unpack(">I", b[at - 4:at])[0]]), bytes([0, 3, 2, 1, 6, 5, 4]))


class Tools(GameBase):
    def pin(self, blob, **kw):
        p = self.path("dl", "Thing.zip")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with zipfile.ZipFile(p, "w") as z:
            for name, data in blob.items():
                z.writestr(name, data)
        return {"id": "thing", "name": "Thing", "for": "x", "url": "https://example.invalid", "license": "MIT", "version": "1", "install": {
            "url": "https://example.invalid/Thing.zip", "version": "1", "bytes": os.path.getsize(p), "sha256": toolbox.sha256(p), "type": "zip", "strip": 1,
            "entry": "run.txt", **kw}}, p

    def test_only_a_matching_download_is_installed(self):
        t, p = self.pin({"top/run.txt": "ok"})
        with mock.patch("mhforge.toolbox.data", return_value={"tools": [t]}):
            r = toolbox.install(["thing"], source=p)
            self.assertEqual(open(toolbox.locate("thing")[0]).read(), "ok")
            self.assertEqual(toolbox.install(["thing"], source=p)[0]["state"] if isinstance(r, list) else toolbox.install(["thing"], source=p)["installed"][0]["state"], "already installed")
            t["install"]["sha256"] = "0" * 64
            toolbox.install(["thing"], source=p, force=True)  # refused quietly per row: the old copy stays
            self.assertEqual(open(toolbox.locate("thing")[0]).read(), "ok")

    def test_an_archive_that_climbs_out_is_refused(self):
        t, p = self.pin({"top/run.txt": "ok", "top/../../evil.txt": "no"})
        with mock.patch("mhforge.toolbox.data", return_value={"tools": [t]}), self.assertRaises(CliError):
            toolbox.install(["thing"], source=p)
        self.assertFalse(os.path.exists(self.path("evil.txt")))

    def test_model_name_is_cut_at_the_suffix_only(self):
        self.assertEqual(mesh._stem("C:/my.meshes/a.mesh.241111606"), "C:/my.meshes/a")

    def test_mesh_commands_explain_what_is_missing(self):
        self.assertEqual(run("mesh", "import", "x.mesh")[0], 2)
        self.assertEqual(run("mesh", "export", "x.glb", "--out", "y.mesh.241111606")[0], 2)
        with mock.patch("mhforge.toolbox.locate", return_value=(None, None)), self.assertRaises(CliError) as c:
            mesh.run({})
        self.assertIn("mhforge tools --install blender", c.exception.fix)


if __name__ == "__main__":
    unittest.main()
