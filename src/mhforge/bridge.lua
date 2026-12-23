-- MonsterHunter Forge live bridge. Placed by `mhforge live start`, removed by `mhforge live stop`.
-- It runs the Lua that `mhforge live run` writes to reframework/data/mhforge/request.json and answers in a file beside it.
-- It only reads that folder on this PC; there is no network code. Delete this file at any time.
local DIR = "mhforge/"
local last, job, frames = nil, nil, 0

local function short(v) return tostring(v):sub(1, 400) end

-- A value as plain data for JSON. Managed objects become their type and fields, `depth` levels down.
local function show(v, depth)
    depth = depth or 1
    local t = type(v)
    if t == "nil" or t == "boolean" or t == "string" then return v end
    if t == "number" then
        if v ~= v or v == math.huge or v == -math.huge then return tostring(v) end
        return v
    end
    if t == "table" then
        if depth < -4 then return "..." end
        local out, n = {}, 0
        for k, x in pairs(v) do
            n = n + 1
            if n > 2000 then break end
            out[type(k) == "number" and #v > 0 and k or tostring(k)] = show(x, depth - 1)
        end
        return out
    end
    if t ~= "userdata" then return short(v) end
    local ok, def = pcall(function() return v:get_type_definition() end)
    if not ok or not def then
        local vec, x = pcall(function() return { x = v.x, y = v.y, z = v.z } end)
        return vec and x.x and x or short(v)
    end
    local out = { ["$type"] = def:get_full_name() }
    local okc, count = pcall(function() return v:get_size() end)
    if okc and type(count) == "number" and def:is_array() then
        out.count = count
        if depth > 0 then
            out.items = {}
            for i = 0, math.min(count, 50) - 1 do
                local oki, x = pcall(function() return v:get_element(i) end)
                out.items[#out.items + 1] = oki and show(x, depth - 1) or "unreadable"
            end
        end
        return out
    end
    if depth <= 0 then return out end
    while def do
        for _, f in ipairs(def:get_fields()) do
            if not f:is_static() then
                local okf, x = pcall(function() return f:get_data(v) end)
                if okf then out[f:get_name()] = show(x, depth - 1) end
            end
        end
        def = def:get_parent_type()
        if def and def:get_full_name() == "System.Object" then break end
    end
    return out
end

local function signature(m)
    local types, names, args = m:get_param_types(), m:get_param_names(), {}
    for i, t in ipairs(types) do 
        local label = names[i]
        args[i] = (t and t:get_full_name() or "?") .. (label and label ~= "" and " " .. tostring(label) or "")
    end
    local r = m:get_return_type()
    return (m:is_static() and "static " or "") .. (r and r:get_full_name() or "?") .. " " .. m:get_name() .. "(" .. table.concat(args, ", ") .. ")"
end

local function answer(id, res)
    res.id = id
    local ok, text = pcall(json.dump_string, res)
    if not ok or not text or text == "" then
        text = json.dump_string({ id = id, ok = false, error = "the result cannot be written as JSON: " .. short(text), printed = res.printed })
    end
    fs.write(DIR .. "response_" .. id .. ".json", text)
end

local function start(req)
    local printed = {}
    local env = setmetatable({
        show = show, signature = signature,
        print = function(...)
            local parts = {}
            for i = 1, select("#", ...) do parts[i] = tostring((select(i, ...))) end
            if #printed < 500 then printed[#printed + 1] = table.concat(parts, "\t") end
        end,
    }, { __index = _G, __newindex = _G })
    local chunk, err = load(req.code, "=live", "t", env)
    if not chunk then
        return answer(req.id, { ok = false, error = "does not compile: " .. tostring(err) })
    end
    job = { id = req.id, depth = req.depth, printed = printed, co = coroutine.create(chunk) }
end

local function step()
    local res = table.pack(coroutine.resume(job.co))
    if res[1] and coroutine.status(job.co) ~= "dead" then return end -- it yielded: carry on next frame
    local done = job
    job = nil
    if not res[1] then
        return answer(done.id, { ok = false, error = tostring(res[2]), printed = done.printed })
    end
    local values = {}
    for i = 2, res.n do
        local ok, v = pcall(show, res[i], done.depth or 1)
        values[#values + 1] = ok and (v == nil and "nil" or v) or ("unreadable: " .. short(v))
    end
    answer(done.id, { ok = true, values = values, printed = done.printed })
end

re.on_frame(function()
    if job then return step() end
    frames = frames + 1
    if frames % 10 ~= 0 then return end
    if #fs.glob([[mhforge\\request\.json]]) == 0 then return end
    local ok, req = pcall(function() return json.load_string(fs.read(DIR .. "request.json")) end)
    if not ok or type(req) ~= "table" or not req.id or req.id == last then return end
    last = req.id
    start(req)
end)

log.info("[mhforge bridge] ready")
