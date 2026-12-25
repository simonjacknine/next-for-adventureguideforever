# Adventure Guide Forever targets

`NextAdventureGuide` supplies `guide:adventureguide` on WoW Forever (interface **16001**). Connect controls activation. Start a journey to use this source. Install QuestieDB for quest giver and receiver lookups.

## Host versions checked

| Reference | Contract |
| --- | --- |
| [Adventure Guide Forever v1.12.23](https://github.com/cjber/adventure-guide-forever/blob/v1.12.23/Core/API.lua) | `AdventureGuideForever.API` version 1, minor 8. The adapter checks the major version and the two read functions at runtime. |
| [ForeverCore v1.17.8](https://github.com/cjber/forever-core/blob/v1.17.8/Core/APIKit.lua) | The host's subscription hub batches changes for the next frame and returns a cancellation function. |

## From a stop to targets

The adapter calls [`Status()` and `CurrentStop()`](https://github.com/cjber/adventure-guide-forever/blob/v1.12.23/docs/api.md) with no arguments. Only `running` and `arrived` read the stop. Paused, queued, loading, disabled, missing and travel-only stops yield an empty list. The stop's label and coordinates describe a place. They never supply a target name or NPC spawn.

Each distinct quest ID per role goes to `context.GetQuestTargets(questID, role)`. Core handles quest eligibility and localization.

| Stop field | Core lookup | Candidate |
| --- | --- | --- |
| `objectiveQuests` | Unfinished objectives in the log | Mob, kill |
| `turninQuests` | Ready quests with a matching NPC finisher | NPC, turn in |
| `pickupQuests` | Quests outside the log with a matching NPC starter | NPC, interact |

For duplicate names at one stop, the first matching role in the table wins. A pickup or turn-in that survives this merge sets `explicitFriendly=true`, so a matching native target keeps the guide's friendly role. The adapter sorts unique names with Lua's default ordering and gives only the first `priorityHint="primary"`. The wrapper rejects a snapshot above 64 candidates.

## Updates and failures

`Subscribe(callback)` requests a fresh read through `context.Invalidate` for changes to `stop`, `journey` or `status`. Suggestions alone have no effect. Disabling retires the listener before calling its cancellation function. A callback from an old activation or replaced API cannot refresh the current guide.

As in the legacy reader, a missing subscription method leaves ordinary refreshes available. A subscription that throws or fails to return a cancellation function fails activation. A failed read, unreadable quest list or invalid response drops the snapshot. The adapter never starts, pauses or resumes a route.

## Verification

Run `python -m pytest -q tests/test_adapter.py` with Lupa's Lua 5.1 runtime. The tests simulate host data, secret values and Connect queries. A separate read-only check exercised the two release files above with a simulated route, timer and quest results. It covered loading, a mixed town stop, pause, a missing stop and cancellation before dispatch.

In the Forever client, verify a mixed stop, a route change in combat, the first master action after combat, disable and re-enable, and normal quest fallback. The offline checks do not establish live timing or taint safety.
