-- {{TITLE}} {{VERSION}}{{BY}}
-- Hooks {{TYPE}}.{{METHOD}} in {{GAME}}. Settings: REFramework menu > Script Generated UI > {{TITLE}}.
local TITLE = "{{TITLE}}"
local CONFIG_FILE = "{{ID}}.json"
local TYPE_NAME = "{{TYPE}}"
local METHOD_NAME = "{{METHOD}}"

local config = { enabled = true }
do
    local ok, saved = pcall(json.load_file, CONFIG_FILE)
    if ok and type(saved) == "table" and type(saved.enabled) == "boolean" then config.enabled = saved.enabled end
end
local function save_config() pcall(json.dump_file, CONFIG_FILE, config) end

local status = "not installed"
local calls = 0

-- Before the game's method runs. args[1] is the thread context, args[2] the object (instance methods),
-- the method's own parameters follow. Convert before use:
--   sdk.to_managed_object(args[2])   sdk.to_int64(args[3])   sdk.to_float(args[3])
-- To change an argument assign a pointer back: args[3] = sdk.to_ptr(5) or sdk.float_to_ptr(1.5).
local function pre(args)
    if not config.enabled then return sdk.PreHookResult.CALL_ORIGINAL end
    calls = calls + 1
--@mode=skip     return sdk.PreHookResult.SKIP_ORIGINAL -- the game's method does not run at all
--@!mode=skip     return sdk.PreHookResult.CALL_ORIGINAL
end

-- After it ran. Return retval unchanged, or a replacement of the same kind.
local function post(retval)
--@mode=replace-return     if config.enabled then
--@mode=replace-return         -- Example replacements: sdk.to_ptr(1) for an integer or true, sdk.float_to_ptr(2.0) for a float.
--@mode=replace-return         -- return sdk.to_ptr(1)
--@mode=replace-return     end
    return retval
end

local function install()
    local type_def = sdk.find_type_definition(TYPE_NAME)
    if not type_def then
        status = "type not found: " .. TYPE_NAME
        return
    end
    local method = type_def:get_method(METHOD_NAME)
    if not method then
        status = "method not found: " .. TYPE_NAME .. "." .. METHOD_NAME
        return
    end
    sdk.hook(method, pre, post)
    status = "hooked " .. TYPE_NAME .. "." .. METHOD_NAME
end

local ok, err = pcall(install)
if not ok then status = "install failed: " .. tostring(err) end
-- One line in re2_framework_log.txt says whether the hook went in: `mhforge log --script {{ID}}` shows it.
if status:sub(1, 6) == "hooked" then log.info("[" .. TITLE .. "] " .. status) else log.error("[" .. TITLE .. "] " .. status) end

re.on_draw_ui(function()
    if imgui.tree_node(TITLE) then
        local changed, value = imgui.checkbox("Enabled", config.enabled)
        if changed then
            config.enabled = value
            save_config()
        end
        imgui.text(status)
        imgui.text("Calls seen: " .. tostring(calls))
        imgui.tree_pop()
    end
end)

re.on_config_save(save_config)
