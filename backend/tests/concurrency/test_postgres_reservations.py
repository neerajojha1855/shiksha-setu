from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings


def test_postgres_for_update_prevents_over_allocation() -> None:
    db_url = get_settings().database_url
    if not db_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL DATABASE_URL not configured; skipping row-lock concurrency test.")

    pg_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1).replace(
        "postgres://", "postgresql+psycopg://", 1
    )
    engine = create_engine(pg_url, pool_pre_ping=True)

    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TEMP TABLE IF NOT EXISTS tmp_inventory_lock_test "
                "(id INT PRIMARY KEY, available INT NOT NULL, reserved INT NOT NULL)"
            )
        )
        conn.execute(
            text("INSERT INTO tmp_inventory_lock_test (id, available, reserved) VALUES (1, 100, 0) "
                 "ON CONFLICT (id) DO UPDATE SET available = 100, reserved = 0")
        )

    def attempt_reserve(amount: int) -> bool:
        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT available, reserved FROM tmp_inventory_lock_test WHERE id = 1 FOR UPDATE")
            ).first()
            if row is None or (row.available - row.reserved) < amount:
                return False
            conn.execute(
                text("UPDATE tmp_inventory_lock_test SET reserved = reserved + :amt WHERE id = 1"),
                {"amt": amount},
            )
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_reserve, [80, 80]))

    assert results.count(True) <= 1
