"""Discover and run trusted, repository-local CryptoZoo scenarios."""
import argparse
from contextlib import nullcontext
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
from uuid import uuid4

ROOT = Path(__file__).resolve().parent / "scenarios"


def catalog():
    entries = {}
    for path in sorted(ROOT.glob("*/scenario.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != 1 or not data.get("purpose"):
            raise ValueError(f"Invalid scenario metadata in {path}")
        for field in ("requires", "evidence"):
            items = data.get(field)
            if not isinstance(items, list) or not items or not all(
                isinstance(item, str) and item for item in items
            ):
                raise ValueError(f"Invalid {field} in {path}")
        entry = path.with_name("run.py")
        if not entry.is_file():
            raise ValueError(f"Missing {entry}")
        entries[path.parent.name] = (data, entry)
    return entries


@dataclass
class Run:
    scenario: str
    run_id: str
    workspace: Path
    returncode: int | None = None


def run_scenario(scenario, entry, *, observe=nullcontext):
    """An optional context manager surrounds the child while its workspace exists."""
    with tempfile.TemporaryDirectory(prefix="cryptozoo-") as work:
        run = Run(scenario, uuid4().hex, Path(work))
        env = dict(os.environ, PYTHONPATH=str(ROOT.parent), PYTHONDONTWRITEBYTECODE="1",
                   ZOO_RUN_ID=run.run_id, ZOO_SCENARIO=run.scenario)
        with observe(run):
            result = subprocess.run([sys.executable, str(entry)], cwd=work, env=env)
            run.returncode = result.returncode
            return result.returncode


def main():
    scenarios = catalog()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    commands.add_parser("list")
    for name in ("show", "run"):
        commands.add_parser(name).add_argument("scenario", choices=scenarios)
    args = parser.parse_args()
    if args.action == "list":
        for name, (data, _) in scenarios.items():
            print(f"{name}  {data['purpose']}")
        return 0
    data, entry = scenarios[args.scenario]
    if args.action == "show":
        print(entry.with_name("scenario.toml").read_text(encoding="utf-8"))
        return 0
    return run_scenario(args.scenario, entry)


if __name__ == "__main__":
    sys.exit(main())
