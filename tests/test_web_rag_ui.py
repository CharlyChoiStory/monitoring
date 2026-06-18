import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('web_app', ROOT / 'scripts' / 'web_app.py')
web_app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(web_app)
SPEC_PHASE3 = importlib.util.spec_from_file_location('web_app_phase3', ROOT / 'scripts' / 'web_app_phase3.py')
web_app_phase3 = importlib.util.module_from_spec(SPEC_PHASE3)
SPEC_PHASE3.loader.exec_module(web_app_phase3)


def test_index_ui_uses_linear_source_list_and_requested_labels():
    html = web_app.INDEX_HTML
    assert 'sticky-top' in html
    assert '<header class="sticky-top">' in html
    assert 'top-controls' in html
    assert 'source-card' in html
    assert html.index('sticky-top') < html.index('조건 일치 결과')
    assert '1). 모니터링 조건' not in html
    assert '1) 모니터링 조건' not in html
    assert '2) 전체목록/조건 일치 결과' not in html
    assert '전체목록' not in html
    assert '조건 일치 결과' in html
    assert '선택 소스 수집' not in html
    assert '전체 선택' not in html
    assert '전체 해제' not in html
    assert '모니터링 소스' in html
    assert '모니터링 조건' not in html
    assert '자연어 질문/조건' not in html
    assert '찾고 싶은 내용을 입력하세요' in html
    assert '필요한 지원사업과 조달정보를 한 번에 찾아보세요' in html
    assert 'placeholder="무엇이든 물어보세요"' in html
    assert 'aria-label="검색"' in html
    assert '법령/조례 모니터링' not in html
    assert 'grid-template-columns:440px 1fr' not in html
    assert 'font-size:16px' in html or 'font-size:17px' in html
    assert 'showAll' not in html
    assert '근거 chunk' not in html
    assert '>근거 chunk<' not in html
    assert '벡터DB chunk 검색' not in html
    assert '공지 날짜' in html
    assert '공지 사이트명' in html
    assert '기한' in html


def test_vector_rag_returns_chunks_embedding_ai_summary_for_natural_language_query():
    notices = [
        {
            'title': 'e-store 36.5 사회적기업 입점 및 공공구매 판로 지원',
            'summary': '사회적기업 제품 판매, 공공구매, 우선구매, 기획전 참여를 돕는 사업입니다.',
            'source_name': 'e-store 36.5',
            'source_kind': '사회적기업 판로',
            'organization': '한국사회적기업진흥원',
            'url': 'https://example.com/sepp',
            'search_text': 'e-store 36.5 사회적기업 입점 공공구매 판로 우선구매 기획전',
        },
        {
            'title': '일반 제조업 설비 교체 공고',
            'summary': '일반 제조 중소기업 설비 지원',
            'source_name': '기업마당',
            'source_kind': '지원사업',
            'organization': '중소벤처기업부',
            'url': 'https://example.com/normal',
            'search_text': '일반 제조업 설비 교체 지원',
        },
    ]
    result = web_app.rag_filter(notices, '사회적기업 제품을 e-store 36.5에 입점하고 공공구매 판로를 넓히고 싶어요')
    assert result['rag_engine']['vector_db'] == 'in_memory_tfidf_cosine'
    assert result['rag_engine']['chunking'] == 'notice_field_chunks'
    assert result['rag_engine']['embedding'] == 'tfidf_hash_embedding'
    assert result['ai_summary']['answer']
    assert result['matches'][0]['title'].startswith('e-store 36.5')
    assert result['matches'][0]['chunks']
    assert result['matches'][0]['ai_summary']


def test_rag_filter_excludes_irrelevant_low_score_notices():
    notices = [
        {
            'title': 'e-store 36.5 사회적기업 입점 및 공공구매 판로 지원',
            'summary': '사회적기업 제품 판매, 공공구매, 우선구매, 기획전 참여를 돕는 사업입니다.',
            'source_name': 'e-store 36.5',
            'source_kind': '사회적기업 판로',
            'organization': '한국사회적기업진흥원',
            'url': 'https://example.com/sepp',
            'search_text': 'e-store 36.5 사회적기업 입점 공공구매 판로 우선구매 기획전',
        }
    ]
    result = web_app.rag_filter(notices, '화성 탐사 로켓 엔진 냉각 시스템')
    assert result['matches'] == []
    assert '0건' in result['ai_summary']['answer']


