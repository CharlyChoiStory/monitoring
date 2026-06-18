from __future__ import annotations

import html
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any


SUPPORTED_CHANNELS = {'dry-run', 'email', 'kakao', 'telegram'}


class DeliveryConfigError(RuntimeError):
    pass


class DeliverySendError(RuntimeError):
    pass


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value == '':
        return default
    return value


def email_config_status() -> dict[str, Any]:
    """Return non-secret email configuration status for UI/API diagnostics.

    Default provider is Kakao SMTP because the Phase4 demo needs a simple
    webapp-send-only channel and Kakao supports SSL SMTP on smtp.kakao.com:465
    with an app password. Secrets are never returned.
    """
    host = _env('PHASE4_EMAIL_SMTP_HOST', 'smtp.kakao.com')
    port = int(_env('PHASE4_EMAIL_SMTP_PORT', '465') or '465')
    sender = _env('PHASE4_EMAIL_FROM') or _env('PHASE4_EMAIL_USERNAME')
    recipients = _env('PHASE4_EMAIL_TO')
    username = _env('PHASE4_EMAIL_USERNAME')
    password = _env('PHASE4_EMAIL_PASSWORD')
    return {
        'provider': _env('PHASE4_EMAIL_PROVIDER', 'kakao'),
        'host': host,
        'port': port,
        'ssl': (_env('PHASE4_EMAIL_SSL', 'true') or 'true').lower() not in {'0', 'false', 'no'},
        'from_configured': bool(sender),
        'to_configured': bool(recipients),
        'username_configured': bool(username),
        'password_configured': bool(password),
        'ready': bool(sender and recipients and username and password),
    }


def _recipient_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.replace(';', ',').split(',') if x.strip()]


def _email_config(recipients_override: str | None = None) -> dict[str, Any]:
    status = email_config_status()
    sender = _env('PHASE4_EMAIL_FROM') or _env('PHASE4_EMAIL_USERNAME')
    recipients = _recipient_list(recipients_override) or _recipient_list(_env('PHASE4_EMAIL_TO'))
    username = _env('PHASE4_EMAIL_USERNAME')
    password = _env('PHASE4_EMAIL_PASSWORD')
    missing = []
    if not sender:
        missing.append('PHASE4_EMAIL_FROM or PHASE4_EMAIL_USERNAME')
    if not recipients:
        missing.append('PHASE4_EMAIL_TO')
    if not username:
        missing.append('PHASE4_EMAIL_USERNAME')
    if not password:
        missing.append('PHASE4_EMAIL_PASSWORD')
    if missing:
        raise DeliveryConfigError('missing email settings: ' + ', '.join(missing))
    return {
        **status,
        'sender': sender,
        'recipients': recipients,
        'username': username,
        'password': password,
    }


def _body_to_html(body: str) -> str:
    """Render a conservative HTML alternative for email clients.

    The plain-text body remains the source of truth, but HTML anchors make
    briefing source links clickable even when long URLs would be wrapped by
    mail clients. Supports Markdown links and bare http(s) URLs.
    """
    link_pattern = re.compile(r'\[([^\]]+)\]\((https?://[^\s)]+)\)|(https?://[^\s<]+)')
    out: list[str] = []
    pos = 0
    for m in link_pattern.finditer(body):
        out.append(html.escape(body[pos:m.start()]))
        if m.group(2):
            label = html.escape(m.group(1))
            url = html.escape(m.group(2), quote=True)
        else:
            raw = m.group(3).rstrip('.,，。)')
            trailing = m.group(3)[len(raw):]
            label = html.escape(raw)
            url = html.escape(raw, quote=True)
            out.append(f'<a href="{url}">{label}</a>')
            out.append(html.escape(trailing))
            pos = m.end()
            continue
        out.append(f'<a href="{url}">{label}</a>')
        pos = m.end()
    out.append(html.escape(body[pos:]))
    rendered = ''.join(out).replace('\n', '<br>\n')
    return f'<!doctype html><html><body style="font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;line-height:1.55;white-space:normal">{rendered}</body></html>'


def send_email(subject: str, body: str, *, recipients: str | None = None, smtp_factory=None) -> dict[str, Any]:
    cfg = _email_config(recipients_override=recipients)
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = cfg['sender']
    msg['To'] = ', '.join(cfg['recipients'])
    msg.set_content(body)
    msg.add_alternative(_body_to_html(body), subtype='html')

    smtp_cls = smtp_factory or (smtplib.SMTP_SSL if cfg['ssl'] else smtplib.SMTP)
    try:
        if cfg['ssl']:
            context = ssl.create_default_context()
            with smtp_cls(cfg['host'], cfg['port'], context=context, timeout=20) as smtp:
                smtp.login(cfg['username'], cfg['password'])
                smtp.send_message(msg)
        else:
            with smtp_cls(cfg['host'], cfg['port'], timeout=20) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(cfg['username'], cfg['password'])
                smtp.send_message(msg)
    except DeliveryConfigError:
        raise
    except Exception as exc:  # pragma: no cover - network/provider specific
        raise DeliverySendError(str(exc)) from exc
    return {
        'channel': 'email',
        'status': 'sent',
        'provider': cfg['provider'],
        'host': cfg['host'],
        'port': cfg['port'],
        'recipient_count': len(cfg['recipients']),
    }


def send_notification(channel: str, subject: str, body: str, *, recipients: str | None = None, smtp_factory=None) -> dict[str, Any]:
    normalized = (channel or 'dry-run').strip().lower()
    if normalized not in SUPPORTED_CHANNELS:
        raise DeliveryConfigError(f'unsupported delivery channel: {channel}')
    if normalized == 'dry-run':
        return {'channel': 'dry-run', 'status': 'dry-run'}
    if normalized in {'email', 'kakao'}:
        result = send_email(subject, body, recipients=recipients, smtp_factory=smtp_factory)
        result['channel'] = normalized
        return result
    if normalized == 'telegram':
        raise DeliveryConfigError('telegram delivery is listed as an option but not configured in this standalone webapp yet')
    raise DeliveryConfigError(f'unsupported delivery channel: {channel}')
