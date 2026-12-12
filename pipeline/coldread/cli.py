"""Command line entry point: ingest, derive, cube, verify, serve, evidence."""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import pathlib
import socketserver
import sys

from . import config, cube, derive, ingest, verify

REPO = pathlib.Path(__file__).resolve().parents[2]


def _data_dir(value: str | None) -> pathlib.Path:
    path = pathlib.Path(value or os.environ.get("STL_DATA_DIR", "../stl-hackathon-2026-grid-starter"))
    if not (path / "val" / "series.csv").exists():
        raise SystemExit(
            f"STL_DATA_DIR does not look like the GRID starter repository: {path}\n"
            "Clone it outside this project and set STL_DATA_DIR."
        )
    return path


def cmd_ingest(args: argparse.Namespace) -> int:
    summary = ingest.run(_data_dir(args.data), pathlib.Path(args.corpus), pathlib.Path(args.out))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_derive(args: argparse.Namespace) -> int:
    summary = derive.run(pathlib.Path(args.parquet), pathlib.Path(args.out))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_cube(args: argparse.Namespace) -> int:
    out = pathlib.Path(args.out)
    for team in (args.teams or "").split(","):
        if not team:
            continue
    summary = cube.run(pathlib.Path(args.derived).parent / "parquet", pathlib.Path(args.derived),
                       out, pathlib.Path(args.demo))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    report = verify.run(_data_dir(args.data), pathlib.Path(args.derived),
                        pathlib.Path(args.public), args.strict, REPO,
                        pathlib.Path(args.golden))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return int(report["exit_code"])


def cmd_serve(args: argparse.Namespace) -> int:
    root = pathlib.Path(args.root).resolve()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    with socketserver.TCPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"serving {root} on http://127.0.0.1:{args.port}")
        httpd.serve_forever()
    return 0


def cmd_evidence(args: argparse.Namespace) -> int:
    import pyarrow.parquet as pq
    evidence = pq.read_table(pathlib.Path(args.derived) / "evidence.parquet").to_pylist()
    rows = [e for e in evidence if e["cluster_key"] == args.cluster]
    if args.limit:
        rows = rows[: args.limit]
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coldread", description="VALORANT pre-match scouting desk")
    parser.add_argument("--version", action="version", version=f"coldread {config.METHOD_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="read the GRID starter repository into local tables")
    p.add_argument("--data", default=None, help="STL_DATA_DIR")
    p.add_argument("--corpus", default="config/corpus-core.json")
    p.add_argument("--out", default="build")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("derive", help="eligibility, clusters, stability, evidence")
    p.add_argument("--parquet", default="build/parquet")
    p.add_argument("--out", default="build/derived")
    p.set_defaults(func=cmd_derive)

    p = sub.add_parser("cube", help="write public aggregate files")
    p.add_argument("--derived", default="build/derived")
    p.add_argument("--out", default="web/public/data")
    p.add_argument("--teams", default="", help="comma separated team ids (informational)")
    p.add_argument("--demo", default="config/demo-manifest.json")
    p.set_defaults(func=cmd_cube)

    p = sub.add_parser("verify", help="release gate")
    p.add_argument("--data", default=None)
    p.add_argument("--derived", default="build/derived")
    p.add_argument("--public", default="web/public/data")
    p.add_argument("--golden", default="tests/golden")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("serve", help="serve the built static app locally")
    p.add_argument("--root", default="web/dist")
    p.add_argument("--port", type=int, default=4173)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("evidence", help="print local evidence rows for one cluster")
    p.add_argument("--derived", default="build/derived")
    p.add_argument("--cluster", required=True)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_evidence)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
