# Runtime Test Matrix

## Purpose

Static validation proves file structure and final-database assumptions. It does not prove that the engine selected the final `REPLACE`, dispatched an on-action, accepted a scope transition or retained the final state after later-loaded content. Run this matrix with the authoritative load order:

1. `[1.15] Tech & Res`
2. `2050: The Fire Falls`
3. `2050 Firefall — Victoria 3 1.15 Compatibility`
4. `2050 Firefall — Core Balance Adapter`
5. `FFPA — Cultural Settlement System`

Use a disposable campaign started with the current release. Disable diagnostic logging during performance tests.

## Preflight

Run local validation:

```powershell
python3 tools/validate_mod.py
```

Run final-stack validation by supplying installation paths as arguments. Paths are development inputs and must not be written into portable Mod data:

```powershell
python3 tools/validate_mod.py `
  --game-root '<Victoria 3 game data root>' `
  --tech-res-root '<Tech & Res root>' `
  --firefall-root '<Firefall root>' `
  --firefall-compat-root '<Firefall 1.15 compatibility root>' `
  --core-balance-root '<Core Balance root>'
```

The final-stack map check uses the same NumPy and Pillow dependencies as the generator. The final-stack result must report:

- exact directed pixel borders for both seed dispatchers, and the distinct land and strait edges for the project frontier;
- sea-facing shores on portless land masses, including Hormuz despite its strait, excluding the M35 lake island;
- native colony port provision `yes`, cost `100000` and level `1`;
- a negative colonial-growth remainder after the conservative positive-source bound;
- exact final Firefall token parity for both replaced laws plus one hard-off field each;
- exact Core Balance AI token parity plus one shared two-law gate;
- the expected final upstream law and company-charter providers for both laws.

### Regression controls after changing the map or generated data

Use Python 3.11 with NumPy and Pillow. For the current Firefall stack, the compatibility package supplies the resolved state regions. Run from this repository with `COMPAT` set to its root and `GAME` pointing to the game data directory.

```sh
python3 tools/generate_province_phases.py --check \
  --state-regions "$COMPAT/map_data/state_regions" \
  --provinces-image "$GAME/map_data/provinces.png" \
  --adjacencies "$GAME/map_data/adjacencies.csv"
