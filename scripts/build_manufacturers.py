from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path, source_records, simplify_reference


def load_label_map(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    payload = load_json(path)
    labels: dict[str, str] = {}

    if isinstance(payload, dict) and all(isinstance(value, str) for value in payload.values()):
        for key, value in payload.items():
            labels[str(key)] = value
        return labels

    for record in source_records(payload, ("labels", "Labels", "items", "Items", "entries", "Entries")):
        key = first_non_empty(record.get("UUID"), record.get("Reference"), record.get("reference"), record.get("Key"), record.get("Code"))
        value = first_non_empty(record.get("Name"), record.get("Text"), record.get("Value"), record.get("Description"), record.get("Label"))
        if key and value:
            labels[str(key)] = str(value)

    return labels


def load_manufacturer_records(path: Path) -> list[dict[str, Any]]:
    payload = load_json(path)
    return source_records(payload, ("manufacturers", "Manufacturers", "items", "Items", "entries", "Entries"))


def normalize_manufacturer(record: dict[str, Any], source_path: Path, source_root: Path, label_map: dict[str, str]) -> dict[str, Any] | None:
    should_skip, reason = is_noise_record(record, source_path.stem)
    if should_skip:
        return None

    manufacturer_uuid = first_non_empty(record.get("UUID"), record.get("Reference"), record.get("reference"), record.get("Code"))
    manufacturer_name = first_non_empty(record.get("Name"), record.get("name"), label_map.get(str(manufacturer_uuid or "")))
    manufacturer_code = first_non_empty(record.get("Code"), record.get("code"))
    description = first_non_empty(record.get("Description"), record.get("description"), label_map.get(str(manufacturer_uuid or "")))

    if not manufacturer_uuid and not manufacturer_name and not manufacturer_code:
        return None

    refined: dict[str, Any] = {
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }

    if manufacturer_uuid:
        refined["uuid"] = manufacturer_uuid
    if manufacturer_code:
        refined["code"] = manufacturer_code
    if manufacturer_name:
        refined["name"] = manufacturer_name
    if description:
        refined["description"] = description

    for key in ["Faction", "HomeFaction", "Group", "Parent", "ManufacturerType"]:
        if record.get(key) not in (None, "", [], {}):
            refined[key[0].lower() + key[1:]] = record.get(key)

    source_ref = simplify_reference(record.get("Reference"))
    if source_ref and source_ref not in refined["references"]:
        refined["references"].append(source_ref)
    if reason:
        refined["filteredReason"] = reason

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined manufacturer catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    manufacturer_path = source_dir / "manufacturers.json"
    label_map = load_label_map(source_dir / "labels.json")
    records = load_manufacturer_records(manufacturer_path)

    accepted: dict[str, dict[str, Any]] = {}
    fallback_count = 0
    for record in records:
        refined = normalize_manufacturer(record, manufacturer_path, source_dir, label_map)
        if refined is None:
            continue

        key = str(refined.get("uuid") or refined.get("code") or refined.get("name") or fallback_count)
        fallback_count += 1
        existing = accepted.get(key)
        if existing:
            for field in ["uuid", "code", "name", "description", "sourcePath"]:
                if field not in existing and field in refined:
                    existing[field] = refined[field]
            for source in refined.get("sources", []):
                if source not in existing.setdefault("sources", []):
                    existing["sources"].append(source)
            for reference in refined.get("references", []):
                if reference not in existing.setdefault("references", []):
                    existing["references"].append(reference)
        else:
            accepted[key] = refined

    output = sorted(accepted.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("code") or ""), str(item.get("uuid") or "")))
    dump_json(target_dir / "manufacturers" / "manufacturers.json", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())