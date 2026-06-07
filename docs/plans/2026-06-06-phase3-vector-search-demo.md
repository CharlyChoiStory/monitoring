# Phase3 Scheduled Collection + Vector Search Demo Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 기존 실시간 수집형 데모를 보존하면서, 별도 Phase3 버전에서 예약/수동 수집된 누적 공고를 증분 색인하고 Vector DB 기반 자연어 검색을 데모한다.

**Architecture:** Phase3는 별도 디렉터리 `/opt/data/workspace/social_enterprise_monitoring_phase3_demo`, 별도 DB `data/phase3_monitor.sqlite`, 별도 웹앱 `scripts/web_app_phase3.py`, 별도 포트 `8093`을 사용한다. 수집은 `phase3_collect_once.py`, 색인은 `src/se_monitor/vector_index.py`, DB 확장은 `src/se_monitor/phase3_db.py`에 둔다.

**Tech Stack:** Python 3.13, SQLite, standard library HTTP server, lightweight TF-IDF/cosine vector index in SQLite JSON. 외부 Vector DB는 Phase3 데모 이후 선택한다.

---

## 성공 기준

- 기존 `/opt/data/workspace/social_enterprise_monitoring_mvp`는 수정하지 않는다.
- Phase3 데모는 `/opt/data/workspace/social_enterprise_monitoring_phase3_demo`에서 실행된다.
- `.env`는 복사하지 않고 `.env.example`만 둔다.
- `python3 scripts/phase3_collect_once.py --limit 10 --sources bizinfo,kstartup,g2b,kakaoimpact` 실행 시 DB와 vector index가 생성된다.
- 같은 데이터를 다시 수집하면 중복 chunk가 폭증하지 않는다.
- `python3 scripts/web_app_phase3.py --port 8093` 실행 후 `/api/phase3/status`, `/api/phase3/search`가 동작한다.
- 질의 `ai와 기상정보를 연계한 사업`에서 AI-only/기상-only synthetic 테스트를 통과한다.

---

## Task 1. Phase3 DB 모듈 생성

**Objective:** Phase3 전용 DB 초기화, 공고 저장, 실행 로그, 조회 API를 만든다.

**Files:**
- Create: `src/se_monitor/phase3_db.py`
- Test: `tests/test_phase3_db.py`

**Required functions:**
- `connect(db_path='data/phase3_monitor.sqlite')`
- `init_db(db_path='data/phase3_monitor.sqlite')`
- `notice_hash(notice_dict)`
- `upsert_notice(con, notice_dict)` returns `new|updated|unchanged`
- `list_notices(con, limit=500)`
- `get_notice(con, notice_id)`
- `record_collection_run(con, run_dict)`
- `status(con)`

**Schema:**
- `notices`
- `notice_changes`
- `collection_runs`

**Verification:**
- Insert one notice → `new`
- Insert same notice → `unchanged`
- Modify summary → `updated`
- Status returns notice count

---

## Task 2. Lightweight vector index 모듈 생성

**Objective:** 새/변경 공고만 chunk로 분해하여 SQLite에 vector index를 저장하고 검색한다.

**Files:**
- Create: `src/se_monitor/vector_index.py`
- Test: `tests/test_phase3_vector_index.py`

**Required functions:**
- `tokenize(text)`
- `chunk_notice(notice)`
- `vectorize(tokens)`
- `cosine(a,b)`
- `init_vector_tables(con)`
- `index_notice(con, notice_id, notice_dict, force=False)`
- `search(con, query, limit=20, filters=None)`
- `reindex_all(con)`

**Schema:**
- `vector_chunks`
- `vector_index_meta`

**Important:**
- Store `raw_hash` per chunk.
- Delete/rebuild chunks for a notice only when notice hash changed or `force=True`.
- Include metadata: source, source_id, title, url, deadline, deadline_status.

**Verification:**
- AI+기상정보 notice ranks above AI-only notice for compound query.
- Search results include evidence chunk text.

---

## Task 3. Phase3 collection script 생성

**Objective:** 소스별 수집 → Phase3 DB upsert → new/updated only vector indexing을 수행하는 CLI를 만든다.

**Files:**
- Create: `scripts/phase3_collect_once.py`

