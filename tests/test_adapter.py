"""Lua 5.1 tests at the AdventureGuideForever and Connect boundaries."""
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]


def load():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
        NS = {}
        secret = setmetatable({}, {__index=function() touched = true; error("read secret") end})
        function issecretvalue(value) return rawequal(value, secret) end
        setmetatable(_G, {__index=function(_, key)
            if key == "AdventureGuideForever" then error("premature host lookup") end
        end})
    """)
    for filename in ("Guide.lua", "Adapter.lua"):
        path = ROOT / filename
        assert path.is_file(), f"Missing {filename}"
        lua.execute('assert(loadstring(...))("NextAdventureGuide", NS)', path.read_text(encoding="utf-8"))
    lua.execute("setmetatable(_G, nil)")
    return lua


def test_availability_is_lazy_and_requires_v1_stop_reads():
    load().execute("""
        assert(NS.Available() == false)
        local function unexpected() error("probe called the host") end
        local api = {version=1, minor=8, Status=unexpected, CurrentStop=unexpected, Subscribe=unexpected}
        AdventureGuideForever = {API=api}
        assert(NS.Available() == true)
        for _, name in ipairs({"version", "Status", "CurrentStop"}) do
            local saved = api[name]
            for _, value in ipairs({false, 2, secret}) do
                api[name] = value
                assert(NS.Available() == false)
            end
            api[name] = saved
        end
        AdventureGuideForever.API = secret
        assert(NS.Available() == false)
        AdventureGuideForever = secret
        assert(NS.Available() == false)
    """)


@pytest.fixture
def lua():
    runtime = load()
    runtime.execute("""
        status, stop, reads = "running", {objectiveQuests={1}}, 0
        api = {
            version=1, minor=8,
            Status=function() return status, reason end,
            CurrentStop=function()
                reads = reads + 1
                return stop, reason
            end,
            Subscribe=function(fn)
                callback = fn
                return function() cancels = (cancels or 0) + 1 end
            end,
        }
        AdventureGuideForever = {API=api}
        local quests = {
            objective={[1]={"Waldwolf", "Shared"}, [5]={}},
            pickup={[3]={"Quest Giver", "Shared", "Both"}, [4]={}},
            turnin={[2]={"Quest Receiver", "Both"}, [6]={}},
        }
        calls = {}
        context = {
            GetQuestTargets=function(id, role)
                assert(quests[role] and quests[role][id], "unexpected quest or role")
                calls[id] = (calls[id] or 0) + 1
                return quests[role][id]
            end,
            Invalidate=function(reason) table.insert(changes, reason) end,
        }
        changes = {}
    """)
    return runtime


def test_town_merges_by_name_with_objectives_first_and_only_one_preference(lua):
    lua.execute("""
        stop = {kind="town", name="Crossroads", map=20, x=.2, y=.3,
            objectiveQuests={1,1,5}, pickupQuests={3,4}, turninQuests={2,6}}
        local rows = NS.Read(context)
        assert(#rows == 5 and calls[1] == 1)
        local function check(index, name, kind, intent, friendly)
            local row = rows[index]
            assert(row.scope == "guide" and row.targetName == name)
            assert(row.intent == intent and row.entityKind == kind and row.explicitFriendly == friendly)
            assert(row.priorityHint == (index == 1 and "primary" or nil))
            assert(row.npcID == nil and row.knownSpawns == nil)
        end
        check(1, "Both", "npc", "turnin", true)
        check(2, "Quest Giver", "npc", "interact", true)
        check(3, "Quest Receiver", "npc", "turnin", true)
        check(4, "Shared", "mob", "kill")
        check(5, "Waldwolf", "mob", "kill")
        status = "arrived"
        local fresh = NS.Read(context)
        assert(fresh ~= rows and fresh[1] ~= rows[1] and fresh[5].targetName == "Waldwolf")
        stop = {pickupQuests={3}}
        assert(NS.Read(context)[3].explicitFriendly == true)
        assert(stop.pickupQuests[1] == 3)
    """)


def test_inactive_travel_and_unresolved_are_fresh_valid_empty_reads(lua):
    lua.execute("""
        for _, state in ipairs({"paused", "queued"}) do
            status = state
            assert(#NS.Read(context) == 0)
        end
        status = nil
        for _, why in ipairs({"none", "loading", "disabled"}) do
            reason = why
            assert(#NS.Read(context) == 0)
        end
        assert(reads == 0)
        status, stop, reason = "running", nil, "none"
        assert(#NS.Read(context) == 0)
        stop, reason = {kind="guide", name="Travel", map=20, x=.2, y=.3}, nil
        local first = NS.Read(context)
        assert(#first == 0 and next(calls) == nil)
        stop = {objectiveQuests={5}, pickupQuests={4}, turninQuests={6}}
        local second = NS.Read(context)
        assert(#second == 0 and second ~= first)
    """)


def test_bad_ids_never_reach_quest_service_or_hide_valid_ids(lua):
    lua.execute("""
        stop = {objectiveQuests={0, -1, 1.5, 2147483648, math.huge, "1", false, 1}}
        local rows = NS.Read(context)
        assert(#rows == 2 and rows[1].targetName == "Shared" and calls[1] == 1)
    """)


@pytest.mark.parametrize("damage", [
    "status = secret", "status = false", "stop = secret", "stop = 'bad'",
    "stop.objectiveQuests = secret", "stop.turninQuests = {2, secret}",
    "stop.pickupQuests = '3'", "stop.pickupQuests = {[2]=3}",
    "api.Status = function() error('private') end",
    "api.CurrentStop = function() error('private') end",
    "context.GetQuestTargets = function() return secret end",
    "context.GetQuestTargets = function() return {'Good',secret} end",
    "context.GetQuestTargets = function() error('private') end",
    "AdventureGuideForever = nil",
])
def test_bad_read_discards_the_whole_snapshot_and_can_recover(lua, damage):
    lua.execute("""
        function valid()
            local rows = NS.Read(context)
            assert(#rows == 2 and rows[2].targetName == "Waldwolf")
        end
        valid()
        savedStatus, savedStop, savedGet = api.Status, api.CurrentStop, context.GetQuestTargets
    """)
    lua.execute(damage)
    lua.execute("""
        local ok, value = pcall(NS.Read, context)
        assert((not ok or value == nil) and not touched)
        AdventureGuideForever, status, stop = {API=api}, "running", {objectiveQuests={1}}
        api.Status, api.CurrentStop, context.GetQuestTargets = savedStatus, savedStop, savedGet
        valid()
    """)


def test_subscriptions_only_invalidate_live_stop_changes(lua):
    lua.execute("""
        assert(NS.Enable(context))
        callback({suggestions=true})
        callback({stop=false, journey="yes", status=secret})
        callback(nil)
        callback(secret)
        assert(#changes == 0)
        callback({stop=true, journey=true})
        callback({journey=true})
        callback({status=true})
        assert(#changes == 3 and type(changes[1]) == "string" and reads == 0)

        local old = callback
        AdventureGuideForever.API = {}
        old({stop=true})
        AdventureGuideForever.API = api
        NS.Disable()
        NS.Disable()
        old({status=true})
        assert(cancels == 1 and #changes == 3)
        assert(NS.Enable(context))
        old({journey=true})
        assert(#changes == 3)
        callback({stop=true})
        assert(#changes == 4)
    """)


def test_reenable_retires_listener_before_host_cancellation(lua):
    lua.execute("""
        local old
        api.Subscribe = function(fn)
            old = fn
            fn({stop=true})
            return function()
                cancels = 1
                fn({stop=true})
                error("host already gone")
            end
        end
        assert(NS.Enable(context))
        api.Subscribe = function(fn) callback = fn; return function() end end
        assert(NS.Enable(context))
        old({stop=true})
        assert(cancels == 1 and #changes == 0)
        callback({stop=true})
        assert(#changes == 1)
    """)


@pytest.mark.parametrize("failure", ["error('host failed')", "return secret", "return nil", "return true"])
def test_failed_registration_cannot_leave_live_callbacks(lua, failure):
    lua.execute("""
        api.Subscribe = function(fn)
            callback = fn
            %s
        end
        assert(NS.Enable(context) == false)
        callback({stop=true})
        assert(#changes == 0)
        NS.Disable()
    """ % failure)


def test_read_only_api_can_still_refresh_without_notifications(lua):
    lua.execute("""
        api.Subscribe = nil
        assert(NS.Available() and NS.Enable(context))
        assert(#NS.Read(context) == 2)
        NS.Disable()
        AdventureGuideForever = nil
        assert(NS.Enable(context) == false)
    """)


def test_host_disappearing_during_subscription_is_cancelled(lua):
    lua.execute("""
        api.Subscribe = function(fn)
            callback = fn
            AdventureGuideForever.API = nil
            return function() cancels = 1 end
        end
        assert(NS.Enable(context) == false and cancels == 1)
        AdventureGuideForever.API = api
        callback({stop=true})
        assert(#changes == 0)
    """)


def test_failed_host_field_access_cannot_break_probe_or_notification(lua):
    lua.execute("""
        assert(NS.Enable(context))
        AdventureGuideForever = setmetatable({}, {__index=function() error("route gone") end})
        assert(NS.Available() == false)
        callback({status=true})
        assert(#changes == 0)
    """)
