"""Checks against a real Monster Hunter Wilds install. Skipped where the game is not installed (CI).
Read-only: nothing is written outside a temp folder."""
import collections
import glob
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from mhforge import formats, game, pak, relog, scan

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
        for kind, want in PROF["suffix"].items():
            if suffix[kind]:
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
