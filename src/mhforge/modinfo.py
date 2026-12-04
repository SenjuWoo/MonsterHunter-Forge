"""modinfo.ini: the small key=value file Fluffy Mod Manager reads beside each installable folder.

Keys are matched without regard to case when read and written in the spelling the installed mods use.
"""
ORDER = ["name", "version", "description", "author", "category", "screenshot", "homepage", "NameAsBundle", "AddonFor",
         "DummyMod"]
_CANON = {k.lower(): k for k in ORDER}


def parse(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";", "[")) or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[_CANON.get(k.strip().lower(), k.strip())] = v.strip()
    return out


def render(fields):
    """CRLF text: Fluffy is a Windows tool and every shipped modinfo.ini uses it."""
    keys = [k for k in ORDER if fields.get(k) not in (None, "")] + sorted(k for k in fields if k not in ORDER and fields[k] not in (None, ""))
    return "".join("%s=%s\r\n" % (k, str(fields[k]).replace("\r", " ").replace("\n", " ")) for k in keys)
