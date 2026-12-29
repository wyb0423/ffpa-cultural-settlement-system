#!/usr/bin/env python3
"""Static validation for FFPA Cultural Settlement System."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path


LOCALIZATION_KEY = re.compile(r"^[ \t]*([A-Za-z0-9_.-]+):(?:\d+)?[ \t]+", re.MULTILINE)
TOP_LEVEL_KEY = re.compile(r"^\s*([A-Za-z0-9_.:-]+)\s*=\s*\{")
STATE_REGION_KEY = re.compile(
    r"^\s*(STATE_[A-Za-z0-9_-]+)\s*=\s*\{", re.MULTILINE
)
PROVINCE_LIST = re.compile(r"\bprovinces\s*=\s*\{([^}]*)\}", re.DOTALL)
PROVINCE_ID = re.compile(
    r"(?<![A-Za-z0-9_])x([0-9A-Fa-f]{6})(?![A-Za-z0-9_])"
)
COLONY_CREATION_FACTOR = re.compile(
    r"\bstate_colony_growth_creation_factor\s*=\s*"
    r"([-+]?\d+(?:\.\d+)?)\b"
)
COLONY_PORT_DEFINES = {
    "ESTABLISH_COLONY_PROVIDE_PORT": "yes",
    "ESTABLISH_COLONY_PORT_COST": "100000",
    "ESTABLISH_COLONY_PORT_LEVEL": "1",
}


@dataclass(frozen=True)
class StackRoot:
    label: str
    path: Path


def script_balance(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    depth = 0
    in_string = False
    escaped = False
    line = 1
    errors: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\n":
            line += 1
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == "#":
            next_newline = text.find("\n", index)
            if next_newline < 0:
                break
            index = next_newline
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                errors.append(f"{path}: unexpected closing brace at line {line}")
                depth = 0
        index += 1
    if in_string:
        errors.append(f"{path}: unterminated string")
    if depth:
        errors.append(f"{path}: brace balance is {depth}")
    return errors


def top_level_keys(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    keys: list[str] = []
    depth = 0
    in_string = False
    escaped = False
    for raw_line in text.splitlines():
        line = raw_line
        visible: list[str] = []
        index = 0
        while index < len(line):
            char = line[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                visible.append(" ")
            elif char == '"':
                in_string = True
                visible.append(" ")
            elif char == "#":
                break
            else:
                visible.append(char)
            index += 1
        code = "".join(visible)
        if depth == 0:
            match = TOP_LEVEL_KEY.match(code)
            if match:
                keys.append(match.group(1))
        depth += code.count("{") - code.count("}")
    return keys


def localization_keys(path: Path) -> tuple[list[str], bool]:
    data = path.read_bytes()
    text = data.decode("utf-8-sig")
    keys = [
        key
        for key in LOCALIZATION_KEY.findall(text)
        if key not in {"l_english", "l_simp_chinese"}
    ]
    return keys, data.startswith(b"\xef\xbb\xbf")


def strip_script_comments(text: str) -> str:
    """Remove Paradox comments without treating # inside strings as a comment."""
    output: list[str] = []
    in_string = False
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if in_string:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            output.append(char)
            index += 1
            continue
        if char == "#":
            while index < len(text) and text[index] not in "\r\n":
                index += 1
            continue
        output.append(char)
        index += 1
    return "".join(output)


def script_tokens(text: str) -> list[str]:
    visible = strip_script_comments(text)
    return re.findall(
        r'"(?:\\.|[^"\\])*"|>=|<=|!=|\?=|==|[{}=<>]|[^\s{}=<>]+',
        visible,
    )


def find_token_sequence(tokens: list[str], sequence: list[str]) -> list[int]:
    if not sequence:
        return []
    return [
        index
        for index in range(len(tokens) - len(sequence) + 1)
        if tokens[index : index + len(sequence)] == sequence
    ]


def overview_layout_errors(text: str) -> list[str]:
    """Layout containers position their direct children. Nested widgets may use anchors."""
    tokens = script_tokens(text)
    parents: list[str] = []
    errors: list[str] = []
    for index, token in enumerate(tokens):
        if token == "{":
            key = tokens[index - 2] if index >= 2 and tokens[index - 1] == "=" else ""
            parents.append(key)
        elif token == "}":
            if parents:
                parents.pop()
        elif (
            len(parents) >= 2
            and parents[-2] in {"hbox", "vbox"}
            and parents[-1] == "default_progressbar_horizontal"
            and token.lower() in {"parentanchor", "widgetanchor", "position"}
            and tokens[index + 1:index + 2] == ["="]
        ):
            errors.append(f"settlement overview progress bar in {parents[-2]} cannot set {token}")
    return errors


def definition_tokens(path: Path, key: str) -> list[str]:
    tokens = script_tokens(path.read_text(encoding="utf-8-sig"))
    return extract_definition(tokens, key, path)


def extract_definition(tokens: list[str], key: str, path: Path) -> list[str]:
    names = {key, f"REPLACE:{key}"}
    for index in range(len(tokens) - 2):
        if tokens[index] not in names or tokens[index + 1 : index + 3] != ["=", "{"]:
            continue
        depth = 0
        for end in range(index + 2, len(tokens)):
            if tokens[end] == "{":
                depth += 1
            elif tokens[end] == "}":
                depth -= 1
                if depth == 0:
                    return tokens[index : end + 1]
    raise ValueError(f"definition {key} not found in {path}")


def files_containing(directory: Path, *needles: str) -> list[Path]:
    if not directory.is_dir():
        return []
    matches: list[Path] = []
    for path in sorted(directory.rglob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        if all(needle in text for needle in needles):
            matches.append(path)
    return matches


def state_region_inventory(directory: Path) -> tuple[set[str], set[str]]:
    states: set[str] = set()
    provinces: set[str] = set()
    for path in sorted(directory.glob("*.txt")):
        text = strip_script_comments(path.read_text(encoding="utf-8-sig"))
        states.update(STATE_REGION_KEY.findall(text))
        for province_list in PROVINCE_LIST.findall(text):
            provinces.update(PROVINCE_ID.findall(province_list))
    return states, provinces


def unconditional_strait_edges(
    path: Path, provinces: set[str]
) -> set[tuple[str, str]]:
    known = {province.upper() for province in provinces}
    edges: set[tuple[str, str]] = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter=";")
        required = {"From", "To", "Type"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"invalid adjacency table header: {path}")
        for row in reader:
            if row["Type"].strip().lower() != "sea" or row.get("adjacency_rule_name", "").strip():
                continue
            first = row["From"].strip().removeprefix("x").upper()
            second = row["To"].strip().removeprefix("x").upper()
            if first in known and second in known:
                edges.add(tuple(sorted((first, second))))
    return edges


def generated_route_edges(
    text: str, candidate_pattern: str, neighbour_pattern: str
) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    for line in text.splitlines():
        candidate = re.search(candidate_pattern, line)
        if candidate:
            for neighbour in re.findall(neighbour_pattern, line):
                edges.add((candidate.group(1).upper(), neighbour.upper()))
    return edges


def generated_body(text: str, name: str) -> str:
    """Generated top-level definitions have an unindented closing brace."""
    header = f"\n{name} = {{\n"
    if text.count(header) != 1:
        raise ValueError(f"expected one generated dispatcher: {name}")
    start = text.index(header) + len(header)
    end = text.find("\n}\n", start)
    if end < 0:
        raise ValueError(f"unclosed generated dispatcher: {name}")
    return text[start:end]


def state_branches(body: str, label: str, guard: str = ""):
    """Read whole state blocks so unrelated or repeated branches cannot satisfy a draw."""
    trigger = label == "eligibility"
    end = "\n\t\t}" if trigger else "\n\t}"
    limit = (r"\t\t\tstate_region = s:(STATE_\w+)" if trigger else
             r"\t\tlimit = \{ state_region = s:(STATE_\w+)" + re.escape(guard) + r" \}")
    if not body.endswith(end):
        raise ValueError(f"unclosed {label} state branch")
    seen = set()
    for i, branch in enumerate(body.removesuffix(end).split(end + "\n")):
        lines = branch.splitlines()
        keyword = "\t\tAND = {" if trigger else ("\telse_if = {" if i else "\tif = {")
        region = re.fullmatch(limit, lines[1]) if len(lines) >= 3 else None
        if not region or region[1] in seen or lines[0] != keyword:
            raise ValueError(f"invalid {label} state branch {i + 1}")
        seen.add(region[1])
        yield region[1], lines[2:]


def transfer_regions(effects: str) -> dict[str, str]:
    """Each selected province must own exactly one guarded transfer in its state."""
    body = generated_body(effects, "ffcs_generated_transfer_selected_v4")
    transfers = {}
    for region, lines in state_branches(body, "transfer"):
        for j, line in enumerate(lines):
            row = re.fullmatch(
                r"\t\t(if|else_if) = \{ limit = \{ \$SELECTED\$ = p:x([A-F0-9]{6}) "
                r"p:x\2\.state\.owner = \$TARGET\$ \} ffcs_tx = \{ X = x\2 "
                r"COUNTRY = \$COUNTRY\$ PROJECT = \$PROJECT\$ \} \}", line)
            if not row or row[1] != ("else_if" if j else "if") or row[2] in transfers:
                raise ValueError(f"invalid or duplicate transfer in {region}: {line}")
            transfers[row[2]] = region
    return transfers


def check_land_draws(triggers: str, effects: str, manifest: dict, handoff: str, guard: str) -> None:
    """Join the eligibility, random and transfer dispatchers by province and state."""
    eligible = {}
    trigger = generated_body(triggers, "ffcs_generated_has_land_seed_v2")
    if not trigger.startswith("\tOR = {\n") or not trigger.endswith("\n\t}"):
        raise ValueError("land seed eligibility requires a disjunction of states")
    trigger = trigger.removeprefix("\tOR = {\n").removesuffix("\n\t}")
    for region, lines in state_branches(trigger, "eligibility"):
        if len(lines) < 3 or lines[0] != "\t\t\tOR = {" or lines[-1] != "\t\t\t}":
            raise ValueError(f"invalid land seed eligibility state {region}")
        for line in lines[1:-1]:
            row = re.fullmatch(
                r"\t\t\t\tAND = \{ p:x([A-F0-9]{6})\.state\.owner = \$TARGET\$ "
                r"OR = \{ ((?:p:x[A-F0-9]{6}\.state\.owner = \$COUNTRY\$ )+)\} \}", line)
            if not row or row[1] in eligible:
                raise ValueError(f"invalid or duplicate land seed eligibility in {region}: {line}")
            eligible[row[1]] = (region, PROVINCE_ID.findall(row[2]))

    transfers = transfer_regions(effects)
    if (len(transfers) != manifest.get("transfer_candidate_count")
            or len(eligible) != manifest.get("land_seed_candidate_count")):
        raise ValueError("land seed or transfer coverage differs from manifest")
    draw = generated_body(effects, "ffcs_generated_take_land_seed_v2")
    if not draw.endswith("\n" + handoff) or effects.count(handoff) != 1:
        raise ValueError("land seed draw must hand off once to transfer_selected_v4 and persist its anchor")
    for region, lines in state_branches(draw.removesuffix("\n" + handoff), "draw", " " + guard):
        if (region not in manifest.get("states", {}) or len(lines) < 8
                or lines[:4] != ["\t\tremove_variable = ffcs_rc",
                                 "\t\tset_variable = { name = ffcs_rs value = $COUNTRY$ }",
                                 "\t\tset_variable = { name = ffcs_ro value = $TARGET$ }",
                                 "\t\trandom_list = {"]
                or lines[-3:] != ["\t\t}", "\t\tremove_variable = ffcs_rs", "\t\tremove_variable = ffcs_ro"]):
            raise ValueError(f"invalid land seed draw state {region}")
        for line in lines[4:-3]:
            row = re.fullmatch(
                r"\t\t\t1 = \{ trigger = \{ var:ffcs_ro \?= p:x([A-F0-9]{6})\.state\.owner "
                r"OR = \{ ((?:var:ffcs_rs \?= p:x[A-F0-9]{6}\.state\.owner )+)\} \} "
                r"set_variable = \{ name = ffcs_rc value = p:x\1 \} \}", line)
            if not row:
                raise ValueError(f"land seed condition must write its own province to ffcs_rc in {region}: {line}")
            if eligible.pop(row[1], None) != (region, PROVINCE_ID.findall(row[2])):
                raise ValueError(f"land seed {region} x{row[1]} does not match its eligibility and neighbours")
            if transfers.get(row[1]) != region:
                raise ValueError(f"land seed {region} x{row[1]} must transfer in the same state")
    if eligible:
        raise ValueError(f"missing land seed draw for x{next(iter(eligible))}")


def island_seed_candidates(text: str) -> set[tuple[str, str]] | None:
    """Require a live target owner and an exact selected-state match for every shore."""
    block = re.search(
        r"^ffcs_generated_has_island_seed_v2 = \{\n"
        r"\towner = \$TARGET\$\n\tOR = \{\n"
        r"(.*?)^\t\}\n\}",
        text, re.MULTILINE | re.DOTALL,
    )
    if not block:
        return None
    candidates = set()
    for line in block[1].splitlines():
        entry = re.fullmatch(
            r"\s*AND = \{ state_region = s:(STATE_\w+) p:x([0-9A-F]{6})\.state = \$STATE\$ \}",
            line,
        )
        if not entry or entry.groups() in candidates:
            return None
        candidates.add(entry.groups())
    return candidates


def island_dispatch_errors(triggers: str, effects: str, candidates: set[tuple[str, str]]) -> list[str]:
    """Ensure exactly one seed is drawn, recorded and retained on the same shore."""
    anchors = re.search(r"^ffcs_generated_has_island_anchor_v2 = \{\n\tOR = \{\n(.*?)^\t\}\n\}",
                        triggers, re.MULTILINE | re.DOTALL)
    expected = {
        f"\t\tAND = {{ state_region = s:{name} var:ffcs_settlement_anchor_v4 ?= p:x{v} }}"
        for name, v in candidates
    }
    if not anchors or set(anchors[1].splitlines()) != expected:
        return ["island anchor validity must match eligible shore provinces"]
    block = re.search(r"^ffcs_generated_take_island_seed_v2 = \{\n\tif = \{\n"
                      r"\t\tlimit = \{ exists = \$PROJECT\$ \$PROJECT\$ = \{ has_variable = ffcs_transfer_budget_v2 "
                      r"var:ffcs_transfer_budget_v2 > 0 \} num_provinces > 1 owner = \$TARGET\$ \}\n"
                      r"(.*?)^\t\}\n\}", effects, re.MULTILINE | re.DOTALL)
    if not block:
        return ["island transfer must require a live project, budget and a multi-province target"]
    remaining = candidates.copy()
    for index, line in enumerate(block[1].splitlines()):
        match = re.fullmatch(
            r"\t\t(if|else_if) = \{ limit = \{ state_region = s:(STATE_\w+) "
            r"p:x([0-9A-F]{6})\.state = \$STATE\$ p:x\3\.state.owner = \$TARGET\$ \} "
            r"ffcs_tx_seed = \{ X = x\3 COUNTRY = \$COUNTRY\$ PROJECT = \$PROJECT\$ \} \}",
            line,
        )
        if (not match or match[1] != ("else_if" if index else "if")
                or (match[2], match[3]) not in remaining):
            return [f"island transfer branch {index + 1} does not match its eligible shore"]
        remaining.remove((match[2], match[3]))
    return ["missing eligible island transfer branches"] if remaining else []


