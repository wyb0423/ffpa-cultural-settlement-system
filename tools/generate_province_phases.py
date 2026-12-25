#!/usr/bin/env python3
"""Generate literal province-route dispatchers from the final map database."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


PROVINCE = re.compile(r'(?<![A-Za-z0-9_])x([0-9A-Fa-f]{6})(?![A-Za-z0-9_])')
PORT = re.compile(r'^\s*port\s*=\s*"?x([0-9A-Fa-f]{6})"?', re.MULTILINE)
BLOCK_START = re.compile(r'^\s*(STATE_[A-Za-z0-9_]+)\s*=\s*\{', re.MULTILINE)


@dataclass(frozen=True)
class StateRegion:
    name: str
    provinces: tuple[int, ...]
    port: int | None


def extract_blocks(text: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for match in BLOCK_START.finditer(text):
        depth = 1
        index = match.end()
        in_string = False
        escaped = False
        while index < len(text) and depth:
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char == "#":
                newline = text.find("\n", index)
                index = len(text) if newline < 0 else newline
                continue
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            index += 1
        if depth:
            raise ValueError(f"Unclosed state-region block {match.group(1)}")
        blocks.append((match.group(1), text[match.end() : index - 1]))
    return blocks


def parse_state_regions(directory: Path) -> tuple[list[StateRegion], dict[int, list[str]]]:
    regions: list[StateRegion] = []
    names: set[str] = set()
    for path in sorted(directory.glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        for name, body in extract_blocks(text):
            if name in names:
                raise ValueError(f"Duplicate state region {name}")
            match = re.search(r"\bprovinces\s*=\s*\{([^}]*)\}", body, re.DOTALL)
            if not match:
                continue
            provinces = tuple(
                sorted({int(value, 16) for value in PROVINCE.findall(match.group(1))})
            )
            if not provinces:
                continue
            port_match = PORT.search(body)
            port = int(port_match.group(1), 16) if port_match else None
            if port not in provinces:
                port = None
            names.add(name)
            regions.append(StateRegion(name, provinces, port))
    return sorted(regions, key=lambda region: region.name), duplicate_provinces(regions)


def duplicate_provinces(regions: list[StateRegion]) -> dict[int, list[str]]:
    occurrences: dict[int, list[str]] = {}
    for region in regions:
        for province_id in region.provinces:
            occurrences.setdefault(province_id, []).append(region.name)
    return {
        province_id: owners
        for province_id, owners in occurrences.items()
        if len(owners) > 1
    }


def build_adjacency(image_path: Path, provinces: set[int]) -> dict[int, set[int]]:
    adjacency = {province_id: set() for province_id in provinces}
    image = np.asarray(Image.open(image_path).convert("RGB"), dtype=np.uint32)
    ids = (image[:, :, 0] << 16) | (image[:, :, 1] << 8) | image[:, :, 2]
    boundaries = (
        (ids[:, :-1], ids[:, 1:]),
        (ids[:-1, :], ids[1:, :]),
        (ids[:, -1:], ids[:, :1]),
    )
    for left, right in boundaries:
        mask = left != right
        for first, second in zip(left[mask].tolist(), right[mask].tolist()):
            if first in adjacency and second in adjacency:
                adjacency[first].add(second)
                adjacency[second].add(first)
    return adjacency


def land_and_coast(
    image: Path, provinces: set[int], default_map: Path
) -> tuple[dict[int, set[int]], set[int]]:
    """Keep sea contact separate from land borders, ignoring lake pixels."""
    text = re.sub(r"#.*", "", default_map.read_text(encoding="utf-8-sig"))
    block = re.search(r"\bsea_starts\s*=\s*\{([^}]*)\}", text)
    sea = {int(v, 16) for v in PROVINCE.findall(block[1])} if block else set()
    if not sea or sea & provinces:
        raise ValueError(f"Missing or overlapping sea provinces in {default_map}")
    graph = build_adjacency(image, provinces | sea)
    coast = {v for v in provinces if not graph[v].isdisjoint(sea)}
    return {v: graph[v] - sea for v in provinces}, coast


def island_shores(
    borders: dict[int, set[int]], coast: set[int], ports: set[int]
) -> list[tuple[int, ...]]:
    """Find portless land masses globally, before adding straits or splitting by region."""
    remaining = set(borders)
    islands = []
    while remaining:
        start = remaining.pop()
        land = {start}
        queue = deque([start])
        while queue:
            for neighbour in borders[queue.popleft()]:
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    land.add(neighbour)
                    queue.append(neighbour)
        if land.isdisjoint(ports) and not land.isdisjoint(coast):
            islands.append((len(land), tuple(sorted(land & coast))))
    # Prefer larger land masses when a target spans disconnected islands.
    return [shore for _, shore in sorted(islands, key=lambda item: (-item[0], item[1]))]


def add_strait_adjacencies(
    path: Path, adjacency: dict[int, set[int]]
) -> set[tuple[int, int]]:
    edges: set[tuple[int, int]] = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter=";")
        required = {"From", "To", "Type"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Invalid adjacency table header in {path}")
        for line_number, row in enumerate(reader, start=2):
            if row["Type"].strip().lower() != "sea" or row.get("adjacency_rule_name", "").strip():
                continue
            try:
                first = int(row["From"].strip().removeprefix("x"), 16)
                second = int(row["To"].strip().removeprefix("x"), 16)
            except ValueError as error:
                raise ValueError(
                    f"Invalid sea adjacency at {path}:{line_number}"
                ) from error
            if first == second:
                raise ValueError(
                    f"Self-adjacent province x{first:06X} at {path}:{line_number}"
                )
            if first in adjacency and second in adjacency:
                edges.add(tuple(sorted((first, second))))
    for first, second in edges:
        adjacency[first].add(second)
        adjacency[second].add(first)
    return edges


def resolve_duplicate_provinces(
    regions: list[StateRegion],
    duplicates: dict[int, list[str]],
    adjacency: dict[int, set[int]],
) -> tuple[list[StateRegion], dict[str, str]]:
    duplicate_ids = set(duplicates)
    unique_owner = {
        province_id: region.name
        for region in regions
        for province_id in region.provinces
        if province_id not in duplicate_ids
    }
    resolutions: dict[int, str] = {}
    for province_id, owners in sorted(duplicates.items()):
        scores = {
            owner: sum(
                unique_owner.get(neighbour) == owner
                for neighbour in adjacency[province_id]
            )
            for owner in owners
        }
        resolutions[province_id] = min(owners, key=lambda owner: (-scores[owner], owner))

    resolved: list[StateRegion] = []
    for region in regions:
        provinces = tuple(
            province_id
            for province_id in region.provinces
            if resolutions.get(province_id, region.name) == region.name
        )
        if provinces:
            resolved.append(
                StateRegion(
                    region.name,
                    provinces,
                    region.port if region.port in provinces else None,
                )
            )
    return resolved, {
        f"x{province_id:06X}": owner
        for province_id, owner in sorted(resolutions.items())
    }


def validate_adjacency(adjacency: dict[int, set[int]]) -> None:
    for province_id, neighbours in adjacency.items():
        if province_id in neighbours:
            raise ValueError(f"Province x{province_id:06X} is adjacent to itself")
        for neighbour in neighbours:
            if province_id not in adjacency[neighbour]:
                raise ValueError(
                    f"Asymmetric edge x{province_id:06X}-x{neighbour:06X}"
                )


def component_count(region: StateRegion, adjacency: dict[int, set[int]]) -> int:
    remaining = set(region.provinces)
    count = 0
    while remaining:
        count += 1
        queue = deque([min(remaining)])
        remaining.remove(queue[0])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    queue.append(neighbour)
    return count


def p(province_id: int) -> str:
    return f"p:x{province_id:06X}"


def owner_neighbours(neighbours: tuple[int, ...], owner: str) -> str:
    tests = " ".join(f"{p(neighbour)}.state.owner = {owner}" for neighbour in neighbours)
    return f"OR = {{ {tests} }}"


def bound_owner_neighbours(neighbours: tuple[int, ...]) -> str:
    tests = " ".join(
        f"var:ffcs_rs ?= {p(neighbour)}.state.owner"
        for neighbour in neighbours
    )
    return f"OR = {{ {tests} }}"


def grouped_trigger(
    name: str,
    regions: list[StateRegion],
    candidates: dict[str, list[tuple[int, tuple[int, ...]]]],
    candidate_owner: str,
    neighbour_test,
    comment: str,
) -> list[str]:
    lines = [comment, f"{name} = {{", "\tOR = {"]
    for region in regions:
        entries = candidates[region.name]
        if not entries:
            continue
        lines.extend(["\t\tAND = {", f"\t\t\tstate_region = s:{region.name}", "\t\t\tOR = {"])
        for candidate, neighbours in entries:
            lines.append(
                f"\t\t\t\tAND = {{ {p(candidate)}.state.owner = {candidate_owner} "
                f"{neighbour_test(neighbours)} }}"
            )
        lines.extend(["\t\t\t}", "\t\t}"])
    lines.extend(["\t}", "}", ""])
    return lines


def transfer_call(candidate: int, *, seed: bool = False) -> str:
    helper = "ffcs_tx_seed" if seed else "ffcs_tx"
    return f"{helper} = {{ X = x{candidate:06X} COUNTRY = $COUNTRY$ PROJECT = $PROJECT$ }}"


# All candidates in a seed draw spend the same single transfer. Check this
# before entering random_list, where the caller's project scope is unavailable.
SEED_GUARD = (
    "exists = $PROJECT$ $PROJECT$ = { has_variable = ffcs_transfer_budget_v2 "
    "var:ffcs_transfer_budget_v2 > 0 } num_provinces > 1"
)


def grouped_effect(
    name: str,
    regions: list[StateRegion],
    candidates: dict[str, list[tuple[int, tuple[int, ...]]]],
    neighbour_test,
    *,
    comment: str,
) -> list[str]:
    lines = [comment, f"{name} = {{"]
    outer_branch = 0
    for region in regions:
        entries = candidates[region.name]
        if not entries:
            continue
        keyword = "if" if outer_branch == 0 else "else_if"
        lines.extend(
            [
                f"\t{keyword} = {{",
                f"\t\tlimit = {{ state_region = s:{region.name} {SEED_GUARD} }}",
                "\t\tremove_variable = ffcs_rc",
                "\t\tset_variable = { name = ffcs_rs value = $COUNTRY$ }",
                "\t\tset_variable = { name = ffcs_ro value = $TARGET$ }",
                "\t\trandom_list = {",
            ]
        )
        for candidate, neighbours in entries:
            lines.append(
                f"\t\t\t1 = {{ trigger = {{ "
                f"var:ffcs_ro ?= {p(candidate)}.state.owner "
                f"{neighbour_test(neighbours)} }} "
                f"set_variable = {{ name = ffcs_rc value = {p(candidate)} }} }}"
            )
        lines.append("\t\t}")
        lines.extend(
            [
                "\t\tremove_variable = ffcs_rs",
                "\t\tremove_variable = ffcs_ro",
                "\t}",
            ]
        )
        outer_branch += 1
    lines.extend(
        [
            "\tif = {",
            "\t\tlimit = { has_variable = ffcs_rc }",
            "\t\tvar:ffcs_rc = { save_temporary_scope_as = ffcs_seed_pick }",
            "\t\tremove_variable = ffcs_rc",
            "\t\t$PROJECT$ = { set_variable = { name = ffcs_settlement_anchor_v4 value = scope:ffcs_seed_pick } }",
            "\t\tffcs_generated_transfer_selected_v4 = { SELECTED = scope:ffcs_seed_pick COUNTRY = $COUNTRY$ TARGET = $TARGET$ PROJECT = $PROJECT$ }",
            "\t}",
            "}",
            "",
        ]
    )
    return lines


def render_outputs(
    regions: list[StateRegion], pixel: dict[int, set[int]], adjacency: dict[int, set[int]],
    shores: list[tuple[int, ...]],
) -> tuple[str, str, dict[str, int]]:
    land = {
        region.name: [(province, tuple(sorted(pixel[province]))) for province in region.provinces if pixel[province]]
        for region in regions
    }
    membership = {v: r.name for r in regions for v in r.provinces}
    islands = [(membership[v], v) for shore in shores for v in shore]
    trigger_lines = [
        "# AUTO-GENERATED by tools/generate_province_phases.py; do not edit.",
        "# Literal pixel-border and unconditional-strait topology for route and frontier checks.",
        "",
    ]
    trigger_lines += grouped_trigger(
        "ffcs_generated_has_land_seed_v2",
        regions,
        land,
        "$TARGET$",
        lambda neighbours: owner_neighbours(neighbours, "$COUNTRY$"),
        "# Root = target state; COUNTRY = sponsor; TARGET = current target owner",
    )
    trigger_lines.extend(
        [
            "# Root = target state; TARGET = current target owner",
            "ffcs_generated_has_port_seed_v2 = {",
            "\tOR = {",
        ]
    )
    for region in regions:
        if region.port is not None:
            trigger_lines.append(
                f"\t\tAND = {{ state_region = s:{region.name} "
                f"{p(region.port)}.state.owner = $TARGET$ }}"
            )
    trigger_lines.extend(["\t}", "}", ""])
    trigger_lines.extend(
        [
            "# STATE = selected state; TARGET = current target owner",
            "ffcs_generated_has_island_seed_v2 = {",
            "\towner = $TARGET$",
            "\tOR = {",
        ]
    )
    for name, province in islands:
        trigger_lines.append(
            f"\t\tAND = {{ state_region = s:{name} {p(province)}.state = $STATE$ }}"
        )
    trigger_lines.extend(["\t}", "}", ""])
    # The saved anchor identifies the actual landing without a new save variable.
    trigger_lines.extend(["ffcs_generated_has_island_anchor_v2 = {", "\tOR = {"])
    for name, province in islands:
        trigger_lines.append(
            f"\t\tAND = {{ state_region = s:{name} var:ffcs_settlement_anchor_v4 ?= {p(province)} }}"
        )
    trigger_lines.extend(["\t}", "}", ""])
    trigger_lines.extend(
        [
            "# Root = target state; COUNTRY = country to test",
            "ffcs_generated_country_owns_port_v2 = {",
            "\tOR = {",
        ]
    )
    for region in regions:
        if region.port is not None:
            trigger_lines.append(
                f"\t\tAND = {{ state_region = s:{region.name} "
                f"{p(region.port)}.state.owner = $COUNTRY$ }}"
            )
    trigger_lines.extend(["\t}", "}", ""])
    effect_lines = [
        "# AUTO-GENERATED by tools/generate_province_phases.py; do not edit.",
        "# Random selection records a candidate; ownership transfer runs afterward.",
        "",
        "# Root = target state; X = literal hex province ID; COUNTRY = sponsor; PROJECT = project state",
        "ffcs_tx = {",
        "\t$PROJECT$ = { add_to_variable_list = { name = ffcs_settlement_provinces_v2 target = p:$X$ } change_variable = { name = ffcs_transfer_budget_v2 add = -1 } }",
        "\tstate_region = { set_owner_of_provinces = { country = $COUNTRY$ provinces = { $X$ } } }",
        "}",
        "",
        "ffcs_tx_seed = {",
        "\t$PROJECT$ = { set_variable = { name = ffcs_settlement_anchor_v4 value = p:$X$ } add_to_variable_list = { name = ffcs_settlement_provinces_v2 target = p:$X$ } change_variable = { name = ffcs_transfer_budget_v2 add = -1 } }",
        "\tstate_region = { set_owner_of_provinces = { country = $COUNTRY$ provinces = { $X$ } } }",
        "}",
        "",
    ]
    effect_lines += grouped_effect(
        "ffcs_generated_take_land_seed_v2",
        regions,
        land,
        bound_owner_neighbours,
        comment="# Root = target state; COUNTRY = sponsor; TARGET = original owner; PROJECT = project state",
    )

    effect_lines.extend(
        [
            "# Root = target state; COUNTRY = sponsor; TARGET = original owner; PROJECT = project state",
            "ffcs_generated_take_port_seed_v2 = {",
        ]
    )
    branch = 0
    for region in regions:
        if region.port is None:
            continue
        keyword = "if" if branch == 0 else "else_if"
        effect_lines.append(
            f"\t{keyword} = {{ limit = {{ state_region = s:{region.name} "
            f"{SEED_GUARD} "
            f"{p(region.port)}.state.owner = $TARGET$ }} "
            f"{transfer_call(region.port, seed=True)} }}"
        )
        branch += 1
    effect_lines.extend(["}", ""])
    # Exactly one live, target-held shore can win. Singletons complete via set_state_owner.
    effect_lines.extend([
        "ffcs_generated_take_island_seed_v2 = {",
        "\tif = {",
        f"\t\tlimit = {{ {SEED_GUARD} owner = $TARGET$ }}",
    ])
    for index, (name, province) in enumerate(islands):
        keyword = "if" if index == 0 else "else_if"
        effect_lines.append(
            f"\t\t{keyword} = {{ limit = {{ state_region = s:{name} "
            f"{p(province)}.state = $STATE$ {p(province)}.state.owner = $TARGET$ }} "
            f"{transfer_call(province, seed=True)} }}"
        )
    effect_lines.extend(["\t}", "}", ""])
    # The engine needs literal IDs both for map neighbours and for province transfers.
    neighbours = [
        "# Root = project carrier; ffcs_visit_v4 = project province",
        "ffcs_generated_read_neighbours_v4 = {",
    ]
    selected = ["# Root = original-owner state", "ffcs_generated_transfer_selected_v4 = {"]
    candidates = 0
    transfer_candidates = 0
    for region in regions:
        members = set(region.provinces)
        n_sources = [province for province in region.provinces if adjacency[province] & members]
        t_sources = [province for province in region.provinces if (adjacency[province] & members) or pixel[province]]
        if n_sources:
            outer = "if" if not candidates else "else_if"
            neighbours.append(f"\t{outer} = {{")
            neighbours.append(f"\t\tlimit = {{ state_region = s:{region.name} }}")
            for i, source in enumerate(n_sources):
                branch = "if" if i == 0 else "else_if"
                entries = []
                for kind, adjacent in (("land", pixel[source]), ("strait", adjacency[source] - pixel[source])):
                    for neighbour in sorted(adjacent & members):
                        entries.append(
                            f"add_to_variable_list = {{ name = ffcs_{kind}_neighbours_v4 target = {p(neighbour)} }}"
                        )
                neighbours.append(
                    f"\t\t{branch} = {{ limit = {{ scope:ffcs_visit_v4 = {p(source)} }} "
                    + " ".join(entries) + " }"
                )
            neighbours.append("\t}")
            candidates += len(n_sources)
        if t_sources:
            outer = "if" if not transfer_candidates else "else_if"
            selected.append(f"\t{outer} = {{")
            selected.append(f"\t\tlimit = {{ state_region = s:{region.name} }}")
            for i, source in enumerate(t_sources):
                branch = "if" if i == 0 else "else_if"
                selected.append(
                    f"\t\t{branch} = {{ limit = {{ $SELECTED$ = {p(source)} "
                    f"{p(source)}.state.owner = $TARGET$ }} {transfer_call(source)} }}"
                )
            selected.append("\t}")
            transfer_candidates += len(t_sources)
    for lines in (neighbours, selected):
        effect_lines.extend([*lines, "}", ""])

    counts = {
        "land_seed_candidate_count": sum(map(len, land.values())),
        "island_seed_candidate_count": len(islands),
        "frontier_candidate_count": candidates,
        "transfer_candidate_count": transfer_candidates,
        "port_seed_count": sum(region.port is not None for region in regions),
    }
    return "\n".join(trigger_lines), "\n".join(effect_lines), counts


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-regions", required=True, type=Path)
    parser.add_argument("--provinces-image", required=True, type=Path)
    parser.add_argument("--default-map", type=Path, help="Defaults to default.map beside provinces.png")
    parser.add_argument("--adjacencies", required=True, type=Path)
    parser.add_argument(
        "--effects-output",
        type=Path,
        default=root
        / "common"
        / "scripted_effects"
        / "ffcs_generated_province_phases.txt",
    )
    parser.add_argument(
        "--triggers-output",
        type=Path,
        default=root
        / "common"
        / "scripted_triggers"
        / "ffcs_generated_province_routes.txt",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path(__file__).resolve().with_name("generated_phase_manifest.json"),
    )
    parser.add_argument("--check", action="store_true", help="Compare all three outputs without writing")
    args = parser.parse_args()

    regions, duplicates = parse_state_regions(args.state_regions)
    all_provinces = {province_id for region in regions for province_id in region.provinces}
    default_map = args.default_map or args.provinces_image.with_name("default.map")
    adjacency, coast = land_and_coast(args.provinces_image, all_provinces, default_map)
    validate_adjacency(adjacency)
    regions, duplicate_resolutions = resolve_duplicate_provinces(
        regions, duplicates, adjacency
    )
    resolved = {province_id for region in regions for province_id in region.provinces}
    adjacency = {
        province_id: neighbours.intersection(resolved)
        for province_id, neighbours in adjacency.items()
        if province_id in resolved
    }
    pixel = {source: neighbours.copy() for source, neighbours in adjacency.items()}
    shores = island_shores(pixel, coast, {r.port for r in regions if r.port is not None})
    strait_edges = add_strait_adjacencies(args.adjacencies, adjacency)
    validate_adjacency(adjacency)

    triggers, effects, counts = render_outputs(regions, pixel, adjacency, shores)
    manifest = {
        "generator_schema": 10,
        "default_map_sha256": hashlib.sha256(default_map.read_bytes()).hexdigest(),
        "portless_island_count": len(shores),
        "island_shore_count": sum(map(len, shores)),
        "selection_mode": "anchored_nearest_land_layer_1_3_9",
        "state_region_count": len(regions),
        "province_count": len(resolved),
        "adjacencies_input_sha256": hashlib.sha256(
            args.adjacencies.read_bytes()
        ).hexdigest(),
        "strait_adjacency_edge_count": len(strait_edges),
        "adjacency_edge_count": sum(map(len, adjacency.values())) // 2,
        "internal_adjacency_edge_count": sum(
            len(adjacency[province_id].intersection(region.provinces))
            for region in regions
            for province_id in region.provinces
        )
        // 2,
        **counts,
        "transfer_branch_count": (
            counts["transfer_candidate_count"]
            + counts["island_seed_candidate_count"]
            + counts["port_seed_count"]
        ),
        "disconnected_state_region_count": sum(
            component_count(region, adjacency) > 1 for region in regions
        ),
        "duplicate_province_resolutions": duplicate_resolutions,
        "trigger_output_sha256": hashlib.sha256(triggers.encode()).hexdigest(),
        "effect_output_sha256": hashlib.sha256(effects.encode()).hexdigest(),
        "states": {
            region.name: {
                "province_count": len(region.provinces),
                "port": f"x{region.port:06X}" if region.port is not None else None,
                "component_count": component_count(region, adjacency),
            }
            for region in regions
        },
    }
    for path, text in (
        (args.triggers_output, triggers),
        (args.effects_output, effects),
        (args.manifest, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"),
    ):
        payload = text.encode("utf-8")
        if args.check:
            if not path.is_file() or path.read_bytes() != payload:
                parser.error(f"missing or stale generated file: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
    action = "Verified" if args.check else "Generated"
    print(
        f"{action} {len(regions)} state regions, {len(resolved)} provinces, "
        f"{manifest['adjacency_edge_count']} edges including {len(strait_edges)} straits"
    )


if __name__ == "__main__":
    main()
