from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path


def simplify_affinity(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []

    simplified: list[dict[str, Any]] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        row: dict[str, Any] = {}
        for source_key, target_key in [("UUID", "uuid"), ("Name", "name"), ("Threshold", "threshold"), ("Value", "value")]:
            if entry.get(source_key) not in (None, "", [], {}):
                row[target_key] = entry.get(source_key)
        if row:
            simplified.append(row)
    return simplified


def normalize_faction(record: dict[str, Any], source_path: Path, source_root: Path) -> dict[str, Any] | None:
    should_skip, _ = is_noise_record(record, source_path.stem)
    if should_skip:
        return None

    faction_uuid = first_non_empty(record.get("UUID"), record.get("Reference"), source_path.stem)
    faction_name = first_non_empty(record.get("Name"), record.get("name"), source_path.stem)
    if not faction_uuid and not faction_name:
        return None

    refined: dict[str, Any] = {
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }
    if faction_uuid:
        refined["uuid"] = faction_uuid
    if faction_name:
        refined["name"] = faction_name

    for source_key, target_key in [
        ("Description", "description"),
        ("FactionType", "factionType"),
        ("IsLawful", "isLawful"),
        ("DisplayColor", "colorHex"),
        ("Color", "colorHex"),
        ("Group", "group"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            refined[target_key] = record.get(source_key)

    reputation = record.get("Reputation") if isinstance(record.get("Reputation"), dict) else None
    if reputation:
        tiers = simplify_affinity(reputation.get("Affinities") or reputation.get("Tiers"))
        if tiers:
            refined["affinities"] = tiers

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined faction catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    factions_dir = source_dir / "factions"
    accepted: dict[str, dict[str, Any]] = {}

    for path in sorted(factions_dir.glob("*.json")):
        payload = load_json(path)
        if not isinstance(payload, dict):
            continue
        refined = normalize_faction(payload, path, source_dir)
        if refined is None:
            continue
        key = str(refined.get("uuid") or refined.get("name") or path.stem)
        accepted[key] = refined

    output = sorted(accepted.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("uuid") or "")))
    dump_json(target_dir / "factions" / "factions.json", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())