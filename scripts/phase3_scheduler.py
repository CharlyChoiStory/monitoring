#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / 'logs' / 'phase3_scheduler.log'


def log(message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = f"[{dt.datetime.now().isoformat(timespec='seconds')}] {message}"
    print(line, flush=True)
    with LOG_PATH.open('a', encoding='utf-8') as f:
        f.write(line + '\n')


def run_collect(args) -> dict:
    cmd = [sys.executable, str(ROOT / 'scripts' / 'phase3_collect_once.py'), '--sources', args.sources, '--limit', str(args.limit), '--db-path', args.db_path]
    if args.criteria:
        cmd += ['--criteria', args.criteria]
    if args.reindex_all:
        cmd.append('--reindex-all')
    log('starting collection: ' + ' '.join(cmd))
    started = time.time()
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True, timeout=args.timeout_seconds)
    elapsed = round(time.time() - started, 3)
    if proc.stdout:
        log('collection stdout: ' + proc.stdout.strip().replace('\n', '\\n')[:6000])
    if proc.stderr:
        log('collection stderr: ' + proc.stderr.strip().replace('\n', '\\n')[:6000])
    summary = {'returncode': proc.returncode, 'elapsed_seconds': elapsed}
    try:
        summary['summary'] = json.loads(proc.stdout)
    except Exception:
        summary['stdout'] = proc.stdout[-2000:]
    log('collection finished: ' + json.dumps(summary, ensure_ascii=False, default=str))
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description='Phase3 demo scheduler loop. Does not install cron or send notifications.')
    ap.add_argument('--interval-minutes', type=float, default=1440)
    ap.add_argument('--run-immediately', action='store_true')
    ap.add_argument('--run-once', action='store_true', help='Run one collection then exit.')
    ap.add_argument('--sources', default='bizinfo,kstartup,g2b,kakaoimpact')
    ap.add_argument('--limit', type=int, default=30)
    ap.add_argument('--db-path', default='data/phase3_monitor.sqlite')
    ap.add_argument('--criteria', default='')
    ap.add_argument('--reindex-all', action='store_true')
    ap.add_argument('--timeout-seconds', type=int, default=300)
    args = ap.parse_args()

    if args.interval_minutes <= 0:
        raise SystemExit('--interval-minutes must be positive')

    log('Phase3 scheduler started; no cron registration and no email/kakao sending')
    if args.run_immediately or args.run_once:
        run_collect(args)
        if args.run_once:
            log('run-once requested; exiting')
            return 0

    interval = args.interval_minutes * 60.0
    next_run = time.time() + interval
    while True:
        sleep_for = max(0.0, next_run - time.time())
        log(f'next collection at {dt.datetime.fromtimestamp(next_run).isoformat(timespec="seconds")} (sleep {round(sleep_for, 1)}s)')
        time.sleep(sleep_for)
        run_collect(args)
        next_run = time.time() + interval


if __name__ == '__main__':
    raise SystemExit(main())
