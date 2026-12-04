-- {{TITLE}} {{VERSION}}{{BY}}
-- REFramework script for {{GAME}}. Settings: REFramework menu > Script Generated UI > {{TITLE}}.
local TITLE = "{{TITLE}}"
local CONFIG_FILE = "{{ID}}.json"

-- Defaults. Anything saved in reframework/data/{{ID}}.json wins over these.
local config = {
    enabled = true,
--@hotkey     toggle_key = 0, -- virtual key code; 0 = none
}

local function load_config()
    local ok, saved = pcall(json.load_file, CONFIG_FILE)
    if ok and type(saved) == "table" then
        for key, value in pairs(saved) do
            if config[key] ~= nil and type(value) == type(config[key]) then config[key] = value end
        end
    end
end

local function save_config()
    pcall(json.dump_file, CONFIG_FILE, config)
end

load_config()

local last_error = nil

-- Runs once per frame while enabled. Put the mod's behaviour here.
local function update()
    -- Example: local player_manager = sdk.get_managed_singleton("app.PlayerManager")
    -- A singleton is nil in menus and loading screens: check before using it.
end

--@hotkey local key_was_down = false
re.on_frame(function()
--@hotkey     if config.toggle_key ~= 0 then
--@hotkey         local down = reframework:is_key_down(config.toggle_key)
--@hotkey         if down and not key_was_down then
--@hotkey             config.enabled = not config.enabled
--@hotkey             save_config()
--@hotkey         end
--@hotkey         key_was_down = down
--@hotkey     end
    if not config.enabled then return end
    local ok, err = pcall(update)
    if not ok and err ~= last_error then
        -- Logged once per distinct error, so a broken frame does not flood the log.
        last_error = err
        log.error("[" .. TITLE .. "] " .. tostring(err))
    end
end)

local function draw_settings()
    local changed, value = imgui.checkbox("Enabled", config.enabled)
    if changed then
        config.enabled = value
        save_config()
    end
--@hotkey     changed, value = imgui.drag_int("Toggle key (virtual key code, 0 = none)", config.toggle_key, 1, 0, 255)
--@hotkey     if changed then
--@hotkey         config.toggle_key = value
--@hotkey         save_config()
--@hotkey     end
    if last_error then imgui.text_colored("Last error: " .. tostring(last_error), 0xFF4040FF) end
end

--@window re.on_frame(function()
--@window     if not reframework:is_drawing_ui() then return end
--@window     if imgui.begin_window(TITLE, true, 0) then draw_settings() end
--@window     imgui.end_window()
--@window end)
--@!window re.on_draw_ui(function()
--@!window     if imgui.tree_node(TITLE) then
--@!window         draw_settings()
--@!window         imgui.tree_pop()
--@!window     end
--@!window end)

re.on_config_save(save_config)
log.info("[" .. TITLE .. "] loaded")