def validate_konya_frontier(neighbours: dict[int, set[int]]) -> list[str]:
    """Replay the northern foothold, including a narrow footprint from an older save."""
    anchor = 0x1D4A61
    fixtures = (
        ([], {0x8505DE: 1, 0x9E386C: 1}),
        ([0x8505DE], {0x9E386C: 3}),
        ([0x8505DE, 0x9E386C], {0x56087A: 1, 0x93F78F: 1, 0xF7871B: 3}),
        ([0x8505DE, 0x9E386C, 0xF7871B, 0x472F2C], {0x56087A: 3, 0x93F78F: 9}),
    )
    errors = []
    for history, expected in fixtures:
        owned = {anchor, *history}
        distance = {anchor: 0}
        contacts = Counter()
        queue = deque([anchor])
        while queue:
            source = queue.popleft()
            for target in neighbours.get(source, ()):
                if target not in distance:
                    distance[target] = distance[source] + 1
                    if target in owned:
                        queue.append(target)
                if target not in owned:
                    contacts[target] += 1
        nearest = min((distance[target] for target in contacts), default=None)
        weights = {
            target: (1, 3, 9)[min(count, 3) - 1]
            for target, count in contacts.items()
            if distance[target] == nearest
        }
        if weights != expected:
            errors.append(f"Konya nearest-layer weights differ for {len(owned)} acquired provinces: {weights}")
    return errors


def final_definition_provider(
    stack_roots: list[StackRoot], database: str, key: str
) -> tuple[str, Path] | None:
    provider: tuple[str, Path] | None = None
    definition = re.compile(
        rf"^\s*(?:(REPLACE|INJECT):)?{re.escape(key)}\s*=\s*\{{",
        re.MULTILINE,
    )
    for stack_root in stack_roots:
        directory = stack_root.path / "common" / database
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.txt")):
            text = strip_script_comments(path.read_text(encoding="utf-8-sig"))
            for match in definition.finditer(text):
                if match.group(1) != "INJECT":
                    provider = (stack_root.label, path)
    return provider


def validate_final_stack(
    stack_roots: list[StackRoot], root: Path, hard_off: float
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    report: list[str] = []

    for stack_root in stack_roots:
        if not (stack_root.path / "common").is_dir():
            errors.append(
                f"{stack_root.label} root has no common directory: {stack_root.path}"
            )
    if errors:
        return errors, report

    validate_stack_map(stack_roots, root, errors, report)
    validate_colony_limits(stack_roots, hard_off, errors, report)
    validate_ai_override(stack_roots[-1].path, root, errors, report)
    validate_law_overrides(stack_roots, root, errors, report)
    validate_discovery_stack(stack_roots, root, errors, report)
    return errors, report


def validate_stack_map(stack_roots, root, errors, report) -> None:
    state_region_root = stack_roots[2].path / "map_data" / "state_regions"
    manifest_path = root / "tools" / "generated_phase_manifest.json"
    if not state_region_root.is_dir():
        errors.append(f"Firefall root has no state-region database: {state_region_root}")
        return
    if not manifest_path.exists():
        errors.append("generated phase manifest is missing")
        return
    source_states, source_provinces = state_region_inventory(state_region_root)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    generated_states = set(manifest.get("states", {}))
    if source_states != generated_states:
        missing = sorted(source_states - generated_states)
        extra = sorted(generated_states - source_states)
        errors.append(
            "generated state-region coverage differs from Firefall: "
            f"missing={missing}, extra={extra}"
        )
    if len(source_provinces) != manifest.get("province_count"):
        errors.append(
            "generated province coverage differs from Firefall: "
            f"source={len(source_provinces)}, generated={manifest.get('province_count')}"
        )
    if source_states == generated_states and len(source_provinces) == manifest.get("province_count"):
        report.append(
            "generated map coverage: "
            f"{len(source_states)} state regions, {len(source_provinces)} provinces"
        )
    adjacency_provider: tuple[str, Path] | None = None
    for stack_root in stack_roots:
        candidate = stack_root.path / "map_data" / "adjacencies.csv"
        if candidate.is_file():
            adjacency_provider = (stack_root.label, candidate)
    if adjacency_provider is None:
        errors.append("final stack has no map_data/adjacencies.csv")
        return
    label, adjacency_path = adjacency_provider
    strait_edges = unconditional_strait_edges(adjacency_path, source_provinces)
    if manifest.get("strait_adjacency_edge_count") != len(strait_edges):
        errors.append(
            "generated strait count differs from final adjacency table: "
            f"source={len(strait_edges)}, "
            f"generated={manifest.get('strait_adjacency_edge_count')}"
        )
    adjacency_hash = hashlib.sha256(adjacency_path.read_bytes()).hexdigest()
    if manifest.get("adjacencies_input_sha256") != adjacency_hash:
        errors.append("generated topology does not match final adjacency table")
    image = next((r.path / "map_data/provinces.png" for r in reversed(stack_roots)
                  if (r.path / "map_data/provinces.png").is_file()), None)
    default_map = next((r.path / "map_data/default.map" for r in reversed(stack_roots)
                        if (r.path / "map_data/default.map").is_file()), None)
    if image is None or default_map is None:
        errors.append("final stack needs both provinces.png and default.map")
        return
    regions, pixel, coast = effective_regions_and_borders(
        stack_roots[3:], state_region_root, source_provinces, image, default_map, manifest, errors
    )
    validate_frontier_graph(root, regions, pixel, coast, manifest, strait_edges, label, errors, report)


def effective_regions_and_borders(layers, state_region_root, source_provinces, image, default_map, manifest, errors):
    from generate_province_phases import (
        land_and_coast, duplicate_provinces, parse_state_regions, resolve_duplicate_provinces,
    )

    regions, duplicates = parse_state_regions(state_region_root)
    province_ids = {int(v, 16) for v in source_provinces}
    pixel, coast = land_and_coast(image, province_ids, default_map)
    if manifest.get("default_map_sha256") != hashlib.sha256(default_map.read_bytes()).hexdigest():
        errors.append("regenerate the map manifest for the final sea definitions")
    allowed = {r.name: r for r in regions}
    effective_regions = allowed.copy()
    regions, resolutions = resolve_duplicate_provinces(regions, duplicates, pixel)
    for layer in layers:
        overrides, _ = parse_state_regions(layer.path / "map_data/state_regions")
        if not overrides:
            continue
        effective_regions.update((r.name, r) for r in overrides)
        # Partial overrides inherit the other regions, including duplicate claims.
        merged = sorted(effective_regions.values(), key=lambda r: r.name)
        if {p for r in merged for p in r.provinces} != province_ids:
            errors.append(f"{layer.label} changes the province inventory")
            break
        claims = duplicate_provinces(merged)
        if layer.label == "firefall_compat" and duplicates and not claims:
            # The map patch may settle an ambiguous upstream claim. It must
            # preserve every uncontested province, port and region.
            if set(allowed) == set(effective_regions) and all(
                r.port == allowed[r.name].port
                and set(allowed[r.name].provinces) - duplicates.keys() <= set(r.provinces)
                and set(r.provinces) <= set(allowed[r.name].provinces)
                for r in merged
            ):
                regions, resolutions = merged, {}
        merged, _ = resolve_duplicate_provinces(merged, claims, pixel)
        if merged != regions:
            errors.append(f"{layer.label} changes province or port assignments after Firefall")
            break  # Later layers inherit this mismatch.
    if resolutions != manifest.get("duplicate_province_resolutions"):
        errors.append("regenerate the phase manifest from the effective state regions")
    for region in regions:
        record = manifest["states"].get(region.name, {})
        port = f"x{region.port:06X}" if region.port is not None else None
        if len(region.provinces) != record.get("province_count") or port != record.get("port"):
            errors.append(f"effective province count or port changed for {region.name}")
    return regions, pixel, coast


def validate_frontier_graph(root, regions, pixel, coast, manifest, strait_edges, label, errors, report) -> None:
    generated_trigger_text = (
        root / "common" / "scripted_triggers" / "ffcs_generated_province_routes.txt"
    ).read_text(encoding="utf-8-sig")
    generated_effect_text = (
        root / "common" / "scripted_effects" / "ffcs_generated_province_phases.txt"
    ).read_text(encoding="utf-8-sig")
    trigger_edges = generated_route_edges(
        generated_trigger_text,
        r"p:x([0-9A-Fa-f]{6})\.state\.owner = \$TARGET\$",
        r"p:x([0-9A-Fa-f]{6})\.state\.owner = \$COUNTRY\$",
    )
    effect_edges = generated_route_edges(
        generated_effect_text,
        r"var:ffcs_ro \?= p:x([0-9A-Fa-f]{6})\.state\.owner",
        r"var:ffcs_rs \?= p:x([0-9A-Fa-f]{6})\.state\.owner",
    )
    membership = {f"{v:06X}": r.name for r in regions for v in r.provinces}
    land = {(f"{a:06X}", f"{b:06X}") for a, ns in pixel.items() for b in ns}
    if trigger_edges != land or effect_edges != land:
        errors.append("land seed eligibility and transfer must match directed pixel borders")
    from generate_province_phases import island_shores

    # Use the final map without strait edges. Check borders across regions too.
    ports = {r.port for r in regions if r.port is not None}
    shores = island_shores(pixel, coast, ports)
    # Independent cross-check: flood from every regional port across real land.
    connected = set(ports)
    queue = deque(ports)
    while queue:
        for neighbour in pixel[queue.popleft()] - connected:
            connected.add(neighbour)
            queue.append(neighbour)
    landing_sites = coast - connected
    if (len(shores) != manifest.get("portless_island_count")
            or len(landing_sites) != manifest.get("island_shore_count")
            or {v for shore in shores for v in shore} != landing_sites):
        errors.append("island shores must cover exactly the sea coast disconnected from all ports")
    report.append(f"portless islands: {len(shores)} with {len(landing_sites)} coastal provinces")
    islands = {(membership[f"{p:06X}"], f"{p:06X}") for p in landing_sites}
    if island_seed_candidates(generated_trigger_text) != islands:
        errors.append("island landing candidates differ from the final portless coasts")
    if ("STATE_LARISTAN", "0170A0") not in islands:
        errors.append("Hormuz island must remain eligible despite its strait to the mainland")
    if ("STATE_NORTHWEST_TERRITORIES", "7780C7") in islands:
        errors.append("the lake island M35 must not be an overseas landing")
    expected_land = {(a, b) for a, b in land if membership[a] == membership[b]}
    expected_sea = {(u, v) for a, b in strait_edges for u, v in ((a, b), (b, a))
                    if membership[u] == membership[v] and (u, v) not in land}
    # Border-only seeds need a transfer even without a neighbour inside their state.
    expected_transfers = {p: membership[p] for edges in (land, expected_sea) for p, _ in edges}
    try:
        transfers = transfer_regions(generated_effect_text)
        if transfers != expected_transfers:
            errors.append("transfer province/state assignments differ from the final land and strait map")
    except ValueError as exc:
        errors.append(str(exc))
    actual = {"land": set(), "strait": set()}
    region_name = None
    for line in generated_effect_text.splitlines():
        if "limit = { state_region = s:" in line:
            region_name = line.split("state_region = s:")[1].split()[0]
        if not (source := re.search(r"scope:ffcs_visit_v4 = p:x([A-F0-9]{6})", line)):
            continue
        province = source[1]
        if membership.get(province) != region_name:
            errors.append(f"misplaced province neighbour branch: {province}")
        for kind, target in re.findall(r"name = ffcs_(land|strait)_neighbours_v4 target = p:x([A-F0-9]{6})", line):
            edge = (province, target)
            if edge in actual[kind]:
                errors.append(f"duplicate {kind} frontier contact: {edge}")
            actual[kind].add(edge)
    if actual["land"] != expected_land or actual["strait"] != expected_sea:
        errors.append("generated frontier graph differs from final in-region pixel/strait topology")
    else:
        report.append(f"frontier: {len(expected_land)//2} land borders, {len(expected_sea)//2} separate straits; seed graph matches {label} map")
        konya = {int(p, 16) for p, region in membership.items() if region == "STATE_KONYA"}
        konya_errors = validate_konya_frontier({p: pixel[p] & konya for p in konya})
        errors.extend(konya_errors)
        if not konya_errors:
            report.append(f"Konya: {len(konya)} provinces, northern foothold and legacy frontier weights match")


def validate_colony_limits(stack_roots, hard_off, errors, report) -> None:
    for define, expected in COLONY_PORT_DEFINES.items():
        matches: list[tuple[str, Path, str]] = []
        pattern = re.compile(rf"^\s*{define}\s*=\s*([^\s#]+)", re.MULTILINE)
        for stack_root in stack_roots:
            directory = stack_root.path / "common" / "defines"
            if not directory.is_dir():
                continue
            for path in sorted(directory.rglob("*.txt")):
                for match in pattern.finditer(path.read_text(encoding="utf-8-sig")):
                    matches.append((stack_root.label, path, match.group(1)))
        if not matches:
            errors.append(f"final stack does not define {define}")
            continue
        label, path, actual = matches[-1]
        if actual != expected:
            errors.append(
                f"{define} must remain {expected}, final value is {actual} from "
                f"{label}:{path.relative_to(stack_roots[[r.label for r in stack_roots].index(label)].path)}"
            )
        else:
            report.append(f"{define}: {actual}")

    # This deliberately overestimates the supported stack: duplicate definitions
    # from earlier layers are still counted, and every institution modifier is
    # multiplied by the maximum supported investment level of five.
    positive_bound = 0.0
    positive_sources = 0
    for stack_root in stack_roots:
        common_root = stack_root.path / "common"
        for path in sorted(common_root.rglob("*.txt")):
            relative = path.relative_to(common_root)
            if relative.parts[0] == "modifier_type_definitions":
                continue
            text = strip_script_comments(path.read_text(encoding="utf-8-sig"))
            for line_number, line in enumerate(text.splitlines(), start=1):
                if "state_colony_growth_creation_factor" not in line:
                    continue
                match = COLONY_CREATION_FACTOR.search(line)
                if not match:
                    errors.append(
                        "unbounded non-literal colonial growth source: "
                        f"{stack_root.label}:{relative}:{line_number}"
                    )
                    continue
                value = float(match.group(1))
                if value <= 0:
                    continue
                multiplier = 5 if relative.parts[0] == "institutions" else 1
                positive_bound += value * multiplier
                positive_sources += 1

    if hard_off + positive_bound >= 0:
        errors.append(
            "colonial growth hard-off is not stronger than the conservative "
            f"positive-source bound: {hard_off:g} + {positive_bound:g} >= 0"
        )
    report.append(
        "colonial growth bound: "
        f"hard-off {hard_off:g}, positive upper bound {positive_bound:g}, "
        f"remaining {hard_off + positive_bound:g}, "
        f"sources {positive_sources}"
    )


def validate_ai_override(core_root, root, errors, report) -> None:
    ai_baseline_matches = files_containing(
        core_root / "common" / "ai_strategies",
        "INJECT:ai_strategy_default",
        "strategic_region_stance_type_scores",
    )
    if len(ai_baseline_matches) != 1:
        errors.append(
            "expected exactly one final Core Balance ai_strategy_default region "
            f"score table, found {len(ai_baseline_matches)}"
        )
    else:
        target_ai = (
            root
            / "common"
            / "ai_strategies"
            / "zzzzz_ffcs_disable_native_resettlement.txt"
        )
        baseline_tokens = script_tokens(
            ai_baseline_matches[0].read_text(encoding="utf-8-sig")
        )
        target_tokens = script_tokens(target_ai.read_text(encoding="utf-8-sig"))
        gate_tokens = script_tokens(
            "NOT = { ffcs_uses_cultural_settlement_law = yes }"
        )
        gate_positions = find_token_sequence(target_tokens, gate_tokens)
        if len(gate_positions) != 1:
            errors.append(
                "FFCS AI table must contain exactly one cultural-settlement law gate"
            )
        else:
            gate_index = gate_positions[0]
            del target_tokens[gate_index : gate_index + len(gate_tokens)]
            if target_tokens != baseline_tokens:
                mismatch = next(
                    (
                        index
                        for index, (target, baseline) in enumerate(
                            zip(target_tokens, baseline_tokens)
                        )
                        if target != baseline
                    ),
                    min(len(target_tokens), len(baseline_tokens)),
                )
                errors.append(
                    "FFCS AI table differs from the final Core Balance table "
                    f"beyond the expected law gate near token {mismatch}"
                )
            else:
                report.append(
                    "AI table: exact Core Balance token parity plus one two-law gate"
                )


EXPLOITATION = "law_colonial_exploitation"
GRANT = "firefall_grant_colonial_exploitation"
GUARD_FILE = "common/laws/zzzzz_ffcs_colonial_exploitation_guard.txt"
REDIRECT_FILE = "common/scripted_effects/zzzzz_ffcs_colonial_law_effects.txt"
GATES = {
    **{key: ["{", "always", "=", "no", "}"] for key in
       ("is_visible", "can_enact", "can_impose", "ai_will_do")},
    **{key: ["{", "value", "=", "0", "}"] for key in
       ("ai_enact_weight_modifier", "ai_impose_chance")},
}


def assignments(tokens):
    """Yield immediate assignments, preserving order, duplicate keys and nested values."""
    i = 0
    while i < len(tokens):
        if tokens[i] == "{":
            raise ValueError(f"unexpected anonymous block at {tokens[i:i+5]}")
        if tokens[i+1:i+2] not in (["="], ["?="]):
            i += 1
            continue
        start = i
        i += 3
        depth = int(tokens[start + 2] == "{")
        while depth:
            if i >= len(tokens):
                raise ValueError(f"unclosed block for {tokens[start]}")
            depth += (tokens[i] == "{") - (tokens[i] == "}")
            i += 1
        yield tokens[start], tokens[start + 1], tokens[start + 2:i]


def guard_errors(tokens, baseline=None):
    if tokens[:3] != ["REPLACE:" + EXPLOITATION, "=", "{"] or tokens[-1:] != ["}"]:
        return ["missing Colonial Exploitation replacement"]
    entries = list(assignments(tokens[3:-1]))
    gates = [(key, value if op == "=" else None) for key, op, value in entries if key in GATES]
    errors = []
    if len(gates) != len(GATES) or dict(gates) != GATES:
        errors.append("Colonial Exploitation must close visibility, enactment, AI and imposition")
    if baseline is not None:
        preserved = [row for row in assignments(baseline[3:-1]) if row[0] not in GATES]
        if [row for row in entries if row[0] not in GATES] != preserved:
            errors.append("Colonial Exploitation changed upstream fields outside the six gates")
    return errors


def validate_law_overrides(stack_roots, root, errors, report) -> None:
    roots = {layer.label: layer.path for layer in stack_roots}
    target_laws = (
        root / "common" / "laws" / "zzzzz_ffcs_colonial_resettlement_guard.txt"
    )
    hard_off_tokens = script_tokens("state_colony_growth_creation_factor = -100")
    for law in ("law_colonial_resettlement", "law_frontier_colonization"):
        law_provider = final_definition_provider(stack_roots, "laws", law)
        if law_provider is None:
            errors.append(f"final upstream {law} provider not found")
        else:
            label, path = law_provider
            baseline_tokens = definition_tokens(path, law)
            target_tokens = definition_tokens(target_laws, law)
            hard_off_positions = find_token_sequence(target_tokens, hard_off_tokens)
            if len(hard_off_positions) != 1:
                errors.append(f"FFCS {law} must contain exactly one hard-off modifier")
            else:
                hard_off_index = hard_off_positions[0]
                del target_tokens[
                    hard_off_index : hard_off_index + len(hard_off_tokens)
                ]
                if target_tokens != baseline_tokens:
                    errors.append(
                        f"FFCS {law} differs from its final upstream definition "
                        "beyond the expected hard-off modifier"
                    )
                else:
                    report.append(
                        f"{law}: exact final-upstream token parity plus hard-off"
                    )
            report.append(
                f"{law} provider: {label}:"
                f"{path.relative_to(roots[label])}"
            )

    source = final_definition_provider(stack_roots, "laws", EXPLOITATION)
    if source is None or source[0] != "firefall":
        errors.append(f"expected Firefall to supply Colonial Exploitation before FFCS, got {source}")
    else:
        baseline = definition_tokens(source[1], EXPLOITATION)
        errors.extend(guard_errors(definition_tokens(root / GUARD_FILE, EXPLOITATION), baseline))
        report.append("Colonial Exploitation: checked six gates and preserved Firefall fields")

    charter_provider = final_definition_provider(
        stack_roots, "company_charter_types", "colonization_charter"
    )
    if charter_provider is None:
        errors.append("final upstream colonization_charter provider not found")
    else:
        label, path = charter_provider
        report.append(
            f"charter provider: {label}:{path.relative_to(roots[label])}"
        )


NOTICES = ("foothold", "phase_2", "phase_3", "phase_4", "completed", "cancelled")
SPEED_RULE = "ffcs_settlement_speed"
SPEED_SETTINGS = [f"{SPEED_RULE}_{tier}" for tier in ("half", "standard", "double", "triple")]


def validate_sources(root: Path, errors: list[str]) -> None:
    metadata = root / ".metadata" / "metadata.json"
    try:
        parsed = json.loads(metadata.read_text(encoding="utf-8"))
        if parsed.get("id") != "com.wyb.ffpa-cultural-settlement-system":
            errors.append("metadata id is not the stable mod id")
        if parsed.get("supported_game_version") != "1.15.*":
            errors.append("supported game version is not 1.15.*")
        if parsed.get("version") != "0.7.0":
            errors.append("metadata version must be 0.7.0")
        core = [dep.get("version") for dep in parsed.get("relationships", [])
                if dep.get("id") == "com.wyb.2050-firefall-core-balance" and dep.get("rel_type") == "dependency"]
        if core != ["1.2.*"]:
            errors.append("landmark preparation requires Core Balance 1.2.*")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"metadata parse failed: {exc}")

    common_files = sorted((root / "common").rglob("*.txt"))
    script_files = (
        common_files
        + sorted((root / "events").rglob("*.txt"))
        + sorted((root / "gui").rglob("*.gui"))
    )
    for path in script_files:
        errors.extend(script_balance(path))

    text_files = [
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".txt", ".gui", ".yml", ".md", ".py", ".json"}
    ]
    for path in text_files:
        data = path.read_bytes()
        if b"\x00" in data:
            errors.append(f"{path.relative_to(root)}: contains NUL bytes")
        for line_number, line in enumerate(
            data.decode("utf-8-sig").splitlines(), start=1
        ):
            if line.rstrip(" \t") != line:
                errors.append(f"{path.relative_to(root)}:{line_number}: trailing whitespace")

    by_database: dict[str, list[tuple[str, Path]]] = {}
    for path in common_files:
        relative = path.relative_to(root / "common")
        database = relative.parts[0]
        by_database.setdefault(database, []).extend(
            (key, path) for key in top_level_keys(path)
        )
    for database, entries in sorted(by_database.items()):
        counts = Counter(key for key, _ in entries)
        for key, count in sorted(counts.items()):
            if count > 1:
                locations = sorted(
                    str(path.relative_to(root)) for found, path in entries if found == key
                )
                errors.append(
                    f"duplicate top-level key in common/{database}: {key} -> {locations}"
                )


