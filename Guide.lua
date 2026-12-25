local _, NS = ...

function NS.Readable(value)
    return not (issecretvalue and issecretvalue(value))
end

function NS.Integer(n, minimum, maximum)
    return NS.Readable(n) and type(n) == "number" and n >= (minimum or 1)
        and n <= (maximum or 2147483647) and n % 1 == 0
end

function NS.SafeName(raw)
    if not NS.Readable(raw) or type(raw) ~= "string" or #raw > 1024 then return end
    local name = raw:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):match("^%s*(.-)%s*$")
    if name ~= "" and #name <= 180 and not name:find("[%c%[%];/|]") then return name end
end

-- Compare the normalized, adapter-owned data. A change to a role, ID or
-- coordinate matters even when the visible name did not change.
local function same(a, b)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    for k, v in pairs(a) do if not same(v, b[k]) then return false end end
    for k in pairs(b) do if a[k] == nil then return false end end
    return true
end

function NS.Register(metadata, needsQuests)
    local api = _G.NextConnectAPI
    if type(api) ~= "table" or api.apiMajor ~= 1 or type(api.RegisterPlugin) ~= "function" then return end
    local session
    local adapter = {IsAvailable=NS.Available}
    function adapter.OnEnable(context)
        if needsQuests and (type(context.GetQuestTargets) ~= "function"
            or type(context.ResolveQuestNPC) ~= "function") then return false end
        if NS.Enable and NS.Enable(context) == false then return false end
        session = {context=context, revision=0}
        return true
    end
    function adapter.OnDisable()
        session = nil
        if NS.Disable then NS.Disable() end
    end
    function adapter.GetSnapshot(context, request)
        local active = session
        if not active or active.context ~= context then return {status="unavailable", revision=0} end
        local ok, rows = pcall(NS.Read, context)
        if active ~= session then return {status="unavailable", revision=0} end
        if not ok or not NS.Readable(rows) or type(rows) ~= "table" or #rows > 64 then rows = nil end
        if not rows or not same(rows, active.rows) then active.revision = active.revision + 1 end
        active.rows = rows
        if request and request.requestedRevision then
            active.revision = math.max(active.revision, request.requestedRevision)
        end
        if active.revision > 2147483647 then return {status="error", revision=2147483647} end
        return {status=rows and "ready" or "error", revision=active.revision, candidates=rows}
    end
    return api.RegisterPlugin(metadata, adapter)
end
