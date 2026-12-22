import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from auth import (
    get_user_language,
    login,
    register,
    set_user_language,
)
from database import get_connection, init_db
from i18n import get_language, set_language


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


def test_new_user_has_vietnamese_language(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận người dùng mới mặc định dùng tiếng Việt."""
    user_id = register(db_connection, "alice", "secret123")

    assert get_user_language(db_connection, user_id) == "vi"


@pytest.mark.parametrize("language", ["vi", "en", "zh_TW"])
def test_set_and_get_user_language(
    db_connection: sqlite3.Connection,
    language: str,
) -> None:
    """Xác nhận đổi và đọc lại ngôn ngữ người dùng."""
    user_id = register(db_connection, "alice", "secret123")

    assert set_user_language(db_connection, user_id, language) is True
    assert get_user_language(db_connection, user_id) == language


def test_user_language_persists_after_reopening_database(
    tmp_path: Path,
) -> None:
    """Xác nhận ngôn ngữ còn nguyên sau khi mở lại database."""
    db_path = tmp_path / "persistent.db"
    conn = get_connection(str(db_path))
    init_db(conn)
    user_id = register(conn, "alice", "secret123")
    assert set_user_language(conn, user_id, "zh_TW") is True
    conn.close()

    reopened_conn = get_connection(str(db_path))
    try:
        assert get_user_language(reopened_conn, user_id) == "zh_TW"
    finally:
        reopened_conn.close()


def test_changing_user_language_does_not_affect_other_users(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận đổi ngôn ngữ một người không đổi người còn lại."""
    first_user_id = register(db_connection, "alice", "secret123")
    second_user_id = register(db_connection, "bob", "secret123")

    assert set_user_language(db_connection, first_user_id, "en") is True
    assert get_user_language(db_connection, first_user_id) == "en"
    assert get_user_language(db_connection, second_user_id) == "vi"


def test_user_language_handles_nonexistent_user(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cập nhật user thiếu trả False và đọc user thiếu báo lỗi."""
    user_id = register(db_connection, "alice", "secret123")
    missing_user_id = user_id + 100

    assert set_user_language(db_connection, missing_user_id, "en") is False
    with pytest.raises(ValueError):
        get_user_language(db_connection, missing_user_id)


@pytest.mark.parametrize("user_id", [0, -1, True, "1", None])
def test_user_language_rejects_invalid_user_ids(
    db_connection: sqlite3.Connection,
    user_id: object,
) -> None:
    """Xác nhận hai hàm từ chối user_id không hợp lệ."""
    assert register(db_connection, "alice", "secret123") == 1

    with pytest.raises(ValueError):
        get_user_language(db_connection, user_id)
    with pytest.raises(ValueError):
        set_user_language(db_connection, user_id, "en")


@pytest.mark.parametrize(
    "code",
    [
        "fr",
        "VI",
        "",
        None,
        5,
        ["vi"],
    ],
)
def test_set_user_language_rejects_invalid_codes_without_updating(
    db_connection: sqlite3.Connection,
    code: object,
) -> None:
    """Xác nhận mã sai bị từ chối và không đổi ngôn ngữ đã lưu."""
    user_id = register(db_connection, "alice", "secret123")
    assert set_user_language(db_connection, user_id, "en") is True

    with pytest.raises(ValueError):
        set_user_language(db_connection, user_id, code)

    assert get_user_language(db_connection, user_id) == "en"


def test_set_user_language_does_not_change_interface_language(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận đổi ngôn ngữ tài khoản không đổi ngôn ngữ giao diện."""
    user_id = register(db_connection, "alice", "secret123")
    previous_language = get_language()
    set_language("zh_TW")
    interface_language = get_language()

    try:
        assert set_user_language(db_connection, user_id, "en") is True
        assert get_language() == interface_language
    finally:
        set_language(previous_language)
