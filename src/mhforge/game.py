"""Find the installed game and read its modding state. Everything here is read-only."""
import os
import re

from .core import CliError, ENV, USAGE, data

ENV_GAME = "MHFORGE_GAME_DIR"
ENV_PROFILE = "MHFORGE_GAME"


def profiles():
    return data("games")["games"]


def profile(game_id=None):
    gid = (game_id or os.environ.get(ENV_PROFILE) or data("games")["default"]).lower()
    for g in profiles():
        if gid == g["id"] or gid in g.get("aliases", []):
            return g
    raise CliError("unknown game profile: %s" % gid, USAGE,
                   fix="one of: %s (example: mhforge doctor --game wilds)" % ", ".join(g["id"] for g in profiles()))


def steam_libraries():
    """Steam library folders from the registry and libraryfolders.vdf; empty off Windows or without Steam."""
    roots = []
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for name in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(os.path.normpath(winreg.QueryValueEx(k, name)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    libs = []
    for r in roots:
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf):
            with open(vdf, encoding="utf-8", errors="replace") as f:
                for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                    libs.append(os.path.normpath(m.group(1).replace("\\\\", "\\")))
        libs.append(r)
    seen, out = set(), []
    for p in libs:
        if p.lower() not in seen and os.path.isdir(p):
            seen.add(p.lower())
            out.append(p)
    return out


def find_game(prof, explicit=None):
    """The game folder: --game-dir, then MHFORGE_GAME_DIR, then every Steam library. None when not installed."""
    for cand in (explicit, os.environ.get(ENV_GAME)):
        if cand:
            if os.path.isfile(os.path.join(cand, prof["exe"])):
                return os.path.normpath(cand)
            raise CliError("no %s in %s" % (prof["exe"], cand), ENV,
                           fix="point --game-dir (or %s) at the folder that holds %s" % (ENV_GAME, prof["exe"]))
    for lib in steam_libraries():
        cand = os.path.join(lib, "steamapps", "common", prof["steam_folder"])
        if os.path.isfile(os.path.join(cand, prof["exe"])):
            return cand
    return None


def require_game(prof, explicit=None):
    g = find_game(prof, explicit)
    if not g:
        raise CliError("%s is not installed in any Steam library" % prof["title"], ENV,
                       fix="pass --game-dir \"<folder with %s>\" or set %s" % (prof["exe"], ENV_GAME))
    return g


def steam_build(game_dir, prof):
    acf = os.path.join(os.path.dirname(os.path.dirname(game_dir)), "appmanifest_%s.acf" % prof["steam_appid"])
    if not os.path.isfile(acf):
        return None
    with open(acf, encoding="utf-8", errors="replace") as f:
        m = re.search(r'"buildid"\s+"(\d+)"', f.read())
    return m.group(1) if m else None


def _real_file(path):
    """A file counts when it resolves to real bytes: mod managers deploy symlinks whose own size reads 0."""
    try:
        return os.path.isfile(path) and os.path.getsize(os.path.realpath(path)) > 0
    except OSError:
        return False


def reframework(game_dir, prof):
    """REFramework state from its loader DLL and its last log. No log means it never ran here."""
    out = {"installed": _real_file(os.path.join(game_dir, "dinput8.dll")), "log": None, "ran": False}
    link = os.path.join(game_dir, "dinput8.dll")
    if os.path.islink(link):
        out["deployed_by_link"] = os.path.realpath(link)
    exe = os.path.join(game_dir, prof["exe"])
    try:  # the loader hooks the game by pattern: a build older than the game's last update often fails to
        out["older_than_game"] = os.path.getmtime(os.path.realpath(link)) < os.path.getmtime(exe)
    except OSError:
        pass
    log = os.path.join(game_dir, prof.get("reframework_log", "re2_framework_log.txt"))
    if not os.path.isfile(log):
        return out
    out["log"] = log
    want = {"tag": r"\] Tag: (\S+)", "commit": r"Commit hash: (\w+)", "commits_past_tag": r"Commits past tag: (\d+)",
            "build_date": r"Build date: (\S+)", "game_name": r"Game name: (\S+)", "tdb_version": r"TDB Version: (\d+)"}
    with open(log, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f):
            for k, pat in list(want.items()):
                m = re.search(pat, line)
                if m:
                    out[k] = m.group(1)
                    del want[k]
            if not want or i > 4000:
                break
    out["ran"] = "tag" in out or "commit" in out
    return out


def pak_slots(game_dir):
    """Vanilla pak families and the highest patch number of each, plus what sits in pak_mods."""
    fam = {}
    for n in os.listdir(game_dir):
        m = re.fullmatch(r"(re_chunk_\d+\.pak(?:\.sub_\d+\.pak)?)(?:\.patch_(\d+)\.pak)?", n)
        if m:
            fam[m.group(1)] = max(fam.get(m.group(1), 0), int(m.group(2) or 0))
    mods_dir = os.path.join(game_dir, "pak_mods")
    mods = sorted(n for n in os.listdir(mods_dir) if n.lower().endswith(".pak")) if os.path.isdir(mods_dir) else []
    return {"families": fam, "pak_mods": mods, "pak_mods_dir": mods_dir if os.path.isdir(mods_dir) else None}


def managers(game_dir, prof):
    """Mod managers seen at this install: Fluffy Mod Manager (in the game folder) and Vortex staging."""
    out = {}
    fluffy_mods = os.path.join(game_dir, "Games", prof["fluffy_game"], "Mods")
    if _real_file(os.path.join(game_dir, "Modmanager.exe")) or os.path.isdir(fluffy_mods):
        out["fluffy"] = {"mods_dir": fluffy_mods if os.path.isdir(fluffy_mods) else None,
                         "mods_active": os.path.isfile(os.path.join(game_dir, "ModdedByFluffyModManager.txt"))}
    appdata = os.environ.get("APPDATA")
    staging = os.path.join(appdata, "Vortex", prof["vortex_id"], "mods") if appdata else None
    if staging and os.path.isdir(staging):
        out["vortex"] = {"staging": staging}
    return out


def running(prof):
    """True when the game process is up (deploying into a running game is refused)."""
    try:
        import subprocess
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + prof["exe"], "/FO", "CSV", "/NH"],
                           capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        return prof["exe"].lower() in r.stdout.lower()
    except Exception:
        return False
