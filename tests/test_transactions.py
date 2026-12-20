import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from auth import register
from database import get_connection, init_db
from transactions import (
    add_category,
    add_transaction,
    delete_category,
    delete_transaction,
    list_transactions,
    rename_category,
    update_transaction,
)


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp cơ sở dữ liệu tạm đã khởi tạo cho mỗi bài kiểm thử."""
    conn = get_connection(str(tmp_path / "test.db"))
    init_db(conn)
    try:
        yield conn
    finally:
        conn.close()


def _create_user(
    conn: sqlite3.Connection,
    username: str,
) -> tuple[int, dict[str, int]]:
    """Tạo người dùng cùng ánh xạ key danh mục sang mã danh mục."""
    user_id = register(conn, username, "secret123")
    rows = conn.execute(
        "SELECT id, key FROM categories WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    categories = {row["key"]: row["id"] for row in rows}
    return user_id, categories


@pytest.fixture
def user_data(
    db_connection: sqlite3.Connection,
) -> tuple[int, dict[str, int]]:
    """Cung cấp người dùng thử và các danh mục mặc định."""
    return _create_user(db_connection, "alice")


def test_add_transaction_returns_id(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận thêm giao dịch thành công trả về mã giao dịch."""
    user_id, categories = user_data

    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    row = db_connection.execute(
        "SELECT id FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert transaction_id == row["id"]


def test_update_transaction_changes_amount_and_note(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể sửa số tiền và ghi chú giao dịch."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert update_transaction(
        db_connection,
        user_id,
        transaction_id,
        amount=25.0,
        note="Updated lunch",
    )
    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 25.0
    assert row["note"] == "Updated lunch"


def test_delete_transaction_removes_it_and_missing_id_returns_false(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận xóa giao dịch và xử lý mã không tồn tại."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert delete_transaction(db_connection, user_id, transaction_id)
    assert list_transactions(db_connection, user_id) == []
    assert not delete_transaction(db_connection, user_id, transaction_id)


def test_list_transactions_returns_only_users_transactions(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận danh sách chứa đúng các giao dịch của người dùng."""
    user_id, categories = user_data
    first_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    second_id = add_transaction(
        db_connection,
        user_id,
        categories["transport"],
        "expense",
        5.0,
        "Bus",
        "2026-01-16",
    )

    transactions = list_transactions(db_connection, user_id)

    assert {transaction["id"] for transaction in transactions} == {
        first_id,
        second_id,
    }


@pytest.mark.parametrize("amount", [0, -1])
def test_add_transaction_rejects_nonpositive_amount(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
    amount: float,
) -> None:
    """Xác nhận số tiền bằng hoặc nhỏ hơn không bị từ chối."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            amount,
            "Invalid amount",
            "2026-01-15",
        )


@pytest.mark.parametrize(
    "date",
    [
        "01/15/2026",
        "2026-1-15",
        "2026-02-30",
    ],
)
def test_add_transaction_rejects_invalid_date(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
    date: str,
) -> None:
    """Xác nhận ngày sai định dạng hoặc không tồn tại bị từ chối."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            12.5,
            "Invalid date",
            date,
        )


def test_add_transaction_rejects_another_users_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận không thể dùng danh mục thuộc người dùng khác."""
    user_id, _ = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")

    assert other_user_id != user_id
    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            other_categories["food"],
            "expense",
            12.5,
            "Lunch",
            "2026-01-15",
        )


def test_add_transaction_rejects_mismatched_category_type(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận loại giao dịch phải khớp loại danh mục."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["salary"],
            "expense",
            12.5,
            "Salary",
            "2026-01-15",
        )


def test_list_transactions_includes_both_date_range_boundaries(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận lọc ngày bao gồm cả hai mốc và sắp xếp giảm dần."""
    user_id, categories = user_data
    dates = (
        "2026-01-09",
        "2026-01-10",
        "2026-01-12",
        "2026-01-15",
        "2026-01-16",
    )
    transaction_ids = [
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            10.0,
            date,
            date,
        )
        for date in dates
    ]

    transactions = list_transactions(
        db_connection,
        user_id,
        start_date="2026-01-10",
        end_date="2026-01-15",
    )

    assert [transaction["date"] for transaction in transactions] == [
        "2026-01-15",
        "2026-01-12",
        "2026-01-10",
    ]
    assert {transaction["id"] for transaction in transactions} == {
        transaction_ids[1],
        transaction_ids[2],
        transaction_ids[3],
    }


def test_list_transactions_filters_by_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể lọc giao dịch theo danh mục."""
    user_id, categories = user_data
    food_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    add_transaction(
        db_connection,
        user_id,
        categories["transport"],
        "expense",
        5.0,
        "Bus",
        "2026-01-16",
    )
    second_food_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        8.0,
        "Coffee",
        "2026-01-17",
    )

    transactions = list_transactions(
        db_connection,
        user_id,
        category_id=categories["food"],
    )

    assert {transaction["id"] for transaction in transactions} == {
        food_id,
        second_food_id,
    }


def test_add_and_rename_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể thêm và đổi tên danh mục."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "Thú cưng",
        "expense",
    )

    assert rename_category(db_connection, category_id, "Chăm sóc thú cưng")
    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Chăm sóc thú cưng"


