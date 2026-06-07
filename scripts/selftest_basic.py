#!/usr/bin/env python3
"""Basic dependency-free self test for the monitoring web app.

Checks:
- module imports and key normalizers
- server health
- source routing
- G2B AI query collect/filter regression
- composite topic AND-style expectation on synthetic notices
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))

BASE = 'http://127.0.0.1:8091'


def assert_true(cond, msg):
    if not cond:
        raise AssertionError(msg)


def post(path, obj, timeout=80):
    data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        assert_true(r.status == 200, f'{path} HTTP {r.status}')
        return json.loads(r.read().decode('utf-8'))


def get(path, timeout=10):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        assert_true(r.status == 200, f'{path} HTTP {r.status}')
        return json.loads(r.read().decode('utf-8'))


def wait_health():
    last = None
    for _ in range(20):
        try:
            return get('/api/health')
        except Exception as e:
            last = e
            time.sleep(0.5)
    raise RuntimeError(f'health failed: {last}')


def test_import_and_normalizers():
    from se_monitor.collectors import g2b
    import scripts.web_app as w
    q = '나라장터에서 ai관련 사업을 찾아'
    kws = g2b._compact_keywords(q)
    terms = w.query_topic_terms(q)
    assert_true('AI' in kws or 'ai' in [x.lower() for x in kws], f'AI keyword missing: {kws}')
    assert_true('ai관련' not in terms, f'query_topic_terms leaked ai관련: {terms}')
    assert_true(terms == ['ai'], f'expected only ai topic term, got {terms}')


def test_health_and_sources():
    health = wait_health()
    assert_true(health.get('ok') is True, f'health not ok: {health}')
    sources = get('/api/sources').get('sources', {})
    for key in ['g2b', 'bizinfo', 'kstartup']:
        assert_true(key in sources, f'missing source {key}')


def test_g2b_ai_query_not_zero():
    q = "나라장터에서 ai관련 사업을 찾아"
    route = post('/api/infer-sources', {"criteria": q})
    assert_true("g2b" in route.get("sources", []), route)
    collect = post("/api/collect", {"criteria": q, "sources": route.get("sources"), "limit": 20})
    notices = collect.get("notices") or []
    assert_true(bool(notices), collect.get("status"))
    filt = post("/api/filter", {"criteria": q, "notices": notices})
    matches = filt.get("matches") or []
    assert_true(bool(matches), {"terms": filt.get("terms"), "status": collect.get("status")})
    joined = " ".join(str(m.get("title", "")) + " " + str(m.get("summary", "")) for m in matches).lower()
    assert_true("ai" in joined or "인공지능" in joined, [m.get("title") for m in matches[:5]])


def test_bio_query_excludes_social_only_false_positive():
    q = "바이오"
    collect = post("/api/collect", {"criteria": q, "sources": ["bizinfo", "kstartup", "g2b", "kakaoimpact"], "limit": 20})
    notices = collect.get("notices") or []
    assert_true(bool(notices), collect.get("status"))
    filt = post("/api/filter", {"criteria": q, "notices": notices})
    matches = filt.get("matches") or []
    assert_true(bool(matches), {"terms": filt.get("terms"), "status": collect.get("status")})
    bad = [m.get("title", "") for m in matches if "바이오" not in (str(m.get("title", "")) + " " + str(m.get("summary", "")) + " " + str(m.get("search_text", ""))).lower() and "bio" not in (str(m.get("title", "")) + " " + str(m.get("summary", "")) + " " + str(m.get("search_text", ""))).lower()]
    assert_true(not bad, bad[:5])


def test_composite_topic_synthetic_gate_expectation():
    # If the app has AND-style core topic gating, only the first notice should pass.
    # This catches the user's complaint: AI-only results should not pass for "AI + 기상정보".
    q = 'ai와 기상정보'
    notices = [
        {
            'source': 'g2b', 'source_name': '나라장터 G2B', 'title': 'AI 기반 기상정보 분석 플랫폼 구축',
            'summary': '인공지능으로 기상정보와 날씨 데이터를 분석하는 사업', 'organization': '테스트기관',
            'category': '입찰공고', 'url': 'https://example.com/ok', 'published_at': '2026-06-01', 'deadline': '2026-12-31',
            'search_text': 'AI 인공지능 기상정보 날씨 데이터'
        },
        {
            'source': 'g2b', 'source_name': '나라장터 G2B', 'title': 'AI 기반 법률정보 통합 검색 서비스',
            'summary': '인공지능 법률 검색 사업', 'organization': '테스트기관',
            'category': '입찰공고', 'url': 'https://example.com/ai-only', 'published_at': '2026-06-01', 'deadline': '2026-12-31',
            'search_text': 'AI 인공지능 법률정보 검색'
        },
    ]
    filt = post('/api/filter', {'criteria': q, 'notices': notices})
    titles = [m.get('title') for m in filt.get('matches', [])]
    assert_true('AI 기반 기상정보 분석 플랫폼 구축' in titles, f'composite matching notice missing: {titles}')
    assert_true('AI 기반 법률정보 통합 검색 서비스' not in titles, f'AI-only notice leaked into composite query: {titles}')


def main():
    tests = [
        test_import_and_normalizers,
        test_health_and_sources,
        test_g2b_ai_query_not_zero,
        test_bio_query_excludes_social_only_false_positive,
        test_composite_topic_synthetic_gate_expectation,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f'PASS {t.__name__}')
        except Exception as e:
            failed += 1
            print(f'FAIL {t.__name__}: {type(e).__name__}: {e}')
    if failed:
        print(f'FAILED {failed}/{len(tests)}')
        raise SystemExit(1)
    print(f'OK {len(tests)} basic selftests passed')


if __name__ == '__main__':
    main()
