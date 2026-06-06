from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"<=\s*(PLACEHOLDER|UNINITIALIZED)\s*=>", re.IGNORECASE)
NOISE_TOKENS = {"template", "test", "fake", "nodraw", "invisible", "dummy"}
FILTER_KEYS = [
    "uuid",
    "UUID",
    "reference",
    "Reference",
    "className",
    "ClassName",
    "itemName",
    "name",
    "Name",
    "type",
    "Type",
    "subType",
    "SubType",
    "classification",
    "Classification",
    "sourcePath",
    "sourceKind",
]
FILTER_CONTAINS_KEYS = ["contains", "Contains"]
FILTER_STARTS_WITH_KEYS = ["startsWith", "StartsWith"]


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def dump_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=True)
        handle.write("\n")


def is_placeholder(text: str | None) -> bool:
    return bool(text and PLACEHOLDER_RE.search(text))


def tokenized(value: str | None) -> set[str]:
    if not value:
        return set()
    return {token for token in re.split(r"[^a-z0-9]+", value.lower()) if token}


def is_noise_record(record: dict[str, Any], source_name: str) -> tuple[bool, str | None]:
    candidates = [
        source_name,
        str(record.get("name") or ""),
        str(record.get("Name") or ""),
        str(record.get("className") or ""),
        str(record.get("ClassName") or ""),
        str(record.get("itemName") or ""),
    ]

    if any(is_placeholder(candidate) for candidate in candidates):
        return True, "placeholder"

    for candidate in candidates:
        tokens = tokenized(candidate)
        if tokens & NOISE_TOKENS:
            return True, next(iter(tokens & NOISE_TOKENS))

    return False, None


def normalize_lookup_value(value: Any) -> str | None:
    if value in (None, "", [], {}):
        return None
    return str(value).strip().lower()


def filter_entry_values(entry: Any) -> set[str]:
    values: set[str] = set()
    if isinstance(entry, str):
        normalized = normalize_lookup_value(entry)
        if normalized:
            values.add(normalized)
        return values

    if isinstance(entry, dict):
        for key in FILTER_KEYS:
            normalized = normalize_lookup_value(entry.get(key))
            if normalized:
                values.add(normalized)
        return values

    normalized = normalize_lookup_value(entry)
    if normalized:
        values.add(normalized)
    return values


def filter_entry_patterns(entry: Any, keys: list[str]) -> set[str]:
    patterns: set[str] = set()
    if isinstance(entry, str):
        normalized = normalize_lookup_value(entry)
        if normalized:
            patterns.add(normalized)
        return patterns

    if isinstance(entry, dict):
        for key in keys:
            value = entry.get(key)
            if isinstance(value, list):
                for item in value:
                    normalized = normalize_lookup_value(item)
                    if normalized:
                        patterns.add(normalized)
            else:
                normalized = normalize_lookup_value(value)
                if normalized:
                    patterns.add(normalized)
        return patterns

    normalized = normalize_lookup_value(entry)
    if normalized:
        patterns.add(normalized)
    return patterns


def load_filter_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = load_json(path)
    if isinstance(payload, list):
        return [entry for entry in payload if isinstance(entry, (str, dict))]
    if isinstance(payload, dict):
        entries = payload.get("entries")
        if isinstance(entries, list):
            return [entry for entry in entries if isinstance(entry, (str, dict))]
    return []


def build_item_match_index(record: dict[str, Any], refined: dict[str, Any], source_path: Path, source_kind: str) -> set[str]:
    values: set[str] = set()
    for candidate in [
        source_path.stem,
        source_kind,
        str(source_path),
    ]:
        normalized = normalize_lookup_value(candidate)
        if normalized:
            values.add(normalized)

    for candidate in [
        record.get("UUID"),
        record.get("uuid"),
        record.get("reference"),
        record.get("Reference"),
        record.get("className"),
        record.get("ClassName"),
        record.get("itemName"),
        record.get("name"),
        record.get("Name"),
        record.get("type"),
        record.get("Type"),
        record.get("subType"),
        record.get("SubType"),
        refined.get("uuid"),
        refined.get("name"),
        refined.get("className"),
        refined.get("itemName"),
        refined.get("type"),
        refined.get("subType"),
        refined.get("classification"),
    ]:
        normalized = normalize_lookup_value(candidate)
        if normalized:
            values.add(normalized)

    return values


