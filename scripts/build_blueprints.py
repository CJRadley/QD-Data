from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, is_noise_record, load_json, relative_path


def normalize_blueprint_record(record: dict[str, Any], source_path: Path, source_root: Path) -> dict[str, Any] | None:
    blueprint = record.get("Blueprint") if isinstance(record.get("Blueprint"), dict) else record
    should_skip, _ = is_noise_record(blueprint if isinstance(blueprint, dict) else {}, source_path.stem)
    if should_skip:
        return None

    if not isinstance(blueprint, dict):
        return None

    blueprint_uuid = first_non_empty(blueprint.get("UUID"), blueprint.get("uuid"), blueprint.get("Key"))
    blueprint_name = first_non_empty(blueprint.get("Name"), blueprint.get("name"), blueprint.get("Key"), source_path.stem)
    if not blueprint_uuid and not blueprint_name:
        return None

    output_info = blueprint.get("Output") if isinstance(blueprint.get("Output"), dict) else None
    output_uuid = first_non_empty(output_info.get("UUID") if output_info else None, blueprint.get("OutputUUID"))

    refined: dict[str, Any] = {
        "sourcePath": relative_path(source_path, source_root),
        "sources": [relative_path(source_path, source_root)],
        "references": [],
    }
    if blueprint_uuid:
        refined["uuid"] = blueprint_uuid
    if blueprint_name:
        refined["name"] = blueprint_name

    for source_key, target_key in [
        ("Key", "key"),
        ("Kind", "kind"),
        ("CategoryUUID", "categoryUUID"),
        ("Availability", "availability"),
        ("Tier", "tier"),
    ]:
        if blueprint.get(source_key) not in (None, "", [], {}):
            refined[target_key] = blueprint.get(source_key)

    if output_uuid:
        refined["outputUUID"] = output_uuid
        refined["references"].append({"kind": "item", "uuid": output_uuid})
    if blueprint.get("CategoryUUID"):
        refined["references"].append({"kind": "category", "uuid": blueprint.get("CategoryUUID")})

    return refined


def main() -> int:
    parser = argparse.ArgumentParser(description="Build refined blueprint catalog")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    blueprints_dir = source_dir / "blueprints"
    accepted: dict[str, dict[str, Any]] = {}

    for path in sorted(blueprints_dir.glob("*.json")):
        payload = load_json(path)
        record = payload if isinstance(payload, dict) else None
        if record is None:
            continue
        refined = normalize_blueprint_record(record, path, source_dir)
        if refined is None:
            continue
        key = str(refined.get("uuid") or refined.get("name") or path.stem)
        accepted[key] = refined

    output = sorted(accepted.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("uuid") or "")))
    dump_json(target_dir / "reference" / "blueprints.json", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())