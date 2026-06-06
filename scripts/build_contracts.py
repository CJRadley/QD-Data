from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path


def normalize_contract(record: dict[str, Any], source_path: Path, source_root: Path) -> dict[str, Any] | None:
    should_skip, _ = is_noise_record(record, source_path.stem)
    if should_skip:
        return None

    mission_type = record.get("MissionType") if isinstance(record.get("MissionType"), dict) else None
    contract_uuid = first_non_empty(
        mission_type.get("UUID") if mission_type else None,
        record.get("UUID"),
        record.get("MissionUUID"),
        source_path.stem,
    )
    contract_name = first_non_empty(
        mission_type.get("Name") if mission_type else None,
        record.get("Name"),
        record.get("DisplayName"),
        source_path.stem,
    )

    if not contract_uuid and not contract_name:
        return None

    refined: dict[str, Any] = {
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }
    if contract_uuid:
        refined["uuid"] = contract_uuid
    if contract_name:
        refined["name"] = contract_name

    for source_key, target_key in [
        ("Kind", "kind"),
        ("Difficulty", "difficulty"),
        ("ReputationGained", "reputationGained"),
        ("Category", "category"),
        ("Description", "description"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            refined[target_key] = record.get(source_key)

    if mission_type:
        for source_key, target_key in [("Type", "missionType"), ("ClassName", "className")]:
            if mission_type.get(source_key) not in (None, "", [], {}):
                refined[target_key] = mission_type.get(source_key)

    blueprints = record.get("Blueprints") if isinstance(record.get("Blueprints"), list) else []
    loot_refs: list[dict[str, Any]] = []
    for entry in blueprints:
        if not isinstance(entry, dict):
            continue
        item_uuid = first_non_empty(entry.get("ItemUUID"), entry.get("UUID"))
        blueprint_uuid = first_non_empty(entry.get("BlueprintUUID"), entry.get("UUID"))
        if item_uuid:
            loot_refs.append({"kind": "item", "uuid": item_uuid})
        if blueprint_uuid:
            loot_refs.append({"kind": "blueprint", "uuid": blueprint_uuid})

    if loot_refs:
        deduped: list[dict[str, Any]] = []
        for entry in loot_refs:
            if entry not in deduped:
                deduped.append(entry)
        refined["loot"] = deduped
        refined["references"].extend(deduped)

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined contract-derived loot sources")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    contracts_dir = source_dir / "contracts"
    accepted: dict[str, dict[str, Any]] = {}
    for path in sorted(contracts_dir.glob("*.json")):
        payload = load_json(path)
        if not isinstance(payload, dict):
            continue
        refined = normalize_contract(payload, path, source_dir)
        if refined is None:
            continue
        key = str(refined.get("uuid") or refined.get("name") or path.stem)
        accepted[key] = refined

    output = sorted(accepted.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("uuid") or "")))
    dump_json(target_dir / "loot" / "loot_sources.json", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())