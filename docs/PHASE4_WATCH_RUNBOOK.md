# Phase4 Watch + Digest Dry-run Runbook

## 목표

Phase4는 Phase3에서 구축한 누적 DB/Vector 검색 위에 “사용자 주문형 감시 조건”을 등록하고, 새로 매칭된 공고만 Digest로 만드는 운영화 MVP입니다.

## 구현 범위

- Watch 등록: 자연어 조건, 이름, 스케줄, 전달 채널 저장
- Watch 실행: Phase3 vector search 재사용
- 중복 방지: 같은 watch에서 이미 알린 notice는 재알림 제외
- Digest 생성: Markdown 브리핑 생성
- 기본 안전 정책: 외부 발송은 `dry-run` 기본값
- 운영 UI: `/phase4`

## 주요 파일

- `src/se_monitor/phase4_watch.py`: Phase4 DB/API 코어
- `scripts/phase4_run_watches.py`: CLI 실행기
- `scripts/web_app_phase3.py`: Phase4 API와 `/phase4` UI 포함
- `tests/test_phase4_watch.py`: Watch 등록/실행/중복방지 테스트

## DB 테이블

- `watches`: 감시 조건
- `watch_runs`: 실행 이력
- `notifications`: 생성된 Digest/알림 단위
- `notification_items`: watch별 notice 중복 발송 방지

## API

### 상태

```bash
curl -s http://127.0.0.1:8093/api/phase4/status
```

### Watch 등록

```bash
curl -s -X POST http://127.0.0.1:8093/api/phase4/watches \
  -H 'Content-Type: application/json' \
  -d '{"name":"AI+기상정보 감시","query":"AI와 기상정보를 연계한 사업이 나오면 알려줘","delivery_channel":"dry-run"}'
```

### Watch 단일 실행

```bash
curl -s -X POST http://127.0.0.1:8093/api/phase4/run \
  -H 'Content-Type: application/json' \
  -d '{"watch_id":1,"limit":20,"dry_run":true}'
```

### 활성 Watch 전체 실행

```bash
curl -s -X POST http://127.0.0.1:8093/api/phase4/run-active \
  -H 'Content-Type: application/json' \
  -d '{"limit":20,"dry_run":true}'
```

## CLI 실행

```bash
cd /opt/data/workspace/social_enterprise_monitoring_phase3_demo
python3 scripts/phase4_run_watches.py
python3 scripts/phase4_run_watches.py --watch-id 1 --limit 20
```

`--send` 옵션은 DB 상태를 `ready`로 표시할 뿐, 실제 외부 발송 통합은 별도 승인 후 연결합니다.

## UI

```bash
python3 scripts/web_app_phase3.py --host 0.0.0.0 --port 8093
```

- Phase3 검색: `http://127.0.0.1:8093/`
- Phase4 운영: `http://127.0.0.1:8093/phase4`

## 검증

```bash
python3 -m py_compile scripts/web_app_phase3.py scripts/phase4_run_watches.py src/se_monitor/phase4_watch.py
python3 - <<'PY'
import pathlib, importlib.util, tempfile
p=pathlib.Path('tests/test_phase4_watch.py')
spec=importlib.util.spec_from_file_location('test_phase4_watch', p)
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
for fn in [mod.test_watch_register_run_and_deduplicate, mod.test_phase4_status_lists_watches_and_notifications]:
    with tempfile.TemporaryDirectory() as d:
        fn(pathlib.Path(d))
        print('PASS', fn.__name__)
PY
```

## Phase5/6로 이어질 작업

- Phase5: 승인된 채널별 실제 발송 어댑터 연결, 실패 재시도, 발송 정책 세분화
- Phase6: 운영 대시보드 고도화, 수집 오류/인덱스 상태/발송 이력 가시화