def settlement_effect(source: str, key: str, errors: list[str]) -> str:
    """Isolate a named effect without depending on adjacent comments or effect order."""
    start = re.search(rf"(?m)^{re.escape(key)}\s*=\s*\{{", source)
    if start:
        depth = 1
        for token in re.finditer(r'"(?:\\.|[^"\\])*"|#[^\n]*|[{}]', source[start.end():]):
            depth += (token[0] == "{") - (token[0] == "}")
            if not depth:
                return source[start.start():start.end() + token.end()]
    errors.append(f"missing or incomplete effect: {key}")
    return ""


def validate_entry(
    root: Path, settlement_effects: str, settlement_effect_tokens: list[str], errors: list[str]
) -> None:
    diplomatic_action = (
        root / "common" / "diplomatic_actions" / "ffcs_cultural_settlement.txt"
    ).read_text(encoding="utf-8-sig")
    on_actions = (
        root / "common" / "on_actions" / "ffcs_settlement_on_actions.txt"
    ).read_text(encoding="utf-8-sig")
    if "ffcs_settlement_resistance_v1" in diplomatic_action:
        errors.append("new settlement projects must not initialize resistance")
    diplomatic_action_tokens = script_tokens(diplomatic_action)
    on_action_tokens = script_tokens(on_actions)
    sponsor_type_gate = script_tokens(
        "OR = { is_country_type = recognized is_country_type = unrecognized }"
    )
    if not find_token_sequence(diplomatic_action_tokens, sponsor_type_gate):
        errors.append("settlement sponsors must be recognized or unrecognized countries")
    if not find_token_sequence(
        diplomatic_action_tokens,
        script_tokens("scope:target_country = { is_country_type = decentralized }"),
    ):
        errors.append("cultural settlements must target only decentralized countries")
    if not find_token_sequence(
        diplomatic_action_tokens,
        script_tokens(
            "custom_tooltip = { text = FFCS_REQUIRES_CULTURAL_SETTLEMENT_LAW_TT "
            "ffcs_uses_cultural_settlement_law = yes }"
        ),
    ):
        errors.append("both cultural-settlement laws must be a visible possible-condition")
    if (
        diplomatic_action.count("ffcs_uses_cultural_settlement_law = yes") != 1
        or settlement_effects.count("ffcs_uses_cultural_settlement_law = yes") != 1
        or on_actions.count("ffcs_uses_cultural_settlement_law = yes") != 1
    ):
        errors.append("player, shared startup revalidation and AI pulse must share the two-law gate")
    action_icon = (
        root
        / "gfx"
        / "interface"
        / "icons"
        / "lens_toolbar_icons"
        / "da_ffcs_establish_cultural_settlement.dds"
    )
    if not action_icon.is_file():
        errors.append("cultural settlement diplomatic-action icon is missing")
    if settlement_effects.count("add_treasury = -100000") != 1:
        errors.append("overseas settlement must charge exactly 100000 once")
    if "add_treasury = -5000" in diplomatic_action + settlement_effects:
        errors.append("land settlements must not retain the old 5000 charge")
    if not find_token_sequence(
        diplomatic_action_tokens,
        script_tokens("ai = { evaluation_chance = { value = 0 } }"),
    ):
        errors.append("diplomatic-action AI must be disabled in favor of the shared AI pulse")
    for required in (
        "on_half_yearly_pulse_country = { on_actions = { ffcs_half_yearly_ai_settlement_pulse_v1 } }",
        "ffcs_half_yearly_ai_settlement_pulse_v1 = { trigger = { is_ai = yes",
        "random_state = { limit = { owner = { is_country_type = decentralized } "
        "save_temporary_scope_as = ffcs_ai_candidate_state "
        "ffcs_state_is_eligible_for_settlement = { COUNTRY = scope:ffcs_ai_settlement_sponsor "
        "TARGET = owner STATE = scope:ffcs_ai_candidate_state } }",
        "scope:ffcs_ai_settlement_state = { ffcs_start_settlement_project_v1 = { COUNTRY = scope:ffcs_ai_settlement_sponsor TARGET = scope:ffcs_ai_settlement_target } }",
    ):
        if not find_token_sequence(on_action_tokens, script_tokens(required)):
            errors.append(f"shared AI settlement pulse missing: {required}")
    for required in (
        "show_effect_in_tooltip = no",
        "ffcs_state_is_eligible_for_settlement = { COUNTRY = scope:country TARGET = scope:target_country STATE = root }",
        "hidden_effect = { scope:second_state = { ffcs_start_settlement_project_v1 = { COUNTRY = root TARGET = scope:target_country } } }",
    ):
        if not find_token_sequence(diplomatic_action_tokens, script_tokens(required)):
            errors.append(f"diplomatic settlement entry missing: {required}")
    for required in (
        "ffcs_start_settlement_project_v1 = {",
        "state_region = { every_scope_state = { limit = { owner = $TARGET$ } save_temporary_scope_as = ffcs_accept_target_state } }",
        "exists = scope:ffcs_accept_target_state",
        "scope:ffcs_accept_target_state = { ffcs_state_is_eligible_for_settlement = { COUNTRY = $COUNTRY$ TARGET = $TARGET$ STATE = scope:ffcs_accept_target_state } }",
        "$COUNTRY$ = { save_temporary_scope_as = ffcs_settlement_sponsor ffcs_initialize_country_schema_v1 = yes",
        "$TARGET$ = { save_temporary_scope_as = ffcs_settlement_original_owner ffcs_initialize_country_schema_v1 = yes }",
        "scope:ffcs_accept_target_state = { save_temporary_scope_as = ffcs_settlement_project",
        "save_temporary_scope_as = ffcs_settlement_project",
        "state_region = { save_temporary_scope_as = ffcs_settlement_state_region }",
        "ffcs_generated_has_land_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner }",
        "else_if = { limit = { ffcs_state_has_sea_seed = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner STATE = scope:ffcs_accept_target_state } } set_variable = { name = ffcs_settlement_route_v2 value = 2 } }",
        "set_variable = { name = ffcs_settlement_route_v2 value = 1 }",
        "set_variable = { name = ffcs_settlement_route_v2 value = 2 }",
        "set_variable = { name = ffcs_settlement_sponsor_v1 value = scope:ffcs_settlement_sponsor }",
        "set_variable = { name = ffcs_settlement_original_owner_v1 value = scope:ffcs_settlement_original_owner }",
        "limit = { var:ffcs_settlement_route_v2 ?= 2 } scope:ffcs_settlement_sponsor = { add_treasury = -100000 }",
        "scope:ffcs_settlement_project = { var:ffcs_settlement_route_v2 ?= 2 } } state_region = { ffcs_ensure_overseas_port_v2 = yes }",
        "scope:ffcs_settlement_project ?= { remove_variable = ffcs_internal_transfer_guard_v1 }",
        "scope:ffcs_settlement_project ?= { remove_variable = ffcs_transfer_budget_v2 }",
        "scope:ffcs_settlement_project = { set_variable = ffcs_internal_transfer_guard_v1 }",
        "ffcs_transfer_one_settlement_province_v3 = yes",
        "if = { limit = { exists = scope:ffcs_settlement_project scope:ffcs_settlement_project = { has_variable_list = ffcs_settlement_provinces_v2 owner = scope:ffcs_settlement_sponsor } } scope:ffcs_settlement_project = { set_variable = { name = ffcs_settlement_progress_v1 value = 25 } set_variable = { name = ffcs_settlement_phase_v1 value = 1 }",
        "scope:ffcs_settlement_target_state ?= { ffcs_update_next_province_progress_v3 = yes }",
        "limit = { num_provinces = 1 } if = { limit = { has_variable = ffcs_settlement_route_v2 "
        "var:ffcs_settlement_sponsor_v1 ?= scope:ffcs_settlement_sponsor "
        "var:ffcs_settlement_original_owner_v1 ?= scope:ffcs_settlement_original_owner } "
        "set_variable = { name = ffcs_settlement_progress_v1 value = 100 } "
        "ffcs_complete_settlement_project_v1 = yes } } else = { scope:ffcs_settlement_project = { "
        "set_variable = ffcs_internal_transfer_guard_v1 } ffcs_transfer_one_settlement_province_v3 = yes",
        "add_to_variable_list = { name = ffcs_active_settlement_states_v1 target = scope:ffcs_settlement_project }",
        "add_journal_entry = { type = je_ffcs_cultural_settlement_overview }",
    ):
        if not find_token_sequence(settlement_effect_tokens, script_tokens(required)):
            errors.append(f"shared settlement startup missing: {required}")

    region_lock_write = script_tokens(
        "state_region = { set_variable = { name = ffcs_settlement_sponsor_v1"
    )
    if any(find_token_sequence(tokens, region_lock_write) for tokens in (
        diplomatic_action_tokens, on_action_tokens, settlement_effect_tokens
    )):
        errors.append("runtime paths must not write the obsolete global region lock")

    start = settlement_effect(settlement_effects, "ffcs_start_settlement_project_v1", errors)
    start_tokens = script_tokens(start)
    validate_startup(start, start_tokens, errors)
    validate_pulses(on_action_tokens, errors)
    validate_diagnostics(diplomatic_action, settlement_effects, on_actions, errors)
    validate_routes(root, (diplomatic_action_tokens, on_action_tokens, start_tokens),
                    sponsor_type_gate, settlement_effects, errors)


