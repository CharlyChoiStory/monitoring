from se_monitor import phase3_db, vector_index


def make_notice(source_id, title, summary, tags):
    return {
        "source": "compound-test",
        "source_id": source_id,
        "title": title,
        "url": f"https://example.test/{source_id}",
        "summary": summary,
        "deadline": "2026-12-31",
        "deadline_status": "open",
        "tags": tags,
    }


def test_compound_query_requires_ai_and_weather_concept_groups(tmp_path):
    con = phase3_db.init_db(str(tmp_path / "phase3.sqlite"))
    try:
        records = [
            make_notice("ai-only", "AI 사업화 지원", "인공지능 머신러닝 모델 개발을 지원합니다.", ["AI", "인공지능"]),
            make_notice("weather-only", "기상정보 활용 지원", "날씨와 예보 데이터를 활용하는 공공서비스 지원입니다.", ["기상정보", "예보"]),
            make_notice("ai-weather", "AI와 기상정보를 연계한 사업", "인공지능 예측모델로 날씨와 기상정보를 분석하는 사회적기업 지원사업입니다.", ["AI", "기상정보", "예측모델"]),
        ]
        for n in records:
            phase3_db.upsert_notice(con, n)
            stored = [x for x in phase3_db.list_notices(con) if x["source_id"] == n["source_id"]][0]
            vector_index.index_notice(con, stored["id"], n)

        results = vector_index.search(con, "ai와 기상정보를 연계한 사업", limit=10)
        ids = [r["source_id"] for r in results]
        assert "ai-weather" in ids
        assert "ai-only" not in ids
        assert "weather-only" not in ids
        assert results[0]["source_id"] == "ai-weather"
        assert results[0]["score"] > 0
    finally:
        con.close()