def test_filter_button_recollects_when_selected_sources_change():
    html = web_app.INDEX_HTML
    assert 'state.selectedKey' in html
    assert 'const currentKey=sources.slice().sort().join' in html
    assert 'state.selectedKey!==currentKey' in html
    assert 'await collect();' in html


def test_notice_to_dict_exposes_required_social_enterprise_fields():
    n = web_app.make_notice(
        'bizinfo',
        '서울 돌봄 예비사회적기업 사업화 지원',
        'https://example.com/care',
        '서울 소재 예비사회적기업 대상, 돌봄 서비스 사업화 비용 최대 3천만원 지원. 신청 마감 2026-07-31.',
        org='서울특별시',
        category='사업화/돌봄'
    )
    d = web_app.notice_to_dict(n)
    for key in ['title','organization','region','target','support_field','deadline','amount','url','summary']:
        assert key in d
    assert d['region'] == '서울'
    assert '예비사회적기업' in d['target']
    assert '돌봄' in d['support_field']
    assert '2026-07-31' in d['deadline']
    assert '3천만원' in d['amount']


def test_rag_answers_social_enterprise_natural_language_intents_with_fit_judgment():
    notices = [
        {
            'title': '서울 돌봄서비스 예비사회적기업 사업화 지원',
            'summary': '서울 소재 예비사회적기업과 사회적기업의 돌봄 서비스 사업화 비용을 최대 3천만원 지원합니다. 마감 2026-07-31.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '서울특별시',
            'region': '서울',
            'target': '예비사회적기업, 사회적기업',
            'support_field': '돌봄, 사업화, 지원금',
            'deadline': '2026-07-31',
            'amount': '최대 3천만원',
            'url': 'https://example.com/seoul-care',
            'search_text': '서울 돌봄 예비사회적기업 사회적기업 사업화 지원금 3천만원',
        },
        {
            'title': '장애인 고용환경 개선 지원금',
            'summary': '장애인 고용 확대와 근무환경 개선을 위한 인건비 및 시설개선 비용을 지원합니다.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '고용노동부',
            'region': '전국',
            'target': '장애인 고용 기업, 사회적기업',
            'support_field': '장애인 고용, 인건비, 시설개선',
            'deadline': '상시/공고문 확인',
            'amount': '공고문 확인',
            'url': 'https://example.com/disabled-hire',
            'search_text': '장애인 고용 확대 인건비 시설개선 사회적기업 지원',
        },
        {
            'title': 'e-store 36.5 공공구매 판로 입점 지원',
            'summary': '사회적기업 제품의 공공구매, 우선구매, 온라인 판로 확대와 입점을 지원합니다.',
            'source_name': 'e-store 36.5',
            'source_kind': '사회적기업 판로',
            'organization': '한국사회적기업진흥원',
            'region': '전국',
            'target': '사회적기업, 예비사회적기업',
            'support_field': '공공구매, 판로, 입점',
            'deadline': '상시/공고문 확인',
            'amount': '비금전/판로지원',
            'url': 'https://example.com/sepp',
            'search_text': '사회적기업 공공구매 우선구매 판로 확대 e-store 36.5 입점',
        },
    ]
    care = web_app.rag_filter(notices, '서울에서 돌봄 서비스를 하는 예비사회적기업이 신청할 만한 사업 찾아줘.')
    assert care['matches'][0]['title'].startswith('서울 돌봄')
    assert care['matches'][0]['fit_judgment']['verdict'] in ['적합','검토']
    assert '서울' in care['matches'][0]['fit_judgment']['reasons'][0]

    disabled = web_app.rag_filter(notices, '우리 회사는 장애인 고용을 늘리려는데 받을 수 있는 지원사업 있어?')
    assert disabled['matches'][0]['title'].startswith('장애인 고용')

    market = web_app.rag_filter(notices, '공공구매나 판로 확대에 도움 되는 공고만 골라줘.')
    assert market['matches'][0]['title'].startswith('e-store 36.5')
    assert all('ai_summary' in m and 'fit_judgment' in m for m in market['matches'])


