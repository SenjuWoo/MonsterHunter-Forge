"""Build the release asset: python -I tools/build_release.py [--out <folder>] [--allow-dirty]

Writes, into dist/ by default:
  monsterhunter-forge-<version>.zip   the runtime payload under one top folder (unzip, run Install.ps1)
  SHA256SUMS                          sha256 of the zip, `sha256sum -c` format
  RELEASE-NOTES.md                    the top CHANGELOG.md entry, for `gh release create --notes-file`

The payload is every file Git tracks at HEAD, minus maintainer records (MAINTAINER_ONLY). Text files get the line
ending .gitattributes names (CRLF for .ps1/.cmd, LF otherwise), whatever the working copy holds; binary files ship
as they are. The zip is reproducible: sorted entries,
every timestamp set to the HEAD commit time. A dirty tree is refused unless --allow-dirty (tests use it).
Standard library only.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "monsterhunter-forge"
# Maintainer records and repository plumbing: they stay in Git, not in what a user installs.
MAINTAINER_ONLY = ("STATE.md", "PLAN.md", "QUALITY.md", "WORKSPACE_OWNERSHIP.md", "upstreams.json", ".gitignore", ".gitattributes", ".github/")


def git(*args):
    r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def version():
    with open(os.path.join(ROOT, "src", "mhforge", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'__version__ = "([^"]+)"', f.read()).group(1)


def manifest(trial=False):
    """Relative posix paths that ship, sorted. A trial build (dirty tree) also takes new files Git does not ignore."""
    files = [p for p in git("ls-files", "-z", *(("--cached", "--others", "--exclude-standard") if trial else ())).split("\0") if p]
    return sorted(p for p in set(files) if os.path.isfile(os.path.join(ROOT, *p.split("/")))
                  and not any(p == m or (m.endswith("/") and p.startswith(m)) for m in MAINTAINER_ONLY))


def eols(files):
    """Line ending each file must ship with, from .gitattributes: 'crlf', 'lf' or None (binary, left as is)."""
    r = subprocess.run(["git", "-C", ROOT, "check-attr", "-z", "--stdin", "eol", "text", "binary"], input="\0".join(files) + "\0",
                       capture_output=True, text=True, encoding="utf-8")
    parts, attrs = r.stdout.split("\0"), {}
    for i in range(0, len(parts) - 2, 3):
        attrs.setdefault(parts[i], {})[parts[i + 1]] = parts[i + 2]
    out = {}
    for p in files:
        a = attrs.get(p, {})
        binary = a.get("binary") == "set" or a.get("text") == "unset"
        out[p] = None if binary else ("crlf" if a.get("eol") == "crlf" else "lf")
    return out


def payload(rel, eol):
    with open(os.path.join(ROOT, *rel.split("/")), "rb") as f:
        blob = f.read()
    if eol is None or b"\0" in blob[:8000]:
        return blob
    blob = blob.replace(b"\r\n", b"\n")
    return blob.replace(b"\n", b"\r\n") if eol == "crlf" else blob


def notes(ver):
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"^## %s\b.*?$\n(.*?)(?=^## |\Z)" % re.escape(ver), text, re.M | re.S)
    if not m:
        raise SystemExit("CHANGELOG.md has no '## %s' entry" % ver)
    return "## %s\n\n%s\n" % (ver, m.group(1).strip())


def build(out, allow_dirty=False):
    if not allow_dirty and git("status", "--porcelain").strip():
        raise SystemExit("the working tree is not clean: commit first (or --allow-dirty for a trial build)")
    ver = version()
    stamp = time.gmtime(max(int(git("log", "-1", "--format=%ct").strip()), 315532800 + 86400))[:6]  # zip dates start at 1980
    os.makedirs(out, exist_ok=True)
    archive = os.path.join(out, "%s-%s.zip" % (NAME, ver))
    top = "%s-%s/" % (NAME, ver)
    files = manifest(trial=allow_dirty)
    eol = eols(files)
    with zipfile.ZipFile(archive + ".tmp", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in files:
            info = zipfile.ZipInfo(top + rel, stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, payload(rel, eol[rel]))
    os.replace(archive + ".tmp", archive)
    with open(archive, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(out, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
        f.write("%s  %s\n" % (digest, os.path.basename(archive)))
    with open(os.path.join(out, "RELEASE-NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(notes(ver))
    return {"version": ver, "archive": archive, "sha256": digest, "files": len(files), "bytes": os.path.getsize(archive)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--allow-dirty", action="store_true")
    a = ap.parse_args()
    r = build(a.out, a.allow_dirty)
    print("%(archive)s  %(files)d files  %(bytes)d bytes  sha256 %(sha256)s" % r)
    sys.exit(0)
