#!/usr/bin/env python3
from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import datetime as dt
import html
from html.parser import HTMLParser
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from se_monitor.collectors import bizinfo, kstartup, g2b
from se_monitor.models import Notice
from se_monitor import phase3_db, vector_index

SOURCES = {
    'bizinfo': {'name': '기업마당 Bizinfo', 'org': '중소벤처기업부', 'kind': '지원사업', 'url': 'https://www.bizinfo.go.kr'},
    'kstartup': {'name': 'K-Startup', 'org': '창업진흥원', 'kind': '창업/지원사업', 'url': 'https://www.k-startup.go.kr'},
    'g2b': {'name': '나라장터 G2B', 'org': '조달청', 'kind': '조달/입찰', 'url': 'https://www.g2b.go.kr'},
    'kakaoimpact': {'name': '카카오임팩트', 'org': '카카오임팩트', 'kind': '기술/임팩트', 'url': 'https://www.kakaoimpact.org'},
}
DEFAULT_SOURCES = ['bizinfo', 'kstartup', 'g2b', 'kakaoimpact']


def load_dotenv() -> None:
    env = ROOT / '.env'
    if not env.exists():
        return
    for line in env.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def notice_to_dict(n) -> dict:
    if dataclasses.is_dataclass(n):
        d = dataclasses.asdict(n)
    elif isinstance(n, dict):
        d = dict(n)
    else:
        d = dict(getattr(n, '__dict__', {}))
    meta = SOURCES.get(d.get('source'), {})
    d.setdefault('organization', meta.get('org', ''))
    d.setdefault('category', meta.get('kind', ''))
    d.setdefault('summary', d.get('title', ''))
    d.setdefault('tags', [])
    return d


def make_notice(src: str, title: str, url: str, summary: str = '') -> Notice:
    meta = SOURCES[src]
    sid = src + '-' + re.sub(r'\W+', '-', title)[:90]
    return Notice(source=src, source_id=sid, title=title[:300], url=url, organization=meta['org'], category=meta['kind'], summary=(summary or title)[:1000], tags=[meta['name'], meta['kind']])