def test_amount_constraint_is_numeric_filter_not_keyword_match():
    constraints = web_app.parse_query_constraints('ai 관련 8천만원 미만 사업을 찾아줘')
    assert constraints['amount'] == {'op': 'lt', 'value': 80000000, 'text': '8천만원', 'word': '미만'}
    assert web_app.query_core_terms('ai 관련 8천만원 미만 사업을 찾아줘') == ['ai']

    notices = [
        {
            'title': 'AI 자동화 바우처 지원사업',
            'summary': 'AI 도입 및 자동화 사업화 비용을 최대 5천만원 지원합니다.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '중소벤처기업부',
            'support_field': 'AI, 디지털전환, 사업화',
            'amount': '최대 5천만원',
            'url': 'https://example.com/ai-50m',
            'search_text': 'AI 인공지능 자동화 디지털전환 사업화 지원금 5천만원',
        },
        {
            'title': 'AI 인재 실증형 창업기업 모집공고',
            'summary': 'AI 실증 사업화 비용을 최대 1억원 지원합니다.',
            'source_name': 'K-Startup 창업지원포털',
            'source_kind': '창업지원',
            'organization': '창업진흥원',
            'support_field': 'AI, 창업, 사업화',
            'amount': '최대 1억원',
            'url': 'https://example.com/ai-100m',
            'search_text': 'AI 인재 실증 창업기업 사업화 지원금 1억원',
        },
        {
            'title': 'AI 교육 멘토링 프로그램',
            'summary': 'AI 교육과 멘토링을 제공합니다. 금액은 공고문 확인.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '중소벤처기업부',
            'support_field': 'AI, 교육',
            'amount': '공고문 확인',
            'url': 'https://example.com/ai-unknown',
            'search_text': 'AI 교육 멘토링 지원',
        },
    ]
    result = web_app.rag_filter(notices, 'ai 관련 8천만원 미만 사업을 찾아줘')
    titles = [m['title'] for m in result['matches']]
    assert titles == ['AI 자동화 바우처 지원사업']


def test_g2b_contract_method_constraint_filters_procurement_notices():
    constraints = web_app.parse_query_constraints('나라장터에서 계약방법이 일반경쟁인 사업을 찾아줘')
    assert constraints['contract_method'] == ['일반경쟁']

    notices = [
        {
            'title': 'AI 시스템 구축 용역',
            'source': 'g2b',
            'source_name': '나라장터 G2B',
            'summary': '공고일반 계약방법 일반경쟁 총액계약 전자입찰',
            'search_text': '공고일반 계약방법 일반경쟁 입찰방식 전자입찰 낙찰방법 적격심사',
        },
        {
            'title': '청주공고 시설센터 구축공사',
            'source': 'g2b',
            'source_name': '나라장터 G2B',
            'summary': '공고일반 계약방법 제한경쟁 총액계약 전자입찰',
            'search_text': '계약방법 제한경쟁 입찰방식 전자입찰 낙찰방법 적격심사',
        },
    ]
    result = web_app.rag_filter(notices, '나라장터에서 계약방법이 일반경쟁인 사업을 찾아줘')
    assert [m['title'] for m in result['matches']] == ['AI 시스템 구축 용역']


