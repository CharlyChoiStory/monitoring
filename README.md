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
