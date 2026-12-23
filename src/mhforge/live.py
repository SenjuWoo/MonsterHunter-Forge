"""The running game as a tool: start it, run Lua inside it and get the answer back, dump its method list, close it again.

A small script (bridge.lua) goes into reframework/autorun while a live session is open. It exchanges two JSON files with
this process in reframework/data/mhforge/. `live stop` removes the script and that folder, and closes the game only when
`live start` was what started it."""
import json
import os
import shutil
import subprocess
import time
import uuid

from . import deploy, game, project, relog, tdb
from .core import CliError, ENV, FAIL, OK, USAGE, read_json, walk_files, write_json
from .scan import home

EXAMPLES = {"live": "mhforge live run --code \"return sdk.get_managed_singleton('app.PlayerManager')\""}
BRIDGE = "mhforge_bridge.lua"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _paths(gdir):
    ref = os.path.join(gdir, "reframework")
    return os.path.join(ref, "autorun", BRIDGE), os.path.join(ref, "data", "mhforge")


def _state_path():
    return os.path.join(home(), "live.json")


def _state():
    return read_json(_state_path()) if os.path.isfile(_state_path()) else {}


def pids(prof):
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + prof["exe"], "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    rows = [ln.split('","') for ln in r.stdout.splitlines() if ln.startswith('"')]
    return [int(x[1]) for x in rows if x[0].strip('"').lower() == prof["exe"].lower()]


def _place_bridge(gdir):
    script, data = _paths(gdir)
    if not os.path.isdir(os.path.dirname(os.path.dirname(script))):
        raise CliError("REFramework is not installed in the game folder", ENV, fix="mhforge doctor shows what is missing")
    os.makedirs(os.path.dirname(script), exist_ok=True)
    os.makedirs(data, exist_ok=True)
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bridge.lua"), script)


def _remove_bridge(gdir):
    script, data = _paths(gdir)
    gone = []
    if os.path.isfile(script):
        os.remove(script)
        gone.append(script)
    if os.path.isdir(data):
        for f in os.listdir(data):
            if f in ("request.json", "names.txt") or f.startswith(("response_", "methods_")):
                os.remove(os.path.join(data, f))
        if not os.listdir(data):
            os.rmdir(data)
            gone.append(data)
    return gone


def call(gdir, code, depth=1, timeout=30, alive=None):
    """Runs Lua in the game; returns the bridge's answer."""
    script, data = _paths(gdir)
    if not os.path.isfile(script):
        raise CliError("no live session", ENV, fix="mhforge live start")
    rid = uuid.uuid4().hex[:12]
    req, resp = os.path.join(data, "request.json"), os.path.join(data, "response_%s.json" % rid)
    with open(req + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"id": rid, "code": code, "depth": depth}, f)
    os.replace(req + ".tmp", req)
    end, check = time.monotonic() + timeout, time.monotonic() + 3
    try:
        while time.monotonic() < end:
            if os.path.isfile(resp):
                try:
                    return read_json(resp)
                except CliError:
                    pass  # still being written
            if alive and time.monotonic() > check:
                if not alive():
                    raise CliError("the game closed while the call was waiting", FAIL, fix="mhforge log shows the last errors")
                check = time.monotonic() + 3
            time.sleep(0.05)
        return None
    finally:
        for p in (req, resp):
            try:
                os.remove(p)
            except OSError:
                pass