def test_g2b_notice_general_fields_become_natural_language_filters():
    notices = [
        {
            'title': '청주공고 시설센터 구축공사',
            'source': 'g2b',
            'source_name': '나라장터 G2B',
            'summary': '공고일반 입찰방식 전자입찰 낙찰방법 적격심사제 계약방법 제한경쟁 계약구분 총액계약 국제입찰구분 국내입찰 재입찰여부 허용 수요기관 청주교육지원청재무관 WTO품목번호 건설공사 공사현장 충청북도 청주시 공사기간 120일 상생결제여부 아니오',
            'search_text': '입찰방식 전자입찰 낙찰방법 적격심사제 계약방법 제한경쟁 계약구분 총액계약 국제입찰구분 국내입찰 재입찰여부 허용 수요기관 청주교육지원청재무관 WTO품목번호 건설공사 공사현장 충청북도 청주시 공사기간 120일 상생결제여부 아니오',
        },
        {
            'title': 'AI 관제센터 일반경쟁 용역',
            'source': 'g2b',
            'source_name': '나라장터 G2B',
            'summary': '공고일반 입찰방식 수기입찰 낙찰방법 협상에의한계약 계약방법 일반경쟁 계약구분 단가계약 국제입찰구분 국제입찰 재입찰여부 불허 수요기관 서울특별시 WTO품목번호 정보통신용역 공사현장 서울특별시 공사기간 30일 상생결제여부 예',
            'search_text': '입찰방식 수기입찰 낙찰방법 협상 계약방법 일반경쟁 계약구분 단가계약 국제입찰 재입찰 불허 수요기관 서울특별시 정보통신용역 공사현장 서울 공사기간 30일 상생결제 예',
        },
    ]

    cases = [
        ('나라장터에서 입찰방식이 전자입찰인 공고 찾아줘', 'bid_method', ['전자입찰'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 낙찰방법이 적격심사제인 공고 찾아줘', 'award_method', ['적격심사제'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 계약구분이 총액계약인 공고 찾아줘', 'contract_type', ['총액계약'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 국내입찰인 건설공사 찾아줘', 'international_bid', ['국내입찰'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 재입찰 허용되는 공고 찾아줘', 'rebid_allowed', ['허용'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 수요기관이 청주교육지원청인 공고 찾아줘', 'demand_agency', ['청주교육지원청'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 공사현장이 충청북도 청주시인 공고 찾아줘', 'work_site', ['충청북도 청주시'], ['청주공고 시설센터 구축공사']),
        ('나라장터에서 공사기간 100일 이상인 공고 찾아줘', 'work_period_days', {'op': 'gte', 'value': 100}, ['청주공고 시설센터 구축공사']),
        ('나라장터에서 상생결제여부가 아니오인 공고 찾아줘', 'winwin_payment', ['아니오'], ['청주공고 시설센터 구축공사']),
    ]
    for query, key, expected_constraint, expected_titles in cases:
        constraints = web_app.parse_query_constraints(query)
        assert constraints['g2b_notice_general'][key] == expected_constraint
        result = web_app.rag_filter(notices, query)
        assert [m['title'] for m in result['matches']] == expected_titles


def test_result_ui_shows_required_field_labels_for_ordered_alert_service():
    html = web_app.INDEX_HTML
    for label in ['기관','지역','지원대상','지원분야','마감일','지원금액','공지 날짜','공지 사이트명','조회수','기한','URL','요약문']:
        assert f'<b>{label}:</b>' in html or f'<b>{label}</b>' in html
    # 메인 카드 타이틀이 제목 역할을 하므로 필드 그리드 안의 중복 '제목' 항목은 표시하지 않는다.
    assert '<div class="field"><b>제목:</b>' not in html
    # 조회수는 기한 필드 전에 보여 담당자가 관심도와 마감 상태를 함께 볼 수 있어야 한다.
    assert html.index('<b>조회수:</b>') < html.index('<b>기한:</b>')
    assert '카카오톡' in html
    assert '이메일' in html


def test_top_controls_balance_condition_and_sources_side_by_side():
    html = web_app.INDEX_HTML
    assert 'class="top-controls"' in html
    assert '찾고 싶은 내용을 입력하세요' in html and '모니터링 소스' in html
    assert html.index('찾고 싶은 내용을 입력하세요') < html.index('모니터링 소스') < html.index('<main class="card result-panel"')
    assert 'control-grid' in html
    assert 'grid-template-columns:minmax(0,1.45fr) minmax(310px,.85fr)' in html


def test_law_source_removed_and_default_sources_are_internal_all_sources():
    assert 'law' not in web_app.SOURCES
    assert 'law' not in web_app.DEFAULT
    assert all(src in web_app.SOURCES for src in web_app.DEFAULT)


def test_title_cleanup_and_view_count_extraction_from_noisy_listing_text():
    raw = '사업화 D-6 마감일자 2026-06-12 2026년도 창업패키지(AI 인재 실증형) 창업기업 모집공고 초기창업패키지 창업진흥원 조회 27,484'
    d = {'title': raw, 'summary': raw, 'source': 'kstartup'}
    web_app.normalize_display_fields(d)
    assert d['display_title'] == '2026년도 창업패키지(AI 인재 실증형) 창업기업 모집공고 초기창업패키지'
    assert d['view_count'] == '27,484'


def test_disability_employment_query_does_not_match_generic_procurement():
    notices = [
        {
            'title': '학교장터 물품·용역 공급 기회 모니터링',
            'summary': '교육·돌봄·지역 서비스 사회적기업이 학교 조달 수요와 공급 공고를 확인합니다.',
            'source_name': '학교장터 S2B',
            'source_kind': '학교 조달',
            'organization': '한국교직원공제회',
            'target': '사회적기업',
            'support_field': '돌봄',
            'search_text': '학교장터 돌봄 사회적기업 조달'
        },
        {
            'title': '장애인 고용환경 개선 지원금',
            'summary': '장애인 고용 확대와 근무환경 개선을 위한 인건비 및 시설개선 비용을 지원합니다.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '고용노동부',
            'target': '장애인 고용 기업, 사회적기업',
            'support_field': '장애인 고용, 인건비',
            'deadline': '상시/공고문 확인',
            'amount': '공고문 확인',
            'url': 'https://example.com/disabled-hire',
            'search_text': '장애인 고용 확대 인건비 시설개선 사회적기업 지원'
        },
    ]
    result = web_app.rag_filter(notices, '우리 회사는 장애인 고용을 늘리려는데 받을 수 있는 지원사업 있어?')
    titles = [m['title'] for m in result['matches']]
    assert '장애인 고용환경 개선 지원금' in titles
    assert '학교장터 물품·용역 공급 기회 모니터링' not in titles


def test_procurement_source_words_and_korean_particles_are_not_relevance_evidence():
    query = '나라장터에서 장애인을 위한 사업 찾아줘'
    assert web_app.raw_tokens(query) == ['나라장터', '장애인', '위한', '사업', '찾아줘']
    assert web_app.query_topic_terms(query) == ['장애인']
    notices = [
        {
            'source': 'g2b',
            'title': '자본시장통합시스템 재구축 사업계획 수립을 위한 AI의 시스템 개발 활용도 검증 사업',
            'summary': '나라장터 입찰공고 API 수집 / 용역 / 80,000,000원 / 중소기업은행',
            'source_name': '나라장터 G2B',
            'source_kind': '조달/입찰',
            'organization': '중소기업은행',
            'support_field': '디지털전환',
            'search_text': '나라장터 G2B 조달 입찰 용역 AI 시스템 개발 사업 위한',
        },
        {
            'source': 'g2b',
            'title': '장애인 편의시설 실태조사 및 개선방안 연구 용역',
            'summary': '장애인 접근성, 편의시설 개선을 위한 연구 용역입니다.',
            'source_name': '나라장터 G2B',
            'source_kind': '조달/입찰',
            'organization': '보건복지부',
            'support_field': '복지 연구',
            'search_text': '나라장터 장애인 편의시설 접근성 개선 연구 용역',
        },
    ]
    result = web_app.rag_filter(notices, query)
    titles = [m['title'] for m in result['matches']]
    assert '장애인 편의시설 실태조사 및 개선방안 연구 용역' in titles
    assert all('장애인' in (m.get('title','') + m.get('summary','') + m.get('search_text','')) for m in result['matches'])
    assert '자본시장통합시스템 재구축 사업계획 수립을 위한 AI의 시스템 개발 활용도 검증 사업' not in titles


def test_page_hides_engine_card_and_keyword_pills():
    html = web_app.INDEX_HTML
    assert '<span>RAG 엔진</span>' not in html
    assert 'id="engine"' not in html
    assert '<div id="terms"></div>' not in html
    assert "$('terms').innerHTML" not in html


def test_public_purchase_results_exclude_demo_watch_items_and_normalize_display_fields():
    notices = [
        {
            'title': '벤처나라 상품 지정·기관추천 공고 모니터링',
            'summary': '사회적기업·소셜벤처의 공공조달 판로 진입을 확인합니다. ※ 사이트 구조/API 제한 시 데모용 감시 항목으로 표시됩니다.',
            'source': 'venture_nara',
            'source_name': '벤처나라',
            'organization': '조달청',
            'url': 'https://shop.g2b.go.kr',
            'support_field': '공공구매/판로',
            'is_demo_watch_item': True,
            'search_text': '벤처나라 공공구매 판로 모니터링 데모용 감시 항목',
        },
        {
            'title': '판로ㆍ해외진출 D-12 마감일자 2026-06-18 2026년도 조달청 벤처나라 입점 기관추천 참가기업 모집공고',
            'summary': '창업기업의 벤처나라 입점과 공공조달 판로 확대를 지원합니다.',
            'source': 'kstartup',
            'source_name': 'K-Startup',
            'organization': '창업진흥원',
            'url': 'https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do?schM=view&pbancSn=177686',
            'published_at': '',
            'deadline': '공고문 확인',
            'support_field': '공공구매/판로',
            'search_text': '벤처나라 입점 기관추천 공공구매 판로 확대 마감일자 2026-06-18 창업진흥원',
        },
    ]
    result = web_app.rag_filter(notices, '공공구매나 판로 확대에 도움 되는 공고만 골라줘')
    titles = [m['title'] for m in result['matches']]
    assert not any('모니터링' in t for t in titles)
    assert result['matches'][0]['url'].startswith('https://www.k-startup.go.kr/web/contents/')
    assert result['matches'][0]['deadline'] == '2026-06-18'
    assert result['matches'][0]['display_deadline'] == '2026-06-18'
    assert result['matches'][0]['display_url_label'] == '원문 보기'


def test_result_ui_uses_display_fields_not_placeholders():
    html = web_app.INDEX_HTML
    assert "display_organization" in html
    assert "display_published_at" in html
    assert "display_deadline" in html
    assert "is_demo_watch_item" in html
    assert '데모용 감시 항목' not in html


def test_collectors_do_not_use_sample_or_fixture_fallbacks():
    src = pathlib.Path(ROOT / 'scripts' / 'web_app.py').read_text(encoding='utf-8')
    assert 'SAMPLE=' not in src
    assert 'fixture_bizinfo' not in src
    assert 'bizinfo_sample.xml' not in src
    assert '데모용 감시 항목' not in src
    assert 'or fixture_bizinfo()' not in src


def test_generic_fetch_returns_empty_when_no_real_links(monkeypatch):
    monkeypatch.setattr(web_app, 'safe_get', lambda url: '<html><body><p>공지 없음</p></body></html>')
    notices, err = web_app.generic_fetch('sepp', 5)
    assert notices == []


def test_results_sort_active_deadlines_before_expired_and_mark_status():
    notices = [
        {
            'title': '지난 공고 사회적기업 판로 지원',
            'summary': '사회적기업 판로 지원. 마감 2026-05-01.',
            'source_name': '기업마당 Bizinfo',
            'organization': '중소벤처기업부',
            'deadline': '2026-05-01',
            'support_field': '판로',
            'search_text': '사회적기업 판로 지원 마감 2026-05-01',
            'url': 'https://example.com/old',
        },
        {
            'title': '진행중 공고 사회적기업 판로 지원',
            'summary': '사회적기업 판로 지원. 마감 2026-07-31.',
            'source_name': '기업마당 Bizinfo',
            'organization': '중소벤처기업부',
            'deadline': '2026-07-31',
            'support_field': '판로',
            'search_text': '사회적기업 판로 지원 마감 2026-07-31',
            'url': 'https://example.com/new',
        },
    ]
    result = web_app.rag_filter(notices, '사회적기업 판로 지원')
    assert result['matches'][0]['title'].startswith('진행중')
    assert result['matches'][0]['deadline_status']['status'] == 'open'
    assert result['matches'][-1]['deadline_status']['status'] == 'expired'
    assert '기한이 지난 항목' in result['ai_summary']['answer']


def test_result_ui_has_readable_grouped_cards_and_expired_section():
    html = web_app.INDEX_HTML
    assert '기한이 남은 결과' in html
    assert '기한이 지난 결과' in html
    assert 'result-head' in html
    assert 'field-grid' in html
    assert 'ai-box' in html
    assert 'deadlineStatus' in html
    assert 'notice-fields' not in html


if __name__ == '__main__':
    test_index_ui_uses_linear_source_list_and_requested_labels()
    test_vector_rag_returns_chunks_embedding_ai_summary_for_natural_language_query()
    test_rag_filter_excludes_irrelevant_low_score_notices()
    test_filter_button_recollects_when_selected_sources_change()
    test_notice_to_dict_exposes_required_social_enterprise_fields()
    test_rag_answers_social_enterprise_natural_language_intents_with_fit_judgment()
    test_result_ui_shows_required_field_labels_for_ordered_alert_service()
    test_disability_employment_query_does_not_match_generic_procurement()
    test_page_hides_engine_card_and_keyword_pills()
    test_public_purchase_results_exclude_demo_watch_items_and_normalize_display_fields()
    test_result_ui_uses_display_fields_not_placeholders()


def test_infer_sources_routes_nara_jangteo_query_to_procurement_only():
    sources, reason = web_app.infer_sources_from_query('나라 장터에서 ai 관련 도입 내역을 찾아줘')
    assert sources == ['g2b']
    assert '조달' in reason or '나라장터' in reason
    assert 'kstartup' not in sources


def test_infer_sources_routes_named_kstartup_query_to_kstartup_only():
    sources, reason = web_app.infer_sources_from_query('K-Startup 초기창업패키지 AI 공고 찾아줘')
    assert sources == ['kstartup']
    assert '특정 사이트' in reason


def test_source_name_synonyms_route_to_expected_sites():
    cases = [
        ('중소벤처기업부 지원사업을 찾아줘', ['bizinfo']),
        ('기업 마당 공고 중 AI 지원사업 알려줘', ['bizinfo']),
        ('창업진흥원 창업지원 포털에서 사회적기업 창업 공고 찾아줘', ['kstartup']),
        ('나라장터 국가 종합전자 조달에서 AI 발주 찾아줘', ['g2b']),
        ('조달청 나라 장터 공공조달 정보 찾아줘', ['g2b']),
    ]
    for query, expected in cases:
        sources, reason = web_app.infer_sources_from_query(query)
        assert sources == expected, query
        assert '특정 사이트' in reason or '조달' in reason or '나라장터' in reason


def test_phase3_explicit_source_filter_understands_source_synonyms():
    cases = [
        ('중소 벤처 기업부 지원사업', 'bizinfo'),
        ('기업 마당 AI 바우처', 'bizinfo'),
        ('창업지원포털 초기창업패키지', 'kstartup'),
        ('창업진흥원 K Startup 공고', 'kstartup'),
        ('국가종합전자조달 AI 용역', 'g2b'),
        ('나라 장터 조달청 발주', 'g2b'),
    ]
    for query, expected in cases:
        filters = web_app_phase3.explicit_source_filter(query)
        assert filters.get('source') == expected, query


def test_g2b_ai_procurement_query_filters_out_irrelevant_procurement_results():
    notices = [
        {
            'source': 'g2b',
            'title': '2026년 112요원 간이 근무복 구매',
            'summary': '나라장터 입찰공고 API 수집 / 물품 / 171,803,520원 / 경찰청',
            'source_name': '나라장터 G2B',
            'source_kind': '조달/입찰',
            'organization': '경찰청',
            'category': '물품',
            'search_text': '근무복 춘추복 피복 물품 경찰청 조달 입찰 나라장터',
            'url': 'https://example.com/uniform',
        },
        {
            'source': 'g2b',
            'title': 'AI 기반 민원 상담 챗봇 및 데이터 분석 플랫폼 구축 용역',
            'summary': '인공지능 AI 챗봇, 데이터 분석, 자동화 플랫폼 구축을 위한 나라장터 발주 공고입니다.',
            'source_name': '나라장터 G2B',
            'source_kind': '조달/입찰',
            'organization': '서울특별시',
            'category': '용역',
            'support_field': '디지털전환, AI, 데이터',
            'search_text': 'AI 인공지능 챗봇 데이터 분석 자동화 플랫폼 구축 용역 발주 나라장터 입찰',
            'url': 'https://example.com/ai-chatbot',
        },
        {
            'source': 'g2b',
            'title': '2026 대구치맥페스티벌 경호 경비 용역',
            'summary': '나라장터 입찰공고 API 수집 / 용역 / 축제 경호 경비',
            'source_name': '나라장터 G2B',
            'source_kind': '조달/입찰',
            'organization': '한국치맥산업협회',
            'category': '용역',
            'search_text': '축제 경호 경비 용역 조달 입찰 나라장터',
            'url': 'https://example.com/security',
        },
    ]
    result = web_app.rag_filter(notices, '나라장터에서 ai 관련 발주 정보를 찾아주세요')
    titles = [m['title'] for m in result['matches']]
    assert titles == ['AI 기반 민원 상담 챗봇 및 데이터 분석 플랫폼 구축 용역']
    assert 'ai' in ' '.join(result['matches'][0]['hits']).lower() or '인공지능' in ' '.join(result['matches'][0]['hits'])


def test_procurement_fallback_does_not_self_match_user_query_echo():
    notices = [
        {
            'source': 'venture_nara',
            'title': "벤처나라에서 '나라장터에서 ai 관련 발주 정보를 찾아주세요' 공공구매·상품 도입 내역 확인",
            'summary': "질문에 포함된 '나라장터에서 ai 관련 발주 정보를 찾아주세요' 기준으로 원문 검색에서 확인해야 하는 결과입니다.",
            'source_name': '벤처나라',
            'source_kind': '공공구매/판로',
            'organization': '조달청',
            'category': '공공구매/판로',
            'search_text': "벤처나라에서 '나라장터에서 ai 관련 발주 정보를 찾아주세요' 공공구매 상품 도입 내역 확인",
            'url': 'https://example.com/fallback',
        }
    ]
    result = web_app.rag_filter(notices, '나라장터에서 ai 관련 발주 정보를 찾아주세요')
    assert result['matches'] == []


def test_compound_topic_query_requires_all_core_concepts():
    notices = [
        {
            'title': 'AI 인재 실증형 창업기업 모집공고',
            'summary': 'AI 기술 실증과 사업화를 지원합니다. 창업기업의 서비스 고도화를 돕습니다.',
            'source_name': 'K-Startup',
            'source_kind': '창업지원',
            'organization': '창업진흥원',
            'support_field': 'AI, 창업, 사업화',
            'url': 'https://example.com/ai-only',
            'search_text': 'AI 인공지능 실증 창업 사업화',
        },
        {
            'title': 'AI 기반 기상정보 활용 서비스 개발 지원',
            'summary': '인공지능과 기상정보, 날씨 데이터, 기후 데이터를 연계한 서비스 개발 사업입니다.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '중소벤처기업부',
            'support_field': 'AI, 기상정보, 데이터',
            'url': 'https://example.com/ai-weather',
            'search_text': 'AI 인공지능 기상정보 날씨 기후 데이터 연계 서비스',
        },
        {
            'title': '기상정보 데이터 개방 사업',
            'summary': '날씨와 기후 데이터를 활용하는 서비스 사업입니다.',
            'source_name': '기업마당 Bizinfo',
            'source_kind': '지원사업',
            'organization': '기상청',
            'support_field': '기상정보, 데이터',
            'url': 'https://example.com/weather-only',
            'search_text': '기상정보 날씨 기후 데이터',
        },
    ]
    result = web_app.rag_filter(notices, 'ai와 기상정보를 연계한 사업')
    assert [m['title'] for m in result['matches']] == ['AI 기반 기상정보 활용 서비스 개발 지원']



def test_natural_language_constraints_apply_region_target_exclusion_and_deadline_window():
    import datetime as dt
    soon=(dt.date.today()+dt.timedelta(days=20)).isoformat()
    late=(dt.date.today()+dt.timedelta(days=55)).isoformat()
    notices=[
        {
            'title':'서울 예비사회적기업 AI 사업화 지원',
            'summary':'서울 소재 예비사회적기업의 AI 서비스 사업화를 지원합니다.',
            'region':'서울','target':'예비사회적기업','support_field':'AI 사업화','deadline':soon,
            'source_name':'기업마당','source_kind':'지원사업','search_text':'서울 예비사회적기업 AI 사업화 지원',
        },
        {
            'title':'서울 예비사회적기업 AI 교육 지원',
            'summary':'서울 소재 예비사회적기업 대상 AI 교육 과정입니다.',
            'region':'서울','target':'예비사회적기업','support_field':'AI 교육','deadline':soon,
            'source_name':'기업마당','source_kind':'지원사업','search_text':'서울 예비사회적기업 AI 교육',
        },
        {
            'title':'부산 예비사회적기업 AI 사업화 지원',
            'summary':'부산 소재 예비사회적기업 대상 AI 사업화.',
            'region':'부산','target':'예비사회적기업','support_field':'AI 사업화','deadline':soon,
            'source_name':'기업마당','source_kind':'지원사업','search_text':'부산 예비사회적기업 AI 사업화',
        },
        {
            'title':'서울 중소기업 AI 사업화 지원',
            'summary':'서울 소재 중소기업 대상 AI 사업화.',
            'region':'서울','target':'중소기업','support_field':'AI 사업화','deadline':soon,
            'source_name':'기업마당','source_kind':'지원사업','search_text':'서울 중소기업 AI 사업화',
        },
        {
            'title':'서울 예비사회적기업 AI 장기 과제',
            'summary':'서울 예비사회적기업 대상 AI 사업화 장기 과제.',
            'region':'서울','target':'예비사회적기업','support_field':'AI 사업화','deadline':late,
            'source_name':'기업마당','source_kind':'지원사업','search_text':'서울 예비사회적기업 AI 사업화',
        },
    ]
    q='서울 소재 예비사회적기업 대상 교육 제외하고 30일 이내 마감되는 AI 지원사업 찾아줘'
    result=web_app.rag_filter(notices,q)
    assert [m['title'] for m in result['matches']]==['서울 예비사회적기업 AI 사업화 지원']
    assert web_app.query_core_terms(q)==['ai']


def test_g2b_search_shortcut_surfaces_when_api_collection_is_unavailable():
    notices,err=web_app.generic_fetch('g2b',3,'나라장터에서 ai 관련 사업을 찾아줘')
    assert notices
    d=web_app.notice_to_dict(notices[0])
    assert d.get('is_search_shortcut') is True
    result=web_app.rag_filter([d],'나라장터에서 ai 관련 사업을 찾아줘')
    assert result['matches']
    assert result['matches'][0]['is_search_shortcut'] is True
    assert '원문 검색' in result['ai_summary']['answer'] or '원문' in result['ai_summary']['answer']
