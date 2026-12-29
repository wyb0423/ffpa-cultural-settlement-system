# FFPA Cultural Settlement System — Agent Guide

## Scope

This Victoria 3 1.15 mod replaces the native player, AI and company-charter paths for Colonial Resettlement and Frontier Colonization with a custom settlement system. Targets must initially be homelands of a sponsor primary culture. Neoimperialism lifts this restriction. It is designed for the final database produced by:

1. `[1.15] Tech & Res`
2. `2050: The Fire Falls`
3. `2050 Firefall — Victoria 3 1.15 Compatibility`
4. `2050 Firefall — Core Balance Adapter`
5. this mod

The identity and dependency contract in `.metadata/metadata.json` is authoritative.

## Ownership

This mod owns only:

- the `ffcs_*` settlement speed game rule, diplomatic action, triggers, values, effects, modifiers, events, notifications and save variables;
- generated `ffcs_*` province-route triggers and state-region phase effects;
- the final `REPLACE` copies of Firefall's `law_colonial_resettlement` and `law_frontier_colonization`, changed only to place the native colonial-growth-generation hard-off inside each existing `modifier` block;
- the six visibility, enactment, AI and imposition gates in `REPLACE:law_colonial_exploitation` and the sole policy override of the compatibility pack’s `firefall_grant_colonial_exploitation` country effect. Keep the law ID and all non-gate fields. Leave the four callers in the existing same-path providers.
- the final `REPLACE:colonization_charter` copy needed to add both law guards to its singleton `possible` section;
- the final `INJECT:ai_strategy_default` copy needed to disable native AI colonization for both laws.

It does not semantically alter the rest of those copied law definitions, the colonial institution definition, global colony concurrency defines, state-region data, culture definitions, or native colonization GUI. The validator must keep both law copies token-identical to the final Firefall provider after removing the single FFCS hard-off field. Colonial Affairs levels remain the capacity input for FFCS, while the law-level hard-off makes the engine-native map command invalid before execution.

## New campaigns and same-version saves

Keep the following names and meanings stable across initialization, monthly ticks, ownership changes and reloads within the same release.

- `ffcs_active_settlement_count_v1`
- `ffcs_active_settlement_states_v1`
- `ffcs_inbound_settlement_count_v1`
- `ffcs_settlement_sponsor_v1`
- `ffcs_settlement_original_owner_v1`
- `ffcs_settlement_progress_v1`
- `ffcs_settlement_phase_v1`
- `ffcs_settlement_schema_v1`
- `ffcs_settlement_schema_v2`
- `ffcs_settlement_schema_v3`
- `ffcs_settlement_route_v2`
- `ffcs_settlement_anchor_v4` (fixed first foothold)
- `ffcs_settlement_provinces_v2`
- `ffcs_settlement_next_province_progress_v3`

## Generated data

`common/scripted_effects/ffcs_generated_province_phases.txt` and `common/scripted_triggers/ffcs_generated_province_routes.txt` are generated from the effective Firefall state regions, `provinces.png` and `adjacencies.csv`. Keep them directly inside their database directories because Victoria 3 does not load these databases recursively. Modify the generator, not the generated files. Generated effects must use unquoted literal province database IDs to preserve the literal province references verified by the generator. Generated seed triggers must receive sponsor and target-owner scopes explicitly and must not depend on the caller's `root` scope.

## Discovery text and choices

- Change event bindings in `tools/generate_discoveries.py` and regenerate the outputs. Maintain both languages in the discovery and landmark localization files. Keep the event IDs, choice order and saved record references consistent.
- Write the discovery brief around the find, the local decision and competing uses. Save eyewitness detail for the flavor text. In a later report, lead with the recorded facts and keep the earlier scene separate. Acknowledging a record must never repeat a reward.
- In each discovery brief, highlight one short subject with `#O`. Keep the dynamic region name outside it. Use `#V` for the threshold in a gated choice hint. These are local formatting rules checked by `tools/validate_mod.py`.
- Give each independent requirement and the fallback its own tooltip entry. Check eligibility at display and settlement separately. Follow the [discovery test matrix](docs/RUNTIME_TEST_MATRIX.md#discovery-events) for generated output, bilingual labels and replay checks.

## Regression rules for routes and journal rows

- Apply partial state overrides on top of inherited regions. Accept resolution of an upstream duplicate only when the province stays with an original claimant, the full province inventory and uncontested assignments are preserved, and ports and region keys remain intact. Reject a later reassignment even if the total count stays constant.
- Compare the manifest’s duplicate resolutions, per-region counts, port IDs, adjacency input and generated hashes against the resolved map. Regenerate effects, triggers and the manifest from the same inputs. When only a manifest changes, verify both generated scripts are still byte-identical.
- Check every caller after a trigger signature change. In particular `ffcs_project_has_frontier_v4` reads land and strait candidate lists on the project carrier. Test an exhausted land frontier with a valid strait, a missing anchor after a carrier change and competition for the original owner’s last province. Never infer exhaustion from a rounded percentage.
- Keep `FFCS_SETTLEMENT_PROGRESS_DISPLAY` in both languages and evaluate it in the state row. Verify the ordinary and `_third_party_name` / `_third_party_desc` notification keys. Reuse the ordinary text only when both audiences have the required scopes.

## Required checks

Before editing, inspect `git status --short --branch` where applicable and preserve user changes. Validate:

- JSON metadata parsing;
- balanced Paradox Script braces and quotes;
- unique owned top-level IDs;
- identical English and Simplified Chinese localization key sets;
- UTF-8 BOM on localization files;
- generated data determinism and complete province assignment;
- exact final Firefall token parity for both replaced laws after removing the FFCS hard-off field;
- the final upstream `ai_strategy_default` strategic-region score table;
- for changes to colonial laws or grants, run `python3 tools/check_colonial_law_stack.py --game-root GAME --load-order LOAD` against a full playset and check all 12 supported combinations. The script simulates switches in memory.
- `git diff --check` where the directory is in a Git worktree.

Runtime evidence must distinguish file loading, top-level parsing, on-action dispatch, trigger/effect execution and final state after later-loaded content.

Commit approved code changes together with their generated outputs. Push only on request. Never force-push.
