"""Checks against a real Monster Hunter Wilds install. Skipped where the game is not installed (CI).
Read-only: nothing is written outside a temp folder."""
import collections
import glob
import json
import os
import random
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from mhforge import convert, formats, game, gamepak, mdf, msg, names, pak, relog, scan, tex, toolbox

PROF = game.profile("wilds")
try:
    GAME = game.find_game(PROF)
except Exception:
    GAME = None


@unittest.skipUnless(GAME, "Monster Hunter Wilds is not installed")
class RealInstall(unittest.TestCase):
    def test_game_paks_are_encrypted_and_only_their_header_is_read(self):
        toc = pak.read_toc(os.path.join(GAME, "re_chunk_000.pak"))
        self.assertEqual((toc["version"][0], toc["encrypted"], toc["entries"]), ("4", True, []))
        self.assertGreater(toc["files"], 100000)

    def test_mod_paks_have_the_layout_the_writer_produces(self):
        paks = glob.glob(os.path.join(GAME, "pak_mods", "*.pak"))
        if not paks:
            self.skipTest("no mod paks installed")
        for p in paks:
            toc = pak.read_toc(p)
            self.assertEqual((toc["version"], toc["feature"], toc["fingerprint"]), ("4.0", 0, 0), p)
            at = pak.HEADER.size + pak.ENTRY.size * toc["files"]
            for e in toc["entries"]:
                self.assertEqual((e["offset"], e["compression"], e["checksum"]), (at, "none", 0), p)
                at += e["stored"]
            self.assertEqual(at, toc["size"], p)

    def test_reframework_state_and_log(self):
        rf = game.reframework(GAME, PROF)
        if not rf["ran"]:
            self.skipTest("REFramework has not run here")
        self.assertTrue(rf["installed"])
        r = relog.analyze(rf["log"])
        self.assertEqual(r["reframework"].get("game"), PROF["reframework_game_name"])
        self.assertTrue(r["reframework"].get("tdb_version", "").isdigit())

    def test_local_mods_agree_with_the_profile(self):
        """The suffix table, the part digits and the physics-option fact, recounted on this machine's mods."""
        archives = scan.mod_archives(GAME, PROF)
        if len(archives) < 5:
            self.skipTest("too few mod archives to count")
        suffix, part, phys = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.Counter()
        words = {"arm": "arm", "torso": "body", "head": "helm", "helm": "helm", "leg": "leg", "waist": "waist"}
        for a in archives[:60]:
            with zipfile.ZipFile(a) as z:
                for n in z.namelist():
                    kind, version = formats.split_versioned(n)
                    if not kind:
                        continue
                    suffix[kind][version] += 1
                    opt = n[:n.lower().find("natives/")].lower() if "natives/" in n.lower() else ""
                    ch = formats.character_path(n)
                    if ch and ch["group"] == "ch03":
                        for w, name in words.items():
                            if re.search(r"\b%ss?\b" % w, opt):
                                part[str(ch["part"])][name] += 1
                    if re.search(r"\bphys", opt):
                        phys[kind] += 1
        with gamepak.if_ready(PROF) as gf:
            live = gf.suffixes() if gf else {}
        for kind, want in PROF["suffix"].items():
            if suffix[kind] and live.get(kind) != want:  # the game itself outranks a count over mods, which can be out of date
                self.assertEqual(suffix[kind].most_common(1)[0][0], want, "suffix of .%s moved: update data/games.json" % kind)
        for digit, counts in part.items():
            if digit in PROF["armor_parts"] and sum(counts.values()) > 50:
                self.assertEqual(counts.most_common(1)[0][0], PROF["armor_parts"][digit], "part digit %s" % digit)
        if sum(phys.values()) > 50:
            self.assertGreater((phys["chain2"] + phys["clsp"]) / sum(phys.values()), 0.6, dict(phys))

    def test_index_of_real_archives(self):
        tmp = tempfile.mkdtemp(prefix="mhforge-real-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {"MHFORGE_HOME": tmp}):
            idx = scan.build_index(GAME, PROF)
            if not idx["mods"]:
                self.skipTest("no mod archives")
            self.assertEqual(idx["unreadable"], [])
            self.assertTrue(scan.ids(PROF)["ids"] or not any("/ch03/" in p for p in idx["paths"]))


@unittest.skipUnless(GAME, "Monster Hunter Wilds is not installed")
class RealFiles(unittest.TestCase):
    """The game's own files through every reader. Needs the tools and an index: mhforge tools --install, mhforge game info."""

    @classmethod
    def setUpClass(cls):
        cls.ctx = gamepak.if_ready(PROF)
        cls.gf = cls.ctx.__enter__()
        cls.addClassCleanup(cls.ctx.__exit__, None, None, None)
        if not cls.gf:
            raise unittest.SkipTest("the game's files are not indexed on this machine")

    def sample(self, kind, count):
        rows = self.gf.find((), kind)[1]
        return [(r["path"], self.gf.read(r["path"])) for r in random.Random(4).sample(rows, min(count, len(rows)))]

    def test_the_profile_has_the_versions_the_game_uses(self):
        live = self.gf.suffixes()
        self.assertEqual({k: live[k] for k in PROF["suffix"]}, PROF["suffix"])

    def test_materials_and_text_survive_the_round_trip(self):
        for path, blob in self.sample("mdf2", 60):
            self.assertTrue(mdf.decode(blob)[1], path)
        for path, blob in self.sample("msg", 40):
            self.assertTrue(msg.decode(blob)[1], path)

    @unittest.skipUnless(toolbox.locate("rsz-types")[0], "no type list")
    def test_data_files_survive_the_round_trip(self):
        for path, blob in self.sample("user", 80):
            self.assertTrue(convert.decode(blob, path)[1], path)
        good = sum(convert.decode(blob, path)[1] for path, blob in self.sample("pfb", 40))
        self.assertGreaterEqual(good, 39)

    @unittest.skipUnless(toolbox.locate("re-mesh-editor")[0], "no GDeflate library")
    def test_textures_keep_their_pixels(self):
        for path, blob in self.sample("tex", 25):
            if tex.info(blob)["width"] <= 2048:
                dds = tex.to_dds(blob)
                self.assertEqual(tex.to_dds(tex.from_dds(dds)), dds, path)

    @unittest.skipUnless(toolbox.locate("rsz-types")[0], "no type list")
    def test_names_lead_to_files_that_exist(self):
        for word, kind, part in (("Rathalos", "monster", "/ch90/"), ("Alma", "character", "/ch04/"), ("Hope", "armor", "/ch03/001/")):
            text = json.dumps(names.find(self.gf, [word], kind, 5))
            paths = re.findall(r'"([^"]+\.mesh)"', text)
            self.assertTrue(any(part in "/" + p for p in paths), (word, text[:300]))
            for p in paths[:5]:
                self.assertTrue(self.gf.resolve(p), p)
