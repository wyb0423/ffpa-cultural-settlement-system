# Cultural Settlement System — Design

## Goal

When a country uses `law_colonial_resettlement` or `law_frontier_colonization`, allow settlement only in state regions that are homelands of at least one of that country's primary cultures. The restriction is a hard trigger shared by players and AI, not a growth penalty or AI preference.

## Why a separate system

The native colonization map interaction exposes neither a scriptable state-target trigger nor an AI target-state score. A colony growth-speed penalty is evaluated only after the engine has created the seed province. Region stances are also too coarse because one strategic region can contain both valid and invalid states.

Victoria 3 1.13 diplomatic actions do expose:

- a required state picker (`state_selection = second_required`);
- a per-state hard trigger (`second_state_trigger`);
- a direct acceptance effect;
- state-aware AI proposal gates and scores.

The custom diplomatic action is the player entry point. AI entry is dispatched from a half-yearly country pulse because runtime tests showed that the generic diplomatic-action AI scheduler did not reliably submit otherwise legal state targets. Both paths call one shared startup effect, which revalidates the same state trigger before persistent mutation.

Victoria 3 1.13.11 exposes a stronger engine command gate: `ESTABLISH_COLONY_NO_COLONIAL_GROWTH` invalidates **Establish Colony** when the acting country produces no colonial growth. Colonial Resettlement and Frontier Colonization therefore receive `state_colony_growth_creation_factor = -100`, a hard-off sentinel larger than every positive creation-factor source in the supported final database. This makes the command invalid before execution and prevents seed-province creation. The Colonial Affairs institution remains active so its investment level and bureaucracy cost continue to drive FFCS capacity and speed.

Company colonization charters are a separate engine-native seed-colony entry point. Because the charter's `possible` section is a singleton that cannot be appended safely, the final `colonization_charter` definition is replaced with an otherwise identical copy containing the shared law gate, so neither players nor AI can grant one while the owner uses Colonial Resettlement or Frontier Colonization. The native AI strategic-region stance is also disabled for both laws to avoid wasted evaluation. Colonial Exploitation is deliberately unaffected.

## Eligibility contract

A project may start only when all of the following are true:

- actor uses `law_colonial_resettlement` or `law_frontier_colonization`;
- actor is recognized or unrecognized, but not decentralized;
- target is decentralized;
- selected state is a primary-culture homeland of the actor;
- actor has an actual province border with the target, or direct strategic adjacency across one sea node to a target-controlled port province or a target-held island shore disconnected by land from every designated port;
- selected state has no active `ffcs` project;
- actor has no other active project in the selected state region; projects sponsored by other countries are allowed;
- actor is below its custom project cap of two projects per Colonial Affairs level;
- actor and target are not at war with each other.

Players and AI may start projects at any strategic-region interest tier, including zero. The monthly project rechecks sponsor validity, target type and ownership, culture, hostility and access.

## State machine

```text
available state
    -> project started
    -> phase 0 / administrative preparation
    -> phase 1 / seed province
    -> phase 2 / contiguous expansion
    -> phase 3 / contiguous expansion
    -> phase 4 / contiguous expansion
    -> completion / final reachable province transferred

At any monthly tick:
    invalid sponsor, law, culture or ownership -> cancel and clean counters
    original owner has no remaining state in the region -> cancel as target exhausted
```

After the immediate foothold splits the state, the project variables remain on the sponsor-owned project state. The original owner's residual state is rediscovered from the fixed state region each month. The sponsor and original owner keep numeric active/inbound counters. Monthly maintenance is dispatched from the sponsor's country pulse and scans only while that sponsor has active projects; this avoids relying on decentralized target countries receiving country pulses.

`on_state_owner_change` cancels a project immediately if war or another effect transfers its project carrier to a third party. It also reconciles every project in that state region: when one competitor or an external conquest removes the original owner's last state, all remaining projects against that owner terminate as target-exhausted. Cleanup decrements the saved original owner rather than the new owner, preventing stranded concurrency counters.

## Progress model

Monthly progress starts at 0.5 points. Add 0.25 per Colonial Affairs level, 0.25 for quinine, 0.5 for civilizing mission, 0.5 for land adjacency and up to 2 points for incorporated population (1 per 10 million). Subtract 0.25 if turmoil reaches 25%.

Divide this subtotal by the sponsor's active project count, apply a floor of 0.25, then multiply by 2.5 and the Homeland Settlement Speed game rule before dividing by 3. The rule offers 0.5×, 1×, 2× and 3× for all sponsors. Both the default setting and saves without the rule use 1×. Fractional gains accumulate each month. The overview displays the monthly gain to two decimal places. Severe malaria requires quinine to start a project but does not reduce monthly progress.

Acceptance initializes progress at 25 and immediately transfers one seed province, so every successful action produces a visible foothold. Later province transfers use dynamically spaced progress thresholds and each monthly pulse can transfer at most two provinces. The first transfer spends its threshold, any remaining monthly progress may spend the recalculated second threshold, and excess beyond that second transfer is discarded. New projects therefore cannot build a hidden transfer backlog or reach 100 while another reachable transfer remains. The 50, 75 and 95 thresholds remain presentation milestones only; crossing 50 grants the sponsor a state-region claim once. Territory disconnected by both pixel borders and unconditional map straits remains with the original owner.

