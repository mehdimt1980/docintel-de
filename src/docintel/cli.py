"""Command-line entry point: `docintel <command>`.

Commands are added as the pipeline grows (fetch, run, eval, report).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from docintel import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docintel",
        description="Scanned German historical pages to structured records, with evaluation.",
    )
    parser.add_argument("--version", action="version", version=f"docintel {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
