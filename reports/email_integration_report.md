# 이메일 알림 연동 검증 보고서

## 결정 반영

1. 운영 자동화
- 반복 cron은 등록하지 않음.
- 찰리님이 특정 시간을 지정하면 그때 one-shot 예약으로 자동 생성/발송하도록 운영.
- 현재는 수동 실행과 one-shot 예약 준비 상태.

2. 알림 연동
- 1차 채널: 이메일
- 테스트 수신자: `charlychoi2027@gmail.com`
- 카카오톡 알림톡: 이메일 안정화 후 후순위 전환

## 구현 내용

- `src/se_monitor/notify.py`
  - `send_email()` 추가
  - SMTP 환경변수 기반 실제 이메일 발송 지원
  - dry-run 지원

- `scripts/send_email_digest.py`
  - `reports/latest_digest.md`를 이메일 본문으로 발송
  - 기본 수신자 `charlychoi2027@gmail.com`

- `docs/operations.md`
  - 수동 실행 방법
  - 이메일 SMTP 설정 방법
  - one-shot 예약 운영 원칙

## 검증 결과

```text
python3 -m compileall src scripts: 성공
python3 -m pytest tests -q: 4 passed
python3 scripts/send_email_digest.py --to charlychoi2027@gmail.com --dry-run: 성공
python3 scripts/send_email_digest.py --to charlychoi2027@gmail.com: SMTP 설정 없음으로 차단
```

실제 이메일 발송 실패 사유:

```text
RuntimeError: SMTP 설정이 없습니다: SMTP_HOST, SMTP_USER, SMTP_PASSWORD, SMTP_FROM/SMTP_USER
```

이는 정상적인 안전 차단이다. 현재 서버에 Himalaya, sendmail, mailx, msmtp 등의 발송 도구가 설정되어 있지 않고 SMTP 자격증명도 없다.

## 실제 발송에 필요한 값

Gmail 발신 계정 기준:

```bash
export SMTP_HOST="smtp.gmail.com"
export SMTP_PORT="587"
export SMTP_USER="발신 Gmail 주소"
export SMTP_PASSWORD="Gmail 앱 비밀번호"
export SMTP_FROM="발신 Gmail 주소"
python3 scripts/send_email_digest.py --to charlychoi2027@gmail.com
```

Gmail 일반 비밀번호가 아니라 2단계 인증 후 생성하는 앱 비밀번호가 필요하다. 비밀번호는 코드나 파일에 저장하지 않고 실행 세션 환경변수로만 주입한다.
