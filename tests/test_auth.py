import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from auth import login, register
from database import get_connection, init_db


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp cơ sở dữ liệu tạm đã khởi tạo cho mỗi bài kiểm thử."""
    conn = get_connection(str(tmp_path / "test.db"))
    init_db(conn)
    try:
        yield conn
    finally:
        conn.close()


def test_register_returns_user_id(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận đăng ký thành công trả về mã người dùng."""
    user_id = register(db_connection, "alice", "secret123")

    row = db_connection.execute(
        "SELECT id FROM users WHERE username = ?",
        ("alice",),
    ).fetchone()
    assert row is not None
    assert user_id == row["id"]


def test_register_rejects_duplicate_username(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tên đăng nhập đã tồn tại bị từ chối."""
    register(db_connection, "alice", "secret123")

    with pytest.raises(ValueError):
        register(db_connection, "alice", "another123")


def test_register_rejects_short_password(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận mật khẩu ngắn hơn sáu ký tự bị từ chối."""
    with pytest.raises(ValueError):
        register(db_connection, "alice", "12345")


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("", "secret123"),
        ("alice", ""),
    ],
)
def test_register_rejects_empty_credentials(
    db_connection: sqlite3.Connection,
    username: str,
    password: str,
) -> None:
    """Xác nhận tên đăng nhập hoặc mật khẩu rỗng bị từ chối."""
    with pytest.raises(ValueError):
        register(db_connection, username, password)


def test_login_returns_user_id_for_correct_credentials(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận đăng nhập đúng trả về mã người dùng."""
    user_id = register(db_connection, "alice", "secret123")

    assert login(db_connection, "alice", "secret123") == user_id


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("alice", "incorrect"),
        ("unknown", "secret123"),
    ],
)
def test_login_returns_none_for_incorrect_credentials(
    db_connection: sqlite3.Connection,
    username: str,
    password: str,
) -> None:
    """Xác nhận thông tin đăng nhập sai trả về None."""
    register(db_connection, "alice", "secret123")

    assert login(db_connection, username, password) is None


def test_password_hash_is_not_plaintext(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cơ sở dữ liệu không lưu mật khẩu dạng văn bản thường."""
    register(db_connection, "alice", "secret123")

    row = db_connection.execute(
        "SELECT password_hash FROM users WHERE username = ?",
        ("alice",),
    ).fetchone()
    assert row is not None
    assert row["password_hash"] != "secret123"


def test_new_user_has_nine_default_categories_with_nonempty_keys(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận người dùng mới có đủ danh mục mặc định với key hợp lệ."""
    user_id = register(db_connection, "alice", "secret123")

    rows = db_connection.execute(
        "SELECT type, key FROM categories WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    assert len(rows) == 9
    assert sum(row["type"] == "expense" for row in rows) == 6
    assert sum(row["type"] == "income" for row in rows) == 3
    assert all(row["key"] for row in rows)


def test_same_password_produces_different_password_hashes(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận salt riêng làm hash khác nhau giữa các người dùng."""
    register(db_connection, "alice", "secret123")
    register(db_connection, "bob", "secret123")

    rows = db_connection.execute(
        "SELECT password_hash FROM users WHERE username IN (?, ?)",
        ("alice", "bob"),
    ).fetchall()
    assert len(rows) == 2
    assert rows[0]["password_hash"] != rows[1]["password_hash"]
