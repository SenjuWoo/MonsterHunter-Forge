"""Checks a REFramework Lua script without running it.

Errors (the script cannot load): unbalanced blocks or brackets, a syntax error reported by a real parser when
StyLua is on PATH. Warnings (worth a look, never a failure): a call to a member the forge's API list does not
know, an API REFramework removed, a per-frame callback without pcall.
"""
import difflib
import re
import shutil
import subprocess

from .core import data

_OPEN = {"function", "if", "do", "repeat"}
_CLOSE = {"end", "until"}


def strip(code):
    """Code with comments and string contents blanked, line structure kept."""
    out, i, n = [], 0, len(code)

    def blank(s):
        return "".join(c if c == "\n" else " " for c in s)

    while i < n:
        c = code[i]
        if code.startswith("--", i):
            m = re.match(r"--\[(=*)\[", code[i:])
            if m:
                end = code.find("]" + m.group(1) + "]", i + m.end())
                end = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = code.find("\n", i)
                end = n if end < 0 else end
            out.append(blank(code[i:end]))
            i = end
        elif c == "[" and re.match(r"\[(=*)\[", code[i:]):
            m = re.match(r"\[(=*)\[", code[i:])
            end = code.find("]" + m.group(1) + "]", i + m.end())
            end = n if end < 0 else end + len(m.group(1)) + 2
            out.append('""' + blank(code[i + 2:end]))
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and code[j] != c and code[j] != "\n":
                j += 2 if code[j] == "\\" else 1
            out.append('""' + blank(code[i + 2:min(j + 1, n)]))
            i = min(j + 1, n)
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _line(code, pos):
    return code.count("\n", 0, pos) + 1


def lint(code, name="script.lua", use_parser=True):
    api = data("lua-api")
    clean = strip(code)
    errors, warnings = [], []

    depth, stack = 0, []
    for m in re.finditer(r"\b(function|if|do|repeat|end|until)\b", clean):
        w = m.group(1)
        if w in _OPEN:
            stack.append((w, _line(clean, m.start())))
        elif stack:
            stack.pop()
        else:
            errors.append({"line": _line(clean, m.start()), "message": "'%s' closes nothing" % w})
    for w, ln in stack[-3:]:
        errors.append({"line": ln, "message": "'%s' opened here is never closed" % w})
    pairs = {")": "(", "]": "[", "}": "{"}
    bstack = []
    for m in re.finditer(r"[()\[\]{}]", clean):
        ch = m.group()
        if ch in "([{":
            bstack.append((ch, m.start()))
        elif not bstack or bstack[-1][0] != pairs[ch]:
            errors.append({"line": _line(clean, m.start()), "message": "unmatched '%s'" % ch})
            break
        else:
            bstack.pop()
    else:
        for ch, pos in bstack[-2:]:
            errors.append({"line": _line(clean, pos), "message": "'%s' is never closed" % ch})

    tables = api["tables"]
    seen = set()
    for m in re.finditer(r"(?<![\w.:])(%s)[.:]([A-Za-z_]\w*)" % "|".join(tables), clean):
        t, member = m.groups()
        if member not in tables[t] and (t, member) not in seen:
            # A local of the same name (local json = require ...) shadows the global: say so instead of guessing.
            shadow = re.search(r"\blocal\s+(?:[\w, ]*\b)?%s\b" % t, clean)
            if not shadow:
                seen.add((t, member))
                near = difflib.get_close_matches(member, tables[t], 3, 0.6)
                warnings.append({"line": _line(clean, m.start()), "message": "REFramework registers no %s.%s: calling it is a runtime error%s" % (
                    t, member, "; close names: " + ", ".join(near) if near else " (mhforge api %s lists what exists)" % t)})
    for bad, why in api.get("removed", {}).items():
        m = re.search(r"(?<![\w.])%s\b" % re.escape(bad), clean)
        if m:
            warnings.append({"line": _line(clean, m.start()), "message": "%s: %s" % (bad, why)})
    if re.search(r"\bre\.on_frame\b", clean) and not re.search(r"\bpcall\b", clean):
        warnings.append({"line": 1, "message": "re.on_frame without pcall: one runtime error repeats every frame in the log"})

    parser = None
    if use_parser and not errors:
        exe = shutil.which("stylua")
        if exe:
            try:
                r = subprocess.run([exe, "--check", "--syntax", "lua54", "-"], input=code.encode("utf-8"), capture_output=True,
                                   timeout=60, creationflags=0x08000000 if hasattr(subprocess, "CREATE_NO_WINDOW") else 0)
                parser = "stylua"
                err = r.stderr.decode("utf-8", "replace")
                if r.returncode == 2 and "error parsing" in err:
                    for pm in re.finditer(r"- (.+?) \((\d+):\d+ to", err):
                        errors.append({"line": int(pm.group(2)), "message": "syntax: " + pm.group(1)})
                    if not errors:
                        errors.append({"line": 1, "message": "syntax error: " + err.strip().splitlines()[-1][:200]})
            except (OSError, subprocess.SubprocessError):
                parser = None
    return {"file": name, "ok": not errors, "errors": errors, "warnings": warnings,
            "syntax_check": parser or ("block and bracket balance (errors found before the parser was needed)" if errors and use_parser and shutil.which("stylua")
                                       else "block and bracket balance only (StyLua not found or switched off: install it for a real parse)")}
