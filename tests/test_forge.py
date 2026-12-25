"""Offline suite: no game, no network. Every game file here is synthetic bytes."""
import contextlib
import glob
import io
import json
import os
import shutil
import struct
import tempfile
import unittest
import zipfile
from unittest import mock

from mhforge import cli, deploy, fbs, formats, lualint, modinfo, package, pak, project, relog, routes, scan, validate, verify
from mhforge.core import CliError, ENV, FAIL, OK, USAGE


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv))
    return code, json.loads(out.getvalue())


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mhforge-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # No test may see a real install, a real index or a real Steam library.
        env = {"MHFORGE_HOME": os.path.join(self.tmp, "home"), "APPDATA": os.path.join(self.tmp, "appdata")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ("MHFORGE_GAME_DIR", "MHFORGE_GAME", "MHFORGE_PATH_LIST"):
            os.environ.pop(k, None)
        p2 = mock.patch("mhforge.game.steam_libraries", return_value=[])
        p2.start()
        self.addCleanup(p2.stop)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def fake_game(self):
        g = self.path("game")
        os.makedirs(os.path.join(g, "reframework", "autorun"))
        os.makedirs(os.path.join(g, "Games", "MonsterHunterWilds", "Mods"))
        for name in ("MonsterHunterWilds.exe", "dinput8.dll", "Modmanager.exe"):
            with open(os.path.join(g, name), "wb") as f:
                f.write(b"x")
        return g

    def fill(self, proj):
        for o in proj["options"]:
            for s in o["slots"]:
                kind, version = formats.split_versioned(s["path"])
                fp = os.path.join(project.option_dir(proj, o), *s["path"].split("/"))
                os.makedirs(os.path.dirname(fp), exist_ok=True)
                with open(fp, "wb") as f:
                    f.write(formats.sample(kind, version))


class PakTests(Base):
    def test_hash_matches_a_measured_pak_entry(self):
        self.assertEqual(pak.path_hash("natives/STM/Art/Model/Character/ch03/CommonTextures/skin/f_body_base_ALBD.tex.241106027"),
                         (0x120E088F, 0x5FC02FF1))

    def test_hash_ignores_letter_case_and_separators(self):
        a = pak.path_hash("natives/STM/Art/X.tex.241106027")
        self.assertEqual(a, pak.path_hash("NATIVES\\stm\\art\\x.TEX.241106027"))

    def test_murmur_reference_values(self):
        self.assertEqual(pak.murmur3_32(b"", 0), 0)
        self.assertEqual(pak.murmur3_32(b"", 1), 0x514E28B7)
        self.assertEqual(pak.murmur3_32(b"abc", 0), 0xB3DD93FA)
        self.assertEqual(pak.murmur3_32(b"Hello, world!", 0x9747B28C), 0x24884CBA)

    def test_pack_layout_and_round_trip(self):
        src = self.path("src")
        names = ["natives/STM/b/Two.mesh.241111606", "natives/STM/a/one.tex.241106027"]
        for i, n in enumerate(names):
            fp = os.path.join(src, *n.split("/"))
            os.makedirs(os.path.dirname(fp))
            with open(fp, "wb") as f:
                f.write(bytes([65 + i]) * (10 + i))
        out = self.path("m.pak")
        pak.write_pak(out, pak.collect_natives(src))
        with open(out, "rb") as f:
            raw = f.read()
        self.assertEqual(raw[:16], b"KPKA" + bytes([4, 0, 0, 0]) + struct.pack("<II", 2, 0))
        toc = pak.read_toc(out)
        self.assertEqual([e["offset"] for e in toc["entries"]], [16 + 96, 16 + 96 + 11])
        self.assertEqual(len(raw), 16 + 96 + 11 + 10)
        known = pak.name_map(names)
        self.assertEqual([known[e["lower"]] for e in toc["entries"]], sorted(names, key=str.lower))
        with open(out, "rb") as f:
            self.assertEqual(pak.read_entry(f, toc["entries"][0]), b"B" * 11)

    def test_encrypted_table_is_reported_not_parsed(self):
        p = self.path("game.pak")
        with open(p, "wb") as f:
            f.write(b"KPKA" + bytes([4, 1]) + struct.pack("<HII", 8, 5, 123) + os.urandom(300))
        toc = pak.read_toc(p)
        self.assertTrue(toc["encrypted"])
        self.assertEqual(toc["entries"], [])
        code, out = run("pak", "unpack", p, "--out", self.path("x"))
        self.assertEqual(code, FAIL)
        self.assertIn("mhforge game extract", out["fix"])

    def test_paths_outside_natives_and_case_twins_are_refused(self):
        a = self.path("a.bin")
        open(a, "wb").close()
        with self.assertRaises(CliError):
            pak.write_pak(self.path("o.pak"), [("stuff/a.bin", a)])
        with self.assertRaises(CliError):
            pak.write_pak(self.path("o.pak"), [("natives/STM/A.tex.1", a), ("natives/STM/a.tex.1", a)])

    def test_cli_pack_list_unpack(self):
        src = self.path("mod", "natives", "STM", "Art")
        os.makedirs(src)
        with open(os.path.join(src, "t.tex.241106027"), "wb") as f:
            f.write(formats.sample("tex", 241106027))
        code, out = run("pak", "pack", self.path("mod"), "--out", self.path("o.pak"))
        self.assertEqual((code, out["files"]), (OK, 1))
        code, out = run("pak", "list", self.path("o.pak"), "--names", self.path("mod"))
        self.assertEqual(out["entries"][0]["path"], "natives/STM/Art/t.tex.241106027")
        self.assertEqual(out["entries"][0]["kind"], "tex")
        code, out = run("pak", "unpack", self.path("o.pak"), "--out", self.path("ex"))
        self.assertEqual((out["named"], out["unnamed"]), (0, 1))
        self.assertTrue(os.listdir(self.path("ex", "_unnamed"))[0].endswith(".tex"))


class FormatTests(Base):
    def test_versioned_names(self):
        self.assertEqual(formats.split_versioned("a/b/x.mesh.241111606"), ("mesh", 241111606))
        self.assertEqual(formats.split_versioned("a/b/x.lua"), (None, None))

    def test_character_path(self):
        c = formats.character_path("natives/STM/Art/Model/Character/ch03/100/001/2/ch03_100_0012.mesh.241111606")
        self.assertEqual(c, {"group": "ch03", "id": "100", "variant": "001", "part": 2})

    def test_sniff_and_samples_agree(self):
        for kind, version in (("mesh", 1), ("mdf2", 45), ("tex", 241106027), ("user", 3), ("pfb", 18), ("clsp", 3),
                              ("chain2", 14), ("jcns", 102), ("msg", 23)):
            self.assertEqual(formats.sniff(formats.sample(kind, version)), kind)

    def test_tex_header(self):
        head = (b"TEX\x00" + struct.pack("<IHHHBBI", 241106027, 2048, 4096, 1, 1, 0xD0, 99) + b"\xff" * 4 + b"\x00" * 16
                + struct.pack("<QII", 248, 8192, 8388608))
        t = formats.tex_info(head)
        self.assertEqual((t["width"], t["height"], t["mips"], t["format_name"], t["header_bytes"]), (2048, 4096, 13, "BC7_UNORM_SRGB", 248))
        self.assertEqual(t["first_mip"]["offset"], 248)

    def test_resource_refs(self):
        blob = b"\x00\x01" + "Art/Model/x/y_ALBD.tex".encode("utf-16-le") + b"\x00\x00\x07" + "nothing here".encode("utf-16-le")
        self.assertEqual(formats.resource_refs(blob), ["Art/Model/x/y_ALBD.tex"])

    def test_modinfo_round_trip(self):
        text = modinfo.render({"name": "A", "version": "1.0", "description": "two\nlines", "NameAsBundle": "B", "AddonFor": ""})
        self.assertEqual(text, "name=A\r\nversion=1.0\r\ndescription=two lines\r\nNameAsBundle=B\r\n")
        self.assertEqual(modinfo.parse("Name=A\nnameasbundle=B\n#x=1\n")["NameAsBundle"], "B")


class LintTests(Base):
    def lint(self, code):
        return lualint.lint(code, use_parser=False)

    def test_clean_script(self):
        r = self.lint("local x = sdk.get_managed_singleton('app.PlayerManager')\nre.on_frame(function() pcall(print, x) end)\n")
        self.assertEqual((r["errors"], r["warnings"]), ([], []))

    def test_unclosed_block_and_bracket(self):
        self.assertIn("never closed", self.lint("if x then\n  y()\n")["errors"][0]["message"])
        self.assertIn("closes nothing", self.lint("y()\nend\n")["errors"][0]["message"])
        self.assertFalse(self.lint("local t = { 1, 2\n")["ok"])

    def test_strings_and_comments_do_not_count(self):
        r = self.lint("local s = 'if end ('\n-- function (\n--[[ if\n]]\nlocal t = [[ do ( ]]\n")
        self.assertTrue(r["ok"], r["errors"])

    def test_unknown_member_warns_but_passes(self):
        r = self.lint("sdk.get_managed_singelton('x')\n")
        self.assertTrue(r["ok"])
        self.assertIn("sdk.get_managed_singelton", r["warnings"][0]["message"])

    def test_shadowed_global_is_not_flagged(self):
        self.assertEqual(self.lint("local json = require('x')\njson.encode({})\n")["warnings"], [])

    def test_removed_api_and_bare_frame_hook_warn(self):
        msgs = " ".join(w["message"] for w in self.lint("io.popen('x')\nre.on_frame(function() end)\n")["warnings"])
        self.assertIn("io.popen", msgs)
        self.assertIn("pcall", msgs)

    def test_calls_reframework_never_registered_warn_with_the_real_name(self):
        msgs = [w["message"] for w in self.lint("imgui.selectable('a')\nimgui.combo_box('a')\nos.remove('x')\nimgui.get_window_draw_list()\n")["warnings"]]
        self.assertEqual(len(msgs), 3, msgs)
        self.assertIn("close names: combo", " ".join(msgs))

    def test_api_command_lists_real_members(self):
        code, out = run("api", "remanagedobject")
        self.assertEqual((code, out["name"], out["kind"]), (OK, "REManagedObject", "object"))
        self.assertLessEqual({"call", "get_field", "set_field", "get_type_definition", "add_ref"}, set(out["members"]))
        self.assertIn({"in": "sdk", "name": "hook_vtable"}, run("api", "--find", "vtable")[1]["hits"])
        self.assertIn("F5", " ".join(run("api", "imgui.ImGuiKey")[1]["members"]))
        code, out = run("api", "nope")
        self.assertEqual((code, out["next"]), (USAGE, "mhforge capabilities api"))


class ProjectTests(Base):
    def test_template_directives(self):
        tpl = "a\n--@flag kept\n--@!flag dropped\n--@mode=x     indented\n--@!mode=x other\n{{NAME}}"
        out = project.render_template(tpl, {"NAME": "n"}, {"flag": True, "mode": "x"})
        self.assertEqual(out, "a\nkept\n    indented\nn")
        with self.assertRaises(CliError):
            project.render_template("{{MISSING}}", {}, {})

    def test_option_parsing_errors_carry_a_fix(self):
        p = project.preset("armor-replace")
        for bad in (["nope=1"], ["parts=body,wings"], ["body_type=alien"], ["novalue"]):
            with self.assertRaises(CliError) as cm:
                project.resolve_options(p, bad)
            self.assertEqual(cm.exception.code, USAGE)
            self.assertTrue(cm.exception.fix)
        v = project.resolve_options(p, ["parts=body,leg", "adult=true"])
        self.assertEqual((v["parts"], v["adult"], v["packing"], v["category"]), (["body", "leg"], True, "auto", "Armor"))

    def test_normalize_target(self):
        from mhforge import game
        prof = game.profile("wilds")
        self.assertEqual(project.normalize_target("Art/x/a.tex", prof), ("natives/STM/Art/x/a.tex.241106027", "tex"))
        self.assertEqual(project.normalize_target("natives/stm/Art/x/a.mesh.5", prof), ("natives/STM/Art/x/a.mesh.5", "mesh"))
        self.assertEqual(project.normalize_target("Sound/a.sbnk", prof), ("natives/STM/Sound/a.sbnk", "sbnk"))

    def test_armor_preset_paths(self):
        proj = project.new_project(self.path("a"), "Armor A", "armor-replace",
                                   ["armor_id=34", "body_type=both", "parts=body", "physics=lite"], git=False)
        main, phys = proj["options"]
        self.assertEqual([s["path"] for s in main["slots"]], [
            "natives/STM/Art/Model/Character/ch03/034/001/2/ch03_034_0012.mesh.241111606",
            "natives/STM/Art/Model/Character/ch03/034/001/2/ch03_034_0012.mdf2.45",
            "natives/STM/Art/Model/Character/ch03/034/000/2/ch03_034_0002.mesh.241111606",
            "natives/STM/Art/Model/Character/ch03/034/000/2/ch03_034_0002.mdf2.45"])
        self.assertEqual(phys["addon_for"], "Armor A")
        self.assertTrue(all(s["kind"] in ("chain2", "clsp") for s in phys["slots"]))

    def test_revealing_preset_builds_the_full_option_tree(self):
        proj = project.new_project(self.path("r"), "Lewd Set", "armor-revealing", ["armor_id=100", "parts=body,leg"], git=False)
        names = [o["name"] for o in proj["options"]]
        self.assertTrue(proj["adult"])
        self.assertEqual(len(names), 2 * 5 + 3)
        self.assertIn("Lewd Set - 1 - Body - nude", names)
        self.assertIn("Lewd Set - Physics - heavy", names)
        self.assertEqual(len({o["dir"] for o in proj["options"]}), len(names))

    def test_adult_presets_exist_and_route(self):
        adult = {p["id"] for p in project.presets() if p.get("adult")}
        self.assertEqual(adult, {"armor-revealing", "body-skin-nude", "npc-nude", "fbs-body-preset"})
        self.assertEqual(routes.plan("nude alma with jiggle physics")["preset"]["id"], "npc-nude")
        self.assertEqual(routes.plan("topless version of the hope armor")["preset"]["id"], "armor-revealing")
        self.assertEqual(routes.plan("nude body texture with pubic hair options")["preset"]["id"], "body-skin-nude")
        self.assertEqual(routes.plan("bigger breasts and hips body slider preset")["preset"]["id"], "fbs-body-preset")

    def test_adult_presets_refuse_a_child_subject(self):
        with self.assertRaises(CliError) as cm:
            project.new_project(self.path("n"), "N", "npc-nude", ["subject=Nata"], git=False)
        self.assertEqual(cm.exception.code, USAGE)
        self.assertFalse(os.path.exists(self.path("n", project.FILE)))

    def test_routes_cover_ordinary_requests(self):
        for text, want in (("show monster hp on screen", "lua-overlay"), ("double the damage of my hammer", "lua-hook"),
                           ("recolor the rathalos armor textures", "texture-replace"), ("replace the great sword model", "weapon-replace"),
                           ("change drop table item data", "data-edit"), ("seikret skin", "companion-skin"),
                           ("unlock all layered armor", "lua-script"), ("edit armor skills", "data-edit"), ("new quest with two rathalos", "data-edit"),
                           ("make layered armor see through", "texture-replace"), ("increase item pouch size", "lua-data-tweak"),
                           ("make monsters have more health", "lua-hook"), ("show part breakage hp", "lua-overlay"), ("transmog weapons", "weapon-replace"),
                           ("remove depth of field", "lua-script"), ("reshade preset", "generic"), ("futa hunter", "armor-revealing"),
                           ("make my palico a cat girl", "companion-skin"), ("change character voice", "generic")):
            r = routes.plan(text)
            self.assertEqual(r["preset"]["id"], want, text)
            self.assertFalse([s for s in r["steps"] if "presets <id>" in s], text)
        self.assertEqual(routes.plan("my mod stopped loading after the update")["route"], "inspect")
        r = routes.plan("zzz qqq")
        self.assertEqual(r["route"], "free")
        self.assertTrue(r["confidence"].startswith("none"))
        self.assertIn("warning", routes.plan("armor", "world"))

    def test_new_refuses_a_used_folder_and_cleans_up_after_a_failure(self):
        os.makedirs(self.path("used"))
        open(self.path("used", "f"), "w").close()
        with self.assertRaises(CliError):
            project.new_project(self.path("used"), "X", "lua-script", [], git=False)
        with self.assertRaises(CliError):
            project.new_project(self.path("bad"), "X", "armor-replace", ["armor_id=abc"], git=False)
        self.assertFalse(os.path.exists(self.path("bad")))

    def test_slots_option_slot_set_bump(self):
        code, out = run("new", "Tex Mod", "--preset", "texture-replace", "--set", "targets=Art/a_ALBD.tex", "--dir", self.path("t"), "--no-git")
        self.assertEqual(code, OK)
        self.assertEqual(run("slots", self.path("t"))[1]["missing"], 1)
        code, out = run("option", self.path("t"), "Tex Mod - Blue", "--addon-for", "main")
        self.assertEqual(out["added"]["addon_for"], "Tex Mod")
        code, out = run("slot", self.path("t"), "tex_mod_blue", "natives/STM/Art/b_ALBD.tex")
        self.assertTrue(out["put_file_at"].endswith("b_ALBD.tex.241106027"))
        self.assertEqual(run("slot", self.path("t"), "tex_mod_blue", "Art/b_ALBD.tex")[0], USAGE)
        self.assertEqual(run("set", self.path("t"), "author=Me", "adult=true")[0], OK)
        self.assertEqual(run("set", self.path("t"), "packing=zip")[0], USAGE)
        proj = project.load(self.path("t"))
        self.assertEqual((proj["author"], proj["adult"]), ("Me", True))
        self.assertEqual(run("bump", self.path("t"), "--part", "minor")[1]["to"], "1.1.0")

    def test_bump_updates_the_script_header(self):
        proj = project.new_project(self.path("s"), "S Mod", "lua-script", [], git=False)
        r = project.bump(proj)
        self.assertEqual(r["to"], "1.0.1")
        with open(self.path("s", "options", "main", "reframework", "autorun", "s_mod.lua"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("-- S Mod 1.0.1"))
        self.assertIn("## 1.0.1", open(self.path("s", "CHANGELOG.md"), encoding="utf-8").read())


class ValidateAndPackageTests(Base):
    def test_validate_catches_what_the_game_would_silently_ignore(self):
        proj = project.new_project(self.path("v"), "V", "generic", [], git=False)
        root = self.path("v", "options", "main", "natives", "STM", "Art")
        os.makedirs(root)
        with open(os.path.join(root, "old.mesh.2109148288"), "wb") as f:
            f.write(formats.sample("mesh"))
        with open(os.path.join(root, "fake.tex.241106027"), "wb") as f:
            f.write(b"DDS " + b"\x00" * 40)
        with open(os.path.join(root, "wrong.mdf2.45"), "wb") as f:
            f.write(formats.sample("mesh"))
        open(os.path.join(root, "empty.user.3"), "wb").close()
        os.makedirs(self.path("v", "options", "main", "reframework", "autorun"))
        with open(self.path("v", "options", "main", "reframework", "autorun", "b.lua"), "w") as f:
            f.write("if x then\n")
        msgs = " | ".join(i["message"] for i in validate.validate_project(project.load(self.path("v")))["issues"] if i["level"] == "error")
        for want in ("not the game's current", "DDS renamed", "content is a mesh file", "empty file", "never closed"):
            self.assertIn(want, msgs)

    def test_validate_flags_files_outside_the_natives_root(self):
        proj = project.new_project(self.path("w"), "W", "generic", [], git=False)
        root = self.path("w", "options", "main", "natives", "Art")
        os.makedirs(root)
        with open(os.path.join(root, "a.mesh.241111606"), "wb") as f:
            f.write(formats.sample("mesh"))
        r = validate.validate_project(project.load(self.path("w")))
        self.assertIn("natives/STM/", r["issues"][0]["message"])

    def test_empty_project_does_not_package(self):
        project.new_project(self.path("e"), "E", "generic", [], git=False)
        self.assertEqual(run("validate", self.path("e"))[0], FAIL)
        self.assertEqual(run("package", self.path("e"))[0], FAIL)

    def test_package_layout_packing_and_reproducibility(self):
        proj = project.new_project(self.path("p"), "Pack Me", "texture-replace",
                                   ["targets=Art/a_ALBD.tex,Art/a.mdf2", "variants=red,blue", "packing=auto", "author=A"], git=False)
        self.fill(proj)
        code, out = run("package", self.path("p"))
        self.assertEqual(code, OK, out)
        self.assertEqual([o["pak_files"] for o in out["options"]], [1, 1])
        self.assertEqual([o["loose_files"] for o in out["options"]], [1, 1])
        with zipfile.ZipFile(out["archive"]) as z:
            names = sorted(z.namelist())
            self.assertEqual(names, [
                "Pack Me/Pack Me - blue/modinfo.ini", "Pack Me/Pack Me - blue/natives/STM/Art/a.mdf2.45", "Pack Me/Pack Me - blue/pack_me-pack_me_blue.pak",
                "Pack Me/Pack Me - red/modinfo.ini", "Pack Me/Pack Me - red/natives/STM/Art/a.mdf2.45", "Pack Me/Pack Me - red/pack_me-pack_me_red.pak"])
            info = modinfo.parse(z.read("Pack Me/Pack Me - red/modinfo.ini").decode())
            self.assertEqual((info["name"], info["NameAsBundle"], info["author"], info["category"]), ("Pack Me - red", "Pack Me", "A", "Visuals"))
            with z.open("Pack Me/Pack Me - red/pack_me-pack_me_red.pak") as f:
                self.assertEqual(f.read(4), b"KPKA")
        first = out["sha256"]
        self.assertEqual(run("package", self.path("p"))[1]["sha256"], first)
        self.assertEqual(run("validate", out["archive"])[0], OK)

    def test_package_ships_runtime_files_only(self):
        proj = project.new_project(self.path("s"), "Script X", "lua-script", [], git=False)
        code, out = run("package", self.path("s"))
        with zipfile.ZipFile(out["archive"]) as z:
            self.assertEqual(sorted(z.namelist()), ["Script X/modinfo.ini", "Script X/reframework/autorun/script_x.lua"])

    def test_strict_fails_on_missing_files_and_dist_is_pruned(self):
        proj = project.new_project(self.path("m"), "M", "armor-replace", ["parts=body,leg"], git=False)
        self.fill(proj)
        os.remove(os.path.join(project.option_dir(proj, proj["options"][0]), *proj["options"][0]["slots"][0]["path"].split("/")))
        self.assertEqual(run("package", self.path("m"), "--strict")[0], FAIL)
        self.assertEqual(run("package", self.path("m"))[0], OK)
        for v in ("1.0.1", "1.0.2", "1.0.3"):
            run("bump", self.path("m"), "--to", v)
            code, out = run("package", self.path("m"))
        self.assertEqual(sorted(os.listdir(self.path("m", "dist"))), ["M-1.0.2.zip", "M-1.0.3.zip"])
        self.assertEqual(out["pruned"], ["M-1.0.1.zip"])

    def test_archive_check_rejects_dev_files_and_missing_modinfo(self):
        from mhforge import game
        z1 = self.path("a.zip")
        with zipfile.ZipFile(z1, "w") as z:
            z.writestr("Mod/natives/STM/a.mesh.241111606", formats.sample("mesh"))
        r = validate.validate_archive(z1, game.profile("wilds"))
        self.assertIn("no modinfo.ini", r["issues"][0]["message"])
        z2 = self.path("b.zip")
        with zipfile.ZipFile(z2, "w") as z:
            z.writestr("Mod/modinfo.ini", "name=Mod\r\n")
            z.writestr("Mod/mhforge.json", "{}")
            z.writestr("Mod/reframework/autorun/a.lua", "local x = 1\n")
        r = validate.validate_archive(z2, game.profile("wilds"))
        self.assertIn("development file", " ".join(i["message"] for i in r["issues"]))


class FbsTests(Base):
    def preset(self):
        p = self.path("base.json")
        with open(p, "w") as f:
            json.dump({"L_Bust_HJ_00ScalevecX": 0.25, "R_Bust_HJ_00ScalevecX": 0.1, "L_Bust_HJ_00PosvecX": 0.04, "R_Bust_HJ_00PosvecX": 0.0,
                       "L_Hip_HJ_00ScalevecY": 0.0, "Auto": False, "Name": "x"}, f)
        return p

    def test_needs_a_base_and_copies_it_into_the_project(self):
        self.assertEqual(run("new", "B", "--preset", "fbs-body-preset", "--dir", self.path("b"), "--no-git")[0], USAGE)
        code, out = run("new", "Big One", "--preset", "fbs-body-preset", "--set", "base=" + self.preset(), "--set", "slot=Leg",
                        "--dir", self.path("b"), "--no-git")
        self.assertEqual(code, OK, out)
        target = self.path("b", "options", "main", "reframework", "data", "FBSPresets", "Leg", "Big One.json")
        self.assertEqual(fbs.target_file(self.path("b")), target)
        self.assertEqual(run("package", self.path("b"))[0], OK)

    def test_scale_set_blend_mirror(self):
        p = self.preset()
        r = fbs.scale(p, "Bust", 2.0, only="Scalevec")
        self.assertEqual(r["values"]["L_Bust_HJ_00ScalevecX"], [0.25, 0.5])
        self.assertNotIn("L_Bust_HJ_00PosvecX", r["values"])
        with self.assertRaises(CliError):
            fbs.scale(p, "NoSuchBone", 2.0)
        with self.assertRaises(CliError) as cm:
            fbs.set_values(p, ["L_Bust=1"])
        self.assertIn("L_Bust_HJ_00ScalevecX", cm.exception.fix)
        fbs.set_values(p, ["L_Hip_HJ_00ScalevecY=0.3", "Auto=true"])
        other = self.path("o.json")
        with open(other, "w") as f:
            json.dump({"L_Bust_HJ_00ScalevecX": 1.5}, f)
        fbs.blend(p, other, 0.5)
        fbs.mirror(p)
        d = json.load(open(p))
        self.assertEqual((d["L_Bust_HJ_00ScalevecX"], d["R_Bust_HJ_00ScalevecX"], d["R_Bust_HJ_00PosvecX"], d["Auto"]), (1.0, 1.0, -0.04, True))
        self.assertEqual(fbs.info(p)["bones"]["L_Hip_HJ_00"], {"ScalevecY": 0.3})


class ScanTests(Base):
    def make_mod(self, name, files):
        zp = self.path(name)
        with zipfile.ZipFile(zp, "w") as z:
            for n, data in files.items():
                z.writestr(n, data)
        return zp

    def test_inspect_archive(self):
        zp = self.make_mod("m.zip", {
            "Set/Body 1/modinfo.ini": "name=Body 1\nNameAsBundle=Set\ncategory=Armor\n",
            "Set/Body 1/natives/STM/Art/Model/Character/ch03/034/001/2/ch03_034_0012.mesh.241111606": formats.sample("mesh"),
            "Set/Body 1/natives/STM/Art/Model/Character/ch03/034/001/2/ch03_034_0012.chain2.13": formats.sample("chain2", 13),
            "Set/Body 1/reframework/autorun/x.lua": "local x = 1\n", "Set/readme.txt": "hi"})
        code, out = run("inspect", zp)
        self.assertEqual(code, OK)
        self.assertEqual(out["option_list"][0]["name"], "Body 1")
        self.assertEqual(out["character_models"], {"ch03/034": {"variants": ["001"], "parts": ["body"], "files": 2}})
        self.assertEqual(out["stale_suffixes"], {"chain2.13 (game uses .14)": 1})
        self.assertEqual(out["scripts"], ["reframework/autorun/x.lua"])

    def test_index_ref_ids_conflicts_and_import(self):
        g = self.fake_game()
        mods = os.path.join(g, "Games", "MonsterHunterWilds", "Mods")
        mesh = "natives/STM/Art/Model/Character/ch03/034/001/2/ch03_034_0012.mesh.241111606"
        for name in ("Red Armor 111 1.0 2026-01-01.zip", "Blue Armor 222 1.0 2026-01-01.zip"):
            shutil.move(self.make_mod(name, {"A/modinfo.ini": "name=A\n", "A/" + mesh: formats.sample("mesh"),
                                             "A/natives/STM/x/%s.mdf2.45" % name[:3]: formats.sample("mdf2")}), mods)
        self.assertEqual(run("ref", "mesh")[0], FAIL)
        code, out = run("index", "--game-dir", g)
        self.assertEqual((out["archives"], out["paths"]), (2, 3))
        code, out = run("ref", "034", "mesh")
        self.assertEqual((out["matches"], out["results"][0]["providers"]), (1, 2))
        self.assertEqual(run("ref", "red", "mdf2")[1]["matches"], 1)
        self.assertEqual(run("ids", "armor")[1]["ids"][0]["id"], "034")
        c = run("conflicts")[1]
        self.assertEqual((c["files_provided_by_more_than_one_mod"], c["pairs"][0]["shared_files"]), (1, 1))
        project.new_project(self.path("imp"), "Imp", "generic", [], git=False)
        code, out = run("import", self.path("imp"), os.path.join(mods, "Red Armor 111 1.0 2026-01-01.zip"), "--filter", r"\.mesh\.")
        self.assertEqual((code, out["copied"]), (OK, 1))
        self.assertTrue(os.path.isfile(self.path("imp", "options", "main", *mesh.split("/"))))

    def test_log_analysis(self):
        log = self.path("re2_framework_log.txt")
        with open(log, "w") as f:
            f.write("[2026-01-01 10:00:00.000] [REFramework] [info] Tag: v1.5.9.1\n"
                    "[2026-01-01 10:00:00.100] [REFramework] [info] [VM::update_pointers] TDB Version: 81\n"
                    "[2026-01-01 10:00:01.000] [REFramework] [info] [IntegrityCheckBypass]: Cached custom pak with name: x0000-a.pak at path: G\\pak_mods\\x0000-a.pak\n"
                    "[2026-01-01 10:00:02.000] [REFramework] [info] [ScriptState] Running script G\\reframework\\autorun\\good_mod.lua...\n"
                    "[2026-01-01 10:00:02.100] [REFramework] [info] [Good Mod] loaded\n"
                    "[2026-01-01 10:00:03.000] [REFramework] [info] [ScriptState] Running script G\\reframework\\autorun\\bad_mod.lua...\n"
                    "[2026-01-01 10:00:03.100] [REFramework] [error] [ScriptState] G\\reframework\\autorun\\bad_mod.lua:3: attempt to index a nil value\n"
                    "stack traceback:\n"
                    "[2026-01-01 10:00:04.000] [REFramework] [error] [JSON] Failed to load file good_mod.json: parse error: unexpected end of input\n"
                    "[2026-01-01 10:00:09.000] [REFramework] [error] Attempting to write dump to G\\reframework_crash.dmp\n")
        r = relog.analyze(log, "good_mod")
        self.assertEqual(r["crashed"]["time"], "2026-01-01 10:00:09")
        self.assertIn("notes", r["script"])  # a config file not written yet is a note, not an error of the script
        self.assertEqual((r["reframework"]["tag"], r["reframework"]["tdb_version"], r["scripts_run"], r["mod_paks_loaded"]),
                         ("v1.5.9.1", "81", ["good_mod.lua", "bad_mod.lua"], ["x0000-a.pak"]))
        self.assertEqual(r["script"]["verdict"], "loaded, no error line mentions it")
        self.assertEqual(relog.analyze(log, "bad_mod")["script"]["errors"], 1)
        self.assertFalse(relog.analyze(log, "absent")["script"]["ran"])
        self.assertEqual(run("log", "--file", log, "--script", "bad_mod", "--game-dir", self.fake_game())[0], FAIL)


class DeployTests(Base):
    def test_install_scripts_then_uninstall_restores_the_game_folder(self):
        from mhforge import game
        g, prof = self.fake_game(), game.profile("wilds")
        proj = project.new_project(self.path("d"), "Dep Mod", "lua-script", [], git=False)
        dest = os.path.join(g, "reframework", "autorun", "dep_mod.lua")
        with mock.patch("mhforge.game.running", return_value=False):
            r = deploy.install(proj, g, prof, scripts=True)
            self.assertEqual(r["installed"], [dest])
            self.assertTrue(os.path.isfile(dest))
            deploy.install(proj, g, prof, scripts=True)  # reinstalling its own file is fine
            cfg = os.path.join(g, "reframework", "data", "dep_mod.json")  # what the script saves on first run
            os.makedirs(os.path.dirname(cfg))
            open(cfg, "w").close()
            r = deploy.uninstall(proj)
        self.assertEqual(r["removed"], [dest, cfg])
        self.assertFalse(os.path.exists(dest))
        self.assertTrue(os.path.isdir(os.path.join(g, "reframework")))

    def test_install_never_overwrites_a_foreign_file_without_force_and_restores_it(self):
        from mhforge import game
        g, prof = self.fake_game(), game.profile("wilds")
        proj = project.new_project(self.path("d"), "Dep Mod", "lua-script", [], git=False)
        dest = os.path.join(g, "reframework", "autorun", "dep_mod.lua")
        with open(dest, "w") as f:
            f.write("-- someone else's\n")
        with mock.patch("mhforge.game.running", return_value=False):
            with self.assertRaises(CliError):
                deploy.install(proj, g, prof, scripts=True)
            deploy.install(proj, g, prof, scripts=True, force=True)
            self.assertNotEqual(open(dest).read(), "-- someone else's\n")
            r = deploy.uninstall(proj)
        self.assertEqual(r["restored"], [dest])
        self.assertEqual(open(dest).read(), "-- someone else's\n")

    def test_install_fluffy_copies_the_built_zip(self):
        g = self.fake_game()
        project.new_project(self.path("f"), "Flu Mod", "lua-script", [], git=False)
        with mock.patch("mhforge.game.running", return_value=False):
            self.assertEqual(run("install", self.path("f"), "--fluffy", "--game-dir", g)[0], FAIL)  # not built yet
            run("package", self.path("f"))
            code, out = run("install", self.path("f"), "--fluffy", "--game-dir", g)
            self.assertEqual(code, OK, out)
            self.assertTrue(os.path.isfile(os.path.join(g, "Games", "MonsterHunterWilds", "Mods", "Flu_Mod-1.0.0.zip")))
            self.assertEqual(run("install", self.path("f"), "--game-dir", g)[0], USAGE)
            self.assertEqual(run("uninstall", self.path("f"))[0], OK)

    def test_outputs_inside_the_game_folder_are_refused(self):
        g = self.fake_game()
        code, out = run("new", "X", "--preset", "lua-script", "--dir", os.path.join(g, "x"), "--game-dir", g, "--no-git")
        self.assertEqual(code, USAGE)
        self.assertIn("mhforge install", out["fix"])
        self.assertFalse(os.path.exists(os.path.join(g, "x")))
        src = self.path("mod", "natives", "STM")
        os.makedirs(src)
        open(os.path.join(src, "a.tex.241106027"), "wb").close()
        self.assertEqual(run("pak", "pack", self.path("mod"), "--out", os.path.join(g, "pak_mods", "a.pak"), "--game-dir", g)[0], USAGE)
        # an installed body preset is edited through a copy, never in place
        installed = os.path.join(g, "reframework", "data", "FBSPresets", "Body", "x.json")
        os.makedirs(os.path.dirname(installed))
        with open(installed, "w") as f:
            f.write('{"L_Bust_HJ_00ScalevecX": 0.4}')
        code, out = run("fbs", "scale", installed, "--match", "Bust", "--factor", "2", "--game-dir", g)
        self.assertEqual(code, USAGE)
        self.assertIn("fbs-body-preset", out["fix"])
        with open(installed) as f:
            self.assertEqual(f.read(), '{"L_Bust_HJ_00ScalevecX": 0.4}')
        self.assertEqual(run("fbs", "info", installed, "--game-dir", g)[0], OK)
        # listing skips what is not a body-shape preset: an empty file, a face preset
        for rel, text in (("FBSPresets/ArmPartsEnable/PartsEnable.json", ""), ("AlmaBSPresets/FacePresets/f.json", '{"JawScalevecX": 1}')):
            os.makedirs(os.path.dirname(os.path.join(g, "reframework", "data", rel)), exist_ok=True)
            with open(os.path.join(g, "reframework", "data", rel), "w") as f:
                f.write(text)
        code, out = run("fbs", "list", "--game-dir", g)
        self.assertEqual((code, [p["name"] for p in out["presets"]]), (OK, ["x"]))
        copy = self.path("copy.json")
        shutil.copyfile(installed, copy)
        self.assertEqual(run("fbs", "scale", copy, "--match", "Bust", "--factor", "nan")[0], USAGE)
        self.assertEqual(run("fbs", "set", copy, "L_Bust_HJ_00ScalevecX=inf")[0], USAGE)
        self.assertEqual(run("--version")[1]["version"], cli.__version__)
        # the mod manager's staging folder is an input too
        staging = os.path.join(os.environ["APPDATA"], "Vortex", "monsterhunterwilds", "x")
        self.assertEqual(run("new", "X", "--preset", "lua-script", "--dir", staging, "--no-git")[0], USAGE)
        self.assertFalse(os.path.exists(staging))

    def test_broken_input_still_answers_with_one_json_object(self):
        bad = self.path("bad.zip")
        with open(bad, "wb") as f:
            f.write(b"not a zip")
        code, out = run("validate", bad)
        self.assertEqual((code, out["ok"]), (FAIL, False))
        self.assertIn("fix", out)
        arr = self.path("arr.json")
        with open(arr, "w") as f:
            f.write("[1, 2]")
        code, out = run("fbs", "info", arr)
        self.assertEqual(code, FAIL)
        self.assertIn("fix", out)
        for args in (("new", "!!!", "--preset", "lua-script", "--dir", self.path("n1"), "--no-git"),
                     ("new", "N", "--preset", "lua-script", "--dir", self.path("n2"), "--no-git", "--version", "1.x"),
                     ("new", "N", "--preset", "lua-hook", "--dir", self.path("n3"), "--no-git", "--set", "type=a\nb")):
            self.assertEqual(run(*args)[0], USAGE, args)
        code, out = run("new", 'Q "x"', "--preset", "lua-hook", "--dir", self.path("q"), "--no-git", "--set", 'type=app.X"; os.exit() --')
        self.assertEqual(code, OK)
        self.assertEqual(run("lint", self.path("q"))[0], OK)  # the quote is escaped inside the string literal
        with open(glob.glob(self.path("q", "options", "*", "reframework", "autorun", "*.lua"))[0], encoding="utf-8") as f:
            text = f.read()
        self.assertIn('local TYPE_NAME = "app.X\\"; os.exit() --"', text)
        self.assertTrue(text.startswith('-- Q "x" 1.0.0'), text[:40])
        self.assertIn('Hooks app.X"; os.exit() --.', text.splitlines()[1])  # a comment shows it as typed

    def test_routes_combine_a_named_npc_with_an_adult_word(self):
        for text, want in (("swimsuit for Olivia", "npc-nude"), ("lingerie outfit for Gemma", "npc-nude"),
                           ("make my hunter's boobs bigger with a slider preset", "fbs-body-preset"),
                           ("show me how to retexture armor", "texture-replace"), ("topless hope armor", "armor-revealing")):
            self.assertEqual(routes.plan(text)["preset"]["id"], want, text)


class CliTests(Base):
    def test_doctor_reports_a_missing_game_as_environment(self):
        code, out = run("doctor")
        self.assertEqual(code, ENV)
        self.assertTrue(out["groups"]["forge"]["ok"])
        self.assertFalse(out["groups"]["game"]["ok"])
        self.assertIn("--game-dir", out["groups"]["game"]["fix"])

    def test_doctor_with_a_game_and_reframework(self):
        with mock.patch("mhforge.game.running", return_value=False):
            code, out = run("doctor", "--game-dir", self.fake_game())
        self.assertEqual(code, OK, out)
        self.assertTrue(out["groups"]["reframework"]["installed"])
        self.assertIn("fluffy", out["groups"]["mod_managers"])

    def test_capabilities_omits_examples_until_asked(self):
        code, out = run("capabilities")
        _, subs = cli.build_parser()
        self.assertEqual({c["command"] for c in out["commands"]}, set(subs))
        self.assertTrue(all("example" not in c for c in out["commands"]))   # default listing: syntax, not worked calls
        _, with_examples = run("capabilities", "--examples")
        self.assertEqual({c["command"] for c in with_examples["commands"]}, set(cli.EXAMPLES))
        self.assertTrue(all(c["example"] for c in with_examples["commands"]))
        self.assertEqual(run("capabilities", "package")[1]["command"], "package")
        self.assertEqual(run("capabilities", "package")[1]["example"], cli.EXAMPLES["package"])
        self.assertEqual(run()[1]["version"], out["version"])
        self.assertTrue(all("example" not in c for c in run()[1]["commands"]))   # bare --help is the default listing too

    def test_usage_errors_are_json_with_exit_2(self):
        for argv in (["bogus"], ["new", "x"], ["presets", "nope"], ["facts", "--game", "mh9"], ["validate", self.path("none")]):
            code, out = run(*argv)
            self.assertEqual(code, USAGE, argv)
            self.assertFalse(out["ok"])
            self.assertTrue(out["error"])

    def test_facts_presets_tools(self):
        self.assertGreaterEqual(run("facts", "pak")[1]["count"], 5)
        self.assertEqual(run("facts", "zzzz")[1]["count"], 0)
        self.assertEqual(len(run("presets", "--adult")[1]["presets"]), 4)
        self.assertIn("options", run("presets", "armor-revealing")[1])
        self.assertIn("reframework", [t["id"] for t in run("tools")[1]["tools"]])

    def test_a_renamed_program_is_found_under_both_names(self):
        from mhforge import toolbox
        suffix = ".exe" if os.name == "nt" else ""
        for name in ("REE Pak Tool", "ree-pak-gui"):
            folder = self.path("bin " + name)
            os.makedirs(folder)
            program = os.path.join(folder, name + suffix)
            open(program, "wb").close()
            os.chmod(program, 0o755)
            with mock.patch.dict(os.environ, {"PATH": folder}):
                path, how = toolbox.locate("ree-pak-gui")
            self.assertEqual((os.path.basename(path).lower(), how), ((name + suffix).lower(), "path"))
        with mock.patch.dict(os.environ, {"PATH": self.path("empty")}):
            self.assertEqual(toolbox.locate("ree-pak-gui"), (None, None))

    def test_other_game_profiles_are_marked_unverified(self):
        code, out = run("plan", "armor", "--game", "rise")
        self.assertEqual(out["game"]["support"], "unverified")
        self.assertEqual(run("new", "W", "--preset", "armor-replace", "--game", "world", "--dir", self.path("w"), "--no-git")[0], USAGE)
        code, out = run("new", "W", "--preset", "generic", "--game", "world", "--set", "targets=chara/a.mod3", "--dir", self.path("w"), "--no-git")
        self.assertEqual(code, OK)
        self.assertEqual(project.load(self.path("w"))["options"][0]["slots"][0]["path"], "nativePC/chara/a.mod3")


def run_bytes(*argv):
    """Raw stdout of one command, as an agent reading a pipe gets it."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue().encode("utf-8")


CEILING = 8192  # bytes: a default listing an agent reads must stay under this (FLEET.md)


class AgentSurfaceTests(Base):
    def fake_index(self, mods=60, per_mod=80):
        """A large synthetic path index, so ref, ids and conflicts have far more rows than their default limits."""
        from mhforge import game
        names = [{"file": "m%d.zip" % i, "name": "Some Long Armor Mod Name Number %d" % i} for i in range(mods)]
        paths = {}
        for i in range(mods):
            for j in range(per_mod):
                p = "natives/STM/Art/Model/Character/ch03/%03d/%03d/2/ch03_%03d_%04d_mesh.mesh.241111606" % (j, i % 3, j, i)
                paths.setdefault(p, []).append(i)
                shared = "natives/STM/Art/Model/Character/ch03/%03d/000/2/tex/shared_ALBD.tex.241106027" % j
                paths.setdefault(shared, []).append(i)
        with open(scan._index_path(game.profile("wilds")), "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "game": "wilds", "built": "test", "mods": names, "paths": paths,
                       "suffixes": {"mesh.241111606": 1}, "unreadable": []}, f)

    def test_default_listings_stay_under_the_byte_ceiling_and_full_returns_more(self):
        self.fake_index()
        with mock.patch("mhforge.game.running", return_value=False):
            listings = [("capabilities",), ("capabilities", "--examples"), ("facts",), ("facts", "tex"), ("presets",),
                        ("tools",), ("api",), ("api", "imgui"), ("api", "imgui.ImGuiKey"), ("plan", "nude armor with jiggle physics"), ("ref", "ch03"), ("ids",), ("conflicts",),
                        ("doctor", "--game-dir", self.fake_game())]
            for argv in listings:
                code, raw = run_bytes(*argv)
                self.assertIn(code, (OK, ENV), argv)
                self.assertLess(len(raw), CEILING, argv)
        for argv, key in ((("ref", "ch03"), "results"), (("ids",), "ids"), (("conflicts",), "pairs"), (("facts",), "facts")):
            short, full = run(*argv)[1], run(*argv, "--full")[1]
            self.assertGreater(len(json.dumps(full[key])), len(json.dumps(short[key])), argv)
        self.assertTrue(all("fact" in f for f in run("facts", "--full")[1]["facts"]))
        self.assertTrue(all("usage" in c and c["example"] for c in run("capabilities", "--full")[1]["commands"]))

    def test_piped_json_is_one_compact_line(self):
        _, raw = run_bytes("capabilities")
        self.assertEqual(raw.count(b"\n"), 1)
        self.assertNotIn(b'": ', raw)

    def test_subcommand_help_is_that_command_in_json(self):
        _, subs = cli.build_parser()
        for name in subs:
            for flag in ("--help", "-h"):
                code, out = run(name, flag, "--json")
                self.assertEqual((code, out["command"]), (OK, name), (name, flag))
                self.assertIn("options", out)

    def test_usage_errors_name_the_next_command(self):
        code, out = run("bogus")
        self.assertEqual(code, USAGE)
        self.assertEqual((out["fix"], out["next"]), ("mhforge capabilities (lists every command)", "mhforge capabilities"))
        for argv, want in ((["new", "x"], "mhforge capabilities new"), (["set", self.path("none"), "x"], "mhforge capabilities set"),
                           (["capabilities", "nope"], "mhforge capabilities"), (["pak", "zip", "x"], "mhforge capabilities pak")):
            code, out = run(*argv)
            self.assertEqual(code, USAGE, argv)
            self.assertEqual(out["next"], want, argv)
            self.assertTrue(out["fix"].strip() and not out["fix"].endswith(" "), argv)

    def test_usage_error_from_a_real_process_is_one_envelope_with_empty_stderr(self):
        import subprocess
        import sys
        boot = "import sys;sys.path.insert(0,'src');from mhforge.cli import main;sys.exit(main())"
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for argv, want in ((["bogus", "--json"], "mhforge capabilities"), (["new", "x", "--json"], "mhforge capabilities new")):
            r = subprocess.run([sys.executable, "-I", "-S", "-c", boot, *argv], cwd=root, capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=120)
            self.assertEqual((r.returncode, r.stderr), (USAGE, b""), argv)
            out = json.loads(r.stdout.decode("utf-8"))
            self.assertEqual((out["ok"], out["next"]), (False, want))
            self.assertTrue(out["error"] and out["fix"])

    def test_doctor_reports_installed_skill_drift_by_content(self):
        home = self.path("user")
        src = os.path.join(cli.ROOT, "skills", "monsterhunter-forge", "SKILL.md")
        claude = os.path.join(home, ".claude", "skills", "monsterhunter-forge")
        os.makedirs(claude)
        os.makedirs(os.path.join(home, ".agents", "skills"))
        with open(src, "rb") as f:
            body = f.read()
        with open(os.path.join(claude, "SKILL.md"), "wb") as f:
            f.write(body.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))  # other line endings, same content
        with mock.patch.dict(os.environ, {"USERPROFILE": home}):
            code, out = run("doctor")
            self.assertEqual(code, ENV)  # no game in tests; skill drift never changes the exit code
            sk = out["groups"]["skills"]
            self.assertEqual({c["agent"]: c["state"] for c in sk["copies"]}, {"claude": "current", "agents": "missing"})
            self.assertFalse(sk["ok"])
            self.assertIn("Install.ps1", sk["fix"])
            self.assertIn("-ExecutionPolicy Bypass", sk["fix"])  # runs where the policy blocks unsigned scripts
            shutil.copytree(claude, os.path.join(home, ".agents", "skills", "monsterhunter-forge"))
            self.assertTrue(run("doctor")[1]["groups"]["skills"]["ok"])
            with open(os.path.join(claude, "SKILL.md"), "ab") as f:
                f.write(b"\nold text\n")
            sk = run("doctor")[1]["groups"]["skills"]
            self.assertEqual(({c["agent"]: c["state"] for c in sk["copies"]}, sk["ok"]), ({"claude": "stale", "agents": "current"}, False))
            os.makedirs(self.path("empty"))
            with mock.patch.dict(os.environ, {"USERPROFILE": self.path("empty")}):
                self.assertEqual(run("doctor")[1]["groups"]["skills"], {"ok": True, "source_sha256": sk["source_sha256"], "copies": []})

    def test_doctor_names_a_configured_game_folder_that_is_gone(self):
        with mock.patch.dict(os.environ, {"MHFORGE_GAME_DIR": self.path("gone")}):
            code, out = run("doctor")
        self.assertEqual(code, ENV)
        self.assertTrue(out["groups"]["forge"]["ok"])
        self.assertIn("gone", out["groups"]["game"]["warning"])
        self.assertIn("MHFORGE_GAME_DIR", out["groups"]["game"]["fix"])

    def test_commands_named_in_the_agent_docs_exist(self):
        import re
        _, subs = cli.build_parser()
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for doc in ("AGENTS.md", "README.md", os.path.join("skills", "monsterhunter-forge", "SKILL.md"), os.path.join("docs", "PLAYBOOK.md")):
            with open(os.path.join(root, doc), encoding="utf-8") as f:
                named = set(re.findall(r"(?:`|^)mhforge ([a-z][a-z-]*)", f.read(), re.M))  # inline code and code-block lines
            self.assertTrue(named, doc)
            self.assertFalse(named - set(subs), doc)


if __name__ == "__main__":
    unittest.main()
