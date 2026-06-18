from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import Any

from se_monitor import vector_index, phase3_db, delivery


def _now() -> str:
    return dt.datetime.now().isoformat(timespec='seconds')


def init_phase4_tables(con: sqlite3.Connection) -> None:
    con.executescript(
        '''
        CREATE TABLE IF NOT EXISTS watches (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          query TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1,
          schedule TEXT DEFAULT 'daily',
          delivery_channel TEXT DEFAULT 'dry-run',
          delivery_recipient TEXT DEFAULT '',
          constraints_json TEXT NOT NULL,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS watch_runs (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          watch_id INTEGER NOT NULL,
          started_at TEXT NOT NULL,
          finished_at TEXT,
          matched_count INTEGER DEFAULT 0,
          new_item_count INTEGER DEFAULT 0,
          status TEXT NOT NULL,
          summary_json TEXT,
          FOREIGN KEY(watch_id) REFERENCES watches(id)
        );
        CREATE TABLE IF NOT EXISTS notifications (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          watch_id INTEGER NOT NULL,
          watch_run_id INTEGER,
          subject TEXT NOT NULL,
          body TEXT NOT NULL,
          delivery_channel TEXT NOT NULL,
          dry_run INTEGER NOT NULL DEFAULT 1,
          status TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY(watch_id) REFERENCES watches(id),
          FOREIGN KEY(watch_run_id) REFERENCES watch_runs(id)
        );
        CREATE TABLE IF NOT EXISTS notification_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          notification_id INTEGER NOT NULL,
          watch_id INTEGER NOT NULL,
          notice_id INTEGER NOT NULL,
          reason TEXT,
          created_at TEXT NOT NULL,
          UNIQUE(watch_id, notice_id),
          FOREIGN KEY(notification_id) REFERENCES notifications(id)
        );
        CREATE INDEX IF NOT EXISTS idx_watches_active ON watches(active);
        CREATE INDEX IF NOT EXISTS idx_watch_runs_watch ON watch_runs(watch_id);
        CREATE INDEX IF NOT EXISTS idx_notifications_watch ON notifications(watch_id);
        '''
    )
    cols = {r[1] for r in con.execute('PRAGMA table_info(watches)').fetchall()}
    if 'delivery_recipient' not in cols:
        con.execute("ALTER TABLE watches ADD COLUMN delivery_recipient TEXT DEFAULT ''")
    con.commit()


def infer_watch_constraints(query: str, delivery_channel: str | None = None) -> dict[str, Any]:
    q = query or ''
    groups: list[list[str]] = []
    toks = set(vector_index.tokenize(q))
    if toks & vector_index.AI_TERMS:
        groups.append(sorted(vector_index.AI_TERMS))
    if toks & vector_index.WEATHER_TERMS:
        groups.append(sorted(vector_index.WEATHER_TERMS))
    sources: list[str] = []
    lq = q.lower()
    if any(x in lq for x in ['나라장터', 'g2b', '조달청', '입찰', '발주']):
        sources.append('g2b')
    if any(x in lq for x in ['기업마당', 'bizinfo', '중소벤처기업부']):
        sources.append('bizinfo')
    if any(x in lq for x in ['k-startup', 'kstartup', '창업진흥원']):
        sources.append('kstartup')
    deadline = 'open' if any(x in q for x in ['마감 전', '기한이 지나지', '접수중', '열린', 'open']) else None
    return {
        'topic_groups': groups,
        'sources': sources,
        'deadline': deadline,
        'delivery': delivery_channel or 'dry-run',
    }


