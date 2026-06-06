from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path, source_records, simplify_reference


def load_commodity_records(source_dir: Path) -> list[tuple[str, Path, dict[str, Any]]]:
    source_files: list[tuple[str, Path]] = []
    for path in [source_dir / "resources" / "commodities.json", source_dir / "trade_locations.json"]:
        if path.exists():
            source_files.append((path.stem, path))

    records: list[tuple[str, Path, dict[str, Any]]] = []
    for source_kind, path in source_files:
        payload = load_json(path)
        for record in source_records(payload, ("commodities", "Commodities", "items", "Items", "entries", "Entries", "locations", "Locations")):
            records.append((source_kind, path, record))
    return records


def simplify_containers(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    simplified: list[dict[str, Any]] = []
    for entry in value:
        if isinstance(entry, dict):
            container: dict[str, Any] = {}
            for source_key, target_key in [("UUID", "uuid"), ("Name", "name"), ("Size", "size")]:
                if entry.get(source_key) not in (None, "", [], {}):
                    container[target_key] = entry.get(source_key)
            if container:
                simplified.append(container)
        else:
            simplified.append({"name": str(entry)})
    return simplified


def normalize_commodity(record: dict[str, Any], source_kind: str, source_path: Path, source_root: Path) -> dict[str, Any] | None:
    should_skip, reason = is_noise_record(record, source_path.stem)
    if should_skip:
        return None

    commodity_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"))
    commodity_key = first_non_empty(record.get("Key"), record.get("key"))
    commodity_name = first_non_empty(record.get("Name"), record.get("name"), record.get("DisplayName"))

    if not commodity_uuid and not commodity_key and not commodity_name:
        return None

    refined: dict[str, Any] = {
        "sourceKind": source_kind,
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }
    if commodity_uuid:
        refined["uuid"] = commodity_uuid
    if commodity_key:
        refined["key"] = commodity_key
    if commodity_name:
        refined["name"] = commodity_name

    for source_key, target_key in [
        ("Description", "description"),
        ("DescriptionText", "descriptionText"),
        ("RefinedVersionUUID", "refinedVersionUUID"),
        ("RefinedVersionName", "refinedVersionName"),
        ("DensityGPerCc", "densityGPerCc"),
        ("Instability", "instability"),
        ("Resistance", "resistance"),
        ("Tier", "tier"),
        ("CommodityGroups", "commodityGroups"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            refined[target_key] = record.get(source_key)

    if isinstance(record.get("CargoContainers"), list):
        refined["cargoContainers"] = simplify_containers(record.get("CargoContainers"))

    if isinstance(record.get("QualityDistributionUUID"), str):
        refined["qualityDistributionUUID"] = record.get("QualityDistributionUUID")
    if isinstance(record.get("QualityLocationOverrideUUID"), str):
        refined["qualityLocationOverrideUUID"] = record.get("QualityLocationOverrideUUID")

    source_ref = simplify_reference(record.get("UUID") or record.get("Reference"))
    if source_ref:
        refined["references"].append(source_ref)
    if reason:
        refined["filteredReason"] = reason

    return refined


def normalize_trade_location(record: dict[str, Any], source_kind: str, source_path: Path, source_root: Path) -> dict[str, Any] | None:
    location_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"))
    location_name = first_non_empty(record.get("Name"), record.get("name"), record.get("LocationName"))
    if not location_uuid and not location_name:
        return None

    refined: dict[str, Any] = {
        "sourceKind": source_kind,
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }
    if location_uuid:
        refined["uuid"] = location_uuid
    if location_name:
        refined["name"] = location_name

    for source_key, target_key in [
        ("Type", "type"),
        ("Category", "category"),
        ("Faction", "faction"),
        ("System", "system"),
        ("Planet", "planet"),
        ("Orbit", "orbit"),
        ("Notes", "notes"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            refined[target_key] = record.get(source_key)

    commodities = record.get("Commodities") or record.get("commodities")
    if isinstance(commodities, list):
        simplified_commodities: list[dict[str, Any]] = []
        for entry in commodities:
            if isinstance(entry, dict):
                simplified = {}
                for source_key, target_key in [("UUID", "uuid"), ("Reference", "reference"), ("Name", "name"), ("BuyPrice", "buyPrice"), ("SellPrice", "sellPrice"), ("Stock", "stock"), ("RefreshMinutes", "refreshMinutes")]:
                    if entry.get(source_key) not in (None, "", [], {}):
                        simplified[target_key] = entry.get(source_key)
                if simplified:
                    simplified_commodities.append(simplified)
            else:
                simplified_commodities.append({"name": str(entry)})
        refined["commodities"] = simplified_commodities

    source_ref = simplify_reference(record.get("UUID") or record.get("Reference"))
    if source_ref:
        refined["references"].append(source_ref)

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined commodity and trade location catalogs")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    commodities: dict[str, dict[str, Any]] = {}
    trade_locations: dict[str, dict[str, Any]] = {}

    for source_kind, source_path, record in load_commodity_records(source_dir):
        normalized = normalize_commodity(record, source_kind, source_path, source_dir)
        if normalized is not None:
            key = str(normalized.get("uuid") or normalized.get("key") or normalized.get("name"))
            commodities[key] = normalized
            continue

        normalized_location = normalize_trade_location(record, source_kind, source_path, source_dir)
        if normalized_location is not None:
            key = str(normalized_location.get("uuid") or normalized_location.get("name"))
            trade_locations[key] = normalized_location

    dump_json(target_dir / "commodities" / "commodities.json", sorted(commodities.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("key") or ""), str(item.get("uuid") or ""))))
    dump_json(target_dir / "commodities" / "trade_locations.json", sorted(trade_locations.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("uuid") or ""))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())