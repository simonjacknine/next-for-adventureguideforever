local _, NS = ...

local function is(value, kind)
    return NS.Readable(value) and type(value) == kind
end

local function host()
    local addon = _G.AdventureGuideForever
    local api = is(addon, "table") and rawget(addon, "API")
    if not is(api, "table") then return end
    local version = rawget(api, "version")
    if NS.Readable(version) and version == 1
        and is(rawget(api, "Status"), "function") and is(rawget(api, "CurrentStop"), "function") then
        return api
    end
end

function NS.Available()
    return host() ~= nil
end

-- API v1 can have no answer while loading or when guidance is inactive.
local function inactive(reason)
    if NS.Readable(reason) and (reason == nil or reason == "none"
        or reason == "disabled" or reason == "loading") then return {} end
end

local function dense(list)
    if not is(list, "table") then return false end
    local count, length = 0, #list
    for index, value in next, list do
        if not NS.Integer(index, 1, length) or not NS.Readable(value) then return false end
        count = count + 1
    end
    return count == length
end

function NS.Read(context)
    local api = host()
    if not api then return nil end
    local status, reason = api.Status()
    if not NS.Readable(status) then return nil end
    if status == nil then return inactive(reason) end
    if status == "paused" or status == "queued" then return {} end
    if status ~= "running" and status ~= "arrived" then return nil end

    local stop, why = api.CurrentStop()
    if not NS.Readable(stop) then return nil end
    if stop == nil then return inactive(why) end
    if type(stop) ~= "table" then return nil end

    local names, roles = {}, {}
    local function collect(ids, role)
        if not NS.Readable(ids) then return false end
        if ids == nil then return true end
        if not dense(ids) then return false end
        local seen = {}
        for _, id in ipairs(ids) do
            if NS.Integer(id) and not seen[id] then
                seen[id] = true
                local targets = context.GetQuestTargets(id, role)
                if not dense(targets) then return false end
                for _, raw in ipairs(targets) do
                    local name = NS.SafeName(raw)
                    if not name then return false end
                    if not roles[name] then
                        roles[name] = role
                        names[#names + 1] = name
                    end
                end
            end
        end
        return true
    end

    -- The first role wins. An objective at this stop stays hostile even if
    -- the same name is also a giver or receiver here.
    if not collect(stop.objectiveQuests, "objective")
        or not collect(stop.turninQuests, "turnin")
        or not collect(stop.pickupQuests, "pickup") then return nil end

    table.sort(names)
    local rows = {}
    for i, name in ipairs(names) do
        local role = roles[name]
        local friendly = role ~= "objective"
        rows[i] = {targetName=name, scope="guide", entityKind=friendly and "npc" or "mob",
            intent=role == "turnin" and "turnin" or friendly and "interact" or "kill",
            explicitFriendly=friendly or nil, priorityHint=i == 1 and "primary" or nil}
    end
    return rows
end

local listener, unsubscribe

function NS.Disable()
    -- The host can call back during cancellation or keep a failed listener.
    local cancel = unsubscribe
    listener, unsubscribe = nil, nil
    if cancel then pcall(cancel) end
end

local function changed(changes, key)
    local flag = rawget(changes, key)
    return NS.Readable(flag) and flag == true
end

function NS.Enable(context)
    NS.Disable()
    local api = host()
    if not api then return false end
    local subscribe = rawget(api, "Subscribe")
    if not NS.Readable(subscribe) then return false end
    if subscribe == nil then return true end
    if type(subscribe) ~= "function" then return false end

    local function onChange(changes)
        if listener ~= onChange or not is(changes, "table") or host() ~= api then return end
        if changed(changes, "stop") or changed(changes, "journey") or changed(changes, "status") then
            context.Invalidate("guide_step")
        end
    end
    local ok, cancel = pcall(subscribe, onChange)
    if not ok or not is(cancel, "function") then return false end
    if host() ~= api then
        pcall(cancel)
        return false
    end
    listener, unsubscribe = onChange, cancel
    return true
end
