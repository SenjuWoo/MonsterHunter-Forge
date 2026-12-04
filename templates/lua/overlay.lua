-- {{TITLE}} {{VERSION}}{{BY}}
-- On-screen overlay for {{GAME}}, drawn with REFramework's draw API. Settings: REFramework menu > {{TITLE}}.
local TITLE = "{{TITLE}}"
local CONFIG_FILE = "{{ID}}.json"

local config = {
    enabled = true,
    x = 40,
    y = 40,
    line_height = 22,
    text_color = 0xFFFFFFFF, -- ABGR
    back_color = 0x90000000,
--@hotkey     toggle_key = 0, -- virtual key code; 0 = none
}

do
    local ok, saved = pcall(json.load_file, CONFIG_FILE)
    if ok and type(saved) == "table" then
        for key, value in pairs(saved) do
            if config[key] ~= nil and type(value) == type(config[key]) then config[key] = value end
        end
    end
end
local function save_config() pcall(json.dump_file, CONFIG_FILE, config) end

local last_error = nil

-- Return the lines to show this frame. Read game state here; return {} to draw nothing.
local function collect()
    local lines = {}
    -- Example:
    -- local player_manager = sdk.get_managed_singleton("app.PlayerManager")
    -- if player_manager then lines[#lines + 1] = "In a session" end
    lines[#lines + 1] = TITLE .. " is running"
    return lines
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
    local ok, lines = pcall(collect)
    if not ok then
        if lines ~= last_error then
            last_error = lines
            log.error("[" .. TITLE .. "] " .. tostring(lines))
        end
        return
    end
    if type(lines) ~= "table" or #lines == 0 then return end
    local width = 0
    for _, line in ipairs(lines) do
        if #line > width then width = #line end
    end
    draw.filled_rect(config.x - 8, config.y - 6, width * 9 + 16, #lines * config.line_height + 12, config.back_color)
    for index, line in ipairs(lines) do
        draw.text(line, config.x, config.y + (index - 1) * config.line_height, config.text_color)
    end
end)

re.on_draw_ui(function()
    if imgui.tree_node(TITLE) then
        local changed, value = imgui.checkbox("Enabled", config.enabled)
        if changed then config.enabled = value end
        local c1, x = imgui.drag_int("X", config.x, 1, 0, 7680)
        if c1 then config.x = x end
        local c2, y = imgui.drag_int("Y", config.y, 1, 0, 4320)
        if c2 then config.y = y end
        local c3, h = imgui.drag_int("Line height", config.line_height, 1, 10, 80)
        if c3 then config.line_height = h end
--@hotkey         local c4, key = imgui.drag_int("Show / hide key (virtual key code, 0 = none)", config.toggle_key, 1, 0, 255)
--@hotkey         if c4 then config.toggle_key = key end
        if last_error then imgui.text_colored("Last error: " .. tostring(last_error), 0xFF4040FF) end
        imgui.tree_pop()
    end
end)

re.on_config_save(save_config)
log.info("[" .. TITLE .. "] loaded")
