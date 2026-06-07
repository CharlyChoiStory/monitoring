# Operations

## 현재 운영 원칙

- 정기 cron은 아직 등록하지 않는다.
- 찰리님이 특정 시간을 수동 지정하면 그때 one-shot 자동 생성/발송 작업으로 예약한다.
- 기본 알림 채널은 **이메일이 아니라 카카오톡 개인 계정**이다.
- 이 MVP의 카카오톡 발송은 카카오 비즈메시지/알림톡이 아니라, PlayMCP 또는 자동화 브리지로 개인 계정에 메시지를 보내는 방식이다.
- 카카오 비즈채널/알림톡 전환은 고객사 대량 발송이나 공식 템플릿 알림이 필요할 때 별도 검토한다.

## 수동 실행

```bash
cd /opt/data/workspace/social_enterprise_monitoring_mvp
python3 scripts/run_collect_and_notify.py --sources bizinfo,kstartup --limit 20
```

실제 카카오톡 발송까지 실행하려면:

```bash
python3 scripts/run_collect_and_notify.py --send
```

관련 변경이 없는 날에는 기본적으로 발송하지 않는다. 연결 상태 점검용으로 빈 digest도 보내야 할 때만:

```bash
python3 scripts/run_collect_and_notify.py --send --send-empty
```

## 카카오톡 개인 계정 발송 설정

공식 Kakao PlayMCP 게이트웨이:

- MCP URL: `https://playmcp.kakao.com/mcp`
- 인증: Bearer OAuth 필요
- OAuth protected resource metadata: `https://playmcp.kakao.com/.well-known/oauth-protected-resource/mcp`
- Authorization server: `https://playauth.kakao.com/playmcp`

현재 서버에는 `mcporter`를 사용자 경로에 설치하고, `mcp-gateway` 서버 정의를 추가해두었다.

```bash
export PATH=/opt/data/home/.npm-global/bin:$PATH
mcporter config list
# mcp-gateway -> https://playmcp.kakao.com/mcp, auth: oauth
```

### 1) PlayMCP 연결 절차

1. PlayMCP 로그인: `https://playmcp.kakao.com`
2. 도구함 접속: `https://playmcp.kakao.com/toolbox`
3. 카카오톡 발송에 필요한 MCP 서버를 도구함에 담기
4. **“OpenClaw와 연결”** 버튼으로 연결 프롬프트 생성
5. 생성된 프롬프트 안의 `oneTimeToken` 값을 서버에 전달
6. 서버에서 OTT를 access/refresh token으로 교환하고 `~/.mcporter/credentials.json`에 저장
7. 연결 검증:

```bash
export PATH=/opt/data/home/.npm-global/bin:$PATH
mcporter list mcp-gateway --schema
```

OTT 교환 명령:

```bash
curl -X POST 'https://playmcp.kakao.com/api/v1/auths/otts:exchange' \
  -H 'accept: */*' \
  -H 'Content-Type: application/json' \
  -d '{"tokenValue":"<ONE_TIME_TOKEN>"}'
```

`credentials.json` vault key 계산값은 `mcp-gateway|92ef5a9fd655a681`이다.

### 2) 모니터링 시스템 발송 연결

PlayMCP 연결이 끝나면 실제 카카오 발송 도구명을 확인한다.

```bash
mcporter list mcp-gateway --schema
```

확인된 도구명을 `KAKAO_SEND_COMMAND`에 연결한다.

```bash
export PATH=/opt/data/home/.npm-global/bin:$PATH
export KAKAO_SEND_COMMAND='mcporter call mcp-gateway.KakaotalkChat-MemoChat message={message}'
export KAKAO_MESSAGE_MAX_CHARS=200
export KAKAO_RECEIVER="me"
python3 scripts/send_kakao_digest.py
```

사용 가능한 placeholder: `{receiver}`, `{subject}`, `{message}`.

### 3) 대체 방식: 자동화 Webhook

PlayMCP MCP tool 호출이 아니라 Webhook 브리지를 쓸 경우:

```bash
export KAKAO_WEBHOOK_URL="자동화 브리지 Webhook URL"
export KAKAO_WEBHOOK_TOKEN="선택: Bearer 토큰"
export KAKAO_RECEIVER="me"
python3 scripts/send_kakao_digest.py
```

Webhook payload는 다음 JSON이다.

```json
{
  "receiver": "me",
  "subject": "[테스트] 사회적기업 공고 모니터링 Digest 2026-06-05",
  "text": "카카오톡으로 보낼 요약 메시지"
}
```

## 이메일 발송은 보조 채널

이메일 스크립트는 백업용으로 남겨둔다.

```bash
python3 scripts/send_email_digest.py --to charlychoi2027@gmail.com --dry-run
```

## one-shot 예약 운영

찰리님이 "오늘 오후 3시에 생성해서 카카오톡으로 보내줘"처럼 시간을 지정하면 Hermes cronjob one-shot으로 `run_once.py`와 `send_kakao_digest.py`를 실행하도록 예약한다. 반복 스케줄은 별도 승인 전까지 만들지 않는다.