def validate_startup(start: str, start_effect_tokens: list[str], errors: list[str]) -> None:
    revalidation_positions = find_token_sequence(
        start_effect_tokens,
        script_tokens(
            "ffcs_state_is_eligible_for_settlement = { COUNTRY = $COUNTRY$ "
            "TARGET = $TARGET$ STATE = scope:ffcs_accept_target_state }"
        ),
    )
    mutation_positions = find_token_sequence(
        start_effect_tokens,
        script_tokens(
            "set_variable = { name = ffcs_active_settlement_count_v1 value = 0 }"
        ),
    )
    if not (
        mutation_positions
        and any(
            position < mutation_positions[0] for position in revalidation_positions
        )
    ):
        errors.append("shared startup must revalidate the selected state before persistent mutation")
    if re.search(
        r"name\s*=\s*ffcs_settlement_(?:sponsor|original_owner)_v1\s+"
        r"value\s*=\s*(?:root|owner)\b",
        start,
    ):
        errors.append("settlement scope variables must be initialized from explicit saved scopes")


def validate_diagnostics(
    diplomatic_action: str, settlement_effects: str, on_actions: str, errors: list[str]
) -> None:
    diagnostic_text = "\n".join((diplomatic_action, settlement_effects, on_actions))
    for marker in (
        "PROJECT_CREATED",
        "PROJECT_REJECTED",
        "AI_PROJECT_STARTED",
        "PROJECT_CARRIER_REBOUND",
        "PROJECT_RECOUNTED",
        "PHASE_APPLIED",
        "CLAIM_GRANTED",
        "TARGET_EXHAUSTED",
        "PROJECT_COMPLETED",
        "PROJECT_CANCELLED",
        "INVARIANT_FAILED",
    ):
        if f"FFCS|{marker}" not in diagnostic_text:
            errors.append(f"runtime diagnostic marker missing: FFCS|{marker}")
    debug_lines = [line for line in diagnostic_text.splitlines() if "debug_log" in line]
    if any("SCOPE.s" in line for line in debug_lines):
        errors.append("debug logs must use direct scopes or saved-variable data functions")
    for match in re.finditer(r'debug_log\s*=\s*"FFCS\|([^|]+)', diagnostic_text):
        marker = match.group(1)
        if marker not in ("AI_PROJECT_STARTED", "INVARIANT_FAILED") and "has_global_variable = ffcs_debug_enabled_v1" not in diagnostic_text[max(0, match.start() - 500) : match.start()]:
            errors.append(f"routine diagnostic marker must be debug-gated: FFCS|{marker}")
    if diagnostic_text.count("FFCS|AI_PROJECT_STARTED") != 1 or not re.search(
        r'if\s*=\s*\{\s*limit\s*=\s*\{\s*scope:ffcs_settlement_sponsor\s*=\s*'
        r'\{\s*is_ai\s*=\s*yes\s*\}\s*\}\s*debug_log\s*=\s*"FFCS\|AI_PROJECT_STARTED',
        settlement_effects,
    ):
        errors.append("AI project startup must have exactly one unconditional diagnostic marker")
    if diagnostic_text.count("FFCS|INVARIANT_FAILED") != 1:
        errors.append("project carrier invariant failure must have exactly one diagnostic marker")
    for marker in ("PROJECT_COMPLETED", "PROJECT_CANCELLED"):
        if diagnostic_text.count(f"FFCS|{marker}") != 1:
            errors.append(f"terminal diagnostic must have one shared definition: FFCS|{marker}")


def validate_pulses(on_action_tokens: list[str], errors: list[str]) -> None:
    for required in (
        "on_monthly_pulse = { on_actions = { ffcs_monthly_orphan_project_cleanup_v1 } }",
        "ffcs_monthly_orphan_project_cleanup_v1 = { effect = { every_state = { limit = { has_variable = ffcs_settlement_sponsor_v1 } if = { limit = { exists = var:ffcs_settlement_sponsor_v1 }",
        "var:ffcs_settlement_sponsor_v1 ?= { save_temporary_scope_as = ffcs_settlement_sponsor } state_region = { ffcs_rebind_settlement_project_v2 = yes }",
        "else = { ffcs_cancel_settlement_project_v1 = { REASON = SPONSOR_DESTROYED } }",
        "on_monthly_pulse_country = { on_actions = { ffcs_monthly_country_pulse_v1 } }",
        "limit = { has_variable = ffcs_active_settlement_count_v1 } save_temporary_scope_as = ffcs_monthly_sponsor",
        "every_state = { limit = { has_variable = ffcs_settlement_sponsor_v1 var:ffcs_settlement_sponsor_v1 ?= scope:ffcs_monthly_sponsor NOT = { owner = scope:ffcs_monthly_sponsor } }",
        "set_variable = { name = ffcs_active_settlement_count_v1 value = 0 }",
        "clear_variable_list = ffcs_active_settlement_states_v1",
        "change_variable = { name = ffcs_active_settlement_count_v1 add = 1 }",
        "add_to_variable_list = { name = ffcs_active_settlement_states_v1 target = prev }",
        "add_journal_entry = { type = je_ffcs_cultural_settlement_overview }",
        "every_state = { limit = { has_variable = ffcs_settlement_sponsor_v1 var:ffcs_settlement_sponsor_v1 ?= scope:ffcs_monthly_sponsor } ffcs_advance_settlement_project_v1 = yes }",
        "ffcs_advance_settlement_project_v1 = yes } "
        "if = { limit = { NOT = { has_variable = ffcs_active_settlement_count_v1 } } clear_variable_list = ffcs_active_settlement_states_v1 } "
        "else_if = { limit = { var:ffcs_active_settlement_count_v1 < 1 } remove_variable = ffcs_active_settlement_count_v1 "
        "clear_variable_list = ffcs_active_settlement_states_v1 }",
        "on_state_owner_change = { on_actions = { ffcs_cancel_project_on_owner_change_v1 ffcs_reconcile_region_on_owner_change_v2 delay = { days = 1 } ffcs_landmark_after_transfer_v2 } }",
        "var:ffcs_settlement_sponsor_v1 ?= owner",
        "ffcs_cancel_settlement_project_v1 = { REASON = OWNER_CHANGED }",
        "ffcs_reconcile_region_on_owner_change_v2 = { trigger = { state_region = { any_scope_state = { has_variable = ffcs_settlement_sponsor_v1 has_variable = ffcs_settlement_original_owner_v1 } } }",
        "state_region = { ffcs_reconcile_exhausted_settlement_projects_v2 = yes }",
    ):
        if not find_token_sequence(on_action_tokens, script_tokens(required)):
            errors.append(f"settlement scheduler or owner-change injection missing: {required}")


def validate_routes(
    root: Path, entry_tokens: tuple[list[str], ...], sponsor_type_gate: list[str],
    settlement_effects: str, errors: list[str],
) -> None:
    cap_trigger = (
        root / "common" / "scripted_triggers" / "ffcs_settlement_triggers.txt"
    ).read_text(encoding="utf-8-sig")
    cap_values = re.findall(
        r"var:ffcs_active_settlement_count_v1\s*<\s*(\d+)", cap_trigger
    )
    if cap_values != ["2", "4", "6", "8", "10"]:
        errors.append(
            "settlement cap must be 2/4/6/8/10 by Colonial Affairs level"
        )
    cultural_law_trigger = script_tokens(
        "ffcs_uses_cultural_settlement_law = { OR = { "
        "has_law_or_variant = law_type:law_colonial_resettlement "
        "has_law_or_variant = law_type:law_frontier_colonization } }"
    )
    trigger_tokens = script_tokens(cap_trigger)
    if len(find_token_sequence(trigger_tokens, cultural_law_trigger)) != 1:
        errors.append("cultural-settlement law trigger must contain both owned laws")

    cultural_scope_gate = script_tokens(
        "ffcs_state_is_in_settlement_scope = { OR = { "
        "is_homeland_of_country_cultures = $COUNTRY$ "
        "$COUNTRY$ = { has_technology_researched = neoimperialism } } }"
    )
    if not find_token_sequence(trigger_tokens, cultural_scope_gate):
        errors.append("settlement scope must unlock non-homelands with neoimperialism")
    if cap_trigger.count("ffcs_state_is_in_settlement_scope") != 3:
        errors.append("settlement entry and monthly validity must share the cultural scope gate")
    if not find_token_sequence(
        trigger_tokens,
        script_tokens("owner = $TARGET$ $TARGET$ = { is_country_type = decentralized"),
    ) or not find_token_sequence(
        trigger_tokens,
        script_tokens("$TARGET$ = { is_country_type = decentralized }"),
    ):
        errors.append("settlement entry and monthly validity must require a decentralized target")
    old_region_lock = script_tokens(
        "state_region = { OR = { has_variable = ffcs_settlement_sponsor_v1 "
        "any_scope_state = { has_variable = ffcs_settlement_sponsor_v1 } } }"
    )
    if find_token_sequence(trigger_tokens, old_region_lock):
        errors.append("settlement entry must not retain the pre-0.4 global region lock")
    if not find_token_sequence(
        trigger_tokens,
        script_tokens(
            "NOT = { has_variable = ffcs_settlement_sponsor_v1 } "
            "custom_tooltip = { text = FFCS_SETTLEMENT_REGION_SPONSOR_LIMIT_TT "
            "NOT = { state_region = { any_scope_state = { "
            "has_variable = ffcs_settlement_sponsor_v1 "
            "var:ffcs_settlement_sponsor_v1 ?= $COUNTRY$ } } } }"
        ),
    ):
        errors.append(
            "settlement entry must block only a busy target state or the same sponsor in the region"
        )
    if not find_token_sequence(
        trigger_tokens,
        script_tokens(
            "OR = { owner = $COUNTRY$ AND = { owner = $TARGET$ "
            "NOT = { has_variable_list = ffcs_settlement_provinces_v2 } } }"
        ),
    ):
        errors.append(
            "a project with a recorded foothold must use its sponsor-owned state carrier"
        )
    for required in (
        "has_variable = ffcs_settlement_route_v2",
        "var:ffcs_settlement_route_v2 = 1",
        "var:ffcs_settlement_route_v2 = 2",
        "ffcs_generated_has_land_seed_v2 = {",
        "ffcs_generated_has_port_seed_v2 = {",
        "COUNTRY = $COUNTRY$",
        "TARGET = $TARGET$",
        "ffcs_generated_country_owns_port_v2 = {",
        "has_variable_list = ffcs_settlement_provinces_v2",
        "has_building = building_port",
        "$COUNTRY$ = { has_port_country = yes }",
        "is_homeland_of_country_cultures = $COUNTRY$",
    ):
        if not find_token_sequence(trigger_tokens, script_tokens(required)):
            errors.append(f"monthly settlement validity missing route check: {required}")
    if not find_token_sequence(trigger_tokens, sponsor_type_gate):
        errors.append("monthly settlement validity must enforce the sponsor country types")
    if not find_token_sequence(
        trigger_tokens,
        script_tokens(
            "$COUNTRY$ = { "
            "ffcs_uses_cultural_settlement_law = yes"
        ),
    ):
        errors.append("monthly settlement validity must retain both supported laws")
    if cap_trigger.count("ffcs_uses_cultural_settlement_law") != 2:
        errors.append("two-law trigger must have one definition and one project-validity call")
    if any(
        "has_strategic_region_interest_tier" in tokens
        for tokens in (*entry_tokens, trigger_tokens)
    ):
        errors.append("player and AI settlement entry must allow any strategic-region interest tier")
    if re.search(r"\$[A-Z_]+\$\.", cap_trigger):
        errors.append("script parameters must not use unsupported chained access")
    for required in (
        "ffcs_state_has_sea_seed = { is_coastal = yes $COUNTRY$ = { has_strategic_adjacency = $STATE$ } "
        "$COUNTRY$ = { has_port_country = yes } OR = { ffcs_generated_has_port_seed_v2 = { TARGET = $TARGET$ } "
        "ffcs_generated_has_island_seed_v2 = { TARGET = $TARGET$ STATE = $STATE$ } } }",
        "has_variable = ffcs_settlement_anchor_v4 var:ffcs_settlement_anchor_v4.state.owner ?= $COUNTRY$ "
        "OR = { ffcs_generated_country_owns_port_v2 = { COUNTRY = $COUNTRY$ } "
        "ffcs_generated_has_island_anchor_v2 = yes } "
        "state_region = { any_scope_state = { owner = $COUNTRY$ has_building = building_port } }",
        "ffcs_state_has_sea_seed = { COUNTRY = $COUNTRY$ TARGET = $TARGET$ STATE = $STATE$ }",
        "NOT = { has_variable = ffcs_settlement_anchor_v4 } NOT = { has_variable_list = ffcs_settlement_provinces_v2 } "
        "scope:ffcs_settlement_target_state = { OR = { ffcs_generated_has_land_seed_v2 = { COUNTRY = $COUNTRY$ TARGET = $TARGET$ } "
        "ffcs_state_has_sea_seed = { COUNTRY = $COUNTRY$ TARGET = $TARGET$ STATE = scope:ffcs_settlement_target_state } } }",
    ):
        if not find_token_sequence(trigger_tokens, script_tokens(required)):
            errors.append(f"entry and anchorless recovery must check the full sea route: {required}")
    if any(
        token.lower() == "root" or token.lower().startswith("root.")
        for token in trigger_tokens
    ):
        errors.append("state-scoped settlement triggers must not depend on caller root scope")

    if re.search(
        r"(?:COUNTRY|TARGET)\s*=\s*var:ffcs_settlement_",
        cap_trigger + settlement_effects,
    ):
        errors.append("nested settlement checks must use restored country scopes, not local var links")