```

Pass `--default-map` when the effective sea definitions do not sit next to the province image. This compares both scripts and the manifest byte for byte without writing. For an isolated rebuild, omit `--check` and supply temporary paths for `--effects-output`, `--triggers-output` and `--manifest`. Recheck which files win after any load order change.

| Case | Check |
|---|---|
| Raw duplicate claim resolved by the compatibility layer | Confirm `xC02050` belongs only to South Cameroon in the resolved map. Verify the manifest reflects the resolution even when route scripts did not change. |
| Negative control in a temporary fixture | Move an uncontested province or change a port. The validator must reject the fixture even when province totals agree. |
| Journal reads 100 while still open | Record unrounded progress, `ffcs_settlement_next_province_progress_v3` and the two frontier lists. Advance one monthly pulse and compare the anchor, transferred provinces and notifications. |
| Third-party observer | Confirm the action title and description for both the actor and an observer in English and Simplified Chinese. Check that each row displays its own progress and monthly gain. |

## Diagnostic switch

With the game in debug mode, enable lifecycle logging from the console through
the bundled hidden debug event:

```text
event ffcs_debug.1
```

Enabling diagnostics also runs a one-shot AI eligibility probe. Re-run it at
any time without toggling the switch:

```text
event ffcs_debug.3
```

Disable it immediately after the functional test:

```text
event ffcs_debug.2
```

`ffcs_debug_enabled_v1` is a test-only global switch, not a supported save interface. Enabled logging emits only for countries and states already carrying FFCS work. Search `game.log` and its rotated files for `FFCS|`.

The generic `effect ...` console command is not available in Victoria 3 1.15;
the event command is the supported test entry point for this Mod.

Expected lifecycle markers:

```text
FFCS|PROJECT_CREATED / FFCS|PROJECT_REJECTED
FFCS|AI_PROJECT_STARTED
FFCS|PROJECT_CARRIER_REBOUND
FFCS|PROJECT_RECOUNTED
FFCS|SEED_TRANSFERRED
FFCS|PHASE_APPLIED / FFCS|CLAIM_GRANTED
FFCS|TARGET_EXHAUSTED
FFCS|PROJECT_COMPLETED / FFCS|PROJECT_CANCELLED
FFCS|JOURNAL_INVALIDATED
FFCS|AI_BLOCKED / FFCS|AI_CANDIDATE_FOUND / FFCS|AI_NO_ELIGIBLE_TARGET
```

Every routine marker above is emitted only while `ffcs_debug_enabled_v1` exists, except `FFCS|AI_PROJECT_STARTED` and `FFCS|INVARIANT_FAILED`, which are unconditional. Sponsor, region and project fields must not be blank or `NULL_STATE`.

The AI probe logs only the first eligible state for each otherwise ready AI
sponsor. `AI_NO_ELIGIBLE_TARGET` means the shared eligibility trigger rejected
every state. After the next half-yearly country pulse, an eligible sponsor must
emit `AI_PROJECT_STARTED`; a candidate without that marker means the shared AI
dispatcher or startup revalidation failed.

## Gate A — Native Establish Colony

### FFCS laws

1. Use a recognized country with Colonial Resettlement, Colonization technology and at least one Colonial Affairs level.
2. Select a state that would otherwise be colonizable.
3. Confirm that **Establish Colony** is invalid before execution with the no-colonial-growth reason.
4. Attempt the command and advance one day.
5. Confirm that no seed province, native colony marker or company colony was created.
6. Repeat steps 1–5 under Frontier Colonization.

### Colonial Exploitation

Use a fresh process and a new campaign for each of the eight supported configurations. Keep the compatibility pack at 1.1.x. Run each row with the Setting Adapter off and on. In the rows with Core Balance and the Setting Adapter, repeat with Flavor Pack enabled. FFCS requires Core Balance. The four combinations missing a Flavor Pack dependency are covered by offline file checks only.

| Core Balance | FFCS | Law availability | Event .1 a, b, e and company release | Event .1 c |
| --- | --- | --- | --- | --- |
| On | On | Hidden, no enactment or imposition | Colonial Resettlement | Colonial Resettlement |
| On | Off | Firefall rules | Colonial Exploitation | Colonial Resettlement |
| Off | Off | Firefall rules | Colonial Exploitation | Colonial Resettlement |

1. Check the law picker, AI selection and diplomatic imposition using a country otherwise eligible under Firefall. With Core Balance confirm the 212 Frontier Colonization and 17 Colonial Resettlement starts.
2. Inspect the new colonial administration after each choice. For company release record **both** countries before and after. The original command runs directly in `effect`, outside `scope:target`. Verify the recipient in the game and check for later law changes.
3. Reload the same campaign with the same mods, advance a pulse and recheck. With FFCS, confirm native colony creation remains unavailable under both supported laws. Inspect logs for missing effects, scope errors and duplicate event IDs.
4. Record these observations separately from the offline results of `tools/check_colonial_law_stack.py`.

## Gate B — Company colonization charter

1. Use a company eligible for `colonization_charter` under ordinary vanilla conditions.
2. Under Colonial Resettlement and then Frontier Colonization, confirm that the charter is unavailable and displays the FFCS law explanation.
3. Confirm that AI cannot grant it during an observer run.
4. Switch to a control colonization law and confirm that the original unrecognized-owner and company eligibility rules still apply.

## Gate C — Cultural target restriction

For the same sponsor, prepare two otherwise equivalent target states:

- positive: a decentralized-country state that is a homeland of at least one sponsor primary culture;
- negative: a decentralized-country state that is not a homeland of any sponsor primary culture.

The custom diplomatic action must list/select only the positive state. Repeat once for a player and once for AI. A negative state receiving a project is a release blocker even if it later cancels.

Run both controls with zero strategic-region interest and without Neoimperialism. For an overseas player case, start as Midye Woods with zero interest in the Near East and use Establish Homeland Settlement on the Konya Tribes. With an active port and the other entry conditions met, Hudavendigar must be selectable and acceptance must establish the first foothold at its port. Repeat from the same opening position with no active sponsor port and verify the overseas route is unavailable.

As a separate negative control, prepare an otherwise eligible homeland state owned by an unrecognized country. It must not be listed or selected by either the player or AI.

## Lifecycle and cleanup

For one valid project, confirm in order:

1. acceptance immediately transfers a visible foothold and emits `PROJECT_CREATED`, `SEED_TRANSFERRED`, `PROJECT_CARRIER_REBOUND` and `PHASE_APPLIED|...|PHASE=1` once; the rebound carrier may remain on the original owner's residual state or follow the sponsor when the whole state changes hands;
2. the first transferred land province touches sponsor territory by a pixel border, while an overseas project is directly adjacent across one sea node and transfers the port province or one eligible island shore first;
3. the sponsor emits one `PROJECT_RECOUNTED` on the monthly pulse, progress changes in the next save, never exceeds the next province threshold while a transfer is available, and no pulse transfers more than two threshold-based provinces;
4. crossing 50 emits `PHASE_APPLIED` and `CLAIM_GRANTED` once and gives the sponsor a claim on the state region without a milestone transfer burst;
5. every later transfer touches the connected project footprint and recalculates `ffcs_settlement_next_province_progress_v3`. In the Core Balance Uliastai opening, seed `x03AA72` has four eligible neighbours. The distant enclave beside `x03BD0A` must remain unavailable. In Konya, start at `x1D4A61` and acquire `x8505DE`. The next transfer must be `x9E386C`, the other neighbour of the foothold. Reload a same-version project that already owns all three plus `xF7871B` and `x472F2C`. Its next transfer must select `x56087A` or `x93F78F` with relative weights 3 and 9;
6. with both a land and a strait candidate, only land can transfer. Once land is exhausted, cross the strait and resume land growth. The last province follows the same rule. Complete and release the slot when neither frontier remains;
7. an overseas project deducts exactly `100000`, creates exactly a level 1 port after the foothold, and gives no refund on cancellation;
8. sponsor active and target inbound counters return to zero.

A selectable target state with only one remaining province must instead transfer and complete immediately on acceptance, including the normal overseas charge when applicable.

### Hormuz island landing

1. Create an Ottoman test case with Neoimperialism, a port on the Persian Gulf and a free slot. Confirm J74 holds only `x0170A0` in `STATE_LARISTAN` while Iran owns `x350DED`. The strait to `xAAA21C` must not count as a free land route.
2. Preview the action twice. Neither preview should deduct funds. Accept once and verify route 2, one £100,000 charge, immediate transfer of the island and a level 1 port if absent. Iran keeps its mainland, designated port and existing port levels.
3. Check that the sponsor's project count returns to its previous value and no project modifier or journal row remains. Reload, advance a month and verify no second charge or transfer.
4. Repeat with the AI eligibility probe and half-yearly pulse. Check that the candidate state survives the switch to sponsor scope. Without a sponsor port or strategic adjacency, neither entry path should qualify.
5. Negative controls include a mainland shore connected to a third-party port and the lake island M35. Neither may use the fallback.

### Nunavut and archipelagos

1. Use a sponsor with strategic adjacency, a port, a free slot and the required technology. Check N13, N14, N15, N17, N18 and N22. Record the coastal and strategic adjacency gates separately for the Arctic sea nodes.
2. Accept N13. Confirm one charge, one coastal transfer, the anchor on that shore, a local port and no transfer of the mainland port. Save and reload. Confirm the monthly pulse keeps the project and observes the ordinary two-transfer limit.
3. Confirm a two-province island keeps its second province until its threshold. Losing the landing or local port must invalidate a continuing project. For a disconnected archipelago, complete the reachable frontier before starting a separate landing. Check the AI pulse uses the same rules.

### Single-province preview and completion

1. Hover and cancel one land target and one island target repeatedly. Check rotated error logs for missing route variables and invalid comparisons. Verify no money, project counters, modifiers, ownership or ports changed.
2. Accept the sea target, then the land target. Confirm only the sea target costs £100,000 and receives port provision. Repeat in reverse order and with both targets eligible in the same AI pulse across different sponsors.
3. Confirm the project clears once, the last province changes hands once, and the next monthly pulse performs no further transfers or charges.

### Cancellation and recovery

Run separate cancellation cases for ongoing multi-province projects.

- sponsor changes away from both FFCS laws;
- target ceases to be a primary-culture homeland before Neoimperialism;
- target owner changes externally;
- sponsor becomes invalid or hostile to the current target owner;
- the active land or overseas route is lost.

Losing only strategic-region interest must not cancel an active project. An active project without `ffcs_settlement_next_province_progress_v3` must derive a threshold before its next monthly gain without resetting its current progress. A new large project whose monthly gain crosses one threshold must transfer exactly one reachable province and keep the unused progress below its recalculated next threshold. A gain large enough to cross two recalculated thresholds must transfer exactly two reachable provinces, discard excess beyond the second threshold and remain below 100 while another reachable transfer exists.

In a controlled test, clear the anchor record of a multi-centre project. Verify that the first still-owned recorded province becomes the anchor, distant acquisitions keep their owner, and progress, thresholds and counters survive. Save and reload. Cut an intermediate project province and verify the disconnected branch stops contributing candidates. Capture the fixed anchor and verify cancellation even if other project provinces survive.

Each case must emit one `PROJECT_CANCELLED` with the expected reason. No project marker or versioned state variable may remain.

## Diplomatic preview and acceptance

1. Pause and repeatedly hover, switch and cancel targets with a land seed (Konya) and an overseas port (Adana). Check every rotated error log for missing project, route and budget variables. Preview must leave money, ownership, counters and project variables unchanged.
2. Accept each route on a multi-province target. Check one recorded foothold and one anchor on the rebound carrier. The land route is free and the sea route costs 100,000 exactly once. No budget or transfer guard may survive the action.
3. Repeat with an AI sponsor, a one-province target and a target that loses eligibility between selection and acceptance. Check the existing immediate-completion and rejection paths.

## Competitive settlement

1. Have countries A and B start projects in the same state region against the same decentralized country D. Both projects must establish distinct sponsor-owned carriers and appear only in their own sponsor's Journal Entry.
2. Have A attempt a second project in that region. It must fail revalidation with no fee, incident, counter or project variable mutation; B's project must not block A's first project.
3. Advance both projects across 50 progress. Both sponsors must receive a region claim exactly once.
4. Inspect every transferred province. Valid ownership transitions are D→A or D→B only; A→B and B→A are release blockers.
5. Let A take D's last reachable province. A must emit `PROJECT_COMPLETED`; B must emit `TARGET_EXHAUSTED` followed by one `PROJECT_CANCELLED|...|REASON=TARGET_EXHAUSTED` in the same ownership-change flow.
6. If B has no other project, its active counter must disappear and `JOURNAL_INVALIDATED` must follow. If B has another project elsewhere, only the exhausted row disappears.
7. Repeat with two different original owners in one state region. Exhausting one owner must not cancel projects against the other.
8. Repeat by removing D's last state through war or an external effect. The state-owner-change reconciliation must produce the same cleanup.
9. For an overseas contest over a unique port, confirm that a later sponsor without a remaining valid seed route cannot start and cannot take the first sponsor's port.
10. The acceptance tick must not emit `Failed to fetch variable for 'ffcs_transfer_budget_v2'`, `Event target link 'var' returned an unset scope` or `PROJECT_CARRIER_REBIND_FAILED`.
11. Load a save in which an established project's variables remain on D's residual target state. On the next monthly pulse, `PROJECT_CARRIER_MOVED` must appear once, the full project state and province list must exist only on A's state, and B must then be able to select D's residual state if its own route remains valid.

## Journal overview

1. Start one land project and one overseas project. Confirm a single **Cultural Settlements** Journal Entry appears with two rows.
2. Confirm each row shows the correct state, route, phase, progress and monthly capacity. Clicking a row must open that state. Reopen the overview and check that the bar fits between its label and percentage at each tested UI scale. Check the new session's GUI log for any `Widget cannot have a position in a layout` error from `ffcs_settlement_overview.gui`.
3. Advance one monthly pulse and confirm the actual progress change equals the smaller of the displayed monthly capacity and the distance to the next province threshold.
4. Cross 50, 75 and 95 progress and confirm the row phase and corresponding notification update once each, including when one pulse jumps directly to 100, with no extra province transfer caused solely by a milestone.
5. Complete or cancel one project and confirm only its row disappears. End the last project and confirm the Journal Entry invalidates, clears its saved row list and emits `JOURNAL_INVALIDATED` only while debug logging is enabled.
6. Remove only the `ffcs_active_settlement_states_v1` list from a test campaign with active projects. Confirm the next monthly pulse rebuilds the list and Journal Entry without resetting progress.
7. With debug logging enabled, initialize twice and reload. Check for a single `SCHEMA_MIGRATED` per version (2 and 3) on the first initialization only, with no change in ownership or project counters.

## Final-state evidence

An effect log proves only immediate execution. After completion or cancellation:

1. advance at least one monthly pulse;
2. save and reload;
3. inspect ownership, state type, project marker and country counters again;
4. search later log entries for another Mod rewriting the same state or top-level definition.

Only this post-reload observation counts as final retained-state evidence.

## AI and performance runs

Restart the game after installing the scripts, then run a 24-month functional observer test followed by a five-year stability test. The first eligible AI start should occur on the next half-yearly country pulse and emit unconditional `AI_PROJECT_STARTED`. Record starts, legal targets, completions, cancellations, native colonies and stuck projects. Then repeat the same save and speed with FFCS disabled for a tick-time baseline. The performance run must have `ffcs_debug_enabled_v1` removed.

Release thresholds are defined in `PERFORMANCE_AND_AI.md`.

## Discovery events

Run these from the mod root. Unit tests use the sibling Core Balance checkout. The last command also accepts `--core-balance-root PATH`. Its replay executes script branches, substitutes controlled outcomes for native operations and models a reload by copying state. It cannot prove engine dispatch or serialization.

```sh
python3 -B tools/generate_discoveries.py --check
python3 -B tools/generate_discovery_targets.py --check --game-root "$GAME" \
  --tech-res-root "$TECH_RES" --firefall-root "$FIREFALL" \
  --firefall-compat-root "$COMPAT" --core-balance-root "$CORE"
