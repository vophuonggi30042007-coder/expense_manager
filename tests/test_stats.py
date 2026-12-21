import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from database import init_db
from stats import monthly_summary, total_by_category, total_by_month


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp kết nối SQLite tạm cho mỗi bài kiểm thử."""
    conn = sqlite3.connect(tmp_path / "test.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _create_user(conn: sqlite3.Connection) -> int:
    """Tạo người dùng mẫu cho các bài kiểm thử thống kê."""
    cursor = conn.execute(
        "INSERT INTO users (username, password_hash, salt) "
        "VALUES (?, ?, ?)",
        ("test-user", "hash", "salt"),
    )
    user_id = cursor.lastrowid
    assert user_id is not None
    return user_id


def test_database_statistics_match_specification(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tổng theo danh mục, tháng và báo cáo tháng."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    food_cursor = db_connection.execute(
        "INSERT INTO categories "
        "(user_id, name, key, type) VALUES (?, ?, ?, ?)",
        (user_id, "Food", None, "expense"),
    )
    food_category = food_cursor.lastrowid
    assert food_category is not None
    salary_cursor = db_connection.execute(
        "INSERT INTO categories "
        "(user_id, name, key, type) VALUES (?, ?, ?, ?)",
        (user_id, "Salary", "salary", "income"),
    )
    salary_category = salary_cursor.lastrowid
    assert salary_category is not None

    db_connection.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, date) "
        "VALUES (?, ?, 'expense', 30.0, '2026-01-10'), "
        "(?, ?, 'expense', 20.0, '2026-01-20'), "
        "(?, ?, 'income', 100.0, '2026-01-15')",
        (
            user_id,
            food_category,
            user_id,
            food_category,
            user_id,
            salary_category,
        ),
    )

    assert total_by_category(
        db_connection,
        user_id,
        "2026-01",
        "expense",
    ) == [(food_category, None, "Food", 50.0)]
    assert total_by_month(
        db_connection,
        user_id,
        "2026",
        "expense",
    ) == [("2026-01", 50.0)]
    assert monthly_summary(db_connection, user_id, "2026-01") == {
        "total_income": 100.0,
        "total_expense": 50.0,
        "balance": 50.0,
    }
