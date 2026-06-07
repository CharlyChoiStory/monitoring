import json
import os
import shlex
import smtplib
import subprocess
import urllib.error
import urllib.request
from email.message import EmailMessage


def dry_run_message(digest_text):
    return '[DRY-RUN 알림] 실제 발송하지 않았습니다.\n\n' + digest_text[:3500]


def send_email(subject, body, to_addr=None, dry_run=False):
    """Send digest email using SMTP environment variables.

    Required env for real send:
    - SMTP_HOST
    - SMTP_PORT (default 587)
    - SMTP_USER
    - SMTP_PASSWORD
    Optional:
    - SMTP_FROM (default SMTP_USER)
    - SMTP_TLS (default true)
    """
    to_addr = to_addr or os.getenv('ALERT_EMAIL_TO', 'charlychoi2027@gmail.com')
    from_addr = os.getenv('SMTP_FROM') or os.getenv('SMTP_USER')
    if dry_run:
        return {'sent': False, 'mode': 'dry_run', 'channel': 'email', 'to': to_addr, 'subject': subject, 'preview': body[:500]}
    host = os.getenv('SMTP_HOST')
    user = os.getenv('SMTP_USER')
    password = os.getenv('SMTP_PASSWORD')
    port = int(os.getenv('SMTP_PORT', '587'))
    use_tls = os.getenv('SMTP_TLS', 'true').lower() not in ('0', 'false', 'no')
    missing = [k for k, v in {'SMTP_HOST': host, 'SMTP_USER': user, 'SMTP_PASSWORD': password, 'SMTP_FROM/SMTP_USER': from_addr}.items() if not v]
    if missing:
        raise RuntimeError('SMTP 설정이 없습니다: ' + ', '.join(missing))
    msg = EmailMessage()
    msg['From'] = from_addr
    msg['To'] = to_addr
    msg['Subject'] = subject
    msg.set_content(body)
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        if use_tls:
            smtp.starttls()
        smtp.login(user, password)
        smtp.send_message(msg)
    return {'sent': True, 'channel': 'email', 'to': to_addr, 'subject': subject}


def format_kakao_message(subject, body, max_chars=None):
    """Format a compact KakaoTalk personal-message digest.

    Kakao PlayMCP's current personal memo tool accepts messages up to 200
    characters, while other bridges may allow longer payloads. Override with
    KAKAO_MESSAGE_MAX_CHARS when needed. The full digest remains available in
    reports/latest_digest.md.
    """
    if max_chars is None:
        max_chars = int(os.getenv('KAKAO_MESSAGE_MAX_CHARS', '200'))
    text = f"📌 {subject}\n\n{body.strip()}"
    if len(text) <= max_chars:
        return text
    suffix = "\n…일부 생략. 전체: reports/latest_digest.md"
    if max_chars <= len(suffix):
        return text[:max_chars]
    return text[: max_chars - len(suffix)].rstrip() + suffix


def _post_json(url, payload, headers=None):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=data,
        headers={'Content-Type': 'application/json; charset=utf-8', **(headers or {})},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            response_body = resp.read().decode('utf-8', 'replace')[:1000]
            return {'status': resp.status, 'body': response_body}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'카카오 Webhook 발송 실패: HTTP {e.code} {e.read().decode("utf-8", "replace")[:500]}') from e


def send_kakao_personal(subject, body, receiver=None, dry_run=False):
    """Send digest to a personal KakaoTalk account through an external bridge.

    Supported integration modes:
    1) KAKAO_WEBHOOK_URL: POST JSON to a PlayMCP/automation webhook.
       Payload: {"receiver": ..., "text": ..., "subject": ...}
       Optional KAKAO_WEBHOOK_TOKEN is sent as Bearer token.
    2) KAKAO_SEND_COMMAND: run a local command template. Placeholders:
       {receiver}, {subject}, {message}. Example:
       KAKAO_SEND_COMMAND='playmcp kakao send --to {receiver} --message {message}'

    This intentionally targets personal KakaoTalk bridge usage, not Kakao BizMessage
    알림톡/친구톡, so no business-channel template approval is assumed here.
    """
    receiver = receiver or os.getenv('KAKAO_RECEIVER', 'me')
    message = format_kakao_message(subject, body)
    if dry_run:
        return {'sent': False, 'mode': 'dry_run', 'channel': 'kakao_personal', 'to': receiver, 'subject': subject, 'preview': message[:500]}

    webhook_url = os.getenv('KAKAO_WEBHOOK_URL')
    command_template = os.getenv('KAKAO_SEND_COMMAND')
    if webhook_url:
        headers = {}
        token = os.getenv('KAKAO_WEBHOOK_TOKEN')
        if token:
            headers['Authorization'] = f'Bearer {token}'
        result = _post_json(webhook_url, {'receiver': receiver, 'text': message, 'subject': subject}, headers=headers)
        return {'sent': True, 'channel': 'kakao_personal', 'mode': 'webhook', 'to': receiver, 'subject': subject, **result}

    if command_template:
        command = command_template.format(
            receiver=shlex.quote(receiver),
            subject=shlex.quote(subject),
            message=shlex.quote(message),
        )
        completed = subprocess.run(command, shell=True, text=True, capture_output=True, timeout=60)
        if completed.returncode != 0:
            raise RuntimeError(f'카카오 명령 발송 실패({completed.returncode}): {completed.stderr[:500]}')
        return {'sent': True, 'channel': 'kakao_personal', 'mode': 'command', 'to': receiver, 'subject': subject, 'stdout': completed.stdout[:500]}

    raise RuntimeError('카카오 개인 계정 발송 설정이 없습니다: KAKAO_WEBHOOK_URL 또는 KAKAO_SEND_COMMAND를 설정하세요.')
