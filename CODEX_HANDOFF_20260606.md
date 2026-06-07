# Codex 인수인계 — 사회적기업 지원사업·조달정보 AI 검색 MVP

작성일: 2026-06-06 KST  
프로젝트 경로: `/opt/data/workspace/social_enterprise_monitoring_mvp`  
실행 서버: `python3 scripts/web_app.py --host 0.0.0.0 --port 8091`  
로컬 확인: `http://127.0.0.1:8091/`  
공개 프리뷰 기준: `http://187.127.106.130:8090/social_enterprise_monitoring_mvp/`는 정적 파일/산출물 다운로드용이며, 웹앱 자체는 현재 8091 포트에서 실행됨.

> 보안 주의: 과거 대화/환경에 credentials가 포함되었을 수 있으나, 이 문서에는 키/토큰/비밀번호/접속 문자열을 기록하지 않는다. 필요한 경우 `.env`는 로컬에서만 확인하고 외부 공유 금지.

---

## 1. 이번 세션에서 완료한 작업

### 1) 메인 UI 문구를 사용자 관점으로 변경

파일: `scripts/web_app.py`

기존 웹페이지 상단 문구:

- 제목: `사회적기업 공고 모니터링 RAG`
- 설명: `질문에 사이트명이 있으면 해당 소스 중심으로, 없으면 기본 전체 소스에서 공고와 조달 정보를 찾아 AI 요약까지 제공합니다.`
- 입력 라벨: `모니터링 조건 · 자연어 질문/조건`

변경 후:

- 브라우저 title: `사회적기업 지원사업·조달정보 AI 검색`
- 화면 제목: `필요한 지원사업과 조달정보를 한 번에 찾아보세요`
- 설명: `궁금한 내용을 평소 말하듯 입력하면 기업마당, K-Startup, 나라장터 등에서 관련 공고를 찾고 핵심 내용과 확인 포인트를 AI가 정리해 드립니다.`
- 입력 라벨: `찾고 싶은 내용을 입력하세요`

검증 결과:

```text
NEW 필요한 지원사업과 조달정보를 한 번에 찾아보세요 True
NEW 궁금한 내용을 평소 말하듯 입력하면 기업마당, K-Startup, 나라장터 등에서 관련 공고를 찾고 핵심 내용과 확인 포인트를 AI가 정리해 드립니다. True
NEW 찾고 싶은 내용을 입력하세요 True
OLD 사회적기업 공고 모니터링 RAG False
OLD 질문에 사이트명이 있으면 해당 소스 중심으로 False
OLD 모니터링 조건 · 자연어 질문/조건 False
```

### 2) 복합 주제어 AND 게이트 구현

사용자 이슈:

- `ai와 기상정보를 연계한 사업`으로 검색하면 AI 관련 결과는 나오지만 기상정보와 관련 없는 결과가 통과함.

원인:

- 기존 RAG 필터가 핵심어 중 하나만 맞아도 통과하는 OR 성격으로 동작.
- `AI`만 있는 항목이 `기상정보` 조건 없이도 통과.

수정 파일: `scripts/web_app.py`

주요 위치:

- `CONCEPT_SYNONYMS`: line 약 471
- `concept_group_for_term()`: line 약 476
- `notice_has_core_topic()`: line 약 486
- `rag_filter()` 내부 intent/core topic gate: line 약 665

추가된 개념 그룹:

```python
CONCEPT_SYNONYMS={
    'ai':['ai','인공지능','생성ai','생성형ai','머신러닝','machinelearning','ml','딥러닝'],
    '기상정보':['기상정보','기상','날씨','기후','기상데이터','기상자료','기상청','기후데이터','기후정보','예보','강수','온도','폭염','한파'],
}
```

의도:

- `ai와 기상정보`처럼 복수 핵심 개념이 있는 경우 각 개념 그룹을 모두 만족해야 통과.
- 단, `장애인 고용` 같은 강한 의도 쿼리는 기존 strong intent 판정으로 유지.
- `디지털전환` intent는 너무 넓어서 복합 주제어 AND를 우회하지 않도록 `intent_gate`에서 제외.

### 3) 회귀 테스트 보강

파일: `tests/test_web_rag_ui.py`

