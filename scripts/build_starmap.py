from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, load_json, source_records


def load_positions(path: Path) -> dict[str, dict[str, Any]]:
    payload = load_json(path)
    positions: dict[str, dict[str, Any]] = {}

    for record in source_records(payload, ("positions", "Positions", "items", "Items", "entries", "Entries")):
        pos_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"))
        if not pos_uuid:
            continue
        row: dict[str, Any] = {}
        for source_key, target_key in [
            ("X", "x"),
            ("Y", "y"),
            ("Z", "z"),
            ("Latitude", "latitude"),
            ("Longitude", "longitude"),
        ]:
            if record.get(source_key) not in (None, "", [], {}):
                row[target_key] = record.get(source_key)
        positions[str(pos_uuid)] = row

    return positions


def normalize_nodes(path: Path, positions: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    payload = load_json(path)
    nodes: list[dict[str, Any]] = []

    for record in source_records(payload, ("nodes", "Nodes", "items", "Items", "entries", "Entries", "locations", "Locations")):
        node_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"))
        node_name = first_non_empty(record.get("Name"), record.get("name"), record.get("DisplayName"))
        if not node_uuid and not node_name:
            continue

        node: dict[str, Any] = {}
        if node_uuid:
            node["uuid"] = node_uuid
        if node_name:
            node["name"] = node_name

        for source_key, target_key in [
            ("Type", "type"),
            ("ParentUUID", "parentUUID"),
            ("System", "system"),
            ("BodyType", "bodyType"),
        ]:
            if record.get(source_key) not in (None, "", [], {}):
                node[target_key] = record.get(source_key)

        if node_uuid and str(node_uuid) in positions:
            node["position"] = positions[str(node_uuid)]

        nodes.append(node)

    return sorted(nodes, key=lambda item: (str(item.get("name") or ""), str(item.get("uuid") or "")))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined starmap catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    positions = load_positions(source_dir / "starmap_positions.json")
    nodes = normalize_nodes(source_dir / "starmap.json", positions)
    dump_json(target_dir / "reference" / "starmap.json", nodes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())