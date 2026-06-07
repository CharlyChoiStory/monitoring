import pytest

from se_monitor import phase3_db


def sample_notice(**overrides):
    notice = {
        "source": "test",
        "source_id": "n1",
        "title": "AI 사회적기업 지원사업",
        "url": "https://example.test/n1",
        "organization": "테스트기관",
        "summary": "인공지능 기반 서비스 개발을 지원합니다.",
        "deadline": "2026-12-31",
        "deadline_status": "open",
        "tags": ["AI", "지원"],
    }
    notice.update(overrides)
    return notice


@pytest.fixture()
def con(tmp_path):
    con = phase3_db.init_db(str(tmp_path / "phase3.sqlite"))
    try:
        yield con
    finally:
        con.close()


def test_upsert_notice_new_unchanged_updated_and_status(con):
    notice = sample_notice()

    assert phase3_db.upsert_notice(con, notice) == "new"
    assert phase3_db.upsert_notice(con, notice) == "unchanged"

    changed = sample_notice(summary="인공지능 기반 서비스 개발과 판로를 함께 지원합니다.")
    assert phase3_db.upsert_notice(con, changed) == "updated"

    notices = phase3_db.list_notices(con)
    assert len(notices) == 1
    assert notices[0]["summary"] == changed["summary"]
    assert notices[0]["tags"] == ["AI", "지원"]

    st = phase3_db.status(con)
    assert st["notice_count"] == 1
    assert st["collection_run_count"] == 0


def test_get_notice_and_record_collection_run(con):
    assert phase3_db.upsert_notice(con, sample_notice()) == "new"
    notice_id = phase3_db.list_notices(con)[0]["id"]

    got = phase3_db.get_notice(con, notice_id)
    assert got["source"] == "test"
    assert got["source_id"] == "n1"

    run_id = phase3_db.record_collection_run(
        con,
        {
            "started_at": "2026-06-06T00:00:00Z",
            "finished_at": "2026-06-06T00:00:01Z",
            "sources": ["test"],
            "limit_count": 10,
            "fetched_count": 1,
            "new_count": 1,
            "updated_count": 0,
            "unchanged_count": 0,
            "error_count": 0,
            "status": "ok",
        },
    )
    assert run_id == 1
    st = phase3_db.status(con)
    assert st["collection_run_count"] == 1
    assert st["last_collection_run"]["sources"] == "test"
