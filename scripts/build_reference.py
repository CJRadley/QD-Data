from __future__ import annotations

import argparse
from pathlib import Path

from qd_shared import dump_json, first_non_empty, load_json, source_records


def load_tags(path: Path) -> list[dict[str, str]]:
    payload = load_json(path)
    tags: list[dict[str, str]] = []

    if isinstance(payload, dict) and all(isinstance(value, str) for value in payload.values()):
        for key, value in payload.items():
            tags.append({"uuid": str(key), "name": value})
        return sorted(tags, key=lambda item: (item["name"], item["uuid"]))

    for record in source_records(payload, ("tags", "Tags", "items", "Items", "entries", "Entries")):
        tag_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"), record.get("Key"))
        tag_name = first_non_empty(record.get("Name"), record.get("name"), record.get("Value"), record.get("Text"))
        if tag_uuid and tag_name:
            tags.append({"uuid": str(tag_uuid), "name": str(tag_name)})

    return sorted(tags, key=lambda item: (item["name"], item["uuid"]))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined reference tag catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    tags = load_tags(source_dir / "tags.json")
    dump_json(target_dir / "reference" / "item_tags.json", tags)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())