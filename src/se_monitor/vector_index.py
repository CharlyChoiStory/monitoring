"""Lightweight stdlib-only TF/cosine vector index stored in SQLite."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from typing import Any

from se_monitor import phase3_db

TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[가-힣]+")
AI_TERMS = {"ai", "인공지능", "머신러닝", "딥러닝", "데이터분석", "예측모델"}
WEATHER_TERMS = {
    "기상정보",
    "기상",
    "날씨",
    "기후",
    "기후데이터",
    "기후정보",
    "기상데이터",
    "기상자료",
    "기후자료",
    "기상청",
    "예보",
    "강수",
    "강우",
    "호우",
    "홍수",
    "수문",
    "온도",
    "폭염",
    "한파",
    "weather",
}


def tokenize(text: str) -> list[str]:
    text = (text or "").lower()
    tokens = TOKEN_RE.findall(text)
    # Add useful Korean compound sub-tokens without external tokenizers.
    extras: list[str] = []
    for token in tokens:
        for term in AI_TERMS | WEATHER_TERMS:
            t = term.lower()
            if t != token and t in token:
                extras.append(t)
    return tokens + extras


def _notice_text(notice: dict[str, Any]) -> str:
    parts = []
    for key in ("title", "summary", "organization", "executing_org", "category", "target", "application_period", "deadline_status"):
        if notice.get(key):
            parts.append(str(notice[key]))
    tags = notice.get("tags") or []
    if isinstance(tags, str):
        parts.append(tags)
    else:
        parts.extend(str(t) for t in tags)
    return "\n".join(parts)


def chunk_notice(notice: dict[str, Any]) -> list[str]:
    title = str(notice.get("title") or "")
    summary = str(notice.get("summary") or "")
    chunks: list[str] = []
    if title or summary:
        chunks.append((title + "\n" + summary).strip())
    # Include a metadata-rich chunk so organization/tags/deadline remain searchable.
    meta = _notice_text(notice).strip()
    if meta and meta not in chunks:
        chunks.append(meta)
    return chunks or [title or str(notice.get("source_id") or "")]


def vectorize(tokens: list[str]) -> dict[str, float]:
    counts = Counter(t.lower() for t in tokens if t)
    if not counts:
        return {}
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1.0
    return {k: v / norm for k, v in counts.items()}


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def init_vector_tables(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS vector_chunks(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notice_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            chunk_text TEXT NOT NULL,
            vector_json TEXT NOT NULL,
            raw_hash TEXT NOT NULL,
            source TEXT,
            source_id TEXT,
            title TEXT,
            url TEXT,
            deadline TEXT,
            deadline_status TEXT,
            metadata_json TEXT,
            UNIQUE(notice_id, chunk_index)
        )
        """
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS vector_index_meta(
            notice_id INTEGER PRIMARY KEY,
            raw_hash TEXT NOT NULL,
            chunk_count INTEGER NOT NULL,
            indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    con.commit()


def _hash_notice(notice: dict[str, Any]) -> str:
    return notice.get("raw_hash") or phase3_db.notice_hash(notice)


def index_notice(con: sqlite3.Connection, notice_id: int, notice_dict: dict[str, Any], force: bool = False) -> int:
    init_vector_tables(con)
    raw_hash = _hash_notice(notice_dict)
    meta = con.execute("SELECT raw_hash, chunk_count FROM vector_index_meta WHERE notice_id=?", (notice_id,)).fetchone()
    if meta and meta[0] == raw_hash and not force:
        return int(meta[1])
    con.execute("DELETE FROM vector_chunks WHERE notice_id=?", (notice_id,))
    metadata = {
        "source": notice_dict.get("source"),
        "source_id": notice_dict.get("source_id"),
        "title": notice_dict.get("title"),
        "url": notice_dict.get("url"),
        "deadline": notice_dict.get("deadline") or notice_dict.get("application_period"),
        "deadline_status": notice_dict.get("deadline_status"),
    }
    chunks = chunk_notice(notice_dict)
    for i, text in enumerate(chunks):
        vec = vectorize(tokenize(text))
        con.execute(
            """
            INSERT INTO vector_chunks(notice_id,chunk_index,chunk_text,vector_json,raw_hash,source,source_id,title,url,deadline,deadline_status,metadata_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                notice_id,
                i,
                text,
                json.dumps(vec, ensure_ascii=False, sort_keys=True),
                raw_hash,
                metadata["source"],
                metadata["source_id"],
                metadata["title"],
                metadata["url"],
                metadata["deadline"],
                metadata["deadline_status"],
                json.dumps(metadata, ensure_ascii=False, sort_keys=True),
            ),
        )
    con.execute(
        "REPLACE INTO vector_index_meta(notice_id,raw_hash,chunk_count,indexed_at) VALUES(?,?,?,CURRENT_TIMESTAMP)",
        (notice_id, raw_hash, len(chunks)),
    )
    con.commit()
    return len(chunks)


def _query_groups(query: str) -> list[set[str]]:
    q = set(tokenize(query))
    groups: list[set[str]] = []
    if q & AI_TERMS:
        groups.append(AI_TERMS)
    if q & WEATHER_TERMS:
        groups.append(WEATHER_TERMS)
    return groups


def _matches_groups(text: str, groups: list[set[str]]) -> bool:
    if not groups:
        return True
    toks = set(tokenize(text))
    return all(bool(toks & group) for group in groups)


def search(con: sqlite3.Connection, query: str, limit: int = 20, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    init_vector_tables(con)
    qvec = vectorize(tokenize(query))
    groups = _query_groups(query)
    sql = "SELECT * FROM vector_chunks"
    params: list[Any] = []
    where = []
    for key, value in (filters or {}).items():
        if key in {"source", "source_id", "deadline_status"}:
            where.append(f"{key}=?")
            params.append(value)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = con.execute(sql, params).fetchall()
    best: dict[int, dict[str, Any]] = {}
    for row in rows:
        chunk_text = row["chunk_text"] if isinstance(row, sqlite3.Row) else row[3]
        title = row["title"] if isinstance(row, sqlite3.Row) else row[8]
        combined_text = f"{title}\n{chunk_text}"
        if not _matches_groups(combined_text, groups):
            continue
        vec = json.loads(row["vector_json"] if isinstance(row, sqlite3.Row) else row[4])
        base_score = cosine(qvec, vec)
        # Do not show zero-evidence filler cards for ordinary queries.
        # Compound concept queries may still pass when every required concept group is present;
        # they receive a small explainable boost only after the AND gate succeeds.
        if base_score <= 0 and not groups:
            continue
        score = base_score
        if groups:
            score += 0.05 * len(groups)
        item = {
            "notice_id": row["notice_id"],
            "chunk_id": row["id"],
            "score": score,
            "evidence": chunk_text,
            "chunk_text": chunk_text,
            "source": row["source"],
            "source_id": row["source_id"],
            "title": row["title"],
            "url": row["url"],
            "deadline": row["deadline"],
            "deadline_status": row["deadline_status"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }
        prev = best.get(item["notice_id"])
        if prev is None or item["score"] > prev["score"]:
            best[item["notice_id"]] = item
    results = sorted(best.values(), key=lambda x: x["score"], reverse=True)
    return results[:limit]


def reindex_all(con: sqlite3.Connection) -> int:
    init_vector_tables(con)
    total = 0
    for notice in phase3_db.list_notices(con, limit=100000):
        total += index_notice(con, notice["id"], notice, force=True)
    return total