추가/수정된 테스트:

- `test_compound_topic_query_requires_all_core_concepts()`
  - `AI`만 있는 항목 제외
  - `기상정보`만 있는 항목 제외
  - `AI + 기상정보` 둘 다 있는 항목만 통과
- UI 문구 기대값 변경
  - `모니터링 조건`, `자연어 질문/조건`이 없어야 함
  - `찾고 싶은 내용을 입력하세요`, `필요한 지원사업과 조달정보를 한 번에 찾아보세요`가 있어야 함

---

## 2. 현재 검증 상태

### 통과

문법 검사:

```bash
python3 -m py_compile scripts/web_app.py tests/test_web_rag_ui.py
```

결과: 통과.

수동 함수 검증:

```text
['AI 기반 기상정보 활용 서비스 개발 지원']
OK compound AND
```

서버 재시작 및 HTML 검증:

- 서버 PID는 세션마다 다름.
- 현재 `python3 scripts/web_app.py --host 0.0.0.0 --port 8091`로 실행.
- `/api/health` HTTP 200 확인.
- 메인 HTML 새 문구 반영 확인.

### 제한/주의

현재 시스템 Python에는 `pytest` 모듈이 없음:

```text
/usr/bin/python3: No module named pytest
```

따라서 pytest 전체 실행은 불가했고, fixture가 필요 없는 테스트 함수만 직접 호출함.

직접 호출 시 통과한 항목 예:

- `test_amount_constraint_is_numeric_filter_not_keyword_match`
- `test_collectors_do_not_use_sample_or_fixture_fallbacks`
- `test_compound_topic_query_requires_all_core_concepts`
- `test_disability_employment_query_does_not_match_generic_procurement`
- `test_filter_button_recollects_when_selected_sources_change`
- `test_g2b_ai_procurement_query_filters_out_irrelevant_procurement_results`
- `test_index_ui_uses_linear_source_list_and_requested_labels`
- `test_infer_sources_routes_named_kstartup_query_to_kstartup_only`

직접 호출에서 확인된 기존 충돌:

- `test_generic_fetch_returns_empty_when_no_real_links`는 `monkeypatch` fixture 필요로 직접 호출 불가.
- `test_infer_sources_routes_nara_jangteo_query_to_procurement_only`는 기대값이 `['g2b', 'venture_nara', 's2b']`이나 현재 실제 코드 정책은 검증된 소스 중심으로 달라졌을 가능성이 있음. Codex가 현재 제품 정책을 확인해 테스트 기대값을 조정할지, 소스 추론을 복구할지 결정 필요.

---

## 3. 서버 실행/검증 명령

프로젝트 경로:

```bash
cd /opt/data/workspace/social_enterprise_monitoring_mvp
```

문법 검사:

```bash
python3 -m py_compile scripts/web_app.py tests/test_web_rag_ui.py src/se_monitor/collectors/g2b.py
```

서버 실행:

```bash
python3 scripts/web_app.py --host 0.0.0.0 --port 8091
```

헬스 체크:

```bash
curl -fsS http://127.0.0.1:8091/api/health
```

HTML 문구 확인:

```bash
python3 - <<'PY'
import urllib.request
html=urllib.request.urlopen('http://127.0.0.1:8091/',timeout=5).read().decode('utf-8')
for s in [
    '필요한 지원사업과 조달정보를 한 번에 찾아보세요',
    '궁금한 내용을 평소 말하듯 입력하면 기업마당, K-Startup, 나라장터 등에서 관련 공고를 찾고 핵심 내용과 확인 포인트를 AI가 정리해 드립니다.',
    '찾고 싶은 내용을 입력하세요',
]:
    print(s, s in html)
PY
```

복합 AND 필터 수동 검증:

```bash
python3 - <<'PY'
import importlib.util
p='scripts/web_app.py'
s=importlib.util.spec_from_file_location('web_app_test',p)
m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
q='ai와 기상정보를 연계한 사업'
notices=[
 {'title':'AI 인재 실증형 창업기업 모집공고','summary':'AI 기술 실증과 사업화를 지원합니다. 창업기업의 서비스 고도화를 돕습니다.'},
 {'title':'AI 기반 기상정보 활용 서비스 개발 지원','summary':'인공지능으로 기상데이터와 날씨 예보 정보를 분석하는 서비스 개발을 지원합니다.'},
 {'title':'기상정보 데이터 개방 사업','summary':'기상청 날씨 데이터를 민간에 개방하는 사업입니다.'},
]
r=m.rag_filter(notices,q)
print([x['title'] for x in r['matches']])
PY
```