def validate_transfer(settlement_effects, settlement_effect_tokens, errors) -> None:
    for required in (
        "limit = { NOT = { has_variable = ffcs_settlement_schema_v2 } }",
        "set_variable = { name = ffcs_settlement_schema_v2 value = 1 }",
        "limit = { NOT = { has_variable = ffcs_settlement_schema_v3 } }",
        "set_variable = { name = ffcs_settlement_schema_v3 value = 1 }",
        "remove_variable = ffcs_settlement_next_province_progress_v3",
        "ffcs_update_next_province_progress_v3 = { if = { limit = { exists = scope:ffcs_settlement_project "
        "scope:ffcs_settlement_project = { has_variable = ffcs_settlement_progress_v1 } "
        "exists = scope:ffcs_settlement_original_owner owner = scope:ffcs_settlement_original_owner "
        "state_region = scope:ffcs_settlement_project.state_region num_provinces > 0 } "
        "save_temporary_scope_as = ffcs_settlement_target_state scope:ffcs_settlement_project = { "
        "set_variable = { name = ffcs_settlement_next_province_progress_v3 value = ffcs_next_province_threshold_v3 } } } }",
        "remove_variable = ffcs_settlement_next_province_progress_v3 set_variable = { name = ffcs_transfer_budget_v2 value = 1 }",
        "clear_saved_scope = ffcs_settlement_target_state scope:ffcs_settlement_state_region = { "
        "every_scope_state = { limit = { owner = scope:ffcs_settlement_original_owner } save_temporary_scope_as = ffcs_settlement_target_state } } "
        "scope:ffcs_settlement_target_state ?= { ffcs_update_next_province_progress_v3 = yes }",
        "NOT = { has_variable = ffcs_settlement_next_province_progress_v3 }",
        "set_local_variable = { name = ffcs_monthly_can_transfer_v3 value = 0 }",
        "set_local_variable = { name = ffcs_monthly_can_transfer_v3 value = 1 }",
        "set_local_variable = { name = ffcs_monthly_progress_target_v4 value = var:ffcs_settlement_progress_v1 }",
        "set_variable = { name = ffcs_settlement_progress_v1 value = var:ffcs_settlement_next_province_progress_v3 }",
        "has_variable = ffcs_settlement_next_province_progress_v3 var:ffcs_settlement_progress_v1 >= var:ffcs_settlement_next_province_progress_v3",
        "has_variable = ffcs_settlement_next_province_progress_v3 local_var:ffcs_monthly_progress_target_v4 >= var:ffcs_settlement_next_province_progress_v3",
        "set_variable = { name = ffcs_settlement_progress_v1 value = local_var:ffcs_monthly_progress_target_v4 }",
        "ffcs_transfer_one_settlement_province_v3 = yes",
        "scope:ffcs_settlement_target_state = { ffcs_complete_settlement_project_v1 = yes }",
        "set_variable = { name = ffcs_settlement_progress_v1 value = 100 }",
        "clear_variable_list = ffcs_settlement_provinces_v2",
        "remove_variable = ffcs_settlement_route_v2",
        "create_building = { building = building_port level = 1 }",
        "ffcs_rebind_settlement_project_v2 = { save_temporary_scope_as = ffcs_rebind_state_region every_scope_state = { limit = { has_variable = ffcs_settlement_sponsor_v1 var:ffcs_settlement_sponsor_v1 ?= scope:ffcs_settlement_sponsor } save_temporary_scope_as = ffcs_old_settlement_project }",
        "scope:ffcs_old_settlement_project = { state_region = scope:ffcs_rebind_state_region var:ffcs_settlement_sponsor_v1 ?= scope:ffcs_settlement_sponsor NOT = { owner = scope:ffcs_settlement_sponsor }",
        "every_scope_state = { limit = { owner = scope:ffcs_settlement_sponsor NOT = { has_variable = ffcs_settlement_sponsor_v1 } } save_temporary_scope_as = ffcs_new_settlement_project }",
        "scope:ffcs_old_settlement_project = { var:ffcs_settlement_original_owner_v1 ?= { save_temporary_scope_as = ffcs_settlement_original_owner } } scope:ffcs_new_settlement_project = { set_variable = { name = ffcs_settlement_sponsor_v1 value = scope:ffcs_settlement_sponsor } set_variable = { name = ffcs_settlement_original_owner_v1 value = scope:ffcs_settlement_original_owner }",
        "every_in_list = { variable = ffcs_settlement_provinces_v2 scope:ffcs_new_settlement_project = { add_to_variable_list = { name = ffcs_settlement_provinces_v2 target = prev } } }",
        "scope:ffcs_old_settlement_project = { ffcs_clear_project_variables_v1 = yes } scope:ffcs_new_settlement_project = { save_temporary_scope_as = ffcs_settlement_project",
        "limit = { ffcs_generated_has_land_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner } } scope:ffcs_settlement_project = { set_variable = { name = ffcs_settlement_route_v2 value = 1 } } ffcs_generated_take_land_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner PROJECT = scope:ffcs_settlement_project }",
        "ffcs_transfer_one_settlement_province_v3 = { save_temporary_scope_as = ffcs_settlement_target_state",
        "limit = { ffcs_state_has_sea_seed = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner STATE = scope:ffcs_settlement_target_state } } "
        "scope:ffcs_settlement_project = { set_variable = { name = ffcs_settlement_route_v2 value = 2 } } "
        "if = { limit = { ffcs_generated_has_port_seed_v2 = { TARGET = scope:ffcs_settlement_original_owner } } "
        "ffcs_generated_take_port_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner PROJECT = scope:ffcs_settlement_project } } "
        "else = { ffcs_generated_take_island_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner "
        "STATE = scope:ffcs_settlement_target_state PROJECT = scope:ffcs_settlement_project } }",
        "change_variable = { name = ffcs_settlement_progress_v1 add = ffcs_monthly_settlement_progress_value }",
        "save_temporary_scope_as = ffcs_settlement_state",
        "save_temporary_scope_as = ffcs_settlement_project",
        "save_temporary_scope_as = ffcs_settlement_target_state",
        "state.owner = scope:ffcs_settlement_sponsor",
        "ffcs_settlement_project_remains_valid = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner }",
        "var:ffcs_settlement_phase_v1 >= 1 OR = { NOT = { has_variable_list = ffcs_settlement_provinces_v2 }",
        "clear_variable_list = ffcs_settlement_provinces_v2 set_variable = { name = ffcs_settlement_phase_v1 value = 0 }",
        "set_variable = { name = ffcs_settlement_next_province_progress_v3 value = var:ffcs_settlement_progress_v1 }",
        "ffcs_reconcile_exhausted_settlement_projects_v2 = { every_scope_state = { limit = { has_variable = ffcs_settlement_sponsor_v1 has_variable = ffcs_settlement_original_owner_v1 NOT = { has_variable = ffcs_internal_transfer_guard_v1 } }",
        "NOT = { state_region = { any_scope_state = { owner = scope:ffcs_settlement_original_owner } } }",
        "ffcs_cancel_settlement_project_v1 = { REASON = TARGET_EXHAUSTED }",
        "ffcs_cancel_settlement_project_v1 = { REASON = PROJECT_INVALID }",
        "scope:ffcs_settlement_target_state = { if = { limit = { scope:ffcs_settlement_project = { has_variable_list = ffcs_settlement_provinces_v2 } NOT = { scope:ffcs_settlement_project = { ffcs_project_has_frontier_v4 = yes } } } ffcs_complete_settlement_project_v1 = yes } "
        "else_if = { limit = { num_provinces > 0 scope:ffcs_settlement_project = { has_variable = ffcs_settlement_progress_v1 } } ffcs_apply_monthly_settlement_progress_v1 = yes } }",
    ):
        if not find_token_sequence(settlement_effect_tokens, script_tokens(required)):
            errors.append(f"settlement phase state machine missing: {required}")
    if "FFCS|PROJECT_CARRIER_MOVED" not in settlement_effects:
        errors.append("project carrier migration must emit a diagnostic marker")
    if settlement_effects.count("ffcs_rebind_settlement_project_v2 = yes") != 2:
        errors.append("every state-splitting transfer path must rebind the project carrier")
    if "state_region = { remove_variable = ffcs_settlement_sponsor_v1 }" in settlement_effects:
        errors.append("cleanup must operate on the state carrier only")
    if "while = {" in settlement_effects:
        errors.append("settlement transfers must not batch provinces in a while loop")
    if "ffcs_settlement_resistance_v1" in settlement_effects:
        errors.append("new games must not read, write or remove the retired resistance variable")
    schema = settlement_effect(settlement_effects, "ffcs_initialize_country_schema_v1", errors)
    if "every_state" in schema or "ffcs_schema_v" in schema:
        errors.append("country initialization must not rescan every state for obsolete projects")
    for version in (2, 3):
        if schema.count(f"|SCHEMA={version}\"") != 1:
            errors.append(f"missing one-time schema diagnostic for v{version}")
    if "ffcs_settlement_setback" in settlement_effects:
        errors.append("settlement state machine must not post resistance setbacks")

    notice_region = "state_region = { save_scope_as = ffcs_notice_region }"
    for notice in NOTICES:
        post = f"post_notification = ffcs_settlement_{notice}"
        if len(find_token_sequence(settlement_effect_tokens, script_tokens(post))) != 1:
            errors.append(f"expected one notification dispatch: {notice}")
        if not find_token_sequence(settlement_effect_tokens, script_tokens(f"{post} }} clear_saved_scope = ffcs_notice_region")):
            errors.append(f"{notice} must release its saved scope before the next project")
        if notice in ("completed", "cancelled"):
            effect = "complete" if notice == "completed" else "cancel"
            binding = f"ffcs_{effect}_settlement_project_v1 = {{ save_temporary_scope_as = ffcs_settlement_state {notice_region}"
        else:
            binding = f"{notice_region} }} scope:ffcs_settlement_sponsor = {{ {post} }}"
        if not find_token_sequence(settlement_effect_tokens, script_tokens(binding)):
            errors.append(f"{notice} must capture its own state region before dispatch or cleanup")
    for target in (
        "scope:ffcs_settlement_state",
        "scope:ffcs_settlement_project",
    ):
        required = (
            "remove_list_variable = { "
            "name = ffcs_active_settlement_states_v1 "
            f"target = {target} }}"
        )
        if not find_token_sequence(settlement_effect_tokens, script_tokens(required)):
            errors.append(f"settlement cleanup must unregister project state: {target}")

    if "local_var:ffcs_monthly_progress_points" in settlement_effects:
        errors.append("monthly progress must use a directly supported change-variable value block")


def validate_monthly(settlement_effects: str, errors: list[str]) -> str:
    monthly_effects = settlement_effect(
        settlement_effects, "ffcs_apply_monthly_settlement_progress_v1", errors
    )
    threshold_initialization = monthly_effects.find(
        "NOT = { has_variable = ffcs_settlement_next_province_progress_v3 }"
    )
    monthly_growth = monthly_effects.find(
        "change_variable = {\n\t\t\tname = ffcs_settlement_progress_v1"
    )
    monthly_target = monthly_effects.find(
        "name = ffcs_monthly_progress_target_v4"
    )
    first_transfer = monthly_effects.find("ffcs_transfer_one_settlement_province_v3 = yes")
    second_threshold = monthly_effects.find(
        "local_var:ffcs_monthly_progress_target_v4 >= var:ffcs_settlement_next_province_progress_v3",
        first_transfer,
    )
    second_transfer = monthly_effects.find(
        "ffcs_transfer_one_settlement_province_v3 = yes",
        first_transfer + 1,
    )
    phase_progression = monthly_effects.find(
        "var:ffcs_settlement_progress_v1 >= 25",
        second_transfer,
    )
    if (
        min(
            threshold_initialization,
            monthly_growth,
            monthly_target,
            first_transfer,
            second_threshold,
            second_transfer,
            phase_progression,
        )
        < 0
        or not (
            threshold_initialization
            < monthly_growth
            < monthly_target
            < first_transfer
            < second_threshold
            < second_transfer
            < phase_progression
        )
    ):
        errors.append("monthly progress must pay at most two sequential province thresholds")
    if monthly_effects.count("ffcs_transfer_one_settlement_province_v3 = yes") != 2:
        errors.append("monthly progress must attempt exactly two threshold-funded transfers")
    if monthly_effects.count(
        "value = var:ffcs_settlement_next_province_progress_v3"
    ) != 2:
        errors.append("both monthly transfers must stop progress at their paid threshold")
    if not re.search(
        r"ffcs_settlement_progress_v1\s*>=\s*50.*?"
        r"state_region\s*=\s*\{\s*add_claim\s*=\s*scope:ffcs_settlement_sponsor\s*\}",
        settlement_effects,
        re.DOTALL,
    ):
        errors.append("settlement sponsor must gain a state-region claim at 50 progress")
    if settlement_effects.count("add_claim = scope:ffcs_settlement_sponsor") != 1:
        errors.append("the 50-progress state-region claim must be granted exactly once")
    if "FFCS|CLAIM_GRANTED" not in settlement_effects:
        errors.append("the 50-progress claim must emit a gated diagnostic marker")
    if not re.search(
        r"ffcs_settlement_progress_v1\s*>=\s*95.*?"
        r"set_variable\s*=\s*\{\s*name\s*=\s*ffcs_settlement_phase_v1\s+value\s*=\s*4",
        settlement_effects,
        re.DOTALL,
    ):
        errors.append("settlement phase 4 must be recorded at 95 progress")
    return monthly_effects


