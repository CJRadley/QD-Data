# QD-Data

QD-Data/
├── README.md
├── scripts/
│   ├── build_all.py               ← run every build script in order
│   ├── build_items.py             ← first-pass item catalog
│   ├── build_manufacturers.py     ← manufacturers catalog
│   ├── build_ships.py             ← ships catalog
│   ├── build_commodities.py       ← commodities + trade locations
│   ├── build_vendors.py           ← vendor metadata + prices
│   ├── build_factions.py          ← faction catalog
│   ├── build_blueprints.py        ← blueprint reference catalog
│   ├── build_contracts.py         ← contract-derived loot sources
│   ├── build_starmap.py           ← starmap reference catalog
│   ├── build_reference.py         ← reference tags
│   └── ...
├── item-data/                     ← local enrichment source files (*.json)
├── data/
│   ├── items/
│   │   ├── items-index.json       ← grouped item index ({ uuid, name, classification })
│   │   └── {classification}.json  ← full item records grouped by classification
│   │
│   ├── vendors/
│   │   ├── vendors.json            ← NPC vendor metadata (id, name, location, faction)
│   │   └── vendor_prices.json      ← { vendor_id, item_id, buy_price, sell_price, stock, refresh_minutes }
│   │
│   ├── ships/
│   │   ├── ships.json              ← ship metadata (id, name, manufacturer, size, role)
│   │   └── compatibility.json      ← { ship_id, hardpoint, size, allowed_item_types }
│   │
│   ├── loot/
│   │   └── loot_sources.json       ← { item_id, source_type, location, drop_rate_tier }
│   │
│   ├── manufacturers/
│   │   └── manufacturers.json      ← { id, name, faction, logo_url, description }
│   │
│   ├── factions/
│   │   └── factions.json           ← { id, name, description, color_hex }
│   │
│   ├── commodities/
│   │   ├── commodities.json        ← raw/refined material metadata
│   │   └── refining_chains.json    ← { input_id, output_id, ratio, facility_type }
│   │
│   ├── reference/
│   │   ├── size_grades.json        ← stat ranges per component type/size
│   │   └── item_tags.json          ← { item_id, tags: [is_lootable, is_craftable, ...] }
│   │
│   └── images/                     ← optional thumbnails (or host elsewhere & reference URLs)
│       └── items/
│           └── {item_id}.webp
│
└── schemas/                        ← JSON Schema files for validation (optional but useful)
    ├── items.schema.json
    ├── vendors.schema.json
    └── ...

## Item Filters

The item build uses [data/reference/filter/item_whitelist.json](data/reference/filter/item_whitelist.json) and [data/reference/filter/item_blacklist.json](data/reference/filter/item_blacklist.json) to control inclusion and exclusion.

Items that are not matched by either list are written to [data/reference/filter/item_filter_log.json](data/reference/filter/item_filter_log.json) when the whitelist is active, so you can review what was left out before refining the lists.

CSV bin exports are written to [data/reference/filter/blacklisted.csv](data/reference/filter/blacklisted.csv), [data/reference/filter/unfiltered.csv](data/reference/filter/unfiltered.csv), and [data/reference/filter/whitelisted.csv](data/reference/filter/whitelisted.csv) for quick review of each filtering category.

A two-stage pass is used by default: seed candidates from `fps-items.json` and `ship-items.json`, then copy only matching records from `scunpacked-data/items/*.json` into local `item-data/*.json`, then enrich accepted candidates from `item-data/*.json`. The audit file [data/reference/filter/missing_enrichment.csv](data/reference/filter/missing_enrichment.csv) lists accepted seed items that did not receive a matching enrichment record.

Filter entries can be exact values or substring rules. For example, `contains` is useful for broad families like `char_armor_`, while exact `reference`, `className`, `itemName`, or `sourcePath` values still work for precise curation.

## Build

Run the full pipeline with:

```powershell
python scripts/build_all.py
```

If you want to regenerate only one family, run the matching script directly.

By default, `scripts/build_items.py` reads `fps-items.json` and `ship-items.json` from `scunpacked-data`, then enriches from `item-data/*.json` in this repo. Use `--include-items-json` only when you want the aggregate `scunpacked-data/items.json` included for seed comparisons.