기대값:

```text
['AI 기반 기상정보 활용 서비스 개발 지원']
```

---

## 4. 남은 작업 제안

### A. 테스트 환경 정리

- `pytest` 설치 또는 프로젝트 venv 확인.
- `requirements-dev.txt` 기반으로 테스트 실행 가능하게 만들기.
- 현재 직접 호출에서 실패/스킵된 테스트를 공식 pytest로 재검증.

예상 명령:

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest tests/test_web_rag_ui.py -q
```

단, 운영 환경에 패키지를 설치해도 되는지 먼저 확인 필요.

### B. S2B/학교장터 수집 문제

이전 진단 요약:

- S2B는 나라장터처럼 전용 collector가 아니라 `generic_fetch()` fallback에 가까움.
- 메인 HTML 링크만 훑는 방식이라 실제 학교장터 입찰/견적 데이터를 수집하지 못할 가능성이 큼.
- fallback “원문 검색 바로가기”는 최종 조건 일치 결과에서 제외되어 사용자에게 0건으로만 보일 수 있음.

Codex 다음 작업 후보:

1. `/api/infer-sources`, `/api/collect`, `/api/filter`로 학교장터 질의 재현.
2. S2B 실제 공개 검색 URL/API/POST 파라미터 조사.
3. 전용 collector 구현 가능 여부 결정.
4. 불가하면 “자동 수집 제한 + 원문 검색 바로가기”를 UI에 명확히 노출.

### C. 소스 추론 테스트 정책 확정

- 현재 `test_infer_sources_routes_nara_jangteo_query_to_procurement_only`의 기대값이 오래된 정책일 수 있음.
- 실제 운영 정책이 “검증된 G2B 중심”인지 “G2B + 벤처나라 + S2B 조달 묶음”인지 결정해야 함.

---

## 5. 사용자 선호/제품 방향

- 한국어 우선, 사용자 입장에서 쉬운 표현 선호.
- “RAG”, “자연어 조건”, “모니터링 조건” 같은 내부 기술 표현은 줄이고, “찾고 싶은 내용”, “궁금한 내용”, “지원사업과 조달정보”처럼 직접적인 표현 선호.
- 결과는 실제 실행/검증 기반으로 보고.
- 웹앱은 local-first. 배포/푸싱은 사용자가 명시적으로 요청할 때만.
- UI는 ChatGPT식 단일 질문 입력창, 읽기 쉬운 근거 카드, 최소 탭 선호.
- 자연어의 조건(기한/소스/조건)은 ranking 힌트가 아니라 hard filter로 강제해야 함.
- 원문 URL/기관/공지일/마감일/기한 확인 중요.

---

## 6. 중요 파일

- `scripts/web_app.py`
  - 웹앱 HTML, API, RAG 필터 핵심 로직.
- `tests/test_web_rag_ui.py`
  - UI 문구, source inference, RAG 필터 회귀 테스트.
- `src/se_monitor/collectors/g2b.py`
  - 나라장터 G2B collector.
- `.env`
  - 민감정보 포함 가능. ZIP/공유 문서에 포함하지 말 것.

---

## 7. Codex에게 바로 줄 수 있는 시작 프롬프트

```text
프로젝트 경로는 /opt/data/workspace/social_enterprise_monitoring_mvp 입니다.
CODEX_HANDOFF_20260606.md를 먼저 읽고 이어서 작업해 주세요.
현재 완료된 작업은 UI 문구 사용자화와 ai+기상정보 복합 주제어 AND 필터입니다.
다음으로는 tests/test_web_rag_ui.py의 pytest 전체 실행 환경을 복구하고, S2B/학교장터 0건 문제를 재현한 뒤 전용 collector 또는 명확한 fallback UI 정책을 제안/구현해 주세요.
민감정보는 절대 출력하지 말고 .env 값은 [REDACTED] 처리하세요.
```