def validate_speed(root: Path, errors: list[str]) -> None:
    settlement_values = (
        root / "common" / "script_values" / "ffcs_settlement_values.txt"
    ).read_text(encoding="utf-8-sig")
    settlement_value_tokens = script_tokens(settlement_values)
    rule_path = root / "common" / "game_rules" / "ffcs_settlement_speed.txt"
    options = " ".join(f"{setting} = {{}}" for setting in SPEED_SETTINGS)
    expected_rule = f"{SPEED_RULE} = {{ default = {SPEED_RULE}_standard {options} }}"
    if script_tokens(rule_path.read_text(encoding="utf-8-sig")) != script_tokens(expected_rule):
        errors.append("settlement speed must offer four settings and default to standard")
    for required in (
        "ffcs_next_province_threshold_v3 = { value = 100 subtract = var:ffcs_settlement_progress_v1 "
        "divide = scope:ffcs_settlement_target_state.num_provinces add = var:ffcs_settlement_progress_v1 max = 100 }",
        "ffcs_monthly_settlement_progress_value = { save_temporary_scope_as = ffcs_value_state",
        "add = 0.5",
        "value = scope:ffcs_value_sponsor.cached_ai_incorporated_population divide = 10000000 max = 2",
        "institution = institution_colonial_affairs value >= 5",
        "has_technology_researched = quinine",
        "has_technology_researched = civilizing_mission",
        "is_adjacent_to_state = scope:ffcs_value_state",
        "turmoil >= 0.25",
        "value = scope:ffcs_value_sponsor.var:ffcs_active_settlement_count_v1",
        "min = 0.25 multiply = 2.5 "
        "if = { limit = { has_game_rule = ffcs_settlement_speed_half } multiply = 0.5 } "
        "else_if = { limit = { has_game_rule = ffcs_settlement_speed_double } multiply = 2 } "
        "else_if = { limit = { has_game_rule = ffcs_settlement_speed_triple } multiply = 3 } "
        "divide = 3 multiply = ffcs_hobart_growth_factor }",
        "ffcs_hobart_growth_factor = { value = 1 if = { limit = { has_global_variable = ffpa_cp_integrity",
        "var:ffcs_settlement_sponsor_v1 ?= { has_variable = ffpa_cp_membership "
        "NOT = { has_variable = ffpa_cp_exited_forever } has_variable_list = ffpa_cp_starting_state_regions "
        "NOT = { is_target_in_variable_list = { name = ffpa_cp_starting_state_regions target = prev.state_region } } }",
        "if = { limit = { global_var:ffpa_cp_integrity < 35 } value = 0.65 } "
        "else_if = { limit = { OR = { global_var:ffpa_cp_phase = 2 global_var:ffpa_cp_integrity < 65 } } "
        "value = 0.40 } else = { value = 0.15 }",
        "ffcs_settlement_progress_fraction = {",
        "ffcs_settlement_phase_value = {",
        "ffcs_settlement_route_value = {",
    ):
        if not find_token_sequence(settlement_value_tokens, script_tokens(required)):
            errors.append(f"shared settlement value missing: {required}")
    if re.search(r"\bgdp\b", settlement_values, re.IGNORECASE):
        errors.append("settlement growth must scale from incorporated population, not GDP")
    if "resistance" in settlement_values.lower():
        errors.append("settlement script values must not expose removed resistance")
    if any("malaria" in token.lower() for token in settlement_value_tokens):
        errors.append("settlement progress must not depend on malaria traits or prevention technology")


def validate_presentation(root: Path, errors: list[str]) -> None:
    journal_entry = (
        root / "common" / "journal_entries" / "ffcs_settlement_journal_entries.txt"
    ).read_text(encoding="utf-8-sig")
    journal_tokens = script_tokens(journal_entry)
    for required in (
        "je_ffcs_cultural_settlement_overview = {",
        "group = je_group_foreign_affairs",
        'gui = "gui/journal_entry_widgets/ffcs_settlement_overview.gui"',
        'name = "widget_je_ffcs_cultural_settlement_overview"',
        'container = "custom_widget_container_3"',
        "outcome = { flags = { hidden invalid_outcome } "
        "conclusion_desc = je_standard_failure_conclusion_desc "
        "trigger = { NOT = { has_variable = ffcs_active_settlement_count_v1 } } "
        "effect = { clear_variable_list = ffcs_active_settlement_states_v1",
        "should_be_pinned_by_default_uninvolved_or_context = yes",
    ):
        if not find_token_sequence(journal_tokens, script_tokens(required)):
            errors.append(f"settlement overview journal entry missing: {required}")
    if "FFCS|JOURNAL_INVALIDATED" not in journal_entry:
        errors.append("settlement journal invalidation diagnostic is missing")

    overview_gui = (
        root / "gui" / "journal_entry_widgets" / "ffcs_settlement_overview.gui"
    ).read_text(encoding="utf-8-sig")
    errors.extend(overview_layout_errors(overview_gui))
    for required in (
        "default_progressbar_horizontal = {",
        "JournalEntry.GetCountry.MakeScope.GetList('ffcs_active_settlement_states_v1')",
        "State.MakeScope.ScriptValue('ffcs_settlement_progress_fraction')",
        'text = "FFCS_SETTLEMENT_PROGRESS_DISPLAY"',
        "[State.MakeScope.ScriptValue('ffcs_monthly_settlement_progress_value')|2]",
        "State.MakeScope.ScriptValue('ffcs_settlement_phase_value')",
        "State.MakeScope.ScriptValue('ffcs_settlement_route_value')",
        "InformationPanelBar.OpenStatePanel(State.AccessSelf)",
    ):
        if required not in overview_gui:
            errors.append(f"settlement overview widget missing: {required}")
    if "resistance" in overview_gui.lower():
        errors.append("settlement overview widget must not display removed resistance")

    messages = (
        root / "common" / "messages" / "ffcs_settlement_messages.txt"
    ).read_text(encoding="utf-8-sig")
    for phase in (2, 3, 4):
        if messages.count(f"ffcs_settlement_phase_{phase} = {{") != 1:
            errors.append(f"settlement phase {phase} message definition missing")
    if "ffcs_settlement_setback" in messages:
        errors.append("removed settlement setback message must not be defined")

    debug_events = (root / "events" / "ffcs_debug_events.txt").read_text(
        encoding="utf-8-sig"
    )
    for required in (
        "ffcs_debug.1",
        "set_global_variable = ffcs_debug_enabled_v1",
        "ffcs_debug.2",
        "remove_global_variable = ffcs_debug_enabled_v1",
        "ffcs_debug.3",
        "trigger_event = { id = ffcs_debug.3 }",
        "FFCS|AI_PROBE_STARTED",
        "FFCS|AI_BLOCKED",
        "FFCS|AI_CANDIDATE_FOUND",
        "FFCS|AI_NO_ELIGIBLE_TARGET",
        "FFCS|AI_PROBE_FINISHED",
        "ffcs_state_is_eligible_for_settlement",
        "remove_variable = ffcs_ai_probe_found_v1",
        "remove_variable = ffcs_ai_probe_sponsor_v1",
        "remove_variable = ffcs_ai_probe_target_v1",
    ):
        if required not in debug_events:
            errors.append(f"debug event entry point missing: {required}")


def validate_native_guards(root: Path, errors: list[str]) -> float:
    native_guard = (
        root / "common" / "laws" / "zzzzz_ffcs_colonial_resettlement_guard.txt"
    ).read_text(encoding="utf-8-sig")
    hard_off_values = [
        float(value)
        for value in re.findall(
        r"state_colony_growth_creation_factor\s*=\s*(-?\d+(?:\.\d+)?)",
        native_guard,
        )
    ]
    hard_off_value = max(hard_off_values) if hard_off_values else 0.0
    if len(hard_off_values) != 2 or any(value > -100 for value in hard_off_values):
        errors.append(
            "both cultural-settlement laws must hard-disable native colonial growth creation"
        )
    for law in ("law_colonial_resettlement", "law_frontier_colonization"):
        if f"REPLACE:{law}" not in native_guard:
            errors.append(f"native colonial-growth replacement missing for {law}")

    errors.extend(guard_errors(script_tokens((root / GUARD_FILE).read_text(encoding="utf-8-sig"))))
    redirect = script_tokens((root / REDIRECT_FILE).read_text(encoding="utf-8-sig"))
    if redirect != script_tokens(f"REPLACE:{GRANT} = {{ activate_law = law_type:law_colonial_resettlement }}"):
        errors.append("FFCS must redirect the shared colonial grant to Colonial Resettlement")

    charter_guard = (
        root
        / "common"
        / "company_charter_types"
        / "zzzzz_ffcs_disable_native_colonization_charter.txt"
    ).read_text(encoding="utf-8-sig")
    if not all(
        token in charter_guard
        for token in (
            "REPLACE:colonization_charter",
            "NOT = { ffcs_uses_cultural_settlement_law = yes }",
        )
    ):
        errors.append(
            "colonization charter must be unavailable under both FFCS laws"
        )
    if charter_guard.count("ffcs_uses_cultural_settlement_law = yes") != 1:
        errors.append("colonization charter must contain exactly one shared law gate")
    charter_tokens = script_tokens(charter_guard)
    for required in (
        "possible = {",
        "owner ?= {",
        "NOT = { is_country_type = unrecognized }",
        "custom_tooltip = {",
    ):
        if not find_token_sequence(charter_tokens, script_tokens(required)):
            errors.append(f"colonization charter guard missing structure: {required}")
    if len(re.findall(r"(?m)^\s*possible\s*=\s*\{", charter_guard)) != 1:
        errors.append("colonization charter replacement must contain exactly one possible section")
    return hard_off_value


def validate_localization(root: Path, fix_bom: bool, errors: list[str]) -> int:
    english = root / "localization" / "english" / "ffcs_cultural_settlement_l_english.yml"
    chinese = root / "localization" / "simp_chinese" / "ffcs_cultural_settlement_l_simp_chinese.yml"
    if fix_bom:
        for path in (english, chinese):
            raw = path.read_bytes()
            if not raw.startswith(b"\xef\xbb\xbf"):
                path.write_bytes(b"\xef\xbb\xbf" + raw)

    en_keys, en_bom = localization_keys(english)
    zh_keys, zh_bom = localization_keys(chinese)
    if not en_bom or not zh_bom:
        errors.append("localization files must use UTF-8 BOM")
    for path in (english, chinese):
        entries = dict(re.findall(
            r'^\s*(notification_ffcs_settlement_\w+):\s*"([^"\n]*)"',
            path.read_text(encoding="utf-8-sig"),
            re.MULTILINE,
        ))
        for notice in NOTICES:
            key = f"notification_ffcs_settlement_{notice}"
            for field in ("name", "desc"):
                scopes = re.findall(r"\[SCOPE\.[^\]]+\]", entries.get(f"{key}_{field}", ""))
                expected = ["[SCOPE.sStateRegion('ffcs_notice_region').GetName]"] if field == "desc" or notice == "completed" else []
                if scopes != expected:
                    errors.append(f"{path.name}: incorrect notification region in {key}_{field}")
            tooltip = entries.get(f"{key}_tooltip", "")
            if f"${key}_name$" not in tooltip or f"${key}_desc$" not in tooltip:
                errors.append(f"{path.name}: {key}_tooltip must reuse its title and description")
    if set(en_keys) != set(zh_keys):
        errors.append(
            "localization key mismatch: "
            f"English-only={sorted(set(en_keys) - set(zh_keys))}, "
            f"Chinese-only={sorted(set(zh_keys) - set(en_keys))}"
        )
    for key in ("FFCS_SETTLEMENT_PROGRESS_DISPLAY",
                "da_ffcs_establish_cultural_settlement_action_notification_third_party_name",
                "da_ffcs_establish_cultural_settlement_action_notification_third_party_desc"):
        if key not in en_keys or key not in zh_keys:
            errors.append(f"missing settlement notification or progress text: {key}")
    obsolete_resistance_keys = {
        "FFCS_SETTLEMENT_RESISTANCE_LABEL",
        "notification_ffcs_settlement_setback_name",
        "notification_ffcs_settlement_setback_desc",
        "notification_ffcs_settlement_setback_tooltip",
    }
    if obsolete_resistance_keys & (set(en_keys) | set(zh_keys)):
        errors.append("removed resistance localization keys must not remain")
    speed_keys = {f"rule_{SPEED_RULE}"}
    for setting in SPEED_SETTINGS:
        speed_keys.update((f"setting_{setting}", f"setting_{setting}_desc"))
    for language, keys in (("English", en_keys), ("Chinese", zh_keys)):
        for missing in sorted(speed_keys.difference(keys)):
            errors.append(f"{language} settlement speed localization missing: {missing}")
        duplicates = sorted(key for key, count in Counter(keys).items() if count > 1)
        if duplicates:
            errors.append(f"{language} duplicate localization keys: {duplicates}")
    return len(en_keys)


def validate_discovery_art(root, events, scenes, errors):
    from discovery_art import PICTURE_DIR, check_dds
    from generate_discoveries import COMMON, PICTURES

    # Inspect the actual event blocks independently of the generator's rendering.
    references = Counter()
    catalog = script_tokens(events.read_text(encoding="utf-8-sig"))
    for number in sorted(set(COMMON) | set(scenes)):
        key = f"ffcs_discovery.{number}"
        try:
            tokens = extract_definition(catalog, key, events)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if number in scenes:
            kind, asset = "texture", scenes[number].texture
        else:
            kind, asset = "video", PICTURES[COMMON[number][0]]
        expected = ["event_image", "=", "{", kind, "=", f'"{asset}"', "}"]
        if tokens.count("event_image") != 1 or not find_token_sequence(tokens, expected):
            errors.append(f"{key}: expected only {kind} {asset}")
        for i in find_token_sequence(tokens, ["texture", "="]):
            if i + 2 < len(tokens):
                references[tokens[i + 2].strip('"')] += 1

    expected_files = {s.texture for s in scenes.values()}
    files = {p.relative_to(root).as_posix() for p in (root / PICTURE_DIR).rglob("*.dds")}
    for name in sorted(files | expected_files | set(references)):
        if name not in expected_files or references[name] != 1:
            errors.append(f"unexpected discovery texture or reference count {references[name]}: {name}")
        if name not in files:
            errors.append(f"missing discovery texture: {name}")
        else:
            try:
                check_dds(root / name)
            except (OSError, ValueError) as exc:
                errors.append(str(exc))


