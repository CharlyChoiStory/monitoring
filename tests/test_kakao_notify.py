from se_monitor.notify import format_kakao_message, send_kakao_personal


def test_format_kakao_message_includes_subject_and_truncates():
    msg = format_kakao_message('제목', '본문' * 2000, max_chars=200)
    assert msg.startswith('📌 제목')
    assert len(msg) <= 220
    assert '일부 생략' in msg


def test_send_kakao_personal_dry_run():
    result = send_kakao_personal('테스트', '본문', receiver='me', dry_run=True)
    assert result['channel'] == 'kakao_personal'
    assert result['mode'] == 'dry_run'
    assert result['to'] == 'me'
    assert result['sent'] is False