def test_category_with_transactions_cannot_be_deleted_but_empty_category_can(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận chỉ xóa được danh mục chưa có giao dịch."""
    user_id, categories = user_data
    add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    with pytest.raises(ValueError):
        delete_category(db_connection, categories["food"])

    assert delete_category(db_connection, categories["parttime"])
    row = db_connection.execute(
        "SELECT id FROM categories WHERE id = ?",
        (categories["parttime"],),
    ).fetchone()
    assert row is None


def test_list_transactions_does_not_show_another_users_transactions(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận danh sách không lộ giao dịch của người dùng khác."""
    user_id, categories = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")
    own_transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    add_transaction(
        db_connection,
        other_user_id,
        other_categories["food"],
        "expense",
        50.0,
        "Other lunch",
        "2026-01-16",
    )

    transactions = list_transactions(db_connection, user_id)

    assert [transaction["id"] for transaction in transactions] == [
        own_transaction_id,
    ]


def test_update_transaction_rejects_negative_amount_without_changing_data(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận số tiền âm bị từ chối và dữ liệu giao dịch được giữ nguyên."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    with pytest.raises(ValueError):
        update_transaction(db_connection, user_id, transaction_id, amount=-5.0)

    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 12.5
    assert row["note"] == "Lunch"


def test_update_transaction_rejects_invalid_date(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận ngày không đúng định dạng bị từ chối khi sửa."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    with pytest.raises(ValueError):
        update_transaction(
            db_connection,
            user_id,
            transaction_id,
            date="2026-02-30",
        )


def test_update_transaction_returns_false_for_missing_id(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận sửa giao dịch không tồn tại trả về False."""
    user_id, _ = user_data
    assert not update_transaction(db_connection, user_id, 99999, amount=20.0)


def test_add_category_trims_surrounding_whitespace(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên danh mục được cắt khoảng trắng ở hai đầu."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "  Thú cưng  ",
        "expense",
    )

    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Thú cưng"


def test_add_category_rejects_duplicate_name_after_trimming(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên trùng sau khi cắt khoảng trắng bị từ chối."""
    user_id, _ = user_data
    add_category(db_connection, user_id, "Thú cưng", "expense")

    with pytest.raises(ValueError):
        add_category(db_connection, user_id, "Thú cưng ", "expense")


def test_rename_category_trims_surrounding_whitespace(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên mới được cắt khoảng trắng ở hai đầu."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "Thú cưng",
        "expense",
    )

    assert rename_category(db_connection, category_id, "  Chăm sóc  ")
    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Chăm sóc"


def test_update_transaction_returns_false_for_another_user_without_changes(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận người dùng khác không thể sửa giao dịch."""
    user_id, categories = user_data
    other_user_id, _ = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert not update_transaction(
        db_connection,
        other_user_id,
        transaction_id,
        amount=50.0,
    )
    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 12.5
    assert row["note"] == "Lunch"


def test_delete_transaction_returns_false_for_another_user(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận người dùng khác không thể xóa giao dịch."""
    user_id, categories = user_data
    other_user_id, _ = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert not delete_transaction(db_connection, other_user_id, transaction_id)
    row = db_connection.execute(
        "SELECT id FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
