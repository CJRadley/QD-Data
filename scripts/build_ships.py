from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path, source_records, simplify_reference


def load_ship_records(source_dir: Path) -> list[tuple[str, Path, dict[str, Any]]]:
    source_files: list[tuple[str, Path]] = []
    for filename in ["ships.json", "ship-items.json"]:
        path = source_dir / filename
        if path.exists():
            source_files.append((filename, path))

    ships_dir = source_dir / "ships"
    if ships_dir.exists():
        for path in sorted(ships_dir.glob("*.json")):
            source_files.append(("ships-file", path))

    records: list[tuple[str, Path, dict[str, Any]]] = []
    for source_kind, path in source_files:
        payload = load_json(path)
        for record in source_records(payload, ("ships", "Ships", "items", "Items", "entries", "Entries")):
            records.append((source_kind, path, record))
    return records


def simplify_sequence(value: Any) -> list[Any]:
    if not isinstance(value, list):
        return []

    simplified: list[Any] = []
    for entry in value:
        if isinstance(entry, dict):
            reference = simplify_reference(entry)
            simplified.append(reference or entry)
        else:
            simplified.append(entry)
    return simplified


def normalize_ship(record: dict[str, Any], source_kind: str, source_path: Path, source_root: Path) -> dict[str, Any] | None:
    should_skip, reason = is_noise_record(record, source_path.stem)
    if should_skip:
        return None

    ship_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"), record.get("ClassName"))
    ship_name = first_non_empty(record.get("Name"), record.get("name"), record.get("DisplayName"))

    if not ship_uuid and not ship_name:
        return None

    refined: dict[str, Any] = {
        "sourceKind": source_kind,
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }

    if ship_uuid:
        refined["uuid"] = ship_uuid
    if ship_name:
        refined["name"] = ship_name

    for source_key, target_key in [
        ("ClassName", "className"),
        ("className", "className"),
        ("Description", "description"),
        ("description", "description"),
        ("Career", "career"),
        ("Role", "role"),
        ("Manufacturer", "manufacturer"),
        ("Size", "size"),
        ("Crew", "crew"),
        ("MaxCrew", "maxCrew"),
        ("ShipType", "shipType"),
        ("Subtype", "subtype"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            refined[target_key] = record.get(source_key)

    if isinstance(record.get("Manufacturer"), dict):
        manufacturer_ref = simplify_reference(record.get("Manufacturer"))
        if manufacturer_ref:
            refined["manufacturer"] = manufacturer_ref
            refined["references"].append({"kind": "manufacturer", **manufacturer_ref})

    for key in ["Parts", "Seating", "Hardpoints", "Tags", "Inventory", "Mounts"]:
        if record.get(key) not in (None, "", [], {}):
            refined[key[0].lower() + key[1:]] = simplify_sequence(record.get(key))

    if reason:
        refined["filteredReason"] = reason

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined ship catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    accepted: dict[str, dict[str, Any]] = {}
    for source_kind, source_path, record in load_ship_records(source_dir):
        refined = normalize_ship(record, source_kind, source_path, source_dir)
        if refined is None:
            continue

        key = str(refined.get("uuid") or refined.get("name"))
        existing = accepted.get(key)
        if existing:
            for field in ["uuid", "name", "className", "description", "career", "role", "manufacturer", "size", "crew", "maxCrew", "shipType", "subtype"]:
                if field not in existing and field in refined:
                    existing[field] = refined[field]
            for source in refined.get("sources", []):
                if source not in existing.setdefault("sources", []):
                    existing["sources"].append(source)
            for reference in refined.get("references", []):
                if reference not in existing.setdefault("references", []):
                    existing["references"].append(reference)
            for field in ["parts", "seating", "hardpoints", "tags", "inventory", "mounts"]:
                if field in refined and field not in existing:
                    existing[field] = refined[field]
        else:
            accepted[key] = refined

    output = sorted(accepted.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("className") or ""), str(item.get("uuid") or "")))
    dump_json(target_dir / "ships" / "ships.json", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())