def validate_landmark_records(root, scenes, errors):
    """Validate both text surfaces and ensure reader events never dispatch a reward."""
    reports = root / "events/ffcs_landmark_reports.txt"
    journal = (root / "common/journal_entries/ffcs_settlement_journal_entries.txt").read_text()
    widget = (root / "gui/journal_entry_widgets/ffcs_landmarks.gui").read_text()
    custom = (root / "common/customizable_localization/ffcs_landmarks.txt").read_text()
    custom += (root / "common/customizable_localization/ffcs_record_catalog.txt").read_text()
    if journal.count('name = "widget_je_ffcs_landmark_records"') != 2 or not all(
            t in widget for t in ("Scope.GetStateRegion", "ffcs_history_detail", "GetList('ffcs_landmarks_v2')")):
        errors.append("missing landmark history view or entry point")
    if set(top_level_keys(reports)) != {f"ffcs_landmark_report.{n}" for n in range(101, 121)}:
        errors.append("expected 20 read-only landmark reports")
    scripts = script_tokens(reports.read_text())
    required = {"je_ffcs_landmark_records", "je_ffcs_landmark_records_reason", "je_ffcs_landmark_records_status",
                "ffcs_acknowledge_record", "ffcs_record_status", "ffcs_record_gone",
                "ffcs_history_owner", "ffcs_history_title", "ffcs_history_status", "ffcs_history_detail",
                "ffcs_history_winner", "ffcs_report_winner", "ffcs_report_detail"}
    required.update(f"notification_ffcs_landmark_result_{k}" for k in ("name", "desc", "tooltip"))
    required.update(re.findall(r"localization_key = (ffcs_record_\w+)", custom))
    for n in range(101, 121):
        name = f"ffcs_landmark_report.{n}"
        required.add(name + ".d")
        try:
            body = extract_definition(scripts, name, reports)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if (not find_token_sequence(body, ["texture", "=", f'"{scenes[n].texture}"'])
                or not find_token_sequence(body, script_tokens(
                    "option = { name = ffcs_acknowledge_record default_option = yes }"))
                or not find_token_sequence(body, script_tokens(f"desc = ffcs_record_status flavor = {name}.d"))
                or body.count("option") != 1 or "after" in body
                or body.count("immediate") != 1 or not find_token_sequence(body, script_tokens(
                    f"immediate = {{ set_variable = ffcs_read_{n}_v2 "
                    f"remove_variable = ffcs_brief_due_{n}_v2 remove_variable = ffcs_brief_retry_{n}_v2 }}"))):
            errors.append(f"incorrect picture or unsafe reader event {name}")
        for suffix in "tab":
            if custom.count(f"localization_key = ffcs_discovery.{n}.{suffix} ") != 1:
                errors.append(f"landmark history missing title or choice {n}.{suffix}")
    previous = None
    for lang in ("english", "simp_chinese"):
        folder = root / "localization" / lang
        path = folder / f"ffcs_landmarks_l_{lang}.yml"
        keys, bom = localization_keys(path)
        content = path.read_text(encoding="utf-8-sig")
        if (not bom or not content.startswith(f"l_{lang}:\n") or not required <= set(keys)
                or any(not re.fullmatch(r' [\w.]+: "[^"]+"', line) for line in content.splitlines()[1:])):
            errors.append(f"{path.name}: invalid landmark text or missing {sorted(required - set(keys))}")
        all_keys = Counter(k for f in folder.glob("*.yml") for k in localization_keys(f)[0])
        status = next((line for line in content.splitlines() if line.startswith(" ffcs_record_status:")), "")
        if not all(term in status for term in ("sStateRegion('ffcs_discovery_region').GetName",
                                               "$ffcs_report_owner$", "$ffcs_report_status$")) or not (
                len(re.findall(r"#O [^#\[\]]+#!", status)) == status.count("#!") == 1):
            errors.append(f"{lang}: incomplete landmark report heading or status")
        refs = set(re.findall(r"\$(ffcs_\w+)\$", content))
        if any(all_keys[k] != 1 for k in set(keys) | refs):
            errors.append(f"{lang}: duplicate or unresolved landmark keys")
        if previous is not None and previous != set(keys):
            errors.append("different English and Chinese landmark keys")
        previous = set(keys)
    return len(previous)


def valid_discovery_markup(key, body):
    if not body.strip() or r"\n" in body:
        return False
    term = r"#O [^#\[\]。！？]+#!"
    if key.endswith(".d"):
        return len(re.findall(term, body)) == 1 and "#" not in re.sub(term, "", body)
    if key.startswith("ffcs_can_"):
        return "#" not in re.sub(r"#V [^#\[\]]+#!", "", body) and body.count("#!") == 1
    return "#" not in re.sub(r"#P [^#\[\]]+#!", "", body)


def validate_discoveries(root: Path, errors: list[str]) -> int:
    from discovery_art import load_scenes
    from generate_discoveries import LANDMARKS, outputs

    try:
        scenes = load_scenes(root)
    except (OSError, ValueError) as exc:
        errors.append(f"invalid discovery art catalog: {exc}")
        return 0
    for name, content in outputs(scenes).items():
        path = root / name
        if not path.is_file() or path.read_bytes() != content.encode():
            errors.append(f"missing or stale discovery output: {name}")
    events = root / "events/ffcs_discoveries.txt"
    if not events.is_file():
        return 0
    validate_discovery_art(root, events, scenes, errors)
    event_ids = Counter(key for p in (root / "events").rglob("*.txt") for key in top_level_keys(p))
    for key, count in event_ids.items():
        if count != 1:
            errors.append(f"duplicate event ID: {key}")
    numbers = [*range(1, 15), *range(21, 37), *range(101, 121)]
    if set(top_level_keys(events)) != {f"ffcs_discovery.{n}" for n in numbers}:
        errors.append("discovery catalog must contain 14 regular, 16 environmental and 20 landmark events")
    regions = {f"STATE_{row[0]}" for row in LANDMARKS.values()}
    manifest = json.loads((root / "tools/generated_phase_manifest.json").read_text())
    if len(regions) != 20 or regions.difference(manifest["states"]):
        errors.append("landmark regions must be distinct keys on the resolved map")

    required = set(re.findall(r"\bffcs_discovery\.\d+\.[tdfabc]\b", events.read_text()))
    required.update(re.findall(r"\bcustom_tooltip = (ffcs_\w+_tt)", events.read_text()))
    for filename in ("ffcs_discovery_modifiers", "ffcs_landmarks"):
        required.update(top_level_keys(root / f"common/static_modifiers/{filename}.txt"))
    required.update(f"ffcs_prepare_{track}_{n}_tt" for track in ("hydro", "hazmat") for n in (12, 24))
    for language in ("english", "simp_chinese"):
        folder = root / "localization" / language
        path = folder / f"ffcs_discoveries_l_{language}.yml"
        keys, bom = localization_keys(path)
        header, *lines = path.read_text(encoding="utf-8-sig").splitlines()
        if not bom or header != f"l_{language}:":
            errors.append(f"bad discovery localization header or BOM: {path.name}")
        if set(keys) != required:
            errors.append(f"discovery localization differences in {language}: {sorted(set(keys) ^ required)}")
        counts = Counter(key for file in folder.glob("*.yml") for key in localization_keys(file)[0])
        if any(counts[k] != 1 for k in keys):
            errors.append(f"duplicate discovery localization in {language}")
        for line in lines:
            if not line:
                continue
            match = re.fullmatch(r' (\w[\w.]*): "([^"]+)"', line)
            if not match:
                errors.append(f"invalid discovery localization: {line}")
                continue
            key, body = match.groups()
            expected = ["[SCOPE.sStateRegion('ffcs_discovery_region').GetName]"] if (
                key.endswith(".d")
            ) else []
            if (re.findall(r"\[[^]]+\]", body) != expected
                    or not valid_discovery_markup(key, body)):
                errors.append(f"incorrect discovery region or formatting in {language}: {key}")
    return len(required) + validate_landmark_records(root, scenes, errors)


def validate_discovery_environment(root, core, errors):
    from discovery_environment import TIERS

    try:
        metadata = json.loads((core / ".metadata/metadata.json").read_text(encoding="utf-8-sig"))
        if not re.fullmatch(r"1\.2\.\d+", str(metadata.get("version", ""))):
            errors.append("expected Core Balance 1.2.x for twelve-tier landmark preparation")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Core Balance metadata parse failed: {exc}")

    queries = {f"ffpa_env_has_{tier}" for tiers in TIERS.values() for tier, _ in tiers}
    effects = {f"ffpa_env_prepare_{track}" for track in TIERS}
    balances = {f"ffpa_env_{track}_region_{field}" for track in TIERS for field in ("done", "goal")}
    uses = {name for path in (root / "common").glob("*/ffcs_discovery*.txt")
            for name in re.findall(r"\bffpa_env_\w+", strip_script_comments(path.read_text()))}
    if uses != queries | effects | balances:
        errors.append(f"unexpected or missing discovery environment references: {sorted(uses ^ (queries | effects | balances))}")

    providers = {}
    for folder, required in (("scripted_triggers", queries), ("scripted_effects", effects), ("script_values", balances)):
        for path in (core / "common" / folder).glob("ffpa_env*.txt"):
            for key in top_level_keys(path):
                if key in required:
                    if key in providers:
                        errors.append(f"duplicate Core Balance {folder} definition: {key}")
                    providers[key] = path
        for key in sorted(required - providers.keys()):
            errors.append(f"missing Core Balance {folder} definition: {key}")

    for track, tiers in TIERS.items():
        prepare = f"ffpa_env_prepare_{track}"
        expected = Counter(f"ffpa_env_has_{tier}" for tier, _ in tiers)
        wrappers = root / "common/scripted_effects/ffcs_discovery_effects.txt"
        try:
            calls = definition_tokens(wrappers, f"ffcs_prepare_{track}_v1")
            if [t for t in calls if t.startswith("ffpa_env_prepare_")] != [prepare]:
                errors.append(f"incorrect Core Balance preparation call for {track}")
        except ValueError as exc:
            errors.append(str(exc))
        snapshots = root / "common/script_values/ffcs_discovery_values.txt"
        bindings = [(snapshots, f"ffcs_{track}_tier_v1")]
        for field in ("done", "goal"):
            key = f"ffpa_env_{track}_region_{field}"
            if key in providers:
                bindings.append((providers[key], key))
        if prepare in providers:
            bindings.append((providers[prepare], prepare))
        for path, key in bindings:
            try:
                actual = Counter(t for t in definition_tokens(path, key) if t.startswith("ffpa_env_has_"))
                if actual != expected:
                    errors.append(f"incorrect {track} hazards in {key}: {sorted(actual.elements())}")
            except ValueError as exc:
                errors.append(str(exc))
    return len(uses)


def validate_discovery_stack(stack_roots, root, errors, report):
    from generate_discovery_targets import TARGETS, render
    from generate_discoveries import PICTURES

    layers = [layer.path for layer in stack_roots]
    expected = render(layers)
    targets = root / TARGETS
    if not targets.is_file() or targets.read_bytes() != expected.encode():
        errors.append("discovery technology/culture targets do not match the dependency stack")
    for name in PICTURES.values():
        if not (layers[0] / f"gfx/event_pictures/{name}.bk2").is_file():
            errors.append(f"missing discovery event picture {name}")
    env_count = validate_discovery_environment(root, layers[-1], errors)
    report.append(f"discovery inputs: {expected.count('is_researching_technology')} technologies, "
                  f"{expected.count('create_pop')} cultures, {env_count} environment definitions")


