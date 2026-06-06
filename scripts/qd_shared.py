from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"<=\s*(PLACEHOLDER|UNINITIALIZED)\s*=>", re.IGNORECASE)
NOISE_TOKENS = {"template", "test", "fake", "nodraw", "invisible", "dummy"}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def dump_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=True)
        handle.write("\n")


def first_non_empty(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def is_placeholder(text: str | None) -> bool:
    return bool(text and PLACEHOLDER_RE.search(text))


def tokenized(value: str | None) -> set[str]:
    if not value:
        return set()
    return {token for token in re.split(r"[^a-z0-9]+", value.lower()) if token}


def is_noise_record(record: dict[str, Any], source_name: str, extra_text: list[str] | None = None) -> tuple[bool, str | None]:
    candidates = [
        source_name,
        str(record.get("name") or ""),
        str(record.get("Name") or ""),
        str(record.get("className") or ""),
        str(record.get("ClassName") or ""),
        str(record.get("itemName") or ""),
    ]
    if extra_text:
        candidates.extend(extra_text)

    if any(is_placeholder(candidate) for candidate in candidates):
        return True, "placeholder"

    for candidate in candidates:
        tokens = tokenized(candidate)
        hit = tokens & NOISE_TOKENS
        if hit:
            return True, sorted(hit)[0]

    return False, None


def relative_path(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def source_records(payload: Any, record_keys: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [entry for entry in payload if isinstance(entry, dict)]

    if isinstance(payload, dict):
        for key in record_keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [entry for entry in value if isinstance(entry, dict)]
            if isinstance(value, dict):
                if all(isinstance(child, dict) for child in value.values()):
                    return [child for child in value.values() if isinstance(child, dict)]
                return [value]

        if any(key in payload for key in ["UUID", "uuid", "Reference", "reference", "Code", "Name", "name"]):
            return [payload]

    return []


def simplify_reference(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        reference_uuid = first_non_empty(value.get("UUID"), value.get("uuid"), value.get("Reference"), value.get("reference"))
        reference_name = first_non_empty(value.get("Name"), value.get("name"))
        reference_code = first_non_empty(value.get("Code"), value.get("code"))
        if not any([reference_uuid, reference_name, reference_code]):
            return None

        result: dict[str, Any] = {}
        if reference_uuid:
            result["uuid"] = reference_uuid
        if reference_code:
            result["code"] = reference_code
        if reference_name:
            result["name"] = reference_name
        return result

    if value not in (None, "", [], {}):
        return {"name": str(value)}

    return None
