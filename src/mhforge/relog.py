"""Read REFramework's log: which build ran, which scripts and paks it loaded, and every error with its source."""
import collections
import os
import re

from .core import CliError, ENV

# [2026-12-01 22:05:51.845] [REFramework] [info] message
_LINE = re.compile(r"^\[([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2})\.[0-9]+\] \[([^\]]+)\] \[(\w+)\] (.*)$")


def analyze(log_path, script=None, tail=15):
    if not log_path or not os.path.isfile(log_path):
        raise CliError("no REFramework log found", ENV,
                       fix="REFramework writes re2_framework_log.txt into the game folder when the game starts with it installed")
    meta, scripts, paks, errors, mine = {}, [], [], [], []
    redirects = set()
    first = last = crashed = None
    want = script.lower() if script else None
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            m = _LINE.match(raw.rstrip("\n"))
            if not m:
                if errors and raw.strip() and len(errors[-1]["message"]) < 600:
                    errors[-1]["message"] += " | " + raw.strip()[:200]
                continue
            when, source, level, msg = m.groups()
            first = first or when
            last = when
            for key, pat in (("tag", r"^Tag: (\S+)"), ("commit", r"^Commit hash: (\w+)"), ("build_date", r"^Build date: (\S+)"),
                             ("game", r"^Game name: (\S+)"), ("tdb_version", r"TDB Version: ([0-9]+)")):
                if key not in meta:
                    mm = re.search(pat, msg)
                    if mm:
                        meta[key] = mm.group(1)
            mm = re.search(r"Running script (.+?)\.\.\.$", msg)
            if mm:
                scripts.append(os.path.basename(mm.group(1).replace("\\", "/")))
            mm = re.search(r"Cached custom pak with name: (\S+)", msg)
            if mm and mm.group(1) not in paks:
                paks.append(mm.group(1))
            mm = re.search(r"Redirecting load of (\S+) to custom pak at path: (.+)$", msg)
            if mm:
                redirects.add((mm.group(1), os.path.basename(mm.group(2).replace("\\", "/"))))
            if "Attempting to write dump" in msg:
                crashed = when
            # a config file a script has not written yet: REFramework logs the failed read, the script falls back to defaults
            first_run = level == "error" and "Failed to load file" in msg and "unexpected end of input" in msg
            if level in ("error", "critical") and not first_run:
                errors.append({"time": when, "source": source, "message": msg[:400]})
            if want and want in msg.lower():
                mine.append({"time": when, "level": "note" if first_run else level, "message": msg[:400]})
    groups = collections.Counter()
    for e in errors:
        mm = re.search(r"([\w .\-']+\.lua)", e["message"]) or re.search(r"file ([\w\\/ .\-']+\.json)", e["message"])
        groups[mm.group(1).replace("\\", "/") if mm else "[%s] %s" % (e["source"], re.sub(r"0x[0-9a-fA-F]+|[0-9]+", "#", e["message"])[:70])] += 1
    out = {"log": log_path, "session": {"start": first, "end": last}, "reframework": meta,
           "scripts_run": scripts, "mod_paks_loaded": paks,
           "pak_redirects": [{"slot": a, "pak": b} for a, b in sorted(redirects)],
           "errors": len(errors), "error_groups": [{"what": k, "count": n} for k, n in groups.most_common(15)],
           "last_errors": errors[-tail:]}
    if crashed:
        out["crashed"] = {"time": crashed, "note": "the game crashed in this session (REFramework wrote reframework_crash.dmp). "
                          "Many REFramework 'Failed to find' errors before it mean the REFramework build is older than the game: "
                          "install the latest nightly; if it already is the latest, REFramework has not caught up with the game update yet and the wait is on its side. To clear a mod of blame, uninstall it and start the game again"}
    if want:
        ran = [s for s in scripts if want in s.lower()]
        errs = [x for x in mine if x["level"] in ("error", "critical")]
        out["script"] = {"query": script, "ran": bool(ran), "files": ran, "lines": mine[-tail:], "errors": len(errs),
                         "verdict": "not run: REFramework never loaded a script matching '%s' in this session" % script if not ran
                         else ("loaded with %d error line(s)" % len(errs) if errs else "loaded, no error line mentions it")}
        notes = [x for x in mine if x["level"] == "note"]
        if notes:
            out["script"]["notes"] = "%d read(s) of a config file that does not exist yet: normal until the script saves its settings once" % len(notes)
    return out
