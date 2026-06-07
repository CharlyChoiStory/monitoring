import sys
sys.path.insert(0, 'src')

from se_monitor.collectors import g2b


def test_g2b_ai_query_scans_beyond_first_limit(monkeypatch):
    monkeypatch.setenv('G2B_SERVICE_KEY', 'dummy-service-key')
    calls = []

    def fake_get_json(url, params):
        calls.append(dict(params))
        page = params.get('pageNo')
        if page == 1:
            items = [
                {
                    'bidNtceNo': f'N{i}',
                    'bidNtceOrd': '000',
                    'bidNtceNm': f'일반 시설관리 용역 {i}',
                    'ntceInsttNm': '테스트기관',
                    'bidNtceDt': '2026-06-01 09:00:00',
                    'bidClseDt': '2026-06-30 18:00:00',
                }
                for i in range(100)
            ]
        else:
            items = [
                {
                    'bidNtceNo': 'AI-1',
                    'bidNtceOrd': '000',
                    'bidNtceNm': 'AI 활용 상품가격 모니터링 지표 작성 연구 사업',
                    'ntceInsttNm': '국가데이터처',
                    'bidNtceDt': '2026-06-02 09:00:00',
                    'bidClseDt': '2026-06-20 18:00:00',
                }
            ]
        return {'response': {'body': {'items': items}}}, ''

    monkeypatch.setattr(g2b, '_get_json', fake_get_json)

    notices = g2b.fetch(limit=1, criteria='나라장터에서 ai 관련 사업 검색')

    assert len(notices) == 1
    assert notices[0].title == 'AI 활용 상품가격 모니터링 지표 작성 연구 사업'
    assert max(call['pageNo'] for call in calls) >= 2


def test_g2b_ai_keyword_does_not_match_inside_english_words():
    assert g2b._keyword_score('High-Repetition-Rate Stabilization Laser', ['AI']) == 0
    assert g2b._keyword_score('AI기반 질의응답 솔루션 도입', ['AI']) == 1
    assert g2b._keyword_score('RAG기반 AI 질의응답 솔루션 도입', ['AI']) == 1


def test_g2b_compound_query_requires_all_concepts():
    groups = g2b._keyword_groups('ai와 기상정보를 연계한 사업')
    assert g2b._groups_match('AI 기반 탄소 데이터 정제 알고리즘 개발 용역', groups) is False
    assert g2b._groups_match('AI와 기상정보를 연계한 날씨 예측 플랫폼 구축', groups) is True