The institution is read through proven 1–5 trigger tiers because Victoria 3 1.13 exposes an investment-level comparison trigger but no proven numeric getter. The same explicit tiers set the concurrent-project limits to 2/4/6/8/10. Lowering institution investment does not cancel projects already in progress, but it prevents starting another project until the active count falls below the new cap.

## Province progress

The generator separates four-neighbour land borders (with horizontal wrapping) from unconditional sea straits. A land seed requires a real border with the sponsor. Overseas routes require a sponsor port and direct strategic adjacency to the coastal target. The usual landing site is the target-held regional port. If the target lacks the port, the generator allows sea-facing provinces on land masses with no designated port. It reads sea colors from `sea_starts` in `default.map` and follows land borders across regions before adding straits. Lake shores are excluded. The first matching shore in the selected state wins, ordered by descending island size and then ascending province ID. The owner is checked again at transfer. A one-province target completes immediately. Larger targets transfer one anchor and use the regular frontier. An island anchor substitutes for ownership of the regional port while the sponsor still needs the anchor and a local port building. Each continuing project stores its seed in `ffcs_settlement_anchor_v4`. Older projects adopt their first surviving recorded acquisition on the next pulse. State-carrier rebinding copies the anchor with the acquisition history.

To build the frontier, traverse only recorded, currently sponsor-owned provinces reachable from the anchor within the region. Visit the anchor’s land neighbours in order of their shortest distance through the project footprint. Admit all original-owner candidates in the first land layer with a frontier. Later layers can add contacts to those candidates. Count one contact per adjoining project province, with weights of 1, 3 and 9 for one, two and at least three contacts. After traversing the land component, use recorded, still-owned far shores as the starting points for the next islands’ land layers. This also handles old projects with multiple landings. A new strait crossing uses the nearest eligible strait layer only when all reachable islands lack land candidates. Each refresh derives the layers from current ownership, the saved anchor and the acquisition history. Rebuild on each project pulse and after every monthly transfer. The last-province check and early completion read the same frontier. Losing an established anchor cancels the project.

After every transfer, the next threshold is recalculated as `current progress + (100 - current progress) / remaining target provinces`. This spaces the remaining reachable provinces across the remaining progress without storing an original province total. A monthly gain first stops at the next threshold and transfers one province. Its unused progress is then compared with the recalculated threshold: if sufficient, a second province transfers and any further excess is discarded; otherwise the unused progress remains toward the next month. A selectable state already reduced to one province completes immediately at acceptance; otherwise the last province transfers only if it remains on the same project frontier. Once an established project has no legal frontier, its next monthly check completes it immediately and releases its concurrency slot instead of waiting for progress 100. Overseas projects charge `100000` when accepted and create a level 1 port during the immediate foothold transfer. Existing projects without `ffcs_settlement_next_province_progress_v3` derive it before their next monthly gain; legacy projects already at 100 continue draining any reachable backlog by up to two provinces per pulse.

## Native feature parity

| Native behavior | Result | Notes |
|---|---|---|
| exact target eligibility | reproduced | hard state trigger for both player and AI |
| coastal/adjacent access | reproduced | actual province border or one-sea-node strategic adjacency to a target-controlled port province or a target-held island shore disconnected by land from every designated port |
| initial foothold | reproduced | land, port or island foothold on acceptance |
| province-by-province visual growth | approximated | one contiguous project-frontier province at each dynamic threshold |
| overseas port cost and provision | reproduced | £100,000 at acceptance; level 1 port after foothold |
| growth divided among colonies | reproduced in intent | custom active-project divisor |
| institution/technology scaling | approximated | explicit tiered progress model |
| malaria/terrain delay | omitted | severe malaria retains the quinine entry requirement only |
| competition | reproduced | multiple sponsors may compete in one region; each project can take only provinces still owned by its fixed original target |
| colony tension/native uprising | omitted | no independent resistance timer or resistance-driven failure |
| colony pause/resume | omitted initially | cancellation is automatic; manual controls can be added later |
| colonial state flag | not scriptable | completed land is unincorporated, not a native colony object |
| native player map interaction | disabled for both FFCS laws | zero colonial-growth generation invalidates the command before seed creation |
| company colonization charter | disabled for both FFCS laws | charter availability has the same law gate for player and AI |

## Compatibility

The final AI score table is copied from `2050 Firefall — Core Balance Adapter` and changes only the `stance_colonize_region` eligibility for the two FFCS laws. Both final Firefall law definitions are copied with only one added `state_colony_growth_creation_factor = -100` field inside their existing `modifier` blocks; this avoids relying on duplicate singleton-block injection. The company-charter gate relies on the final `colonization_charter` definition. All three are intentionally load-order-sensitive and must be compared whenever an upstream law, institution, AI strategy or charter definition changes.

Old saves may already contain engine-native colonies or active company charters created before version 0.2. FFCS does not destructively transfer or delete that territory. Active FFCS projects created before version 0.3 lack a provable route/frontier record and cancel on their next monthly check without returning land or money. Projects from the broken quoted-province-ID or route-scope test builds reset a phase that left no sponsor-owned frontier, re-evaluate the real land/port seed and retry it on the next sponsor monthly pulse. Version 0.4 preserves existing projects while removing the obsolete state-region-wide sponsor lock through `ffcs_settlement_schema_v2`; `ffcs_settlement_schema_v3` preserves active projects while removing their legacy resistance variable.

No machine-specific game or Workshop path is stored in runtime files. Tool scripts accept paths as command-line arguments.
