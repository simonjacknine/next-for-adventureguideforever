"""Run the actual entry points and lifecycle against the public Connect API."""
import json
from pathlib import Path

from lupa.lua51 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]


def test_registration_and_snapshot_lifecycle():
    manifest = json.loads((ROOT / "tools/product.json").read_text())
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
        ns = {}
        probes = 0
        C_AddOns = {IsAddOnLoaded=function() probes=probes+1 end}
        NextConnectAPI = {apiMajor=1, RegisterPlugin=function(meta, adapter)
            assert(not plugin)
            spec, plugin = meta, adapter
        end}
    """)
    for path in manifest["runtime"]:
        lua.execute('assert(loadstring(...))("Plugin", ns)', (ROOT / path).read_bytes())
    lua.execute("""
        local host, slug = ...
        assert(probes==0 and spec.upstream[1]==host)
        assert(spec.id=="jacknine.next."..slug and spec.logicalSourceId=="guide:"..slug)
        assert(spec.interfaces[1]==16001 and spec.capabilities[1]=="targetSource")
        assert(type(plugin.IsAvailable)=="function" and type(ns.Read)=="function")
        local ctx={GetQuestTargets=function() end,ResolveQuestNPC=function() end}
        local disabled, enabled = 0, 0
        ns.Enable=function(context) assert(context==ctx) enabled=enabled+1 end
        ns.Disable=function() disabled=disabled+1 end
        local x=0.25
        ns.Read=function(context)
            assert(context==ctx)
            return {{targetName="Wolf",scope="guide",entityKind="mob",intent="kill",
                knownSpawns={{mapID=1,x=x,y=0.5}}}}
        end
        assert(plugin.GetSnapshot(ctx).status=="unavailable")
        assert(plugin.OnEnable(ctx) and enabled==1)
        assert(plugin.GetSnapshot(ctx).revision==1 and plugin.GetSnapshot(ctx).revision==1)
        x=0.5
        assert(plugin.GetSnapshot(ctx).revision==2)
        assert(plugin.GetSnapshot(ctx,{requestedRevision=10}).revision==10)
        ns.Read=function() error("private message") end
        local errorResult=plugin.GetSnapshot(ctx)
        assert(errorResult.status=="error" and not errorResult.candidates and errorResult.revision==11)
        ns.Read=function() local t={} for i=1,65 do t[i]={} end return t end
        assert(plugin.GetSnapshot(ctx).status=="error")
        ns.Read=function() return {} end
        assert(plugin.GetSnapshot(ctx).status=="ready")
        plugin.OnDisable()
        assert(disabled==1 and plugin.GetSnapshot(ctx).status=="unavailable")
    """, manifest["host"], manifest["directory"][4:].lower())
