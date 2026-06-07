# Phase3 데모 Runbook

## 개요

Phase3 데모는 기존 실시간 수집형 MVP를 수정하지 않고, 별도 저장소 디렉터리에서 누적 수집된 공고를 SQLite 기반 경량 Vector Index로 검색하는 데모입니다.

- 작업 디렉터리: `/opt/data/workspace/social_enterprise_monitoring_phase3_demo`
- Phase3 DB: `data/phase3_monitor.sqlite`
- Phase3 웹앱: `scripts/web_app_phase3.py`
- 기본 포트: `8093`
- 기술: Python 표준 라이브러리 HTTP 서버 + SQLite + TF-IDF 유사 cosine 검색

## 기존 MVP와 Phase3 차이

- 기존 MVP: 요청 시점 실시간 수집/검색 중심
- Phase3: 수동 또는 예약 수집으로 DB에 누적 저장 후, 변경분만 vector chunk로 색인
- 기존 MVP 디렉터리와 DB는 수정하지 않음
- `.env`는 복사하지 않으며 필요 시 현재 Phase3 디렉터리에 직접 준비

## 초기 확인

```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 -m py_compile scripts/phase3_collect_once.py scripts/phase3_scheduler.py scripts/web_app_phase3.py src/se_monitor/phase3_db.py src/se_monitor/vector_index.py
```

## 수동 수집

```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 scripts/phase3_collect_once.py --sources bizinfo,kstartup,g2b,kakaoimpact --limit 10
```

전체 재색인이 필요하면:

```bash
python3 scripts/phase3_collect_once.py --sources bizinfo --limit 10 --reindex-all
```

결과는 JSON으로 출력되며 주요 필드는 다음과 같습니다.

- `fetched`: 수집된 원천 공고 수
- `new_count`: 신규 저장 공고 수
- `updated_count`: 변경 저장 공고 수
- `unchanged_count`: 중복/변경 없음 수
- `indexed_count`: 새로 생성된 vector chunk 수
- `errors`: 소스별 오류 목록

## 웹앱 실행

```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 scripts/web_app_phase3.py --port 8093
```

접속:

- 로컬 UI: `http://127.0.0.1:8093/`
- Health: `http://127.0.0.1:8093/api/health`
- 상태 API: `http://127.0.0.1:8093/api/phase3/status`

외부에서 보려면 서버/컨테이너가 `8093` 포트를 공개해야 합니다. 포트 매핑이 없으면 local-only입니다.

## API 사용 예시

상태 확인:

```bash
curl -s http://127.0.0.1:8093/api/phase3/status
```

자연어 검색:

```bash
curl -s -X POST http://127.0.0.1:8093/api/phase3/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"ai와 기상정보를 연계한 사업","limit":5}'
```

웹에서 수동 수집 실행과 동일한 API:

```bash
curl -s -X POST http://127.0.0.1:8093/api/phase3/collect \
  -H 'Content-Type: application/json' \
  -d '{"sources":["bizinfo","kstartup","g2b","kakaoimpact"],"limit":10}'
```

## 스케줄러 실행

실제 cron 등록 없이 데모용 루프를 실행합니다.

1회만 실행:

```bash
python3 scripts/phase3_scheduler.py --run-once --sources bizinfo,kstartup,g2b,kakaoimpact --limit 10
```

즉시 1회 실행 후 매일 반복:

```bash
python3 scripts/phase3_scheduler.py --interval-minutes 1440 --run-immediately
```

로그 위치:

```text
logs/phase3_scheduler.log
```

## 테스트/검증 명령

```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 -m py_compile scripts/phase3_collect_once.py scripts/phase3_scheduler.py scripts/web_app_phase3.py src/se_monitor/phase3_db.py src/se_monitor/vector_index.py
python3 scripts/phase3_collect_once.py --sources bizinfo,kstartup,g2b,kakaoimpact --limit 10
python3 scripts/web_app_phase3.py --port 8093
```

서버 실행 후 별도 터미널에서:

```bash
curl -s http://127.0.0.1:8093/api/health
curl -s http://127.0.0.1:8093/api/phase3/status
curl -s -X POST http://127.0.0.1:8093/api/phase3/search -H 'Content-Type: application/json' -d '{"query":"ai와 기상정보를 연계한 사업","limit":5}'
```

## 제한사항

- 외부 Vector DB가 아닌 SQLite JSON 기반 경량 vector index입니다.
- 형태소 분석기가 없어 토큰화는 정규식 기반입니다.
- 일부 공공 사이트는 API 키/네트워크/동적 페이지 구조에 따라 0건 또는 오류가 발생할 수 있습니다.
- `/api/phase3/collect`는 데모 편의를 위해 동기 실행되며, 긴 수집에는 별도 작업 큐가 더 적합합니다.
- 카카오임팩트는 안정적인 공개 API가 없으므로 최소 fallback 데모 항목을 사용합니다.

## Phase4 이후 계획

Phase4 Watch/Digest dry-run MVP는 별도 문서에 정리했습니다.

- 문서: `docs/PHASE4_WATCH_RUNBOOK.md`
- UI: `http://127.0.0.1:8093/phase4`
- 핵심: 자연어 Watch 등록, Phase3 Vector DB 기반 실행, 중복 알림 방지, Markdown Digest dry-run

남은 Phase5/6 계획:

- 승인된 채널별 실제 발송 어댑터 연결
- 실패 재시도 및 발송 정책 세분화
- 운영 대시보드 고도화
- source별 수집 오류/인덱스 상태/발송 이력 가시화
