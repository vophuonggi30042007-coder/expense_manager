import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from auth import register
from category_ai import build_predictor
from database import get_connection, init_db
from transactions import add_category, add_transaction


@pytest.fixture
def account(tmp_path: Path) -> Iterator[tuple[sqlite3.Connection, int]]:
    """Cung cấp database tạm có một người dùng chưa có giao dịch."""
    conn = get_connection(str(tmp_path / "ai.db"))
    init_db(conn)
    user_id = register(conn, "alice", "secret123")
    yield conn, user_id
    conn.close()


def _category(conn: sqlite3.Connection, user_id: int, key: str) -> int:
    """Tìm mã danh mục mặc định theo key."""
    row = conn.execute(
        "SELECT id FROM categories WHERE user_id = ? AND key = ?",
        (user_id, key),
    ).fetchone()
    return row["id"]


# Các câu này không trùng nguyên văn với ví dụ ban đầu.
@pytest.mark.parametrize(
    ("note", "key"),
    [
        ("學校午餐", "food"),
        ("和朋友喝咖啡", "food"),
        ("雞肉飯", "food"),
        ("買捷運票", "transport"),
        ("機車加油", "transport"),
        ("英文課本", "study"),
        ("週末看電影", "entertainment"),
        ("新的鞋子", "shopping"),
        ("這個月房租", "other"),
        ("打工", "parttime"),
        ("領獎學金", "other_income"),
        ("Cà phê với bạn", "food"),
        ("com trua o truong", "food"),
        ("đổ xăng xe máy", "transport"),
        ("Coffee with friends", "food"),
        ("new running shoes", "shopping"),
    ],
)
def test_predicts_new_user_notes(
    account: tuple[sqlite3.Connection, int],
    note: str,
    key: str,
) -> None:
    """Xác nhận người dùng mới vẫn được gợi ý đúng bằng ba thứ tiếng."""
    conn, user_id = account
    expected = _category(conn, user_id, key)
    assert build_predictor(conn, user_id).predict(note) == expected


@pytest.mark.parametrize("note", ["", "   ", "!!!", "xyzabc", "12345"])
def test_returns_none_when_unsure(
    account: tuple[sqlite3.Connection, int],
    note: str,
) -> None:
    """Xác nhận không đoán bừa khi ghi chú không có từ nào đã học."""
    conn, user_id = account
    assert build_predictor(conn, user_id).predict(note) is None


def test_learns_from_user_choice(
    account: tuple[sqlite3.Connection, int],
) -> None:
    """Xác nhận người dùng sửa một lần thì lần sau đoán theo."""
    conn, user_id = account
    fun = _category(conn, user_id, "entertainment")
    food = _category(conn, user_id, "food")
    assert build_predictor(conn, user_id).predict("珍珠奶茶") == food

    add_transaction(
        conn, user_id, fun, "expense", 60.0, "珍珠奶茶", "2026-01-01"
    )
    assert build_predictor(conn, user_id).predict("珍珠奶茶") == fun


def test_learns_custom_category(
    account: tuple[sqlite3.Connection, int],
) -> None:
    """Xác nhận học được danh mục người dùng tự tạo."""
    conn, user_id = account
    pets = add_category(conn, user_id, "寵物", "expense")
    add_transaction(
        conn, user_id, pets, "expense", 300.0, "貓咪飼料", "2026-01-01"
    )
    assert build_predictor(conn, user_id).predict("買貓咪飼料") == pets


def test_does_not_learn_from_other_users(
    account: tuple[sqlite3.Connection, int],
) -> None:
    """Xác nhận dữ liệu của người khác không ảnh hưởng gợi ý."""
    conn, user_id = account
    other_id = register(conn, "bob", "secret123")
    fun = _category(conn, other_id, "entertainment")
    add_transaction(
        conn, other_id, fun, "expense", 60.0, "珍珠奶茶", "2026-01-01"
    )
    food = _category(conn, user_id, "food")
    assert build_predictor(conn, user_id).predict("珍珠奶茶") == food