**CLI:**
```bash
python3 scripts/phase3_collect_once.py --sources bizinfo,kstartup,g2b,kakaoimpact --limit 30
python3 scripts/phase3_collect_once.py --sources bizinfo --limit 10 --reindex-all
```

**Behavior:**
- Load `.env` if present.
- Use existing collectors where possible.
- For G2B/KakaoImpact collection, reuse safe logic from `scripts/web_app.py` or add minimal fallback.
- Write `collection_runs`.
- Print JSON summary.

**Verification:**
- Command exits 0.
- `data/phase3_monitor.sqlite` exists.
- Notice count and vector chunk count are > 0 if sources return data.

---

## Task 4. Phase3 scheduler script 생성

**Objective:** 데모용 예약 수집 루프를 만든다. 실제 cron 등록은 하지 않는다.

**Files:**
- Create: `scripts/phase3_scheduler.py`

**CLI:**
```bash
python3 scripts/phase3_scheduler.py --interval-minutes 1440 --run-immediately
```

**Behavior:**
- 표준 라이브러리만 사용.
- 일정 간격으로 `phase3_collect_once.py` 호출 또는 내부 함수 호출.
- 로그는 `logs/phase3_scheduler.log`에 저장.

**Verification:**
- `--run-once` 또는 `--run-immediately --interval-minutes 9999`로 1회 실행 가능.

---

## Task 5. Phase3 web app 생성

**Objective:** DB/Vector index에서 자연어 검색하는 별도 웹 데모를 만든다.

**Files:**
- Create: `scripts/web_app_phase3.py`

**Endpoints:**
- `GET /`
- `GET /api/health`
- `GET /api/phase3/status`
- `POST /api/phase3/search`
- `POST /api/phase3/collect`

**UI:**
- “Phase3: 예약수집 + Vector DB 검색 데모” 명확히 표시
- DB 공고 수, chunk 수, 마지막 수집 시각 표시
- 자연어 검색창
- 결과 카드: 제목, 기관, 마감일, 소스, URL, 근거 chunk, 점수
- 수동 수집 버튼

**Verification:**
- `python3 scripts/web_app_phase3.py --port 8093`
- `/api/phase3/status` returns JSON
- search returns JSON

---

## Task 6. Compound natural-language hard gate 테스트 추가

**Objective:** Vector search가 자연스럽더라도 복합 질의는 concept-level AND를 지키게 한다.

**Files:**
- Modify: `src/se_monitor/vector_index.py`
- Test: `tests/test_phase3_compound_query.py`

**Cases:**
- Query: `ai와 기상정보를 연계한 사업`
- AI-only record rejected or ranked below hard threshold
- Weather-only record rejected or ranked below hard threshold
- AI+weather record accepted

**Concept groups:**
- AI: `AI`, `인공지능`, `머신러닝`, `딥러닝`, `데이터분석`, `예측모델`
- Weather: `기상정보`, `기상`, `날씨`, `기후데이터`, `예보`, `weather`

---

## Task 7. 문서/실행법 정리

**Files:**
- Create: `docs/PHASE3_DEMO_RUNBOOK.md`

**Include:**
- 기존 데모와 Phase3 데모 차이
- 실행 명령
- 수집 명령
- 스케줄러 명령
- 테스트 명령
- 제한사항
- Phase4 이후 계획

---

## Final verification

Run:
```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 -m py_compile scripts/phase3_collect_once.py scripts/phase3_scheduler.py scripts/web_app_phase3.py src/se_monitor/phase3_db.py src/se_monitor/vector_index.py
python3 -m pytest tests/test_phase3_db.py tests/test_phase3_vector_index.py tests/test_phase3_compound_query.py -q
python3 scripts/phase3_collect_once.py --sources bizinfo,kstartup,g2b,kakaoimpact --limit 10
python3 scripts/web_app_phase3.py --port 8093
```

Then verify:
- `http://127.0.0.1:8093/api/health`
- `http://187.127.106.130:8093/` only if port is publicly mapped. If not mapped, report local-only.

---

## Team execution plan

- 오더리/플래니: 이 문서 기준으로 scope lock.
- 메이키-A: DB + vector index.
- 메이키-B: collection + scheduler.
- 메이키-C: web app + UI.
- 체키: tests + API verification.
- 가디: `.env` 미복사, 실제 알림 발송 없음, 기존 데모 무수정 확인.
- 브리피: 최종 실행법과 남은 리스크 보고.
