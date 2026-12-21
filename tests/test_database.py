import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from database import get_connection, init_db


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


def _create_user_and_category(conn: sqlite3.Connection) -> tuple[int, int]:
    """Tạo người dùng và danh mục hợp lệ để kiểm thử giao dịch."""
    user_cursor = conn.execute(
        "INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)",
        ("test-user", "hash", "salt"),
    )
    user_id = user_cursor.lastrowid
    assert user_id is not None

    category_cursor = conn.execute(
        "INSERT INTO categories (user_id, name, type) VALUES (?, ?, ?)",
        (user_id, "Food", "expense"),
    )
    category_id = category_cursor.lastrowid
    assert category_id is not None
    return user_id, category_id


def test_init_db_creates_four_tables(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận init_db tạo đủ bốn bảng theo đặc tả."""
    init_db(db_connection)

    rows = db_connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = ? AND name NOT LIKE 'sqlite_%'",
        ("table",),
    ).fetchall()
    table_names = {row[0] for row in rows}

    assert {"users", "categories", "transactions", "budgets"} <= table_names


def test_init_db_is_idempotent(db_connection: sqlite3.Connection) -> None:
    """Xác nhận có thể gọi init_db hai lần liên tiếp."""
    init_db(db_connection)
    init_db(db_connection)


def test_transaction_rejects_nonexistent_user(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận giao dịch không thể tham chiếu người dùng không tồn tại."""
    init_db(db_connection)
    _, category_id = _create_user_and_category(db_connection)

    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            "INSERT INTO transactions "
            "(user_id, category_id, type, amount, date) "
            "VALUES (?, ?, ?, ?, ?)",
            (-1, category_id, "expense", 10.0, "2026-01-01"),
        )


def test_transaction_rejects_negative_amount(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cơ sở dữ liệu từ chối giao dịch có số tiền âm."""
    init_db(db_connection)
    user_id, category_id = _create_user_and_category(db_connection)

    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            "INSERT INTO transactions "
            "(user_id, category_id, type, amount, date) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, category_id, "expense", -10.0, "2026-01-01"),
        )


def test_get_connection_enables_foreign_keys_and_row_factory(
    tmp_path: Path,
) -> None:
    """Xác nhận get_connection cấu hình đúng khóa ngoại và Row."""
    conn = get_connection(str(tmp_path / "test.db"))
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.row_factory is sqlite3.Row
    finally:
        conn.close()


def test_category_schema_matches_specification(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận thứ tự cột danh mục và key của danh mục."""
    init_db(db_connection)

    columns = db_connection.execute(
        "PRAGMA table_info(categories)"
    ).fetchall()
    assert [column[1] for column in columns] == [
        "id",
        "user_id",
        "name",
        "key",
        "type",
    ]


def test_init_db_creates_transaction_indexes(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận hai chỉ mục giao dịch được tạo."""
    init_db(db_connection)

    indexes = db_connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'index' AND name LIKE 'idx_tx_%'"
    ).fetchall()
    assert {index["name"] for index in indexes} == {
        "idx_tx_user_date",
        "idx_tx_user_category",
    }