def validate_frontier(root, settlement_effects, settlement_effect_tokens, monthly_effects, errors) -> None:
    trigger_tokens = script_tokens(
        (root / "common/scripted_triggers/ffcs_settlement_triggers.txt").read_text(encoding="utf-8-sig")
    )
    frontier_effects = root / "common/scripted_effects/ffcs_project_frontier.txt"
    frontier_tokens = script_tokens(frontier_effects.read_text())
    for required in (
        "is_target_in_variable_list = { name = ffcs_settlement_provinces_v2 target = prev }",
        "NOT = { is_target_in_variable_list = { name = ffcs_visited_v4 target = prev } }",
        "limit = { state.owner = scope:ffcs_settlement_original_owner }",
        "add_to_variable_list = { name = ffcs_next_wave_v4 target = var:ffcs_settlement_anchor_v4 }",
        "while = { limit = { has_variable_list = ffcs_next_wave_v4 }",
        "every_in_list = { variable = ffcs_land_neighbours_v4 ffcs_visit_neighbour_v4 = { KIND = land QUEUE = ffcs_next_wave_v4 } }",
        "every_in_list = { variable = ffcs_strait_neighbours_v4 ffcs_visit_neighbour_v4 = { KIND = strait QUEUE = ffcs_settled_shores_v5 } }",
        "prev = { set_variable = { name = ffcs_selected_v4 value = prev } }",
        "random_in_list = { variable = ffcs_$KIND$_one_v4 weight = { base = 1",
        "NOT = { is_target_in_variable_list = { name = $QUEUE$ target = prev } } } "
        "add_to_variable_list = { name = $QUEUE$ target = prev }",
        "variable = ffcs_next_wave_v4 scope:ffcs_settlement_project = { "
        "add_to_variable_list = { name = ffcs_visited_v4 target = prev } "
        "add_to_variable_list = { name = ffcs_wave_v4 target = prev } } } clear_variable_list = ffcs_next_wave_v4",
        "limit = { NOT = { is_target_in_variable_list = { name = ffcs_$KIND$_one_v4 target = prev } } } "
        "if = { limit = { NOT = { has_variable = ffcs_$KIND$_layer_closed_v5 } } "
        "add_to_variable_list = { name = ffcs_$KIND$_one_v4 target = prev } }",
        "clear_variable_list = ffcs_wave_v4 "
        "if = { limit = { has_variable_list = ffcs_land_one_v4 } set_variable = ffcs_land_layer_closed_v5 } "
        "if = { limit = { has_variable_list = ffcs_strait_one_v4 } set_variable = ffcs_strait_layer_closed_v5 }",
        "limit = { NOT = { has_variable_list = ffcs_next_wave_v4 } has_variable_list = ffcs_settled_shores_v5 } "
        "every_in_list = { variable = ffcs_settled_shores_v5 limit = { scope:ffcs_settlement_project = { "
        "NOT = { is_target_in_variable_list = { name = ffcs_visited_v4 target = prev } } } } "
        "scope:ffcs_settlement_project = { add_to_variable_list = { name = ffcs_next_wave_v4 target = prev } } } "
        "clear_variable_list = ffcs_settled_shores_v5",
        "clear_variable_list = ffcs_visited_v4 "
        "remove_variable = ffcs_land_layer_closed_v5 remove_variable = ffcs_strait_layer_closed_v5",
        "limit = { has_variable_list = ffcs_land_one_v4 has_variable_list = ffcs_strait_one_v4 } "
        "clear_variable_list = ffcs_strait_one_v4 clear_variable_list = ffcs_strait_two_v4 "
        "clear_variable_list = ffcs_strait_three_v4",
        "modifier = { add = 2 prev = { is_target_in_variable_list = { name = ffcs_$KIND$_two_v4 target = prev } } }",
        "modifier = { add = 6 prev = { is_target_in_variable_list = { name = ffcs_$KIND$_three_v4 target = prev } } }",
    ):
        if not find_token_sequence(frontier_tokens, script_tokens(required)):
            errors.append(f"project frontier contract missing: {required}")
    for required in (
        "if = { limit = { has_variable_list = ffcs_land_one_v4 } ffcs_choose_frontier_v4 = { KIND = land } } else = { ffcs_choose_frontier_v4 = { KIND = strait } }",
        "set_variable = { name = ffcs_settlement_anchor_v4 value = scope:ffcs_old_settlement_project.var:ffcs_settlement_anchor_v4 }",
        "if = { limit = { NOT = { has_variable = ffcs_settlement_anchor_v4 } } set_variable = { name = ffcs_settlement_anchor_v4 value = prev } }",
        "remove_variable = ffcs_settlement_anchor_v4",
    ):
        if not find_token_sequence(settlement_effect_tokens, script_tokens(required)):
            errors.append(f"project anchor lifecycle missing: {required}")
    for tier in ("two", "three"):
        name = f"ffcs_$KIND$_{tier}_v4"
        promote = f"limit = {{ NOT = {{ is_target_in_variable_list = {{ name = {name} target = prev }} }} }} add_to_variable_list = {{ name = {name} target = prev }}"
        if not find_token_sequence(frontier_tokens, script_tokens(promote)):
            errors.append(f"frontier contact tier missing: {tier}")
    for transfer in ("ffcs_transfer_one_settlement_province_v3 = yes",
                     "scope:ffcs_settlement_target_state = { ffcs_transfer_one_settlement_province_v3 = yes }"):
        refresh = script_tokens(transfer + " scope:ffcs_settlement_project = { ffcs_refresh_frontier_v4 = yes")
        if not find_token_sequence(script_tokens(monthly_effects), refresh):
            errors.append(f"monthly transfer must refresh the frontier afterwards: {transfer}")
    for required in (
        "num_provinces = 1 owner = scope:ffcs_settlement_original_owner state_region = scope:ffcs_settlement_project.state_region "
        "OR = { scope:ffcs_settlement_project = { has_variable = ffcs_settlement_anchor_v4 OR = { "
        "any_in_list = { variable = ffcs_land_one_v4 state = scope:ffcs_settlement_state } "
        "any_in_list = { variable = ffcs_strait_one_v4 state = scope:ffcs_settlement_state } } } "
        "AND = { scope:ffcs_settlement_project = { NOT = { has_variable = ffcs_settlement_anchor_v4 } "
        "NOT = { has_variable_list = ffcs_settlement_provinces_v2 } } "
        "state_region = { any_scope_state = { count = 1 owner = scope:ffcs_settlement_original_owner } } "
        "OR = { AND = { scope:ffcs_settlement_project = { var:ffcs_settlement_route_v2 ?= 1 } "
        "ffcs_generated_has_land_seed_v2 = { COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner } } "
        "AND = { scope:ffcs_settlement_project = { var:ffcs_settlement_route_v2 ?= 2 } ffcs_state_has_sea_seed = { "
        "COUNTRY = scope:ffcs_settlement_sponsor TARGET = scope:ffcs_settlement_original_owner STATE = scope:ffcs_settlement_state } } } } } } "
        "set_local_variable = { name = ffcs_claim_final_state_v2 value = 1 } }",
        "if = { limit = { local_var:ffcs_claim_final_state_v2 = 1 } set_state_owner = scope:ffcs_settlement_sponsor }",
        "clear_saved_scope = ffcs_completion_port_region scope:ffcs_settlement_project = {",
        "if = { limit = { var:ffcs_settlement_route_v2 ?= 2 } "
        "state_region = { save_temporary_scope_as = ffcs_completion_port_region } } "
        "set_variable = ffcs_internal_transfer_guard_v1",
        "scope:ffcs_completion_port_region ?= { ffcs_ensure_overseas_port_v2 = yes } "
        "clear_saved_scope = ffcs_completion_port_region",
        "ffcs_refresh_frontier_v4 = yes scope:ffcs_settlement_target_state = { if = {",
        "NOT = { has_variable = ffcs_settlement_anchor_v4 } has_variable = ffcs_settlement_progress_v1 var:ffcs_settlement_phase_v1 >= 1",
    ):
        if not find_token_sequence(settlement_effect_tokens, script_tokens(required)):
            errors.append(f"project completion or recovery gate missing: {required}")
    completion = definition_tokens(
        root / "common/scripted_effects/ffcs_settlement_effects.txt", "ffcs_complete_settlement_project_v1"
    )
    for i, token in enumerate(completion):
        if "ffcs_completion_route_v2" in token or (
            token.endswith("var:ffcs_settlement_route_v2") and completion[i + 1] != "?="
        ):
            errors.append("completion must not assume a route exists during action previews")
            break
    if settlement_effect_tokens.count("set_state_owner") != 1:
        errors.append("only the validated final province may be transferred as a whole state")
    for required in (
        "ffcs_project_has_frontier_v4 = { OR = { has_variable_list = ffcs_land_one_v4 has_variable_list = ffcs_strait_one_v4 } }",
        "NOT = { has_variable = ffcs_settlement_anchor_v4 } NOT = { has_variable_list = ffcs_settlement_provinces_v2 }",
    ):
        if not find_token_sequence(trigger_tokens, script_tokens(required)):
            errors.append(f"project frontier validity missing: {required}")


def validate_generated(root: Path, settlement_effects: str, errors: list[str]) -> None:
    generated_effects = root / "common" / "scripted_effects" / "ffcs_generated_province_phases.txt"
    generated_triggers = root / "common" / "scripted_triggers" / "ffcs_generated_province_routes.txt"
    generated_effect_text = generated_effects.read_text(encoding="utf-8-sig")
    generated_trigger_text = generated_triggers.read_text(encoding="utf-8-sig")
    if "ffcs_generated_has_frontier_v2" in settlement_effects + generated_trigger_text:
        errors.append("old country-wide frontier must not be used")
    for body, names in (
        (generated_effect_text, ("take_land_seed_v2", "take_port_seed_v2", "take_island_seed_v2", "read_neighbours_v4", "transfer_selected_v4")),
        (generated_trigger_text, ("has_land_seed_v2", "has_port_seed_v2", "has_island_seed_v2", "has_island_anchor_v2", "country_owns_port_v2")),
    ):
        for name in names:
            if f"\nffcs_generated_{name} = {{" not in body:
                errors.append(f"missing generated dispatcher: {name}")
    for helper, expected_body in (
        (
            "ffcs_tx",
            "\t$PROJECT$ = { add_to_variable_list = { name = ffcs_settlement_provinces_v2 target = p:$X$ } "
            "change_variable = { name = ffcs_transfer_budget_v2 add = -1 } }\n"
            "\tstate_region = { set_owner_of_provinces = { country = $COUNTRY$ provinces = { $X$ } } }",
        ),
        (
            "ffcs_tx_seed",
            "\t$PROJECT$ = { set_variable = { name = ffcs_settlement_anchor_v4 value = p:$X$ } "
            "add_to_variable_list = { name = ffcs_settlement_provinces_v2 target = p:$X$ } "
            "change_variable = { name = ffcs_transfer_budget_v2 add = -1 } }\n"
            "\tstate_region = { set_owner_of_provinces = { country = $COUNTRY$ provinces = { $X$ } } }",
        ),
    ):
        if (generated_effect_text.count(f"\n{helper} = {{\n") != 1
                or f"\n{helper} = {{\n{expected_body}\n}}\n" not in generated_effect_text):
            errors.append(f"missing or altered generated transfer helper: {helper}")
    if "root.owner" in generated_trigger_text:
        errors.append("generated seed triggers must receive the target owner explicitly")

    manifest_path = root / "tools" / "generated_phase_manifest.json"
    if not manifest_path.is_file():
        errors.append("generated phase manifest is missing")
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("generator_schema") != 10:
        errors.append("generated manifest schema must be 10")
    island_candidates = island_seed_candidates(generated_trigger_text)
    if not island_candidates:
        errors.append("island landings must check owner and unique state bindings")
    elif len(island_candidates) != manifest.get("island_seed_candidate_count"):
        errors.append("generated island landing count differs from manifest")
    else:
        errors.extend(island_dispatch_errors(generated_trigger_text, generated_effect_text, island_candidates))
    if manifest.get("strait_adjacency_edge_count", 0) <= 0:
        errors.append("generated manifest must include unconditional strait adjacency")
    if not manifest.get("adjacencies_input_sha256"):
        errors.append("generated manifest must identify its adjacency input")
    if manifest.get("selection_mode") != "anchored_nearest_land_layer_1_3_9":
        errors.append("generated manifest must identify nearest-layer land-first selection")
    hashes = (
        (
            "effect_output_sha256",
            hashlib.sha256(generated_effect_text.encode()).hexdigest(),
        ),
        (
            "trigger_output_sha256",
            hashlib.sha256(generated_trigger_text.encode()).hexdigest(),
        ),
    )
    for key, actual in hashes:
        if manifest.get(key) != actual:
            errors.append(f"generated output does not match manifest: {key}")
    transfer_calls = re.findall(
        r"ffcs_tx(?:_seed)? = \{ X = x([0-9A-Fa-f]{6}) COUNTRY = \$COUNTRY\$ PROJECT = \$PROJECT\$ \}",
        generated_effect_text,
    )
    if len(transfer_calls) != manifest.get("transfer_branch_count"):
        errors.append("generated transfer branch count does not match manifest")
    random_candidates = generated_effect_text.count("\n\t\t\t1 = { trigger = {")
    expected_random_candidates = manifest.get("land_seed_candidate_count", 0)
    seed_calls = re.findall(
        r"ffcs_tx_seed = \{ X = x([A-F0-9]{6}) COUNTRY = \$COUNTRY\$ PROJECT = \$PROJECT\$ \}",
        generated_effect_text,
    )
    expected_direct_seeds = manifest["port_seed_count"] + manifest.get("island_seed_candidate_count", 0)
    if len(seed_calls) != expected_direct_seeds:
        errors.append("every port and island seed must persist the transferred province as its anchor")
    handoff = (
        "\tif = {\n"
        "\t\tlimit = { has_variable = ffcs_rc }\n"
        "\t\tvar:ffcs_rc = { save_temporary_scope_as = ffcs_seed_pick }\n"
        "\t\tremove_variable = ffcs_rc\n"
        "\t\t$PROJECT$ = { set_variable = { name = ffcs_settlement_anchor_v4 value = scope:ffcs_seed_pick } }\n"
        "\t\tffcs_generated_transfer_selected_v4 = { SELECTED = scope:ffcs_seed_pick COUNTRY = $COUNTRY$ TARGET = $TARGET$ PROJECT = $PROJECT$ }\n"
        "\t}"
    )
    if random_candidates != expected_random_candidates:
        errors.append("every generated land seed must be randomized")
    if "ffcs_random_project_v5" in generated_effect_text:
        errors.append("land draws must not depend on a temporary project variable")
    seed_guard = (
        "exists = $PROJECT$ $PROJECT$ = { has_variable = ffcs_transfer_budget_v2 "
        "var:ffcs_transfer_budget_v2 > 0 } num_provinces > 1"
    )
    try:
        check_land_draws(generated_trigger_text, generated_effect_text, manifest, handoff, seed_guard)
    except ValueError as exc:
        errors.append(str(exc))
    land_guards = generated_effect_text.count(seed_guard + " }\n\t\tremove_variable = ffcs_rc")
    port_guards = generated_effect_text.count(seed_guard + " p:x")
    if land_guards != generated_effect_text.count("random_list = {") or port_guards != manifest["port_seed_count"]:
        errors.append("each land draw and port seed must require a live project and a positive budget")
    if len(re.findall(r"set_variable = \{ name = ffcs_rc value = p:x[A-F0-9]{6} \}", generated_effect_text)) != expected_random_candidates:
        errors.append("every randomized candidate must write its province scope to ffcs_rc")
    if any(
        any(forbidden in line for forbidden in ("$PROJECT$", "$COUNTRY$", "$TARGET$", "set_owner_of_provinces", "ffcs_tx"))
        for line in generated_effect_text.splitlines()
        if "1 = { trigger = {" in line
    ):
        errors.append("generated random_list entries must use bound scopes and avoid ownership transfer")
    if generated_effect_text.count("var:ffcs_ro ?= p:x") != expected_random_candidates:
        errors.append("every randomized candidate must recheck its bound original owner")
    if re.search(r'provinces\s*=\s*\{\s*"x[0-9A-Fa-f]{6}"', generated_effect_text):
        errors.append("generated province effects must use unquoted database IDs")
    state_total = sum(
        state.get("province_count", 0)
        for state in manifest.get("states", {}).values()
    )
    if state_total != manifest.get("province_count"):
        errors.append("generated state-region province accounting is incomplete")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fix-localization-bom", action="store_true")
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--tech-res-root", type=Path)
    parser.add_argument("--firefall-root", type=Path)
    parser.add_argument("--firefall-compat-root", type=Path)
    parser.add_argument("--core-balance-root", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    errors: list[str] = []

    validate_sources(root, errors)
    settlement_effects = (
        root / "common" / "scripted_effects" / "ffcs_settlement_effects.txt"
    ).read_text(encoding="utf-8-sig")
    settlement_effect_tokens = script_tokens(settlement_effects)
    validate_entry(root, settlement_effects, settlement_effect_tokens, errors)
    validate_transfer(settlement_effects, settlement_effect_tokens, errors)
    monthly_effects = validate_monthly(settlement_effects, errors)
    validate_frontier(root, settlement_effects, settlement_effect_tokens, monthly_effects, errors)
    validate_speed(root, errors)
    validate_presentation(root, errors)
    hard_off_value = validate_native_guards(root, errors)
    key_count = validate_localization(root, args.fix_localization_bom, errors)
    validate_generated(root, settlement_effects, errors)
    key_count += validate_discoveries(root, errors)

    stack_arguments = (
        args.game_root,
        args.tech_res_root,
        args.firefall_root,
        args.firefall_compat_root,
        args.core_balance_root,
    )
    stack_report: list[str] = []
    if any(stack_arguments):
        if not all(stack_arguments):
            errors.append(
                "final-stack validation requires --game-root, --tech-res-root, "
                "--firefall-root, --firefall-compat-root and --core-balance-root together"
            )
        else:
            stack_errors, stack_report = validate_final_stack(
                [
                    StackRoot("game", args.game_root.resolve()),
                    StackRoot("tech_res", args.tech_res_root.resolve()),
                    StackRoot("firefall", args.firefall_root.resolve()),
                    StackRoot("firefall_compat", args.firefall_compat_root.resolve()),
                    StackRoot("core_balance", args.core_balance_root.resolve()),
                ],
                root,
                hard_off_value,
            )
            errors.extend(stack_errors)

    if errors:
        print("VALIDATION FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Validation passed: {key_count} localization keys, metadata and script structure OK")
    for line in stack_report:
        print(f"- {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
