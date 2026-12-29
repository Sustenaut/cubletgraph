"""``cubletgraph``: write the cublet layer's graph file and kinds file.

    cubletgraph ROOT NAME... [--owner Sustenaut] [--own NAME]... [--out code.graph.json] [--kinds code.kinds.json]

ROOT holds one checkout per NAME (ROOT/NAME), each with its cublet record.
"""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as installed
from pathlib import Path

from . import build, read


def _version() -> str:
    try:
        return installed("cubletgraph")
    except PackageNotFoundError:
        return "unreleased"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cubletgraph", description="Write the cublet layer's pgraph files.")
    parser.add_argument("root", type=Path, help="the directory holding one checkout per package")
    parser.add_argument("names", nargs="+", help="the packages, each a checkout ROOT/NAME")
    parser.add_argument("--owner", default="Sustenaut", help="the GitHub owner of the packages' repositories")
    parser.add_argument(
        "--own",
        action="append",
        default=[],
        metavar="NAME",
        help="a package of ours (repeatable): without a record it is not shown as outside our control",
    )
    parser.add_argument("--out", type=Path, default=Path("code.graph.json"), help="where the graph file goes")
    parser.add_argument("--kinds", type=Path, default=Path("code.kinds.json"), help="where the kinds file goes")
    args = parser.parse_args(argv)
    try:
        packages = [read.package(args.root / name, name) for name in args.names]
    except read.Refused as refused:
        print(f"cubletgraph: {refused}", file=sys.stderr)
        return 1
    graph = build.build(packages, args.owner, f"cubletgraph {_version()}", frozenset(args.own))
    build.write(graph, args.out)
    build.write(build.kinds(), args.kinds)
    print(f"{len(graph['nodes'])} nodes, {len(graph['links'])} links from {len(packages)} packages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
