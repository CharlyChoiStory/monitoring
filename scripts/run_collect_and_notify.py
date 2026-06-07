#!/usr/bin/env python3
"""Collect notices, generate digest, and optionally send a KakaoTalk alert.

Default mode is safe dry-run. Use --send to send through the configured Kakao
bridge. If no relevant changes are found, the script stays quiet unless
--send-empty is provided.
"""
import argparse
import datetime as dt
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports'
DEFAULT_MCPORTER_BIN = pathlib.Path('/opt/data/home/.npm-global/bin')
DEFAULT_KAKAO_COMMAND = 'mcporter call mcp-gateway.KakaotalkChat-MemoChat message={message}'


def _run(cmd, *, env=None):
    return subprocess.run(
        cmd,
        cwd=ROOT,
        env=env or os.environ.copy(),
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )


def _prepare_env():
    env = os.environ.copy()
    if DEFAULT_MCPORTER_BIN.exists():
        env['PATH'] = str(DEFAULT_MCPORTER_BIN) + os.pathsep + env.get('PATH', '')
    env.setdefault('KAKAO_SEND_COMMAND', DEFAULT_KAKAO_COMMAND)
    env.setdefault('KAKAO_MESSAGE_MAX_CHARS', '200')
    env.setdefault('KAKAO_RECEIVER', 'me')
    return env


def _relevant_change_count(output):
    total = 0
    for match in re.finditer(r'relevant_changes\s+(\d+)', output):
        total += int(match.group(1))
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sources', default='bizinfo,kstartup')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--send', action='store_true', help='Actually send KakaoTalk alert. Default is dry-run only.')
    ap.add_argument('--send-empty', action='store_true', help='Send even when there are no relevant changes.')
    ap.add_argument('--subject', default=None)
    args = ap.parse_args()

    env = _prepare_env()
    REPORTS.mkdir(exist_ok=True)

    collect = _run([
        sys.executable,
        'scripts/run_once.py',
        '--sources', args.sources,
        '--limit', str(args.limit),
        '--digest',
    ], env=env)
    print(collect.stdout, end='')
    if collect.stderr:
        print(collect.stderr, file=sys.stderr, end='')
    if collect.returncode != 0:
        raise SystemExit(collect.returncode)

    digest_path = REPORTS / 'latest_digest.md'
    today = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
    archive_path = REPORTS / f'digest_{today}.md'
    if digest_path.exists():
        shutil.copy2(digest_path, archive_path)
        print(f'Archive: {archive_path}')

    change_count = _relevant_change_count(collect.stdout)
    if change_count == 0 and not args.send_empty:
        print('Notify: skipped (relevant_changes=0). Use --send-empty to notify anyway.')
        return

    subject = args.subject or f'사회적기업 공고 모니터링: 관련 변경 {change_count}건 ({dt.date.today().isoformat()})'
    send_cmd = [sys.executable, 'scripts/send_kakao_digest.py', '--subject', subject]
    if not args.send:
        send_cmd.append('--dry-run')
    send = _run(send_cmd, env=env)
    print(send.stdout, end='')
    if send.stderr:
        print(send.stderr, file=sys.stderr, end='')
    if send.returncode != 0:
        raise SystemExit(send.returncode)


if __name__ == '__main__':
    main()