def matches_filter_entry(match_index: set[str], entry: Any) -> bool:
    if bool(match_index & filter_entry_values(entry)):
        return True

    if isinstance(entry, dict):
        contains_patterns = filter_entry_patterns(entry, FILTER_CONTAINS_KEYS)
        if contains_patterns and any(
            pattern in candidate for pattern in contains_patterns for candidate in match_index
        ):
            return True

        starts_patterns = filter_entry_patterns(entry, FILTER_STARTS_WITH_KEYS)
        if starts_patterns and any(
            candidate.startswith(pattern) for pattern in starts_patterns for candidate in match_index
        ):
            return True

    return False


def load_filter_bundle(filter_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    whitelist = load_filter_file(filter_dir / "item_whitelist.json")
    blacklist = load_filter_file(filter_dir / "item_blacklist.json")
    return whitelist, blacklist


def summarize_item(refined: dict[str, Any], reason: str, category: str) -> dict[str, Any]:
    summary = {
        "uuid": refined.get("uuid"),
        "name": refined.get("name"),
        "className": refined.get("className"),
        "itemName": refined.get("itemName"),
        "type": refined.get("type"),
        "subType": refined.get("subType"),
        "classification": refined.get("classification"),
        "sourcePath": refined.get("sourcePath"),
        "sourceKind": refined.get("sourceKind"),
        "reason": reason,
        "category": category,
    }
    return {key: value for key, value in summary.items() if value not in (None, "", [], {})}


def dump_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "uuid",
        "name",
        "className",
        "itemName",
        "type",
        "subType",
        "classification",
        "sourcePath",
        "sourceKind",
        "reason",
        "category",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def first_non_empty(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def normalize_manufacturer(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None

    manufacturer_uuid = first_non_empty(value.get("UUID"), value.get("uuid"), value.get("Reference"))
    manufacturer_name = first_non_empty(value.get("Name"), value.get("name"))
    manufacturer_code = first_non_empty(value.get("Code"), value.get("code"))

    if not any([manufacturer_uuid, manufacturer_name, manufacturer_code]):
        return None

    result: dict[str, Any] = {}
    if manufacturer_uuid:
        result["uuid"] = manufacturer_uuid
    if manufacturer_code:
        result["code"] = manufacturer_code
    if manufacturer_name:
        result["name"] = manufacturer_name
    return result


def normalize_tags(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [token for token in re.split(r"[\s,]+", value) if token]
    if isinstance(value, list):
        normalized: list[str] = []
        for entry in value:
            if isinstance(entry, str):
                normalized.append(entry)
            elif isinstance(entry, dict):
                tag_value = first_non_empty(entry.get("Name"), entry.get("name"), entry.get("value"), entry.get("UUID"), entry.get("uuid"))
                if tag_value is not None:
                    normalized.append(str(tag_value))
            else:
                normalized.append(str(entry))
        return normalized
    return [str(value)]


def simplify_ports(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []

    ports: list[dict[str, Any]] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        port: dict[str, Any] = {}
        for source_key, target_key in [
            ("PortName", "name"),
            ("DisplayName", "displayName"),
            ("Size", "size"),
            ("MinSize", "minSize"),
            ("MaxSize", "maxSize"),
            ("Position", "position"),
            ("Uneditable", "uneditable"),
        ]:
            if entry.get(source_key) is not None:
                port[target_key] = entry.get(source_key)
        if port:
            ports.append(port)
    return ports


def simplify_inventory(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None

    simplified: dict[str, Any] = {}
    if isinstance(value.get("Volume"), dict):
        volume = value["Volume"]
        simplified["volume"] = {
            key: volume[key]
            for key in ["SCU", "SCUConverted", "Unit"]
            if volume.get(key) is not None
        }
    for key in ["Width", "Height", "Length", "Mass"]:
        if value.get(key) is not None:
            simplified[key.lower()] = value[key]
    return simplified or None


def merge_sources(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    for key in ["name", "className", "itemName", "type", "subType", "size", "grade", "classification", "description", "descriptionText", "manufacturer", "tags", "ports", "inventory", "kind", "subkind"]:
        if key not in existing or existing[key] in (None, "", [], {}):
            if key in incoming and incoming[key] not in (None, "", [], {}):
                existing[key] = incoming[key]

    existing_sources = existing.setdefault("sources", [])
    for source in incoming.get("sources", []):
        if source not in existing_sources:
            existing_sources.append(source)

    existing_references = existing.setdefault("references", [])
    for reference in incoming.get("references", []):
        if reference not in existing_references:
            existing_references.append(reference)

    return existing


def build_item_record(record: dict[str, Any], source_kind: str, source_path: Path, source_root: Path) -> dict[str, Any] | None:
    source_name = source_path.stem
    should_skip, reason = is_noise_record(record, source_name)
    if should_skip:
        return None

    std_item = record.get("stdItem") if isinstance(record.get("stdItem"), dict) else None
    raw_entity = record.get("Raw", {}).get("Entity") if isinstance(record.get("Raw"), dict) else None

    uuid = first_non_empty(
        record.get("UUID"),
        record.get("uuid"),
        record.get("reference"),
        record.get("Reference"),
        record.get("__ref"),
        std_item.get("UUID") if std_item else None,
        raw_entity.get("__ref") if isinstance(raw_entity, dict) else None,
    )
    if not uuid:
        return None

    name = first_non_empty(
        record.get("Name"),
        record.get("name"),
        record.get("DisplayName"),
        std_item.get("Name") if std_item else None,
        raw_entity.get("Components", {}).get("SAttachableComponentParams", {}).get("AttachDef", {}).get("Localization", {}).get("Name") if isinstance(raw_entity, dict) else None,
    )

    description = first_non_empty(
        record.get("Description"),
        record.get("description"),
        record.get("DescriptionText"),
        std_item.get("DescriptionText") if std_item else None,
        raw_entity.get("Components", {}).get("SAttachableComponentParams", {}).get("AttachDef", {}).get("Localization", {}).get("Description") if isinstance(raw_entity, dict) else None,
    )

    manufacturer = normalize_manufacturer(
        first_non_empty(
            record.get("Manufacturer"),
            std_item.get("Manufacturer") if std_item else None,
            raw_entity.get("Components", {}).get("SAttachableComponentParams", {}).get("AttachDef", {}).get("Manufacturer") if isinstance(raw_entity, dict) else None,
        )
    )

    item_type = first_non_empty(record.get("type"), record.get("Type"), std_item.get("Type") if std_item else None)
    sub_type = first_non_empty(record.get("subType"), record.get("SubType"), std_item.get("SubType") if std_item else None)
    classification = first_non_empty(record.get("classification"), record.get("Classification"), std_item.get("Type") if std_item else None)

    ports = simplify_ports(std_item.get("Ports")) if std_item else []
    inventory = simplify_inventory(std_item.get("InventoryOccupancy") if std_item else None)
    tags = normalize_tags(first_non_empty(record.get("tags"), record.get("Tags"), std_item.get("Tags") if std_item else None))

    relative_path = str(source_path.relative_to(source_root))
    refined: dict[str, Any] = {
        "uuid": uuid,
        "name": name,
        "sourceKind": source_kind,
        "sourcePath": relative_path,
        "sources": [relative_path],
        "references": [],
    }

    if item_type:
        refined["type"] = item_type
    if sub_type:
        refined["subType"] = sub_type
    if classification:
        refined["classification"] = classification
    if description:
        refined["description"] = description
    if manufacturer:
        refined["manufacturer"] = manufacturer
        if manufacturer.get("uuid"):
            refined["references"].append({"kind": "manufacturer", "uuid": manufacturer["uuid"]})
    if tags:
        refined["tags"] = tags
    if ports:
        refined["ports"] = ports
    if inventory:
        refined["inventory"] = inventory

    class_name = first_non_empty(record.get("className"), record.get("ClassName"), std_item.get("ClassName") if std_item else None)
    if class_name:
        refined["className"] = class_name
    if record.get("itemName"):
        refined["itemName"] = record.get("itemName")
    if record.get("size") is not None:
        refined["size"] = record.get("size")
    elif std_item and std_item.get("Size") is not None:
        refined["size"] = std_item.get("Size")
    if record.get("grade") is not None:
        refined["grade"] = record.get("grade")
    elif std_item and std_item.get("Grade") is not None:
        refined["grade"] = std_item.get("Grade")

    if reason:
        refined["filteredReason"] = reason

    return refined


def relative_source_path(path: Path, source_root: Path) -> str:
    try:
        return str(path.relative_to(source_root))
    except ValueError:
        return str(path)


def slugify_classification(value: str | None) -> str:
    if not value:
        return "unclassified"
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "unclassified"


def collect_seed_sources(source_root: Path, include_items_json: bool = False) -> list[tuple[str, Path]]:
    sources: list[tuple[str, Path]] = []

    root_files = ["fps-items.json", "ship-items.json"]
    if include_items_json:
        root_files.append("items.json")

    for filename in root_files:
        path = source_root / filename
        if path.exists():
            sources.append((filename, path))

    return sources


def collect_enrichment_sources(enrichment_root: Path) -> list[tuple[str, Path]]:
    sources: list[tuple[str, Path]] = []

    if enrichment_root.exists():
        for path in sorted(enrichment_root.glob("*.json")):
            sources.append(("items-file", path))

    return sources


def iter_records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [record for record in payload if isinstance(record, dict)]
    if isinstance(payload, dict):
        if isinstance(payload.get("Item"), dict):
            return [payload["Item"]]
        if isinstance(payload.get("Items"), list):
            return [record for record in payload["Items"] if isinstance(record, dict)]
        if any(key in payload for key in ["Raw", "UUID", "uuid", "className", "ClassName", "stdItem"]):
            return [payload]
        candidates = payload.get("items") or payload.get("Items") or payload.get("entities") or payload.get("Entities") or []
        if isinstance(candidates, list):
            return [record for record in candidates if isinstance(record, dict)]
    return []


def sync_item_data_from_seed(source_items_dir: Path, enrichment_dir: Path, accepted: dict[str, dict[str, Any]]) -> dict[str, int]:
    accepted_uuids = {normalize_lookup_value(uuid) for uuid in accepted.keys() if normalize_lookup_value(uuid)}
    accepted_class = {
        normalize_lookup_value(record.get("className"))
        for record in accepted.values()
        if normalize_lookup_value(record.get("className"))
    }
    accepted_item_names = {
        normalize_lookup_value(record.get("itemName"))
        for record in accepted.values()
        if normalize_lookup_value(record.get("itemName"))
    }

    enrichment_dir.mkdir(parents=True, exist_ok=True)

    removed = 0
    for existing in enrichment_dir.glob("*.json"):
        existing.unlink()
        removed += 1

    if not source_items_dir.exists():
        return {
            "sourceFiles": 0,
            "matchedFiles": 0,
            "copiedFiles": 0,
            "removedFiles": removed,
        }

    source_files = sorted(source_items_dir.glob("*.json"))
    copied = 0
    matched = 0

    for path in source_files:
        payload = load_json(path)
        records = iter_records(payload)
        should_copy = False
        for record in records:
            std_item = record.get("stdItem") if isinstance(record.get("stdItem"), dict) else None
            raw_entity = record.get("Raw", {}).get("Entity") if isinstance(record.get("Raw"), dict) else None
            record_uuid = normalize_lookup_value(
                first_non_empty(
                    record.get("UUID"),
                    record.get("uuid"),
                    record.get("reference"),
                    record.get("Reference"),
                    record.get("__ref"),
                    std_item.get("UUID") if std_item else None,
                    raw_entity.get("__ref") if isinstance(raw_entity, dict) else None,
                )
            )
            record_class = normalize_lookup_value(
                first_non_empty(
                    record.get("className"),
                    record.get("ClassName"),
                    std_item.get("ClassName") if std_item else None,
                )
            )
            record_item_name = normalize_lookup_value(
                first_non_empty(
                    record.get("itemName"),
                    record.get("ItemName"),
                    record.get("name"),
                    record.get("Name"),
                    std_item.get("Name") if std_item else None,
                )
            )

            if (
                (record_uuid and record_uuid in accepted_uuids)
                or (record_class and record_class in accepted_class)
                or (record_item_name and record_item_name in accepted_item_names)
            ):
                should_copy = True
                break

        if should_copy:
            matched += 1
            destination = enrichment_dir / path.name
            shutil.copy2(path, destination)
            copied += 1

    return {
        "sourceFiles": len(source_files),
        "matchedFiles": matched,
        "copiedFiles": copied,
        "removedFiles": removed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined QD-Data item catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--enrichment-dir", type=Path, default=None, help="Path to QD-Data/item-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    parser.add_argument(
        "--include-items-json",
        action="store_true",
        help="Include aggregate scunpacked-data/items.json as an input source.",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    enrichment_dir = args.enrichment_dir or project_root / "item-data"
    target_dir = args.target_dir or project_root / "data"

    if not source_dir.exists():
        raise SystemExit(f"Source directory not found: {source_dir}")
    if not enrichment_dir.exists():
        raise SystemExit(f"Enrichment directory not found: {enrichment_dir}")

    seed_entries = collect_seed_sources(source_dir, include_items_json=args.include_items_json)
    if not seed_entries:
        raise SystemExit("No seed source files found")

    reference_dir = target_dir / "reference"
    filter_dir = reference_dir / "filter"
    whitelist_entries, blacklist_entries = load_filter_bundle(filter_dir)
    whitelist_active = bool(whitelist_entries)

    accepted: dict[str, dict[str, Any]] = {}
    accepted_enriched: dict[str, bool] = {}
    accepted_class_to_uuid: dict[str, str] = {}
    accepted_item_name_to_uuid: dict[str, str] = {}
    filter_log: list[dict[str, Any]] = []
    blacklisted_items: list[dict[str, Any]] = []
    unfiltered_items: list[dict[str, Any]] = []
    whitelisted_items: list[dict[str, Any]] = []
    source_counts = Counter()
    stage_counts = Counter()
    rejection_counts = Counter()
    filter_counts = Counter()
    scanned_records = 0
    merged_enrichment_records = 0

    for source_kind, source_path in seed_entries:
        payload = load_json(source_path)
        records = iter_records(payload)

        for record in records:
            if not isinstance(record, dict):
                continue
            scanned_records += 1
            stage_counts["seedScannedRecords"] += 1
            source_counts[source_kind] += 1
            refined = build_item_record(record, source_kind, source_path, source_dir)
            if refined is None:
                _, reason = is_noise_record(record, source_path.stem)
                rejection_counts[reason or "unclassified"] += 1
                continue

            match_index = build_item_match_index(record, refined, source_path, source_kind)
            blacklist_hit = next((entry for entry in blacklist_entries if matches_filter_entry(match_index, entry)), None)
            if blacklist_hit is not None:
                filter_counts["blacklisted"] += 1
                summary = summarize_item(refined, "blacklisted", "excluded")
                filter_log.append(summary)
                blacklisted_items.append(summary)
                continue

            whitelist_hit = next((entry for entry in whitelist_entries if matches_filter_entry(match_index, entry)), None) if whitelist_active else None
            if whitelist_active and whitelist_hit is None:
                filter_counts["unlisted"] += 1
                summary = summarize_item(refined, "not on whitelist", "excluded")
                filter_log.append(summary)
                unfiltered_items.append(summary)
                continue

            if whitelist_hit is not None:
                filter_counts["whitelisted"] += 1
                whitelisted_items.append(summarize_item(refined, "whitelisted", "included"))
            else:
                filter_counts["allowedByDefault"] += 1

            existing = accepted.get(refined["uuid"])
            if existing:
                accepted[refined["uuid"]] = merge_sources(existing, refined)
            else:
                accepted[refined["uuid"]] = refined
            accepted_enriched[refined["uuid"]] = False

    for uuid, record in accepted.items():
        class_name = normalize_lookup_value(record.get("className"))
        item_name = normalize_lookup_value(record.get("itemName"))
        if class_name:
            if class_name in accepted_class_to_uuid and accepted_class_to_uuid[class_name] != uuid:
                accepted_class_to_uuid[class_name] = ""
            else:
                accepted_class_to_uuid[class_name] = uuid
        if item_name:
            if item_name in accepted_item_name_to_uuid and accepted_item_name_to_uuid[item_name] != uuid:
                accepted_item_name_to_uuid[item_name] = ""
            else:
                accepted_item_name_to_uuid[item_name] = uuid

    source_items_dir = source_dir / "items"
    sync_counts = sync_item_data_from_seed(source_items_dir, enrichment_dir, accepted)
    enrichment_entries = collect_enrichment_sources(enrichment_dir)
    if not enrichment_entries:
        raise SystemExit("No enrichment source files found after seed-driven copy into item-data")

    for source_kind, source_path in enrichment_entries:
        payload = load_json(source_path)
        records = iter_records(payload)

        for record in records:
            if not isinstance(record, dict):
                continue
            scanned_records += 1
            stage_counts["enrichmentScannedRecords"] += 1
            source_counts[source_kind] += 1
            refined = build_item_record(record, source_kind, source_path, enrichment_dir)
            if refined is None:
                _, reason = is_noise_record(record, source_path.stem)
                rejection_counts[reason or "unclassified"] += 1
                continue

            target_uuid = refined.get("uuid") if isinstance(refined.get("uuid"), str) else None
            if not target_uuid or target_uuid not in accepted:
                class_name = normalize_lookup_value(refined.get("className"))
                item_name = normalize_lookup_value(refined.get("itemName"))
                if class_name:
                    target_uuid = accepted_class_to_uuid.get(class_name) or target_uuid
                if (not target_uuid or target_uuid not in accepted) and item_name:
                    target_uuid = accepted_item_name_to_uuid.get(item_name) or target_uuid

            if not target_uuid or target_uuid not in accepted:
                continue

            accepted[target_uuid] = merge_sources(accepted[target_uuid], refined)
            if not accepted_enriched.get(target_uuid, False):
                accepted_enriched[target_uuid] = True
                merged_enrichment_records += 1

    items = sorted(accepted.values(), key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item["uuid"])))
    filter_log = sorted(filter_log, key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item.get("uuid") or ""), str(item.get("sourcePath") or "")))
    blacklisted_items = sorted(blacklisted_items, key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item.get("uuid") or ""), str(item.get("sourcePath") or "")))
    unfiltered_items = sorted(unfiltered_items, key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item.get("uuid") or ""), str(item.get("sourcePath") or "")))
    whitelisted_items = sorted(whitelisted_items, key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item.get("uuid") or ""), str(item.get("sourcePath") or "")))
    missing_enrichment_items = sorted(
        [
            summarize_item(accepted[uuid], "missing enrichment", "audit")
            for uuid, enriched in accepted_enriched.items()
            if not enriched
        ],
        key=lambda item: (str(item.get("classification") or ""), str(item.get("name") or ""), str(item.get("uuid") or ""), str(item.get("sourcePath") or "")),
    )

    target_items_dir = target_dir / "items"
    target_items_index_path = target_items_dir / "items-index.json"
    legacy_items_path = target_dir / "items.json"
    filter_log_path = filter_dir / "item_filter_log.json"
    blacklisted_csv_path = filter_dir / "blacklisted.csv"
    unfiltered_csv_path = filter_dir / "unfiltered.csv"
    whitelisted_csv_path = filter_dir / "whitelisted.csv"
    missing_enrichment_csv_path = filter_dir / "missing_enrichment.csv"

    if legacy_items_path.exists() and legacy_items_path.is_file():
        legacy_items_path.unlink()
    target_items_dir.mkdir(parents=True, exist_ok=True)

    grouped_items: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        classification = str(item.get("classification") or "unclassified")
        grouped_items.setdefault(classification, []).append(item)

    groups: list[dict[str, Any]] = []
    used_filenames: set[str] = set()
    for classification in sorted(grouped_items.keys(), key=lambda value: value.lower()):
        group_records = grouped_items[classification]
        slug_base = slugify_classification(classification)
        filename = f"{slug_base}.json"
        suffix = 2
        while filename in used_filenames:
            filename = f"{slug_base}_{suffix}.json"
            suffix += 1
        used_filenames.add(filename)

        dump_json(target_items_dir / filename, group_records)
        groups.append(
            {
                "classification": classification,
                "records": len(group_records),
                "path": f"data/items/{filename}",
                "items": [
                    {
                        "uuid": record.get("uuid"),
                        "name": record.get("name"),
                        "classification": record.get("classification") or "unclassified",
                    }
                    for record in group_records
                ],
            }
        )

    dump_json(
        target_items_index_path,
        {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "totalItems": len(items),
            "totalClassifications": len(groups),
            "groups": groups,
        },
    )

    dump_csv(blacklisted_csv_path, blacklisted_items)
    dump_csv(unfiltered_csv_path, unfiltered_items)
    dump_csv(whitelisted_csv_path, whitelisted_items)
    dump_csv(missing_enrichment_csv_path, missing_enrichment_items)
    dump_json(filter_log_path, {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "whitelistActive": whitelist_active,
        "whitelistPath": "data/reference/filter/item_whitelist.json",
        "blacklistPath": "data/reference/filter/item_blacklist.json",
        "itemsIndexPath": "data/items/items-index.json",
        "counts": {
            "scannedRecords": scanned_records,
            "seedScannedRecords": stage_counts["seedScannedRecords"],
            "enrichmentScannedRecords": stage_counts["enrichmentScannedRecords"],
            "acceptedRecords": len(items),
            "filteredRecords": len(filter_log),
            "enrichedRecords": merged_enrichment_records,
            "missingEnrichmentRecords": len(missing_enrichment_items),
            "itemDataSourceFiles": sync_counts["sourceFiles"],
            "itemDataMatchedFiles": sync_counts["matchedFiles"],
            "itemDataCopiedFiles": sync_counts["copiedFiles"],
            "itemDataRemovedFiles": sync_counts["removedFiles"],
            "filterReasons": dict(sorted(filter_counts.items())),
            "rejectedNoiseRecords": sum(rejection_counts.values()),
            "noiseReasons": dict(sorted(rejection_counts.items())),
        },
        "items": filter_log,
    })

    return 0


if __name__ == "__main__":
    raise SystemExit(main())