#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from se_monitor import phase3_db, vector_index, phase4_watch


def main() -> int:
    ap = argparse.ArgumentParser(description='Run Phase4 watches and generate dry-run digests by default.')
    ap.add_argument('--db-path', default=str(ROOT / 'data/phase3_monitor.sqlite'))
    ap.add_argument('--watch-id', type=int, default=0)
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--send', action='store_true', help='Mark delivery as ready. External sending still requires separate approved sender integration.')
    args = ap.parse_args()

    con = phase3_db.init_db(args.db_path)
    vector_index.init_vector_tables(con)
    phase4_watch.init_phase4_tables(con)
    if args.watch_id:
        result = phase4_watch.run_watch(con, args.watch_id, limit=args.limit, dry_run=not args.send)
    else:
        result = phase4_watch.run_active_watches(con, limit=args.limit, dry_run=not args.send)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
