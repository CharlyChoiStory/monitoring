import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from se_monitor import phase3_db, vector_index
from se_monitor import phase4_watch


def _add_notice(con, notice):
    status = phase3_db.upsert_notice(con, notice)
    row = con.execute('SELECT id FROM notices WHERE source=? AND source_id=?', (notice['source'], notice['source_id'])).fetchone()
    vector_index.index_notice(con, row['id'], phase3_db.get_notice(con, row['id']), force=True)
    return row['id'], status


def test_watch_register_run_and_deduplicate(tmp_path):
    db = tmp_path / 'phase4.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-weather-1',
        'title': 'AI 기상정보 연계 사회적기업 지원사업',
        'summary': '인공지능 AI와 기상정보 데이터를 활용하는 서비스 개발 사업을 지원합니다.',
        'url': 'https://example.com/ai-weather',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '기상정보'],
    })
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-only-1',
        'title': 'AI 교육 지원사업',
        'summary': '인공지능 교육 콘텐츠 제작을 지원합니다.',
        'url': 'https://example.com/ai-only',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI'],
    })

    watch_id = phase4_watch.create_watch(con, {
        'name': 'AI+기상정보 감시',
        'query': 'ai와 기상정보를 연계한 사업이 나오면 알려줘',
        'delivery_channel': 'dry-run',
        'schedule': 'daily',
    })
    watch = phase4_watch.get_watch(con, watch_id)
    assert watch['query'].startswith('ai와 기상정보')
    assert watch['constraints']['topic_groups']

    first = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=True)
    assert first['matched_count'] == 1
    assert first['new_item_count'] == 1
    assert 'AI 기상정보' in first['digest_markdown']
    assert first['delivery']['dry_run'] is True

    second = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=True)
    assert second['matched_count'] == 1
    assert second['new_item_count'] == 0
    assert '새로 알릴 항목이 없습니다' in second['digest_markdown']


def test_g2b_ai_watch_requires_ai_topic_hit(tmp_path):
    db = tmp_path / 'phase4_g2b_ai.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'g2b',
        'source_id': 'g2b-ai-1',
        'title': 'AI 민원상담 시스템 구축 용역',
        'summary': '인공지능 기반 상담 챗봇과 데이터 분석 기능을 도입합니다.',
        'url': 'https://example.com/g2b-ai',
        'organization': '조달청',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '나라장터'],
    })
    _add_notice(con, {
        'source': 'g2b',
        'source_id': 'g2b-general-1',
        'title': '사무용 가구 구매 입찰 공고',
        'summary': '나라장터 신규 사업 발주 공고입니다. 책상과 의자를 구매합니다.',
        'url': 'https://example.com/g2b-general',
        'organization': '조달청',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['나라장터'],
    })

    watch_id = phase4_watch.create_watch(con, {
        'name': '나라장터 AI 신규사업',
        'query': '나라장터에서 ai 관련 신규 사업이 올라오면 알려줘',
        'delivery_channel': 'dry-run',
    })
    result = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=True)
    titles = [m.get('title') for m in result['matches']]
    assert titles == ['AI 민원상담 시스템 구축 용역']
    assert result['matched_count'] == 1
    assert result['new_item_count'] == 1


def test_ai_climate_info_watch_excludes_ai_only(tmp_path):
    db = tmp_path / 'phase4_climate_info.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-climate-1',
        'title': 'AI 기후정보 분석 지원사업',
        'summary': '인공지능과 기후정보 데이터를 연계해 예측 서비스를 개발하는 사업입니다.',
        'url': 'https://example.com/ai-climate',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '기후정보'],
    })
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-only-climate-query-1',
        'title': 'AI 교육 지원사업',
        'summary': '인공지능 교육 콘텐츠 제작을 지원합니다.',
        'url': 'https://example.com/ai-only-climate-query',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI'],
    })

    watch_id = phase4_watch.create_watch(con, {
        'name': 'AI+기후정보 감시',
        'query': 'AI와 기후정보를 연계한 사업이 나오면 알려줘',
        'delivery_channel': 'dry-run',
    })
    result = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=True)
    titles = [m.get('title') for m in result['matches']]
    assert titles == ['AI 기후정보 분석 지원사업']


def test_watch_constraints_topic_groups_are_enforced_even_when_query_is_broad(tmp_path):
    db = tmp_path / 'phase4_constraints_topics.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-weather-constraint-1',
        'title': 'AI 기상자료 분석 지원사업',
        'summary': '인공지능으로 기상자료와 기후데이터를 분석하는 서비스를 지원합니다.',
        'url': 'https://example.com/ai-weather-constraint',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '기상자료'],
    })
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'ai-only-constraint-1',
        'title': 'AI 교육 지원사업',
        'summary': '인공지능 교육 콘텐츠 제작을 지원합니다.',
        'url': 'https://example.com/ai-only-constraint',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI'],
    })

    watch_id = phase4_watch.create_watch(con, {
        'name': 'Broad query with explicit AI+weather constraints',
        'query': 'AI 관련 사업이 나오면 알려줘',
        'delivery_channel': 'dry-run',
        'constraints': {
            'topic_groups': [sorted(vector_index.AI_TERMS), sorted(vector_index.WEATHER_TERMS)],
            'sources': [],
            'deadline': None,
            'delivery': 'dry-run',
        },
    })
    result = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=True)
    titles = [m.get('title') for m in result['matches']]
    assert titles == ['AI 기상자료 분석 지원사업']


def test_phase4_status_lists_watches_and_notifications(tmp_path):
    db = tmp_path / 'phase4_status.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    watch_id = phase4_watch.create_watch(con, {'query': '서울 사회적기업 지원사업', 'name': '서울 감시'})
    status = phase4_watch.phase4_status(con)
    assert status['watch_count'] == 1
    assert status['notification_count'] == 0
    assert status['watches'][0]['id'] == watch_id
