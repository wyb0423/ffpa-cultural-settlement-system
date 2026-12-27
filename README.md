# FFPA — Cultural Settlement System

This mod completely replaces engine-native colonization for countries using **Colonial Resettlement** or **Frontier Colonization**. The target must belong to a decentralized country. Initially it must also be a homeland of one of the sponsor's primary cultures. Researching Neoimperialism lifts the homeland restriction. The other eligibility and route checks still apply.

The player starts a project through the **Establish Homeland Settlement** diplomatic action and chooses the exact target state. Acceptance immediately establishes the first visible foothold. AI countries use a half-yearly dispatcher with the same hard eligibility checks and shared startup effect. Each Colonial Affairs institution level supports two concurrent projects, for a level 1–5 range of 2/4/6/8/10. Different countries may compete in the same state region, but one sponsor cannot run two projects there. Land projects start on a province sharing a real border with sponsor territory; overseas projects must be directly adjacent across one sea node, cost £100,000, normally start at the target-held port province and create a level 1 port if needed. When the target lacks the regional port, settlers can land on a target-held island shore with no land path to a designated port. The same sea access and cost apply. Only a single-province target completes immediately. Disconnected islands without a strait require separate landings. Monthly progress can transfer up to two provinces from the original target. Growth follows the sponsor-owned project provinces connected to the first foothold. Each transfer draws from the nearest available land layer around the foothold. Within that layer, candidates touching one, two or at least three connected project provinces have relative weights of 1, 3 and 9. A project crosses a same-region strait after exhausting its reachable land. Land expansion then spreads out from the acquired shore.

While projects are active, the **Homeland Settlements** Journal Entry lists every project state with its route, phase, progress bar and monthly capacity. At 50 progress the sponsor gains a claim on the state region; expansion milestones at 50, 75 and 95 also generate notifications. Each monthly gain can pay at most two sequential province thresholds, recalculating after each transfer, so new projects cannot reach 100 while another reachable transfer remains. If competitors exhaust the original target's remaining land, losing projects terminate immediately and their sponsor's last Journal Entry closes.

Both laws receive a hard negative colonial-growth-generation sentinel. Victoria 3 rejects the native **Establish Colony** command when a country produces no colonial growth, before it creates the seed province. Company colonization charters are also unavailable under either law, and native AI colonization-region scoring remains disabled. Core Balance assigns the opening laws to 229 recognized countries. FFCS controls the availability of Colonial Exploitation during play.

### Hobart Accord

With the Setting Adapter enabled, the sponsor's opening state regions keep their normal speed. Elsewhere, members gain 15% of the usual monthly progress at integrity 65 or higher, 40% at 35–64 and 65% below 35. Revision talks raise the minimum speed to 40%. This factor applies after the game speed rule and project split, including in the journal. The first foothold and immediate completion of a single-province target are unchanged. Withdrawal, dissolution or any summit resolution restores normal progress without resetting existing projects. Without the adapter the factor is 1.

## Colonial Exploitation

FFCS [hides the law](common/laws/zzzzz_ffcs_colonial_exploitation_guard.txt) and blocks enactment, AI selection and diplomatic imposition. Its ID, institution, technology, exclusions and modifiers remain available to existing scripts. The [country effect](common/scripted_effects/zzzzz_ffcs_colonial_law_effects.txt) changes four grants to Colonial Resettlement. These are options a, b and e in `colonial_administration_events.1` and the company-subject release callback. Option c always grants Colonial Resettlement.

Use the 1.1.x Firefall compatibility pack and update Core Balance, Flavor Pack and the Setting Adapter together when installed. Remove the retired Core Balance file `common/laws/zzzz_ffpa_colonial_exploitation.txt` if upgrading by copying files. Starting without FFCS restores the Firefall law rules and the default grants even if Flavor Pack or the Setting Adapter is present. Neither optional pack is required for this policy.

Run `python3 tools/check_colonial_law_stack.py --game-root GAME --load-order LOAD` from this repository. Supply a full `content_load.json` with all four local mods active. The check resolves the effective files in memory for eight combinations with Core Balance and four more without Core Balance or FFCS. It leaves the launcher and saves unchanged. See the [runtime checks](docs/RUNTIME_TEST_MATRIX.md#colonial-exploitation) for the remaining in-game steps.

## Settlement discoveries

Each project gets one 20% chance at 40 actual progress. Countries draw from 14 general events and 8 events tied to current hazards. Each event can appear once per country. An open choice blocks further ordinary offers, followed by an 18-month cooldown from resolution. The 20 world landmarks are independent. The first project to reach 50 **or successfully finish** claims the region's event, including an immediate one-province settlement. Cancellation never awards an unclaimed landmark.

FFCS 0.6.0 requires Core Balance 1.2.x. Landmark preparation covers all 12 hazard tiers, including war ruins, war damage, minefields and saline desert. One affected track receives up to 24 base crew-months. With two affected tracks, each receives up to 12. The event records both tiers when it opens. At selection the sponsor must still hold land in the region. A changed tier forfeits its own share. Credit stops just short of the next stage.

The 8 ordinary hazard events still use the original 8 tiers. A minefield alone leaves only general events in the ordinary pool. A minefield alongside irrigation decay also qualifies for water damage stories. With the environment rule off, all 14 general events and 20 landmarks remain available without preparation rewards.

## Load order

1. `[1.15] Tech & Res`
2. `2050: The Fire Falls`
3. `2050 Firefall — Victoria 3 1.15 Compatibility` 1.1.x
4. `2050 Firefall — Core Balance Adapter` 1.2.x
5. `FFPA — Cultural Settlement System` 0.6.0

## Troubleshooting after a map or game update

- **A route disappears.** Check the final province owner, the state’s port province and the applicable land or sea connection. A coastal state alone does not prove the sponsor controls a usable port. Compare the effective map after the compatibility and Core Balance layers with the generated manifest.
- **The journal shows 100 but a project is active.** The label rounds to an integer. Check the saved progress, next transfer threshold, original owner, anchor and reachable frontier before changing anything. A rounded label cannot establish that a transfer ran.
- **A notification shows a raw key.** Test the initiating country and an observer separately. Each language needs the third-party name and description as well as the ordinary keys. Confirm that the progress display resolves on the state row.

Start a new campaign with this release. The [runtime test matrix](docs/RUNTIME_TEST_MATRIX.md) covers same-version reloads, ownership changes and the resolved map. The [Chinese gameplay guide](docs/CULTURAL_SETTLEMENT_GAMEPLAY_ZH.md) covers routes, requirements and costs.

## Important limitation

Victoria 3 does not expose the native colony object, colony tension, or its internal province-growth scheduler as general script effects. This mod reproduces the visible workflow with a scripted project and a generated literal province-adjacency database. The resulting territory is unincorporated, but it is not an engine-native colony while the custom project is running.

See [settlement design](docs/CULTURAL_SETTLEMENT_DESIGN.md) and [performance and AI](docs/PERFORMANCE_AND_AI.md) for implementation details.