def create_watch(con: sqlite3.Connection, watch: dict[str, Any]) -> int:
    init_phase4_tables(con)
    query = (watch.get('query') or '').strip()
    if not query:
        raise ValueError('query is required')
    name = (watch.get('name') or query[:40]).strip()
    delivery = watch.get('delivery_channel') or watch.get('delivery') or 'dry-run'
    delivery_recipient = (watch.get('delivery_recipient') or watch.get('recipient') or watch.get('email_to') or '').strip()
    schedule = watch.get('schedule') or 'daily'
    constraints = watch.get('constraints') or infer_watch_constraints(query, delivery)
    now = _now()
    cur = con.execute(
        '''INSERT INTO watches(name,query,active,schedule,delivery_channel,delivery_recipient,constraints_json,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (name, query, 1 if watch.get('active', True) else 0, schedule, delivery, delivery_recipient, json.dumps(constraints, ensure_ascii=False, sort_keys=True), now, now),
    )
    con.commit()
    return int(cur.lastrowid)


def _row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if not row:
        return None
    d = dict(row)
    if 'constraints_json' in d:
        d['constraints'] = json.loads(d.get('constraints_json') or '{}')
    if 'summary_json' in d and d.get('summary_json'):
        d['summary'] = json.loads(d['summary_json'])
    return d


def get_watch(con: sqlite3.Connection, watch_id: int) -> dict[str, Any]:
    init_phase4_tables(con)
    row = con.execute('SELECT * FROM watches WHERE id=?', (watch_id,)).fetchone()
    if not row:
        raise KeyError(f'watch not found: {watch_id}')
    return _row_dict(row)  # type: ignore[return-value]


def list_watches(con: sqlite3.Connection, active_only: bool = False) -> list[dict[str, Any]]:
    init_phase4_tables(con)
    sql = 'SELECT * FROM watches'
    if active_only:
        sql += ' WHERE active=1'
    sql += ' ORDER BY id DESC'
    return [_row_dict(r) for r in con.execute(sql).fetchall()]  # type: ignore[misc]


def delete_watch(con: sqlite3.Connection, watch_id: int) -> bool:
    """Delete one saved alert and its preview/delivery history."""
    init_phase4_tables(con)
    exists = con.execute('SELECT id FROM watches WHERE id=?', (watch_id,)).fetchone()
    if not exists:
        return False
    con.execute('DELETE FROM notification_items WHERE watch_id=?', (watch_id,))
    con.execute('DELETE FROM notifications WHERE watch_id=?', (watch_id,))
    con.execute('DELETE FROM watch_runs WHERE watch_id=?', (watch_id,))
    con.execute('DELETE FROM watches WHERE id=?', (watch_id,))
    con.commit()
    return True


def _notice_title(con: sqlite3.Connection, notice_id: int) -> str:
    n = phase3_db.get_notice(con, notice_id) or {}
    return n.get('title') or f'notice #{notice_id}'


SOURCE_LABELS = {
    'g2b': '나라장터',
    'bizinfo': '기업마당',
    'kstartup': 'K-Startup',
    'kakaoimpact': '카카오임팩트',
    'venture': '벤처나라',
    's2b': '학교장터',
}


def _source_label(match: dict[str, Any]) -> str:
    return match.get('source_name') or SOURCE_LABELS.get(str(match.get('source') or '').lower(), match.get('source') or '공식 사이트')


def _match_summary(match: dict[str, Any]) -> str:
    summary = (match.get('ai_summary') or match.get('summary') or match.get('evidence') or match.get('chunk_text') or '').strip()
    title = (match.get('title') or '').strip()
    if not summary:
        return f"'{title}' 공고가 등록 조건과 관련이 있어 확인이 필요합니다." if title else '등록 조건과 관련 있는 새 공고입니다.'
    summary = ' '.join(summary.split())
    if len(summary) > 320:
        summary = summary[:317].rstrip() + '...'
    return summary


def make_digest(watch: dict[str, Any], matches: list[dict[str, Any]], new_matches: list[dict[str, Any]]) -> str:
    lines = [
        f"# {watch['name']} 새 소식 알림",
        '',
        f"- 등록한 조건: {watch['query']}",
        f"- 확인 시각: {_now()}",
        f"- 조건에 맞는 전체 결과: {len(matches)}건",
        f"- 새로 알려드리는 결과: {len(new_matches)}건",
        '',
    ]
    if not new_matches:
        lines.append("새로 알릴 항목이 없습니다. 이미 안내한 공고는 중복 발송하지 않습니다.")
    for i, m in enumerate(new_matches, 1):
        title = m.get('title') or f"공고 #{m.get('notice_id')}"
        lines.extend([
            f"## {i}. {title}",
            f"- 사이트: {_source_label(m)}",
            f"- 근거: 사업명 '{title}'",
            f"- AI 요약: {_match_summary(m)}",
            f"- 링크: {m.get('url') or '-'}",
            '',
        ])
    lines.append('※ 이 메일은 등록하신 관심 조건에 맞춰 새로 확인된 공고만 선별해 보낸 알림입니다.')
    return '\n'.join(lines)


def _matches_topic_groups(match: dict[str, Any], topic_groups: list[list[str]]) -> bool:
    """Require one evidence hit from every explicit Watch topic group.

    Watch constraints may store a narrow user phrase such as ``기상정보``.
    Expand those phrases to the same synonym sets used by vector search so
    the second-pass hard filter does not accidentally drop valid results
    expressed as 기후/홍수/강우/etc.
    """
    if not topic_groups:
        return True
    text = '\n'.join(
        str(match.get(key) or '')
        for key in ('title', 'summary', 'organization', 'executing_org', 'target', 'category', 'evidence', 'chunk_text')
    )
    tokens = set(vector_index.tokenize(text))
    expanded_groups: list[set[str]] = []
    for group in topic_groups:
        terms = {str(term).lower() for term in group if str(term).strip()}
        if terms & vector_index.AI_TERMS:
            terms |= vector_index.AI_TERMS
        if terms & vector_index.WEATHER_TERMS:
            terms |= vector_index.WEATHER_TERMS
        expanded_groups.append(terms)
    return all(bool(tokens & group) for group in expanded_groups)


def run_watch(
    con: sqlite3.Connection,
    watch_id: int,
    limit: int = 20,
    dry_run: bool = True,
    smtp_factory=None,
) -> dict[str, Any]:
    init_phase4_tables(con)
    vector_index.init_vector_tables(con)
    watch = get_watch(con, watch_id)
    started = _now()
    constraints = watch.get('constraints') or {}
    filters: dict[str, Any] = {}
    sources = constraints.get('sources') or []
    if len(sources) == 1:
        filters['source'] = sources[0]
    if constraints.get('deadline') == 'open':
        filters['deadline_status'] = 'open'
    matches = vector_index.search(con, watch['query'], limit=max(limit, 50), filters=filters)
    topic_groups = constraints.get('topic_groups') or []
    if topic_groups:
        matches = [m for m in matches if _matches_topic_groups(m, topic_groups)]
    matches = matches[:limit]
    already = {r[0] for r in con.execute('SELECT notice_id FROM notification_items WHERE watch_id=?', (watch_id,)).fetchall()}
    new_matches = [m for m in matches if m['notice_id'] not in already]
    digest = make_digest(watch, matches, new_matches)
    subject = f"{watch['name']}: 신규 {len(new_matches)}건 / 전체 {len(matches)}건"
    now = _now()
    channel = watch.get('delivery_channel') or 'dry-run'
    recipient = (watch.get('delivery_recipient') or '').strip()
    delivery_result: dict[str, Any] = {'dry_run': dry_run, 'channel': channel, 'status': 'dry-run' if dry_run else 'skipped'}
    notif_status = 'dry-run' if dry_run else 'skipped'
    run_status = 'ok'
    if not dry_run:
        try:
            if new_matches:
                sent = delivery.send_notification(channel, subject, digest, recipients=recipient or None, smtp_factory=smtp_factory)
                delivery_result = {'dry_run': False, **sent}
                notif_status = sent.get('status') or 'sent'
            else:
                delivery_result = {'dry_run': False, 'channel': channel, 'status': 'skipped', 'reason': 'no new matches'}
                notif_status = 'skipped'
        except Exception as exc:
            delivery_result = {'dry_run': False, 'channel': channel, 'status': 'failed', 'error': str(exc)}
            notif_status = 'failed'
            run_status = 'failed'
    run_cur = con.execute(
        '''INSERT INTO watch_runs(watch_id,started_at,finished_at,matched_count,new_item_count,status,summary_json)
           VALUES(?,?,?,?,?,?,?)''',
        (watch_id, started, now, len(matches), len(new_matches), run_status, json.dumps({'dry_run': dry_run, 'delivery': delivery_result}, ensure_ascii=False)),
    )
    run_id = int(run_cur.lastrowid)
    notif_cur = con.execute(
        '''INSERT INTO notifications(watch_id,watch_run_id,subject,body,delivery_channel,dry_run,status,created_at)
           VALUES(?,?,?,?,?,?,?,?)''',
        (watch_id, run_id, subject, digest, channel, 1 if dry_run else 0, notif_status, now),
    )
    notification_id = int(notif_cur.lastrowid)
    if notif_status != 'failed':
        for m in new_matches:
            con.execute(
                '''INSERT OR IGNORE INTO notification_items(notification_id,watch_id,notice_id,reason,created_at)
                   VALUES(?,?,?,?,?)''',
                (notification_id, watch_id, m['notice_id'], m.get('evidence') or '', now),
            )
    con.commit()
    return {
        'watch_id': watch_id,
        'watch_run_id': run_id,
        'notification_id': notification_id,
        'matched_count': len(matches),
        'new_item_count': len(new_matches),
        'matches': matches,
        'new_matches': new_matches,
        'digest_markdown': digest,
        'delivery': delivery_result,
    }


def run_active_watches(con: sqlite3.Connection, limit: int = 20, dry_run: bool = True) -> dict[str, Any]:
    results = [run_watch(con, w['id'], limit=limit, dry_run=dry_run) for w in list_watches(con, active_only=True)]
    return {'watch_count': len(results), 'runs': results, 'new_item_count': sum(r['new_item_count'] for r in results)}


def phase4_status(con: sqlite3.Connection) -> dict[str, Any]:
    init_phase4_tables(con)
    watches = list_watches(con)
    notification_count = con.execute('SELECT COUNT(*) FROM notifications').fetchone()[0]
    watch_run_count = con.execute('SELECT COUNT(*) FROM watch_runs').fetchone()[0]
    return {
        'watch_count': len(watches),
        'watch_run_count': watch_run_count,
        'notification_count': notification_count,
        'watches': watches,
    }
