import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from se_monitor import delivery, phase3_db, phase4_watch, vector_index


class FakeSMTP:
    instances = []

    def __init__(self, host, port, **kwargs):
        self.host = host
        self.port = port
        self.kwargs = kwargs
        self.logged_in = None
        self.messages = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def login(self, username, password):
        self.logged_in = (username, password)

    def send_message(self, msg):
        self.messages.append(msg)


def _add_notice(con, notice):
    phase3_db.upsert_notice(con, notice)
    row = con.execute('SELECT id FROM notices WHERE source=? AND source_id=?', (notice['source'], notice['source_id'])).fetchone()
    vector_index.index_notice(con, row['id'], phase3_db.get_notice(con, row['id']), force=True)
    return row['id']


def _email_env(monkeypatch):
    FakeSMTP.instances.clear()
    monkeypatch.setenv('PHASE4_EMAIL_PROVIDER', 'kakao')
    monkeypatch.setenv('PHASE4_EMAIL_SMTP_HOST', 'smtp.kakao.com')
    monkeypatch.setenv('PHASE4_EMAIL_SMTP_PORT', '465')
    monkeypatch.setenv('PHASE4_EMAIL_SSL', 'true')
    monkeypatch.setenv('PHASE4_EMAIL_USERNAME', 'sender@kakao.com')
    monkeypatch.setenv('PHASE4_EMAIL_PASSWORD', 'app-password')
    monkeypatch.setenv('PHASE4_EMAIL_FROM', 'sender@kakao.com')
    monkeypatch.setenv('PHASE4_EMAIL_TO', 'ops@example.com,owner@example.com')


def test_email_config_status_uses_kakao_defaults(monkeypatch):
    for key in list(delivery.os.environ):
        if key.startswith('PHASE4_EMAIL_'):
            monkeypatch.delenv(key, raising=False)
    status = delivery.email_config_status()
    assert status['provider'] == 'kakao'
    assert status['host'] == 'smtp.kakao.com'
    assert status['port'] == 465
    assert status['ready'] is False


def test_send_email_via_configured_smtp(monkeypatch):
    _email_env(monkeypatch)
    result = delivery.send_email('테스트 제목', '본문입니다', smtp_factory=FakeSMTP)
    assert result['status'] == 'sent'
    assert result['recipient_count'] == 2
    smtp = FakeSMTP.instances[0]
    assert smtp.host == 'smtp.kakao.com'
    assert smtp.port == 465
    assert smtp.logged_in == ('sender@kakao.com', 'app-password')
    assert smtp.messages[0]['Subject'] == '테스트 제목'
    assert smtp.messages[0]['To'] == 'ops@example.com, owner@example.com'


def test_run_watch_sends_email_when_not_dry_run(tmp_path, monkeypatch):
    _email_env(monkeypatch)
    db = tmp_path / 'phase4_email.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'email-ai-weather-1',
        'title': 'AI 기상정보 연계 지원사업',
        'summary': '인공지능과 기상정보 데이터를 연계하는 서비스 개발을 지원합니다.',
        'url': 'https://example.com/email-ai-weather',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '기상정보'],
    })
    watch_id = phase4_watch.create_watch(con, {
        'name': '이메일 AI+기상정보 감시',
        'query': 'ai와 기상정보를 연계한 사업이 나오면 알려줘',
        'delivery_channel': 'email',
    })
    result = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=False, smtp_factory=FakeSMTP)
    assert result['delivery']['status'] == 'sent'
    assert result['delivery']['channel'] == 'email'
    assert result['new_item_count'] == 1
    assert FakeSMTP.instances[0].messages[0]['Subject'].startswith('이메일 AI+기상정보 감시')
    notif = con.execute('SELECT status, dry_run, delivery_channel FROM notifications WHERE id=?', (result['notification_id'],)).fetchone()
    assert dict(notif) == {'status': 'sent', 'dry_run': 0, 'delivery_channel': 'email'}


def test_run_watch_sends_to_watch_specific_recipient(tmp_path, monkeypatch):
    _email_env(monkeypatch)
    db = tmp_path / 'phase4_email_recipient.sqlite'
    con = phase3_db.init_db(str(db))
    phase4_watch.init_phase4_tables(con)
    _add_notice(con, {
        'source': 'bizinfo',
        'source_id': 'recipient-ai-weather-1',
        'title': 'AI 기상정보 맞춤형 모니터링 사업',
        'summary': 'AI와 기상정보를 함께 활용하는 신규 서비스 사업입니다.',
        'url': 'https://example.com/recipient-ai-weather',
        'organization': '테스트기관',
        'deadline_status': 'open',
        'application_period': '2026-06-01~2026-06-30',
        'tags': ['AI', '기상정보'],
    })
    watch_id = phase4_watch.create_watch(con, {
        'name': '수신자 지정 Watch',
        'query': 'ai와 기상정보를 연계한 사업',
        'delivery_channel': 'email',
        'delivery_recipient': 'custom-recipient@example.com',
    })
    watch = phase4_watch.get_watch(con, watch_id)
    assert watch['delivery_recipient'] == 'custom-recipient@example.com'

    result = phase4_watch.run_watch(con, watch_id, limit=10, dry_run=False, smtp_factory=FakeSMTP)
    assert result['delivery']['status'] == 'sent'
    assert result['delivery']['recipient_count'] == 1
    assert FakeSMTP.instances[0].messages[0]['To'] == 'custom-recipient@example.com'
