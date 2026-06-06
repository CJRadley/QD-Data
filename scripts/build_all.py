from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


SCRIPT_ORDER = [
    "build_items.py",
    "build_manufacturers.py",
    "build_ships.py",
    "build_commodities.py",
    "build_vendors.py",
    "build_factions.py",
    "build_blueprints.py",
    "build_contracts.py",
    "build_starmap.py",
    "build_reference.py",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run every QD-Data build script")
    parser.add_argument("--script-dir", type=Path, default=None, help="Path to the scripts directory")
    args = parser.parse_args()

    script_dir = args.script_dir or Path(__file__).resolve().parent

    for script_name in SCRIPT_ORDER:
        script_path = script_dir / script_name
        if not script_path.exists():
            raise SystemExit(f"Missing build script: {script_path}")
        subprocess.run([sys.executable, str(script_path)], check=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())