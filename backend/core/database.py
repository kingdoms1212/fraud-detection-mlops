"""DB 접속과 시계. 시각은 전부 시간대 표시 없는 UTC 로 저장한다."""

import os
from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.engine import URL


def utc_now():
    return datetime.now(UTC).replace(tzinfo=None)


def iso(value):
    """DB 의 UTC 시각을 응답용 문자열로. 값이 없으면 None."""
    return value.replace(tzinfo=UTC).isoformat() if value else None


def mysql_engine():
    url = URL.create(
        "mysql+pymysql",
        username=os.getenv("FRAUDOPS_DB_USER", "fraudops"),
        password=os.getenv("FRAUDOPS_DB_PASSWORD"),
        host=os.getenv("FRAUDOPS_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("FRAUDOPS_DB_PORT", "3306")),
        database="fraudops",
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, pool_pre_ping=True, connect_args={
        "connect_timeout": 3, "read_timeout": 5, "write_timeout": 5,
        "init_command": "SET time_zone = '+00:00'",
    })


class Database:
    def __init__(self, engine, clock=None):
        self.engine = engine
        self.clock = clock or utc_now
