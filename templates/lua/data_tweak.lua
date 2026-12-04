-- {{TITLE}} {{VERSION}}{{BY}}
-- Sets fields on a live game object in {{GAME}}. Settings: REFramework menu > Script Generated UI > {{TITLE}}.
local TITLE = "{{TITLE}}"
local CONFIG_FILE = "{{ID}}.json"
local SINGLETON = "{{SINGLETON}}"
local INTERVAL = {{INTERVAL}} -- frames between re-applying

-- field name = value. Find field names in REFramework > DeveloperTools > ObjectExplorer > Singletons.
-- A dotted name walks into nested objects: "_Status._Stamina" reads field _Status, then sets _Stamina on it.
local TWEAKS = {
    -- ["_ExampleField"] = 100,
}

local config = { enabled = true }
do
    local ok, saved = pcall(json.load_file, CONFIG_FILE)
    if ok and type(saved) == "table" and type(saved.enabled) == "boolean" then config.enabled = saved.enabled end
end
local function save_config() pcall(json.dump_file, CONFIG_FILE, config) end

local results = {}
local frame = 0

-- The object the tweaks apply to. Return nil when it does not exist yet (menus, loading).
local function target()
    return sdk.get_managed_singleton(SINGLETON)
end

local function set_path(object, path, value)
    local owner, last = object, path
    for part in path:gmatch("[^%.]+") do
        if last ~= path then
            owner = owner:get_field(last)
            if owner == nil then return "nil at " .. last end
        end
        last = part
    end
    owner:set_field(last, value)
    return "ok"
end

local function apply()
    local object = target()
    if not object then return end
    for path, value in pairs(TWEAKS) do
        local ok, result = pcall(set_path, object, path, value)
        local text = ok and result or tostring(result)
        if results[path] ~= text then
            results[path] = text
            if text ~= "ok" then log.error("[" .. TITLE .. "] " .. path .. ": " .. text) end
        end
    end
end

re.on_frame(function()
    frame = frame + 1
    if config.enabled and frame % INTERVAL == 0 then apply() end
end)

re.on_draw_ui(function()
    if imgui.tree_node(TITLE) then
        local changed, value = imgui.checkbox("Enabled", config.enabled)
        if changed then
            config.enabled = value
            save_config()
        end
        imgui.text("Target: " .. SINGLETON .. (target() and "" or " (not available right now)"))
        for path, value in pairs(TWEAKS) do
            imgui.text(path .. " = " .. tostring(value) .. "   [" .. (results[path] or "pending") .. "]")
        end
        imgui.tree_pop()
    end
end)

re.on_config_save(save_config)
log.info("[" .. TITLE .. "] loaded")
