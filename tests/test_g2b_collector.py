import sys
sys.path.insert(0, 'src')
sys.path.insert(0, 'scripts')

from se_monitor.collectors import g2b
from web_app import notice_to_dict, parse_query_constraints, notice_satisfies_constraints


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


def test_g2b_contract_method_only_query_does_not_use_method_as_title_keyword(monkeypatch):
    monkeypatch.setenv('G2B_SERVICE_KEY', 'dummy-service-key')
    calls = []

    def fake_get_json(url, params):
        calls.append(dict(params))
        return {'response': {'body': {'items': [
            {
                'bidNtceNo': 'LIMITED-1',
                'bidNtceOrd': '000',
                'bidNtceNm': '청사 시설개선 공사',
                'ntceInsttNm': '테스트기관',
                'bidNtceDt': '2026-06-01 09:00:00',
                'bidClseDt': '2026-06-30 18:00:00',
                'cntrctCnclsMthdNm': '제한경쟁',
            }
        ]}}}, ''

    monkeypatch.setattr(g2b, '_get_json', fake_get_json)

    notices = g2b.fetch(limit=1, criteria='나라장터에서 계약방법이 제한경쟁인 공고')

    assert len(notices) == 1
    assert notices[0].title == '청사 시설개선 공사'
    assert '제한경쟁' in notices[0].summary
    assert calls
    assert all('bidNtceNm' not in call for call in calls)


def test_g2b_structured_notice_fields_self_test_all_supported_queries():
    item = {
        'bidNtceNo': 'STRUCT-1',
        'bidNtceOrd': '000',
        'bidNtceNm': '청주시 교육시설 개선 건설공사',
        'ntceInsttNm': '충청북도교육청',
        'dminsttNm': '청주교육지원청',
        'bidNtceDt': '2026-06-01 09:00:00',
        'bidClseDt': '2026-06-30 18:00:00',
        'bidMethdNm': '전자입찰',
        'sucsfbidMthdNm': '적격심사제',
        'cntrctCnclsMthdNm': '제한경쟁',
        'cntrctCnclsStleNm': '총액계약',
        'intrbidYn': '국내입찰',
        'rbidPermsnYn': '재입찰 허용',
        'cstrnWorkTypeNm': '건설공사',
        'cstrnWorkRgnNm': '충청북도 청주시',
        'cstrnTerm': '120일',
        'winwinPaymntYn': '아니오',
    }
    doc = notice_to_dict(g2b._notice_from_bid(item))
    queries = [
        ('입찰방식이 전자입찰인 공고', ('g2b_notice_general', 'bid_method', ['전자입찰'])),
        ('낙찰방법이 적격심사제인 공고', ('g2b_notice_general', 'award_method', ['적격심사제'])),
        ('계약방법이 제한경쟁인 공고', ('contract_method', None, ['제한경쟁'])),
        ('계약구분이 총액계약인 공고', ('g2b_notice_general', 'contract_type', ['총액계약'])),
        ('국내입찰인 공고', ('g2b_notice_general', 'international_bid', ['국내입찰'])),
        ('재입찰 허용되는 공고', ('g2b_notice_general', 'rebid_allowed', ['허용'])),
        ('수요기관이 청주교육지원청인 공고', ('g2b_notice_general', 'demand_agency', ['청주교육지원청'])),
        ('건설공사 공고', ('g2b_notice_general', 'wto_item', ['건설공사'])),
        ('공사현장이 충청북도 청주시인 공고', ('g2b_notice_general', 'work_site', ['충청북도 청주시'])),
        ('공사기간 100일 이상인 공고', ('g2b_notice_general', 'work_period_days', {'op': 'gte', 'value': 100})),
        ('상생결제여부가 아니오인 공고', ('g2b_notice_general', 'winwin_payment', ['아니오'])),
    ]
    for query, expected in queries:
        constraints = parse_query_constraints(query)
        group, key, value = expected
        if group == 'contract_method':
            assert constraints[group] == value, query
        elif key == 'work_period_days':
            assert constraints[group][key] == value, query
        else:
            assert constraints[group][key] == value, query
        assert notice_satisfies_constraints(doc, constraints), query
