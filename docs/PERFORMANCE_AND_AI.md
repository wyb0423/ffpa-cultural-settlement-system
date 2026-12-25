# Performance and AI Assessment

## Static cost model

An active sponsor iterates its marked project states on its monthly pulse. Each project builds its frontier from its anchor, visiting each connected recorded province once and inspecting its in-region land and strait neighbours. Further rebuilds follow each paid transfer, up to twice on the same pulse. The country and global orphan-repair passes also inspect state scopes.

Large projects cost more than small ones. The literal map dispatcher looks up a region and source province for each visited province. The traversal keeps temporary wave, membership and candidate lists on the carrier and clears them within the pulse. Profile a mature Alaska project and several competing sponsors when measuring tick time.

## AI feasibility

The diplomatic-action AI path is disabled. A native half-yearly country pulse selects one legal target state for each eligible AI sponsor below its project cap, then calls the same startup effect as the player action. This avoids depending on the engine's opaque diplomatic-action proposal scheduling.

AI safety rules:

- each eligible AI country can start at most one project per half-yearly pulse;
- no start above the project cap;
- project cap is exactly two per Colonial Affairs institution level (2/4/6/8/10);
- no start while bankrupt/defaulting or at war;
- exact homeland and access checks before proposal;
- one state is chosen randomly from the complete eligible set;
- native colonization stance is disabled for both laws so the AI does not split attention between systems;
- native Establish Colony is invalid because both laws produce no colonial growth;
- company colonization charters are unavailable to owners using either law.

## Risks requiring runtime evidence

- the half-yearly global eligible-state selection cost may be higher than static inspection suggests;
- transferring province chunks can invalidate or recreate state scopes differently from static inspection;
- province scopes stored in a variable list require explicit save/reload evidence on 1.15;
- saved sponsor and state-region scopes may not survive the final whole-state ownership merge as expected;
- later-loaded AI mods can restore native colonization scores;
- later-loaded law or institution mods can overcome/remove the colonial-growth hard-off;
- later-loaded company-charter definitions can remove the law gate;
- engine state recalculation cost may be higher in Firefall's enlarged map.

## Hands-off test matrix

Run at normal speed for at least 24 in-game months in observer mode and record:

| Metric | Target |
|---|---:|
| invalid custom targets | 0 |
| native colonies opened by players, AI or companies under either FFCS law | 0 |
| native Establish Colony rejection | command invalid before execution with no-colonial-growth reason |
| company colonization charter under either FFCS law | unavailable |
| projects stuck after invalidation | 0 |
| negative active/inbound counters | 0 |
| max simultaneous projects at institution levels 1–5 | 2/4/6/8/10 |
| eligible AI project starts | at least 1 |
| started projects completing or cleanly cancelling | 100% |
| sustained monthly tick regression | under 2% in the same save and speed |

Performance claims remain estimates until this runtime matrix is completed on the user's actual load order.
