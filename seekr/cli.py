import argparse
import os
import sys

from . import __version__
from .corpus import build
from .index import Index, QueryError
from .server import serve


def load_dir(index, path):
    n = 0
    for root, _, files in os.walk(path):
        for f in sorted(files):
            if f.endswith((".md", ".txt", ".rst")):
                p = os.path.join(root, f)
                text = open(p, encoding="utf-8", errors="replace").read()
                first = text.strip().splitlines()[0].lstrip("# ").strip() if text.strip() else f
                index.add(os.path.relpath(p, path), first or f, text, category=os.path.splitext(f)[1][1:], size="long" if len(text) > 4000 else "short")
                n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(prog="seekr", description="Full-text search with BM25 ranking.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8400); s.add_argument("--dir", help="index .md/.txt/.rst files from a folder instead of the Python standard library docs")
    q = sub.add_parser("query"); q.add_argument("text"); q.add_argument("--dir"); q.add_argument("--limit", type=int, default=5)
    a = ap.parse_args(argv)
    idx = Index()
    n = load_dir(idx, a.dir) if a.dir else build(idx)
    if not n:
        print("error: nothing to index", file=sys.stderr)
        return 2
    if a.cmd == "serve":
        serve(idx, port=a.port)
        return 0
    try:
        r = idx.search(a.text, a.limit)
    except QueryError as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(f"{r['total']} result(s) in {n} documents")
    for h in r["hits"]:
        print(f"{h['score']:8.3f}  {h['id']}  {h['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
