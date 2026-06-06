from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from qd_shared import dump_json, first_non_empty, load_json, source_records


def load_trade_records(path: Path) -> list[dict[str, Any]]:
    payload = load_json(path)
    return source_records(payload, ("locations", "Locations", "items", "Items", "entries", "Entries", "tradeLocations", "TradeLocations"))


def normalize_vendor(record: dict[str, Any]) -> dict[str, Any] | None:
    vendor_uuid = first_non_empty(record.get("UUID"), record.get("uuid"), record.get("Reference"), record.get("reference"))
    vendor_name = first_non_empty(record.get("Name"), record.get("name"), record.get("LocationName"))
    if not vendor_uuid and not vendor_name:
        return None

    vendor: dict[str, Any] = {}
    if vendor_uuid:
        vendor["vendor_id"] = vendor_uuid
    if vendor_name:
        vendor["name"] = vendor_name

    for source_key, target_key in [
        ("Type", "type"),
        ("Faction", "faction"),
        ("System", "system"),
        ("Planet", "planet"),
        ("Orbit", "orbit"),
    ]:
        if record.get(source_key) not in (None, "", [], {}):
            vendor[target_key] = record.get(source_key)

    return vendor


def normalize_vendor_prices(vendor_id: str, record: dict[str, Any]) -> list[dict[str, Any]]:
    commodities = record.get("Commodities") or record.get("commodities")
    if not isinstance(commodities, list):
        return []

    rows: list[dict[str, Any]] = []
    for entry in commodities:
        if not isinstance(entry, dict):
            continue
        item_id = first_non_empty(entry.get("UUID"), entry.get("ItemUUID"), entry.get("Reference"), entry.get("Name"))
        if not item_id:
            continue
        row: dict[str, Any] = {
            "vendor_id": vendor_id,
            "item_id": item_id,
        }
        for source_key, target_key in [
            ("BuyPrice", "buy_price"),
            ("SellPrice", "sell_price"),
            ("Stock", "stock"),
            ("RefreshMinutes", "refresh_minutes"),
        ]:
            if entry.get(source_key) not in (None, "", [], {}):
                row[target_key] = entry.get(source_key)
        rows.append(row)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Build vendor metadata and vendor prices")
    parser.add_argument("--source-dir", type=Path, default=None, help="Path to scunpacked-data")
    parser.add_argument("--target-dir", type=Path, default=None, help="Path to QD-Data/data")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    source_dir = args.source_dir or project_root.parent / "scunpacked-data"
    target_dir = args.target_dir or project_root / "data"

    trade_path = source_dir / "trade_locations.json"
    commodity_trade_path = source_dir / "resources" / "commodity_trade_locations.json"
    vendors: dict[str, dict[str, Any]] = {}
    prices: list[dict[str, Any]] = []

    for record in load_trade_records(trade_path):
        vendor = normalize_vendor(record)
        if vendor is None:
            continue
        vendor_id = str(vendor.get("vendor_id") or vendor.get("name"))
        vendors[vendor_id] = vendor
        prices.extend(normalize_vendor_prices(vendor_id, record))

    if commodity_trade_path.exists():
        commodity_trade_records = load_json(commodity_trade_path)
        if isinstance(commodity_trade_records, list):
            for record in commodity_trade_records:
                if not isinstance(record, dict):
                    continue
                item_id = first_non_empty(record.get("CommodityUUID"), record.get("CommodityKey"), record.get("CommodityName"))
                sold_at = record.get("SoldAt")
                if not item_id or not isinstance(sold_at, list):
                    continue

                for location in sold_at:
                    if not isinstance(location, dict):
                        continue

                    vendor_id = str(first_non_empty(location.get("TradeLocationUUID"), location.get("TradeLocationClassName"), location.get("TradeLocationDisplayName")))
                    if not vendor_id:
                        continue

                    vendor_name = first_non_empty(location.get("TradeLocationDisplayName"), location.get("TradeLocationClassName"), vendor_id)
                    if vendor_id not in vendors:
                        vendor_row: dict[str, Any] = {"vendor_id": vendor_id}
                        if vendor_name:
                            vendor_row["name"] = vendor_name
                        if location.get("StarmapObjectUUID"):
                            vendor_row["starmapObjectUUID"] = location.get("StarmapObjectUUID")
                        vendors[vendor_id] = vendor_row

                    row: dict[str, Any] = {
                        "vendor_id": vendor_id,
                        "item_id": item_id,
                        "availability": "sold",
                    }
                    if location.get("MatchedTagUUID"):
                        row["matched_tag_uuid"] = location.get("MatchedTagUUID")
                    if location.get("MatchedTagName"):
                        row["matched_tag_name"] = location.get("MatchedTagName")
                    prices.append(row)

    dump_json(
        target_dir / "vendors" / "vendors.json",
        sorted(vendors.values(), key=lambda item: (str(item.get("name") or ""), str(item.get("vendor_id") or ""))),
    )
    dump_json(
        target_dir / "vendors" / "vendor_prices.json",
        sorted(prices, key=lambda item: (str(item.get("vendor_id") or ""), str(item.get("item_id") or ""))),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())