def safe_get(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 phase3-social-enterprise-monitor/0.1'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(700000).decode(r.headers.get_content_charset() or 'utf-8', 'ignore')


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self._href = None; self._buf = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == 'a': self._href = dict(attrs).get('href'); self._buf = []
    def handle_data(self, data):
        if self._href is not None: self._buf.append(data)
    def handle_endtag(self, tag):
        if tag.lower() == 'a' and self._href is not None:
            text = ' '.join(html.unescape(' '.join(self._buf)).split())
            self.links.append((text, self._href)); self._href = None; self._buf = []


def generic_fetch(src: str, limit: int, criteria: str = '') -> list[Notice]:
    meta = SOURCES[src]
    out, seen = [], set()
    try:
        p = LinkParser(); p.feed(safe_get(meta['url']))
        for text, href in p.links:
            if len(text) < 6 or len(text) > 180:
                continue
            if not any(w in text for w in ['공고','모집','지원','사업','프로그램','소식','임팩트','기술','입찰','계약']):
                continue
            url = urllib.parse.urljoin(meta['url'], href or '')
            key = (text, url)
            if key in seen:
                continue
            seen.add(key)
            out.append(make_notice(src, text, url, f"{meta['name']}에서 수집한 공개 링크입니다."))
            if len(out) >= limit:
                break
    except Exception:
        raise
    if not out and src in ('g2b', 'kakaoimpact'):
        q = urllib.parse.quote(criteria or meta['name'])
        fallback_url = 'https://www.g2b.go.kr/search/search.do?kwd=' + q if src == 'g2b' else meta['url']
        out.append(make_notice(src, f"{meta['name']} 원문 검색 바로가기", fallback_url, '외부 사이트/API 응답이 없을 때 제공하는 원문 확인용 바로가기입니다.'))
    return out[:limit]


def collect_source(src: str, limit: int, criteria: str = '') -> tuple[list[dict], dict]:
    start = time.perf_counter(); err = None; notices = []
    try:
        if src == 'bizinfo':
            notices = bizinfo.fetch(os.getenv('BIZINFO_API_URL'), os.getenv('BIZINFO_KEY', 'B18O84'), limit, criteria=criteria) or []
        elif src == 'kstartup':
            notices = kstartup.fetch(limit=limit) or []
        elif src == 'g2b':
            try:
                notices = g2b.fetch(limit=limit, criteria=criteria) or []
            except Exception as e:
                err = f'G2B API 실패: {e}'
                notices = generic_fetch(src, limit, criteria)
        elif src == 'kakaoimpact':
            notices = generic_fetch(src, limit, criteria)
        else:
            err = f'unknown source: {src}'
    except Exception as e:
        err = str(e); notices = []
    docs = [notice_to_dict(n) for n in notices[:limit]]
    return docs, {'source': src, 'fetched': len(docs), 'error': err, 'elapsed_ms': int((time.perf_counter() - start) * 1000)}


def run_collection(sources: list[str], limit: int, db_path: str = phase3_db.DEFAULT_DB, reindex_all: bool = False, criteria: str = '') -> dict:
    load_dotenv()
    started = dt.datetime.now().isoformat(timespec='seconds')
    con = phase3_db.init_db(db_path)
    vector_index.init_vector_tables(con)
    summary = {'ok': True, 'started_at': started, 'finished_at': None, 'sources': sources, 'limit': limit, 'fetched': 0, 'new': 0, 'updated': 0, 'unchanged': 0, 'indexed': 0, 'errors': [], 'source_status': []}
    valid_sources=[s for s in sources if s in SOURCES]
    for src in sources:
        if src not in SOURCES:
            summary['errors'].append({'source': src, 'error': 'unknown source'})
    collected=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(valid_sources)))) as ex:
        futs={ex.submit(collect_source, src, limit, criteria): src for src in valid_sources}
        for fut in concurrent.futures.as_completed(futs):
            src=futs[fut]
            try:
                docs, st=fut.result()
            except Exception as e:
                docs=[]; st={'source':src,'fetched':0,'error':str(e),'elapsed_ms':0}
            collected.append((src, docs, st))
    for src, docs, st in collected:
        summary['source_status'].append(st)
        if st.get('error'):
            summary['errors'].append({'source': src, 'error': st['error']})
        summary['fetched'] += len(docs)
        for d in docs:
            try:
                state = phase3_db.upsert_notice(con, d)
                summary[state if state in ('new','updated','unchanged') else 'unchanged'] += 1
                if state in ('new', 'updated'):
                    row = con.execute('SELECT id, raw_hash FROM notices WHERE source=? AND source_id=?', (d['source'], d['source_id'])).fetchone()
                    if row:
                        d['raw_hash'] = row['raw_hash']
                        summary['indexed'] += vector_index.index_notice(con, row['id'], d)
            except Exception as e:
                summary['errors'].append({'source': src, 'notice': d.get('title'), 'error': str(e)})
    if reindex_all:
        try:
            summary['indexed'] += vector_index.reindex_all(con)
            summary['reindex_all'] = True
        except Exception as e:
            summary['errors'].append({'source': 'reindex_all', 'error': str(e)})
    summary['finished_at'] = dt.datetime.now().isoformat(timespec='seconds')
    phase3_db.record_collection_run(con, summary)
    summary['db_status'] = phase3_db.status(con)
    summary['ok'] = True  # external source failures are reported in errors but do not fail the command
    return summary


def parse_sources(value: str) -> list[str]:
    if not value or value == 'default':
        return DEFAULT_SOURCES
    return [s.strip() for s in value.split(',') if s.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description='Phase3 one-shot collection + SQLite vector indexing')
    ap.add_argument('--sources', default=','.join(DEFAULT_SOURCES))
    ap.add_argument('--limit', type=int, default=30)
    ap.add_argument('--db-path', default=phase3_db.DEFAULT_DB)
    ap.add_argument('--criteria', default='')
    ap.add_argument('--reindex-all', action='store_true')
    args = ap.parse_args()
    summary = run_collection(parse_sources(args.sources), max(1, args.limit), args.db_path, args.reindex_all, args.criteria)
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
