import json
import pathlib
import socket
import sys
import threading
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import web_app_phase3
from se_monitor import phase3_db, phase4_watch, vector_index


def _free_port():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _start_server(tmp_path, monkeypatch):
    db = tmp_path / 'cron_api.sqlite'
    con = phase3_db.init_db(str(db))
    vector_index.init_vector_tables(con)
    phase4_watch.init_phase4_tables(con)
    phase4_watch.create_watch(con, {
        'name': 'Cron dry-run watch',
        'query': '나라장터에서 ai 관련 사업',
        'delivery_channel': 'email',
        'delivery_recipient': 'owner@example.com',
    })
    con.close()
    monkeypatch.setattr(web_app_phase3, 'DB_PATH', db)
    port = _free_port()
    httpd = web_app_phase3.ThreadingHTTPServer(('127.0.0.1', port), web_app_phase3.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, f'http://127.0.0.1:{port}'


def _get_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode('utf-8'))


def test_cron_endpoint_runs_active_watches_as_dry_run_without_secret(tmp_path, monkeypatch):
    monkeypatch.delenv('PHASE4_CRON_SECRET', raising=False)
    httpd, base = _start_server(tmp_path, monkeypatch)
    try:
        status, body = _get_json(base + '/api/cron/phase4/run-active?dry_run=1&limit=5')
    finally:
        httpd.shutdown()
    assert status == 200
    assert body['ok'] is True
    assert body['dry_run'] is True
    assert body['result']['watch_count'] == 1


def test_cron_endpoint_requires_bearer_token_when_secret_configured(tmp_path, monkeypatch):
    monkeypatch.setenv('PHASE4_CRON_SECRET', 'top-secret')
    httpd, base = _start_server(tmp_path, monkeypatch)
    try:
        try:
            _get_json(base + '/api/cron/phase4/run-active?dry_run=1')
            assert False, 'request without Authorization should fail'
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
        status, body = _get_json(
            base + '/api/cron/phase4/run-active?dry_run=1',
            headers={'Authorization': 'Bearer top-secret'},
        )
    finally:
        httpd.shutdown()
    assert status == 200
    assert body['ok'] is True
    assert body['result']['watch_count'] == 1


def test_preview_button_runs_watch_in_send_mode_while_rendering_result():
    html = web_app_phase3.phase4_page()
    start = html.index('async function previewOne')
    end = html.index('async function sendOne')
    preview_fn = html[start:end]
    assert "renderRunResult(d)" in preview_fn
    assert "dry_run:false" in preview_fn
    assert "dry_run:true" not in preview_fn
    assert "메일 발송" in preview_fn or "전송" in preview_fn
