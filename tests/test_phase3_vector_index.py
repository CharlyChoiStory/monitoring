import pytest

from se_monitor import phase3_db, vector_index


def notice(source_id, title, summary, tags=None):
    return {
        "source": "synthetic",
        "source_id": source_id,
        "title": title,
        "url": f"https://example.test/{source_id}",
        "organization": "테스트기관",
        "summary": summary,
        "deadline": "2026-12-31",
        "deadline_status": "open",
        "tags": tags or [],
    }


@pytest.fixture()
def con(tmp_path):
    con = phase3_db.init_db(str(tmp_path / "phase3.sqlite"))
    vector_index.init_vector_tables(con)
    try:
        yield con
    finally:
        con.close()


def upsert_and_index(con, n):
    assert phase3_db.upsert_notice(con, n) in {"new", "updated", "unchanged"}
    notice_id = phase3_db.list_notices(con, limit=1)[0]["id"]
    return vector_index.index_notice(con, notice_id, n)


def test_tokenize_vectorize_and_cosine():
    tokens = vector_index.tokenize("AI와 기상정보 기반 예측모델")
    assert "ai" in tokens
    assert "기상정보" in tokens
    vec = vector_index.vectorize(tokens)
    assert vector_index.cosine(vec, vec) == pytest.approx(1.0)
    assert vector_index.cosine(vec, {}) == 0.0


def test_index_notice_is_idempotent_and_search_has_evidence(con):
    n = notice("ai-weather", "AI 기상정보 연계 사업", "인공지능과 날씨 데이터를 결합한 예측모델 개발 지원", ["AI", "기상정보"])
    assert upsert_and_index(con, n) >= 1
    before = con.execute("SELECT COUNT(*) FROM vector_chunks").fetchone()[0]
    notice_id = phase3_db.list_notices(con, limit=1)[0]["id"]
    assert vector_index.index_notice(con, notice_id, n) >= 1
    after = con.execute("SELECT COUNT(*) FROM vector_chunks").fetchone()[0]
    assert after == before

    results = vector_index.search(con, "ai와 기상정보를 연계한 사업")
    assert results
    assert results[0]["title"] == "AI 기상정보 연계 사업"
    assert "evidence" in results[0]
    assert "기상" in results[0]["evidence"]


def test_ai_weather_notice_ranks_above_ai_only_for_compound_query(con):
    both = notice("both", "AI 기상정보 연계 사업", "인공지능으로 기상정보와 예보를 분석하는 지원사업", ["AI", "기상정보"])
    ai_only = notice("ai-only", "AI 자동화 지원사업", "인공지능과 머신러닝 기반 업무 자동화 지원", ["AI"])
    for n in (ai_only, both):
        phase3_db.upsert_notice(con, n)
        stored = [x for x in phase3_db.list_notices(con) if x["source_id"] == n["source_id"]][0]
        vector_index.index_notice(con, stored["id"], n)

    results = vector_index.search(con, "ai와 기상정보를 연계한 사업")
    assert [r["source_id"] for r in results] == ["both"]
