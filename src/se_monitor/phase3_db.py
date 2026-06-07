from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import pathlib
import sqlite3
from typing import Any

DEFAULT_DB = 'data/phase3_monitor.sqlite'


def _root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2]


def _resolve(db_path: str | pathlib.Path) -> pathlib.Path:
    p = pathlib.Path(db_path)
    if not p.is_absolute():
        p = _root() / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def connect(db_path: str | pathlib.Path = DEFAULT_DB) -> sqlite3.Connection:
    con = sqlite3.connect(_resolve(db_path))
    con.row_factory = sqlite3.Row
    return con


def init_db(db_path: str | pathlib.Path = DEFAULT_DB) -> sqlite3.Connection:
    con = connect(db_path)
    con.executescript(
        '''
        CREATE TABLE IF NOT EXISTS notices (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          source TEXT NOT NULL,
          source_id TEXT NOT NULL,
          title TEXT NOT NULL,
          url TEXT,
          organization TEXT,
          executing_org TEXT,
          category TEXT,
          target TEXT,
          summary TEXT,
          published_at TEXT,
          application_period TEXT,
          deadline TEXT,
          deadline_status TEXT,
          tags_json TEXT,
          attachment_name TEXT,
          attachment_url TEXT,
          raw_json TEXT NOT NULL,
          raw_hash TEXT NOT NULL,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          UNIQUE(source, source_id)
        );
        CREATE TABLE IF NOT EXISTS notice_changes (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          notice_id INTEGER NOT NULL,
          old_hash TEXT,
          new_hash TEXT NOT NULL,
          changed_at TEXT NOT NULL,
          change_type TEXT NOT NULL,
          FOREIGN KEY(notice_id) REFERENCES notices(id)
        );
        CREATE TABLE IF NOT EXISTS collection_runs (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          started_at TEXT NOT NULL,
          finished_at TEXT,
          sources TEXT,
          limit_value INTEGER,
          fetched INTEGER DEFAULT 0,
          new_count INTEGER DEFAULT 0,
          updated_count INTEGER DEFAULT 0,
          unchanged_count INTEGER DEFAULT 0,
          indexed_count INTEGER DEFAULT 0,
          errors_json TEXT,
          summary_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_notices_source ON notices(source);
        CREATE INDEX IF NOT EXISTS idx_notice_changes_notice ON notice_changes(notice_id);
        '''
    )
    con.commit()
    return con


def _dict(notice: Any) -> dict[str, Any]:
    if dataclasses.is_dataclass(notice):
        d = dataclasses.asdict(notice)
    elif isinstance(notice, dict):
        d = dict(notice)
    else:
        d = dict(getattr(notice, '__dict__', {}))
    d.setdefault('source', '')
    d.setdefault('source_id', d.get('url') or d.get('title') or '')
    d.setdefault('title', d.get('source_id') or '제목 없음')
    if d.get('tags') is None:
        d['tags'] = []
    return d


def notice_hash(notice_dict: dict[str, Any]) -> str:
    d = _dict(notice_dict)
    d.pop('raw_hash', None)
    d.pop('id', None)
    return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def upsert_notice(con: sqlite3.Connection, notice_dict: dict[str, Any]) -> str:
    d = _dict(notice_dict)
    h = notice_hash(d)
    now = dt.datetime.now().isoformat(timespec='seconds')
    row = con.execute('SELECT id, raw_hash FROM notices WHERE source=? AND source_id=?', (d['source'], d['source_id'])).fetchone()
    raw_json = json.dumps(d, ensure_ascii=False, sort_keys=True, default=str)
    tags_json = json.dumps(d.get('tags') or [], ensure_ascii=False)
    base_vals = (d.get('title') or '제목 없음', d.get('url') or '', d.get('organization'), d.get('executing_org'), d.get('category'), d.get('target'), d.get('summary'), d.get('published_at'), d.get('application_period'), d.get('deadline') or d.get('application_period'), d.get('deadline_status'), tags_json, d.get('attachment_name'), d.get('attachment_url'), raw_json, h)
    if not row:
        cur = con.execute('''INSERT INTO notices(source,source_id,title,url,organization,executing_org,category,target,summary,published_at,application_period,deadline,deadline_status,tags_json,attachment_name,attachment_url,raw_json,raw_hash,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (d['source'], d['source_id'], *base_vals, now, now))
        con.execute('INSERT INTO notice_changes(notice_id,old_hash,new_hash,changed_at,change_type) VALUES (?,?,?,?,?)', (cur.lastrowid, None, h, now, 'new'))
        con.commit(); return 'new'
    if row['raw_hash'] == h:
        return 'unchanged'
    con.execute('''UPDATE notices SET title=?,url=?,organization=?,executing_org=?,category=?,target=?,summary=?,published_at=?,application_period=?,deadline=?,deadline_status=?,tags_json=?,attachment_name=?,attachment_url=?,raw_json=?,raw_hash=?,updated_at=? WHERE id=?''', (*base_vals, now, row['id']))
    con.execute('INSERT INTO notice_changes(notice_id,old_hash,new_hash,changed_at,change_type) VALUES (?,?,?,?,?)', (row['id'], row['raw_hash'], h, now, 'updated'))
    con.commit(); return 'updated'


def _row_to_notice(r: sqlite3.Row) -> dict[str, Any]:
    d = json.loads(r['raw_json']) if r['raw_json'] else {}
    d.update({'id': r['id'], 'raw_hash': r['raw_hash']})
    return d


def list_notices(con: sqlite3.Connection, limit: int = 500) -> list[dict[str, Any]]:
    return [_row_to_notice(r) for r in con.execute('SELECT * FROM notices ORDER BY updated_at DESC, id DESC LIMIT ?', (limit,))]


def get_notice(con: sqlite3.Connection, notice_id: int) -> dict[str, Any] | None:
    r = con.execute('SELECT * FROM notices WHERE id=?', (notice_id,)).fetchone()
    return _row_to_notice(r) if r else None


def record_collection_run(con: sqlite3.Connection, run_dict: dict[str, Any]) -> int:
    d = dict(run_dict)
    cur = con.execute('''INSERT INTO collection_runs(started_at,finished_at,sources,limit_value,fetched,new_count,updated_count,unchanged_count,indexed_count,errors_json,summary_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)''', (
        d.get('started_at') or dt.datetime.now().isoformat(timespec='seconds'), d.get('finished_at'), ','.join(d.get('sources') or []) if isinstance(d.get('sources'), list) else d.get('sources'), d.get('limit'), d.get('fetched', 0), d.get('new', d.get('new_count', 0)), d.get('updated', d.get('updated_count', 0)), d.get('unchanged', d.get('unchanged_count', 0)), d.get('indexed', d.get('indexed_count', 0)), json.dumps(d.get('errors') or [], ensure_ascii=False), json.dumps(d, ensure_ascii=False, default=str)))
    con.commit(); return int(cur.lastrowid)


def status(con: sqlite3.Connection) -> dict[str, Any]:
    notice_count = con.execute('SELECT COUNT(*) FROM notices').fetchone()[0]
    chunk_count = 0
    try:
        chunk_count = con.execute('SELECT COUNT(*) FROM vector_chunks').fetchone()[0]
    except sqlite3.Error:
        pass
    last = con.execute('SELECT * FROM collection_runs ORDER BY id DESC LIMIT 1').fetchone()
    run_count = con.execute('SELECT COUNT(*) FROM collection_runs').fetchone()[0]
    return {'notice_count': notice_count, 'vector_chunk_count': chunk_count, 'collection_run_count': run_count, 'last_collection': dict(last) if last else None, 'last_collection_run': dict(last) if last else None}