def start(prof, gdir, timeout, launch=True, proj=None, option=None, force=False):
    st, was = _state(), pids(prof)
    if proj:
        if was:
            raise CliError("the game is running: files are placed before it starts", ENV, pid=was[0], fix="close the game (mhforge live stop when the forge started it), then run this again")
        if os.path.isfile(deploy.live_receipt()):  # an earlier session that was never stopped
            deploy.uninstall(None, live=True)
        placed = deploy.install(proj, gdir, prof, option=option, force=force, loose=True, live=True)
        st = {"project": proj["_dir"], "option": option}
        write_json(_state_path(), st)
        return {**start(prof, gdir, timeout, launch), "placed": placed["files"], "note": "mhforge live stop removes the project's files again"}
    _place_bridge(gdir)
    log = os.path.join(gdir, prof["reframework_log"])
    if was:
        if call(gdir, "return true", timeout=3):
            return {"ok": True, "state": "already open", "pid": was[0]}
        raise CliError("the game is running without the bridge", ENV, pid=was[0],
                       fix="in the game: REFramework menu (Insert) > ScriptRunner > Reset Scripts, then run this again; or close the game and run this again")
    if not launch:
        return {"ok": True, "state": "bridge placed; start the game"}
    began = time.time()
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([os.path.join(gdir, prof["exe"])], cwd=gdir, creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end, seen = time.monotonic() + timeout, False
    while time.monotonic() < end:
        time.sleep(2)
        now = pids(prof)
        if now:
            seen = True
            write_json(_state_path(), {**st, "game_dir": gdir, "pid": now[0], "started_by_forge": True, "since": began})
        elif seen or time.time() - began > 90:
            raise CliError("the game closed while starting" if seen else "the game did not start", FAIL,
                           fix="mhforge log shows the last errors; Steam must be running and signed in", crash_dump=os.path.isfile(os.path.join(gdir, "reframework_crash.dmp"))
                           and os.path.getmtime(os.path.join(gdir, "reframework_crash.dmp")) > began)
        if now and os.path.isfile(log) and os.path.getmtime(log) > began and call(gdir, "return true", timeout=2):
            r = relog.analyze(log)
            return {"ok": True, "state": "open", "pid": now[0], "seconds": round(time.time() - began), "scripts_run": len(r["scripts_run"]),
                    "mod_paks_loaded": r["mod_paks_loaded"], "log_errors": r["errors"], "next": "mhforge live run --code \"return 1 + 1\"   |   mhforge live dump   |   mhforge live stop"}
    raise CliError("the bridge did not answer within %d seconds" % timeout, FAIL, fix="the game is still running: try mhforge live status, or raise --timeout")


def stop(prof, gdir, keep_game=False):
    st, now = _state(), pids(prof)
    mine = st.get("started_by_forge") and st.get("pid") in now
    closed = None
    if mine and not keep_game:
        subprocess.run(["taskkill", "/PID", str(st["pid"])], capture_output=True, creationflags=_NO_WINDOW)
        for i in range(30):
            if st["pid"] not in pids(prof):
                closed = "closed"
                break
            time.sleep(1)
        else:
            subprocess.run(["taskkill", "/F", "/PID", str(st["pid"])], capture_output=True, creationflags=_NO_WINDOW)
            time.sleep(2)
            closed = "ended (it did not close when asked)"
    gone = _remove_bridge(gdir)
    left = pids(prof)
    placed = os.path.isfile(deploy.live_receipt())
    if placed and not left:
        r = deploy.uninstall(None, live=True)
        gone += r["removed"]
        st["restored"], st["left_in_place"] = r["restored"], r["left_in_place"]
    if os.path.isfile(_state_path()) and not left:
        os.remove(_state_path())
    note = "left running: the forge did not start it" if left and not mine else "left running" if left else closed or "not running"
    out = {"ok": True, "game": note, "removed": gone[:40], "removed_count": len(gone), **{k: st[k] for k in ("restored", "left_in_place") if st.get(k)}}
    if left and placed:
        out["next"] = "the project's test files stay until the game is closed: then run mhforge live stop again"
    return out


_DUMP = r"""
local names, out, part, n = {}, {}, 0, 0
for line in (fs.read("mhforge/names.txt") or ""):gmatch("[^\r\n]+") do names[#names + 1] = line end
local function flush()
    part = part + 1
    fs.write(("mhforge/methods_%04d.txt"):format(part), table.concat(out, "\n") .. "\n")
    out = {}
end
local clock = os.clock()
for i, name in ipairs(names) do
    local def = sdk.find_type_definition(name)
    if def then
        local ok, methods = pcall(def.get_methods, def)
        if ok and #methods > 0 then
            local alive = name:find("Manager$") and sdk.get_managed_singleton(name) ~= nil
            out[#out + 1] = "#" .. name .. (alive and "\tsingleton" or "")
            for _, m in ipairs(methods) do
                local fine, s = pcall(signature, m)
                if fine then out[#out + 1] = s; n = n + 1 end
            end
        end
    end
    if #out > 40000 then flush() end
    if os.clock() - clock > 0.05 then coroutine.yield(); clock = os.clock() end
end
flush()
return { parts = part, methods = n, types = #names }
"""


_CHECK = r"""
local sm = sdk.get_native_singleton("via.SceneManager")
local scene = sdk.call_native_func(sm, sdk.find_type_definition("via.SceneManager"), "get_CurrentScene()")
local list, target = scene:call("findComponents(System.Type)", sdk.typeof("via.render.Mesh")), nil
for i = 0, list:get_size() - 1 do
    local m = list:get_element(i)
    if m:call("get_MeshReady()") and m:call("get_MaterialReady()") then target = m:add_ref(); break end
end
if not target then return { error = "no model is on screen yet: wait for the title screen, then run the check again" } end
local function res(kind, path) return sdk.create_resource(kind, path):add_ref():create_holder(kind .. "Holder"):add_ref() end
local function put(mesh, mat)
    target:call("setMesh(via.render.MeshResourceHolder)", mesh)
    target:call("set_Material(via.render.MeshMaterialResourceHolder)", mat)
end
local mesh0, mat0 = target:call("getMesh()"):add_ref(), target:call("get_Material()"):add_ref()
local out = {}
for i, pair in ipairs(PAIRS) do
    local ok, err = pcall(function()
        local o, t = { mesh = pair[1], mdf2 = pair[2] }, 0
        out[i] = o
        put(res("via.render.MeshResource", pair[1]), res("via.render.MeshMaterialResource", pair[2]))
        repeat t = t + 1; coroutine.yield() until t > 240 or (t > 3 and target:call("get_MeshReady()") and target:call("get_MaterialReady()"))
        o.mesh_loaded, o.material_loaded = target:call("get_MeshReady()"), target:call("get_MaterialReady()")
        if not o.mesh_loaded then return end
        local b = target:call("get_ModelLocalAABB()")
        o.box_min, o.box_max = { b.minpos.x, b.minpos.y, b.minpos.z }, { b.maxpos.x, b.maxpos.y, b.maxpos.z }
        o.materials, o.textures = {}, {}
        for k = 0, target:call("get_MaterialNum()") - 1 do
            o.materials[k + 1] = target:call("getMaterialName(System.UInt32)", k)
            for v = 0, target:call("getMaterialTextureNum(System.UInt32)", k) - 1 do
                local h = target:call("getMaterialTexture(System.UInt32, System.UInt32)", k, v)
                if h then o.textures[h:call("get_ResourcePath()")] = true end
            end
        end
    end)
    if not ok then out[i] = { mesh = pair[1], error = tostring(err) } end
end
put(mesh0, mat0)
return out
"""


def check(prof, gdir, proj, option, timeout):
    """Loads each mesh of a project with its material file in the running game, on a model that is on screen."""
    root = project.option_dir(proj, project.find_option(proj, option) if option else proj["options"][0])
    prefix = prof["natives_root"].lower() + "/"
    files = {f.lower(): f for f in walk_files(root) if f.lower().startswith(prefix)}
    pairs = []
    for low, f in files.items():
        if ".mesh." not in low or low.startswith(prefix + "streaming/"):
            continue
        stem = f[len(prefix):].rsplit(".mesh.", 1)[0]
        pairs.append(("%s.mesh" % stem, "%s.mdf2" % stem))
    if not pairs:
        raise CliError("the option holds no .mesh files", USAGE, fix="data and text: mhforge live run reads the value; textures and screens: mhforge live shot")
    code = "local PAIRS = {%s}\n%s" % (", ".join("{%s, %s}" % (json.dumps(m), json.dumps(d)) for m, d in pairs), _CHECK)
    r = call(gdir, code, 6, timeout, lambda: pids(prof))
    if not r or not r.get("ok"):
        raise CliError("the check did not finish: %s" % (r["error"] if r else "no answer within %d seconds" % timeout), FAIL, fix="try again from the title screen")
    rows = r["values"][0]
    if isinstance(rows, dict):
        raise CliError(rows.get("error", "no result"), FAIL)
    for row in rows:
        textures = sorted(row.pop("textures", None) or {})
        mine = [t for t in textures if any(k.startswith((prefix + t).lower() + ".") for k in files)]
        row["textures"] = {"count": len(textures), "from_this_mod": mine}
        row["ok"] = bool(row.get("mesh_loaded") and row.get("material_loaded"))
        for k in ("box_min", "box_max"):
            row[k] = [round(x, 3) for x in row[k]] if row.get(k) else None
    good = all(x["ok"] for x in rows)
    return {"ok": good, "models": rows, "tier": "loaded by the game: how it looks and moves still needs eyes on it",
            **({} if good else {"fix": "a model that does not load: check its file version (mhforge validate) and that its .mdf2 names every material of the mesh"})}


def dump(prof, gdir, types, timeout):
    """Every method of the game's own classes, as REFramework sees them, into the forge's method index."""
    _, data = _paths(gdir)
    names = sorted(n for n in types if n.split(".")[0] in ("app", "via", "ace", "soundlib") and not set(n) & set("<`[,"))
    if not os.path.isdir(data):
        raise CliError("no live session", ENV, fix="mhforge live start")
    with open(os.path.join(data, "names.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(names) + "\n")
    r = call(gdir, _DUMP, 3, timeout, lambda: pids(prof))
    if not r or not r.get("ok"):
        raise CliError("the dump did not finish: %s" % (r["error"] if r else "no answer within %d seconds" % timeout), FAIL, fix="raise --timeout, or try again from the title screen")
    info = r["values"][0]
    files = [os.path.join(data, "methods_%04d.txt" % (i + 1)) for i in range(int(info["parts"]))]
    kept = tdb.build(files, prof["id"], game.steam_build(gdir, prof))
    for p in files + [os.path.join(data, "names.txt")]:
        os.remove(p)
    return {"ok": True, **kept, "next": "mhforge types <class> --filter <word>   |   mhforge types --method <word>"}


def cmd_live(a):
    prof = game.profile(a.game)
    gdir = game.require_game(prof, a.game_dir)
    if a.action == "start":
        return start(prof, gdir, a.timeout or 300, not a.no_launch, project.load(a.project) if a.project else None, a.option, a.force), OK
    if a.action == "stop":
        return stop(prof, gdir, a.keep_game), OK
    up = pids(prof)
    if a.action == "status":
        script, _ = _paths(gdir)
        answers = bool(up and os.path.isfile(script) and call(gdir, "return true", timeout=5))
        return {"ok": True, "game_running": bool(up), "bridge_placed": os.path.isfile(script), "bridge_answers": answers,
                "started_by_forge": bool(_state().get("pid") in up)}, OK
    if not up:
        raise CliError("the game is not running", ENV, fix="mhforge live start")
    if a.action == "shot":
        from . import shot
        out = a.guard(a.out or "game.png", a)
        if not out.lower().endswith(".png"):
            raise CliError("--out is a .png here", USAGE)
        r = shot.capture(up[0], out, a.size)
        return {"ok": True, "out": out, **r, **({"note": "the picture is one flat colour: a loading or fade screen, take another"} if r["blank"] else {})}, OK
    if a.action == "check":
        if not a.project:
            raise CliError("live check needs --project", USAGE, fix="mhforge live start --project <project>, then mhforge live check --project <project>")
        out = check(prof, gdir, project.load(a.project), a.option or _state().get("option"), a.timeout or 120)
        return out, OK if out["ok"] else FAIL
    if a.action == "dump":
        from . import convert
        return dump(prof, gdir, convert.types().ids, a.timeout or 600), OK
    if bool(a.file) == bool(a.code):
        raise CliError("live run needs a .lua file or --code", USAGE, fix="mhforge live run probe.lua   |   mhforge live run --code \"return 1 + 1\"")
    code = a.code
    if a.file:
        if not os.path.isfile(a.file):
            raise CliError("not found: %s" % a.file, USAGE)
        with open(a.file, encoding="utf-8-sig") as f:
            code = f.read()
    r = call(gdir, code, a.depth, a.timeout or 30, lambda: pids(prof))
    if r is None:
        raise CliError("no answer from the game", FAIL, fix="mhforge live status; a loading screen can hold it up, so try again or raise --timeout")
    text = json.dumps(r.get("values"), ensure_ascii=False)
    if len(text) > a.max_chars:
        r["values"], r["truncated"] = text[:a.max_chars], len(text) - a.max_chars
    r.pop("id", None)
    if not r.get("printed"):
        r.pop("printed", None)
    return r, OK if r.get("ok") else FAIL


def register(add):
    sp = add("live", cmd_live, "The running game: start it, run Lua inside it and read the result, take a picture of it, list its methods, close it again.")
    sp.add_argument("action", choices=["start", "status", "run", "shot", "check", "dump", "stop"], help="start: place the bridge script and launch; run: Lua in, values out; shot: a picture of the game window; "
                    "check: load the project's models in the engine; dump: index every method (once per game update); stop: remove the bridge, close the game if start launched it")
    sp.add_argument("file", nargs="?", help="run: a .lua file")
    sp.add_argument("--code", help="run: Lua text; what it returns is the result. show(object, depth) and signature(method) help; coroutine.yield() waits a frame")
    sp.add_argument("--depth", type=int, default=1, help="run: how many levels of an object's fields to return")
    sp.add_argument("--timeout", type=int, help="seconds to wait (start 300, run 30, dump 600)")
    sp.add_argument("--max-chars", type=int, default=6000, help="run: longest result to print")
    sp.add_argument("--project", help="start: place this mod project's files loose for the session; stop takes them out again")
    sp.add_argument("--option", help="start: which option of the project")
    sp.add_argument("--force", action="store_true", help="start: move files that are already there aside for the session")
    sp.add_argument("--no-launch", action="store_true", help="start: only place the bridge")
    sp.add_argument("--out", help="shot: the .png to write (default: game.png)")
    sp.add_argument("--size", type=int, default=1280, help="shot: widest picture in pixels")
    sp.add_argument("--keep-game", action="store_true", help="stop: leave the game running")
