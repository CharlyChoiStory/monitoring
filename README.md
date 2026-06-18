# 사회적기업 공고 모니터링 MVP

Bizinfo + K-Startup 공고를 수집해 사회적기업 관련 공고를 필터링하고 digest를 생성하는 로컬 MVP입니다.

```bash
python3 scripts/init_db.py
python3 scripts/run_collect_and_notify.py --sources bizinfo,kstartup --limit 20
```

기본 알림 채널은 이메일이 아니라 **카카오톡 개인 계정**입니다. 현재 Kakao PlayMCP 연결은 `mcporter call mcp-gateway.KakaotalkChat-MemoChat message={message}` 방식이며, 메시지 제한은 200자입니다.

운영 명령:

```bash
# 안전 점검: 수집 + digest 생성 + 카카오 dry-run
python3 scripts/run_collect_and_notify.py

# 실제 카카오톡 발송: 관련 변경이 있을 때만 발송
python3 scripts/run_collect_and_notify.py --send

# 관련 변경이 없어도 상태 확인 메시지 발송
python3 scripts/run_collect_and_notify.py --send --send-empty
```

정기 cron 등록은 아직 하지 않습니다. Bizinfo 실제 URL은 `BIZINFO_API_URL` 환경변수로 설정 가능하며, 없으면 제공 fixture로 검증합니다.

## 웹 데모

```bash
python3 scripts/web_app.py --host 0.0.0.0 --port 8091
```

기능:

- 사용자가 버튼을 누를 때만 Bizinfo + K-Startup 실제 데이터를 수집합니다.
- 전체 공고 목록을 먼저 보여줍니다.
- 사회적기업 담당자가 자연어 기준과 키워드를 입력하면 해당 기준에 맞는 공고만 필터링합니다.
- 현재 필터 결과 상위 N건을 Kakao PlayMCP 나챗봇으로 발송합니다.

## Phase3/Phase4 운영 데모

대표 운영 URL:

- https://charly-ai-monitoring.vercel.app/

최근 반영 내역:

- 나라장터/G2B 공고 수집기 보강
- 구조화 필드 기반 자연어 조건 인식 보강
  - 낙찰방법
  - 계약방법
  - 계약구분
  - 국제입찰구분
  - 재입찰여부
  - 수요기관
  - WTO 품목번호/공사종류
  - 공사현장
  - 공사기간
  - 상생결제여부
- 구조화 필드 조건만 있는 질의도 후보 부족 시 결과 안내/원문 확인 링크를 제공하도록 보정
- Phase4 관심 알림/Watch 화면 및 이메일 발송 흐름 보강
- Vercel 배포 설정과 정적 에셋 포함

검증:

```bash
uv run --with pytest pytest -q
# 60 passed
```

보안 주의:

- 실제 API 키, SMTP 비밀번호, Vercel 토큰, `.env` 값은 저장소에 커밋하지 않습니다.
- 필요한 환경변수 이름은 `.env.example`에만 예시 형태로 관리합니다.