python3 -B -m unittest discover -s tools -p 'test_discovery_*.py'
python3 -B tools/check_discoveries.py
```

Edit the catalog in `generate_discoveries.py` and both discovery localization files together. Omit `--check` to rebuild generated scripts. The separate target generator resolves literal tech and culture names in dependency order, including Firefall's replacement of vanilla cultures. New targets from optional later mods get licensing or salvage money instead. Leave the province generator untouched.

Pair FFCS 0.7.0 with Core Balance 1.2.x. The replay reads the opening atlas from Core, checks all 20 landmark routes, and compares stage caps with the independent crew-month table in `tools/discovery_environment.py`. It checks all 12 tiers for both landmarks and the 16 ordinary hazard stories. The longer remediation schedule leaves the 12 and 24 crew-month awards unchanged.

### Text and option review

| Surface | What to verify |
|---|---|
| Discovery | Read the brief and choices with the scene hidden. The player should understand the trade-off. Check that the region link, short highlighted subject and choice labels remain distinct in both languages. |
| Gated choice | Compare the displayed requirement with the trigger just below and at its threshold. Check loss of control separately. Distinguish resources required for eligibility from resources actually spent. |
| Settlement | Change eligibility between opening and answering. Compare the outcome with the stated fallback, including payments, local effects and cooldown. Inspect the expanded tooltip for duplicated native effects and empty rows. |
| Later report | Verify the historical discoverer, date and current status even when the original country no longer exists. Keep the scene below the record. Opening and acknowledging the report must not change payment or ownership. |

The presentation tests check bindings, markup and selected eligibility boundaries. The replay compares the fallback with the default choice for every gated discovery. Verify actual wrapping, dynamically resolved names and which choices appear together in the game client when a runtime check is authorized.

### Recovery and runtime evidence

The recovery tests call the monthly project eligibility trigger on competing carriers and inject missing effects or interruptions. The replay passes only recipient, region and ticket across a discovery dispatch. It checks briefing triggers and immediate effects separately. Compare the following observations with engine behavior when running the acceptance cases.

| Case | Expected evidence |
|---|---|
| Winner eliminated, an earlier rival has changed law or lost its anchor | The dead winner's old window cannot pay. Only an eligible rival can succeed, even before country cleanup. If none qualify, the claim is released and the ticket remains invalid. |
| Missing payment or partial licensing | The affected part stays at 1 and the region at 5. Revisit after a month and verify that no economic effect repeats. Confirm reserve growth or debt reduction, pool growth, state population, new modifiers and Core's capped regional balances separately. |
| Research | Check technology completion or a rise across a 2.5 percentage point progress boundary. A smaller unobservable change or a pre-existing local bonus whose refresh cannot be confirmed stays under review. |
| Ownership or tier changes during recovery | A missing pick cannot start payment or grant a mark. A complete pick retains answer-day exclusions. Recheck current ownership and tier before delivery. |
| Later holder | Check that only the reader event entry records receipt. A missing entry allows one retry in a later month while still holding land. A second failure leaves the journal and stops automatic requests. |
| Interrupted ordinary answer | Confirm per-country quarantine before payment and after pending-lock cleanup. Exclude the story from pool checks and draws. Undelivered offers remain eligible. |

For runtime acceptance, keep separate evidence for file loading and parse errors, the diplomatic action or country pulse, the event and option effects, and the resulting state after the next pulse. Compare a fresh error log against the same playset without this change.

1. Start fresh campaigns with the environment rule on and off. Cross 40 with 8–10 projects over ten years at varying speeds. Check actual progress, pending offers and the 12-month minimum after an answer. Verify a full 18 months with fewer than two eligible completed projects. Include timeout and a reload before selection. Each ordinary event ID appears at most once per nation.
2. In the Home Counties, compare immediate success on the single province with a rival crossing 50 first. Repeat with early frontier completion, cancellation, same-month arrivals and an ordinary choice still pending. Verify one region reservation and one local mark, no extra claim and no new progress notification type.
3. Check both tracks in Beijing. From zero work, Sinai and Lima should reach 12/546 and 12/552, Panama 12/480 and 12/414. Compare balances immediately before and after selection to isolate natural decay. Clear one track before discovery to test a single award of 24. Western Switzerland and Northern Norway start clean. No award can build a station or exceed the stage threshold minus 0.00001. At the cap, check the next operating or natural tick and its notification.
4. Save and reload the same campaign before and after the offer. In Panama let war ruins downgrade before selecting. The new stage must start at zero and the waterworks still receive 12. Lose all local land before selection, then repeat with a reconquest. Verify recipient, cash fallback, research, crew size and permanent marks in the save. Cancel after settlement of rewards and check persistence. Confirm that unclaimed sites stay available after failed projects.
5. Compare small, medium and large economies. Observe AI choices at the three resource thresholds, during default and after recovery. Check event art, both languages, automatic effect tooltips, AI budgets and monthly tick time in the full playset.
6. Check stories 29–30 for war ruins, 31–32 for war damage, 33–34 for minefields and 35–36 for saline desert. With the environment rule off or initialization incomplete, verify zero preparation and only general ordinary stories. Earlier saves receive no migration or reseeding. Leave every old claimed region closed.
7. Register ten projects together. Save with two real misses, one blocked offer, ten completed slots, and at months 11, 12, 17, 18, 47 and 48. At month 48 remove expired slots before counting. Exclude lost holdings, merged duplicates, live projects and slots without a matching story from the early threshold. With two eligible slots, allow the same round to continue after a miss. Reload each case and advance one pulse. Verify FIFO ordering, stable ties, the forced third attempt and one active offer. Complete the last project during cooldown. The project journal closes while the queue continues. Repeat with a lost holding, cancellation, rival exhaustion, a carrier change and two completions in one region. Merge without extending expiry.
8. Inspect individual region phases 1 (reserved), 2 (entered), 3 (committing), 4 (settled), 5 (review). Compare reservation, entry, selection and settlement dates with the actual game calendar. January is month zero in the script value. Verify the name follows the same country after formation, and a dead winner uses the fallback. Open two landmarks with a regular report outstanding. Check actual popups, event option previews, native timeout, AI choices, saves before and after entry and the six-month guard. If native timeout plus a month exceeds six months, increase the guard.
9. On a disposable test copy interrupt delivery and confirm one retry with a new ticket. Delayed replies must fail the original ticket check. Two undelivered requests release a regular lock without consuming the story or resetting misses. A landmark uses A and its reservation snapshot. Interrupt one payment after its start flag and check that the item stays under review. Eliminate a winner before any payment and confirm one full month of absence before succession by the earliest still eligible project. Elimination after a payment never reopens a claim.
10. Lose Texas before and after selection. Check that local cash conversion and permanent eligibility are mutually exclusive. Check mark removal after owner change and after the next month, then reacquire and verify only the earned mark returns. Confirm the later holder sees a single illustrated report, including an AI first find. Check the live register on both journal surfaces with no projects remaining and in both languages. Validate the settlement result feed separately from the original six progress messages.
11. With diagnostics enabled, correlate REGISTER and REPORT or LANDMARK lines by country, region, project, event and delivery ticket. Compare country counters for registrations, attempts, failed rolls, forced hits, merged, lost, expired, overflow, exhausted, sent, entered, answered and undelivered. A sent event does not establish display. Benchmark five years plus a ten-year parallel run at the same speed against the same baseline with logging off. Investigate sustained monthly slowdown of 2% or more.

### Offline pacing comparison

Run `python3 -B tools/check_discoveries.py`. The replay interprets the two mods' scripts with native actions stubbed. Deep copies check saved data dependencies only. The controls model the old discard-on-block rule at 20% and 40%. The fixed control uses 24-month deadlines and disables the early draw. The dynamic queue runs the production scripts. Fifty deterministic seeds (0–49) each supply the same project rolls and shuffled general catalogue for each policy. Every report is answered immediately with A. Each simulated country has 3 million people, GDP 10 million, innovation 100 and a research target. Projects complete on crossing, either every twenty months, in groups of five at months 0 and 36, or all together at month 0. Follow every policy through month 48 after the last group. All figures are means per country. The gap includes leading and trailing silence. Blocked and expired count discarded opportunities, not misses.

| Timing | Policy | Reports | Longest gap (months) | Blocked | Expired | Treasury | Investment | Research | People |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Spaced | 20% | 2.18 | 135.68 | 0 | 0 | 18150 | 10500 | 1232 | 2160 |
| Spaced | 40% | 4.34 | 87.92 | 0 | 0 | 35400 | 22500 | 2420 | 4176 |
| Spaced | Fixed | 5.18 | 67.36 | 0 | 0 | 44850 | 26250 | 2728 | 4824 |
| Spaced | Dynamic | 5.18 | 67.36 | 0 | 0 | 44850 | 26250 | 2728 | 4824 |
| Grouped | 20% | 1.44 | 58.80 | 3.32 | 0 | 10950 | 4500 | 924 | 1656 |
| Grouped | 40% | 1.96 | 48.00 | 5.80 | 0 | 14700 | 6000 | 1276 | 2304 |
| Grouped | Fixed | 3.88 | 31.20 | 0 | 2.80 | 32700 | 20250 | 2156 | 3600 |
| Grouped | Dynamic | 5.14 | 27.48 | 0 | 0.14 | 44100 | 26250 | 2728 | 4824 |
| Five together | Fixed | 1.92 | 31.44 | 0 | 1.22 | 14850 | 14250 | 748 | 1728 |
| Five together | Dynamic | 2.48 | 29.04 | 0 | 0.02 | 20100 | 17250 | 1144 | 2016 |
| Ten together | Fixed | 2.00 | 30.00 | 0 | 6.14 | 15300 | 6000 | 1320 | 2304 |
| Ten together | Dynamic | 3.96 | 12.48 | 0 | 2.58 | 33300 | 20250 | 2288 | 3600 |

These are finite samples, excluding landmarks and the economic effects of temporary modifiers. Separately, exact branch enumeration gives 0.40, 1.42, 2.39 and 4.96 expected reports for 1, 3, 5 and 10 eligible draws with uninterrupted delivery. The long-run checks include the two earlier 340-month tests and a third with ten concurrent state references and repeated reloads.
