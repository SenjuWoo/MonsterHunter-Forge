"""Repository checks that need the Git checkout: public-text guard and the release archive's contents.
Both skip in an unpacked release (no .git), where there is nothing tracked to guard and nothing to build."""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_CHECKOUT = os.path.isdir(os.path.join(ROOT, ".git")) and shutil.which("git")


def tracked():
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8")
    return [p for p in r.stdout.split("\0") if p]


def builder():
    spec = importlib.util.spec_from_file_location("build_release", os.path.join(ROOT, "tools", "build_release.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(IS_CHECKOUT, "not a Git checkout")
class PublicText(unittest.TestCase):
    """Public tracked text names only the published owner: no personal home path, Windows user name or drive layout."""

    def leaks(self):
        sep = "\\"
        rules = [
            ("home folder path", re.compile(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\s]+")),
            ("home folder path", re.compile(r"(?i)/(?:c/)?users/[a-z0-9._-]+/(?:appdata|desktop|documents|downloads)")),
            ("drive layout", re.compile(r"(?i)(?<![a-z0-9])[a-z]:" + re.escape(sep) + r"[^\s\"'`<>|*?]+" + re.escape(sep))),
        ]
        me = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(me) >= 3:
            rules.append(("this PC's user name", re.compile(r"(?i)(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(me))))
        here = os.path.dirname(ROOT)
        if len(here) > 3:
            rules.append(("this checkout's location", re.compile(re.escape(here), re.I)))
        return rules

    def test_tracked_text_has_no_personal_paths_or_names(self):
        rules, found = self.leaks(), []
        for rel in tracked():
            path = os.path.join(ROOT, *rel.split("/"))
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as f:
                blob = f.read()
            if b"\0" in blob[:4096]:
                continue  # binary
            text = blob.decode("utf-8", errors="replace")
            for what, rx in rules:
                m = rx.search(text)
                if m:
                    found.append("%s: %s (%r)" % (rel, what, m.group(0)[:60]))
        self.assertEqual(found, [])

    def test_owner_handle_is_the_only_one_in_project_links(self):
        for rel in ("README.md", "SECURITY.md", "uabs-companion.json", ".github/ISSUE_TEMPLATE/config.yml"):
            with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8") as f:
                owners = set(re.findall(r"github\.com/([A-Za-z0-9-]+)/MonsterHunter-Forge", f.read()))
            self.assertLessEqual(owners, {"SenjuWoo"}, rel)


@unittest.skipUnless(IS_CHECKOUT, "not a Git checkout")
class ReleaseArchive(unittest.TestCase):
    def test_archive_ships_every_documented_runtime_file_and_no_maintainer_records(self):
        b = builder()
        out = tempfile.mkdtemp(prefix="mhforge-release-")
        self.addCleanup(shutil.rmtree, out, True)
        r = b.build(out, allow_dirty=True)
        top = "monsterhunter-forge-%s/" % r["version"]
        with zipfile.ZipFile(r["archive"]) as z:
            names = {n[len(top):] for n in z.namelist() if n.startswith(top)}
            self.assertEqual(len(names), len(z.namelist()), "every entry sits under one top folder")
            # line endings follow .gitattributes, not the working copy: CRLF for the launchers, LF for the rest
            for rel in ("mhforge.cmd", "Install.ps1"):
                blob = z.read(top + rel)
                self.assertEqual(blob.count(b"\r\n"), blob.count(b"\n"), rel)
            for rel in ("tests/test_agent_contract.py", "AGENTS.md", "src/mhforge/cli.py"):
                self.assertNotIn(b"\r\n", z.read(top + rel), rel)
        must = {"forge_mcp.py", "mhforge.cmd", "Install.ps1", "Uninstall.ps1", "AGENTS.md", "CLAUDE.md", "README.md", "LICENSE",
                "THIRD-PARTY.md", "CHANGELOG.md", "uabs-companion.json", "pyproject.toml", "docs/COMMANDS.md", "docs/PLAYBOOK.md",
                "skills/monsterhunter-forge/SKILL.md", "tests/run_tests.py", "tools/gen_docs.py", "tools/build_release.py"}
        for folder in ("src/mhforge", "data", "templates/lua", "tests"):
            must |= {"%s/%s" % (folder, f) for f in os.listdir(os.path.join(ROOT, *folder.split("/")))
                     if os.path.isfile(os.path.join(ROOT, *folder.split("/"), f)) and not f.endswith(".pyc")}
        # every repository file the user-facing docs point at ships too
        for doc in ("README.md", "AGENTS.md", "skills/monsterhunter-forge/SKILL.md", "docs/PLAYBOOK.md"):
            with open(os.path.join(ROOT, *doc.split("/")), encoding="utf-8") as f:
                for ref in re.findall(r"[A-Za-z0-9_./-]+\.(?:md|py|ps1|cmd|json)\b", f.read()):
                    ref = ref.lstrip("./")
                    if os.path.isfile(os.path.join(ROOT, *ref.split("/"))) and not ref.startswith(b.MAINTAINER_ONLY):
                        must.add(ref)
        self.assertEqual(sorted(must - names), [])
        for gone in ("STATE.md", "PLAN.md", "QUALITY.md", "WORKSPACE_OWNERSHIP.md", ".gitignore"):
            self.assertNotIn(gone, names)
        self.assertFalse([n for n in names if n.startswith(".github/")])
        with open(os.path.join(out, "SHA256SUMS"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "%s  %s\n" % (r["sha256"], os.path.basename(r["archive"])))
        with open(os.path.join(out, "RELEASE-NOTES.md"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("## %s\n" % r["version"]))
        again = b.build(os.path.join(out, "again"), allow_dirty=True)
        self.assertEqual(again["sha256"], r["sha256"], "two builds of the same tree are identical")


if __name__ == "__main__":
    unittest.main()
