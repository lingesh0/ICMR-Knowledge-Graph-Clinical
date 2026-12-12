"""Command line entry point.

  python -m stwkg.cli catalog [--live]          # list / refresh STW sources
  python -m stwkg.cli download                  # fetch all STW PDFs (idempotent)
  python -m stwkg.cli build [--llm] [--backend neo4j] [--wipe]   # parse + extract + build KG
  python -m stwkg.cli fixtures                  # build KG from data/fixtures/md (offline demo)
  python -m stwkg.cli stats [--min-nodes 14000]
  python -m stwkg.cli ask "dose of levetiracetam in status epilepticus"
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import settings


def main(argv=None):
    ap = argparse.ArgumentParser("stwkg")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("catalog"); c.add_argument("--live", action="store_true")
    sub.add_parser("download")
    b = sub.add_parser("build")
    b.add_argument("--llm", action="store_true"); b.add_argument("--backend"); b.add_argument("--wipe", action="store_true")
    b.add_argument("--reuse-parsed", action="store_true", help="skip PDF parsing, reuse data/processed/docs")
    f = sub.add_parser("fixtures"); f.add_argument("--backend")
    s = sub.add_parser("stats"); s.add_argument("--min-nodes", type=int, default=0)
    a = sub.add_parser("ask"); a.add_argument("question"); a.add_argument("--care-level"); a.add_argument("--no-llm", action="store_true")
    a.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "catalog":
        from .ingest.catalog import build_catalog
        cat = build_catalog(live=args.live)
        by = {}
        for e in cat:
            by[e.specialty] = by.get(e.specialty, 0) + 1
        print(json.dumps({"guidelines": len(cat), "by_specialty": by}, indent=1))
    elif args.cmd == "download":
        from .ingest.catalog import load_catalog
        from .ingest.download import download
        m = download(load_catalog())
        print(f"downloaded/verified {len([k for k in m if not k.startswith('_')])} PDFs; failed: {m.get('_failed', [])}")
    elif args.cmd == "build":
        from .build import build_graph, load_docs, parse_corpus
        docs = load_docs() if args.reuse_parsed else parse_corpus(use_llm=args.llm)
        _, stats = build_graph(docs, backend=args.backend, wipe=args.wipe)
        print(json.dumps(stats, indent=1))
    elif args.cmd == "fixtures":
        from .build import build_graph, parse_markdown_dir
        docs = parse_markdown_dir(settings.data_dir / "fixtures" / "md")
        _, stats = build_graph(docs, backend=args.backend)
        print(json.dumps(stats, indent=1))
    elif args.cmd == "stats":
        from .qa.pipeline import open_store
        st = open_store().stats()
        print(json.dumps(st, indent=1))
        if args.min_nodes and st["nodes"] < args.min_nodes:
            print(f"FAIL: {st['nodes']} nodes < required {args.min_nodes}", file=sys.stderr)
            sys.exit(1)
    elif args.cmd == "ask":
        from .qa.pipeline import QAPipeline
        res = QAPipeline().ask(args.question, care_level=args.care_level, use_llm=not args.no_llm)
        if args.json:
            print(json.dumps(res, indent=1))
        else:
            print("Routed to:", ", ".join(f"{g['title']} ({g['score']:.2f})" for g in res["guidelines"]) or "-")
            print("Analysis:", res["query_analysis"])
            print("\n" + res["answer"] + "\n")
            print(f"[mode={res['mode']}  grounded={res['verification'] and res['verification'].get('grounded')}  "
                  f"latency={res['latency_ms']}]")
            print(res["disclaimer"])


if __name__ == "__main__":
    main()
