import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from budget import get_budget_status, set_budget
from database import init_db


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


def _create_user(conn: sqlite3.Connection, username: str) -> int:
    """Tạo người dùng mẫu và trả về mã người dùng."""
    cursor = conn.execute(
        "INSERT INTO users (username, password_hash, salt) "
        "VALUES (?, ?, ?)",
        (username, "hash", "salt"),
    )
    user_id = cursor.lastrowid
    assert user_id is not None
    return user_id


def _create_category(
    conn: sqlite3.Connection,
    user_id: int,
    name: str,
    category_type: str = "expense",
    key: str | None = None,
) -> int:
    """Tạo danh mục mẫu và trả về mã danh mục."""
    cursor = conn.execute(
        "INSERT INTO categories (user_id, name, key, type) "
        "VALUES (?, ?, ?, ?)",
        (user_id, name, key, category_type),
    )
    category_id = cursor.lastrowid
    assert category_id is not None
    return category_id


def _add_transaction(
    conn: sqlite3.Connection,
    user_id: int,
    category_id: int,
    amount: float,
    date: str,
    transaction_type: str = "expense",
) -> None:
    """Thêm giao dịch mẫu bằng SQL."""
    conn.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, date) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, category_id, transaction_type, amount, date),
    )


def test_set_budget_inserts_then_updates_existing_record(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cùng bộ khóa cập nhật một bản ghi ngân sách."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_id = _create_category(db_connection, user_id, "Food")

    first_budget_id = set_budget(
        db_connection,
        user_id,
        category_id,
        "2026-01",
        100.0,
    )
    second_budget_id = set_budget(
        db_connection,
        user_id,
        category_id,
        "2026-01",
        150.0,
    )
    rows = db_connection.execute(
        "SELECT id, limit_amount FROM budgets "
        "WHERE user_id = ? AND category_id = ? AND month = ?",
        (user_id, category_id, "2026-01"),
    ).fetchall()

    assert isinstance(first_budget_id, int) and first_budget_id > 0
    assert second_budget_id == first_budget_id
    assert len(rows) == 1
    assert rows[0]["id"] == first_budget_id
    assert rows[0]["limit_amount"] == 150.0


@pytest.mark.parametrize(
    ("invalid_field", "invalid_value"),
    [
        ("limit_amount", 0),
        ("limit_amount", -1),
        ("limit_amount", float("nan")),
        ("limit_amount", float("inf")),
        ("limit_amount", True),
        ("limit_amount", "100"),
        ("month", "2026-1"),
        ("month", "2026-13"),
        ("month", ""),
        ("month", None),
        ("user_id", 0),
        ("user_id", True),
        ("category", "missing"),
        ("category", "other_user"),
        ("category", "income"),
    ],
)
def test_set_budget_rejects_invalid_values_without_inserting(
    db_connection: sqlite3.Connection,
    invalid_field: str,
    invalid_value: object,
) -> None:
    """Xác nhận dữ liệu sai bị từ chối và không lưu ngân sách."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    other_user_id = _create_user(db_connection, "other-user")
    expense_category_id = _create_category(
        db_connection,
        user_id,
        "Food",
    )
    other_category_id = _create_category(
        db_connection,
        other_user_id,
        "Other food",
    )
    income_category_id = _create_category(
        db_connection,
        user_id,
        "Salary",
        category_type="income",
    )

    target_user_id = user_id
    category_id = expense_category_id
    month = "2026-01"
    limit_amount: object = 100.0
    if invalid_field == "limit_amount":
        limit_amount = invalid_value
    elif invalid_field == "month":
        month = invalid_value
    elif invalid_field == "user_id":
        target_user_id = invalid_value
    elif invalid_value == "other_user":
        category_id = other_category_id
    elif invalid_value == "income":
        category_id = income_category_id
    else:
        category_id = 999999

    with pytest.raises(ValueError):
        set_budget(
            db_connection,
            target_user_id,
            category_id,
            month,
            limit_amount,
        )

    count = db_connection.execute(
        "SELECT COUNT(*) FROM budgets"
    ).fetchone()[0]
    assert count == 0


@pytest.mark.parametrize(
    ("amount", "expected_spent", "expected_percent", "expected_status"),
    [
        (79.0, 79.0, 79.0, "safe"),
        (79.99, 79.99, 79.99, "safe"),
        (80.0, 80.0, 80.0, "near"),
        (100.0, 100.0, 100.0, "near"),
        (100.01, 100.01, 100.01, "over"),
        (None, 0.0, 0.0, "safe"),
    ],
)
def test_get_budget_status_uses_percentage_thresholds(
    db_connection: sqlite3.Connection,
    amount: float | None,
    expected_spent: float,
    expected_percent: float,
    expected_status: str,
) -> None:
    """Xác nhận trạng thái dùng phần trăm và gồm đúng các ngưỡng."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_id = _create_category(
        db_connection,
        user_id,
        f"Category {expected_status} {amount}",
    )
    set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
    if amount is not None:
        _add_transaction(
            db_connection,
            user_id,
            category_id,
            amount,
            "2026-01-15",
        )

    result = get_budget_status(db_connection, user_id, "2026-01")

    assert len(result) == 1
    assert result[0]["spent"] == expected_spent
    assert result[0]["percent_used"] == expected_percent
    assert result[0]["remaining"] == round(100.0 - expected_spent, 2)
    assert result[0]["status"] == expected_status


def test_get_budget_status_returns_exact_fields_and_rounded_values(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cấu trúc kết quả, key tùy chọn và giá trị tính toán."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    food_category_id = _create_category(
        db_connection,
        user_id,
        "Food",
        key="food",
    )
    custom_category_id = _create_category(
        db_connection,
        user_id,
        "Custom",
    )
    set_budget(db_connection, user_id, food_category_id, "2026-01", 300.0)
    set_budget(db_connection, user_id, custom_category_id, "2026-01", 100.0)
    _add_transaction(
        db_connection,
        user_id,
        food_category_id,
        100.0,
        "2026-01-10",
    )
    _add_transaction(
        db_connection,
        user_id,
        custom_category_id,
        101.0,
        "2026-01-11",
    )

    results = get_budget_status(db_connection, user_id, "2026-01")
    by_id = {row["category_id"]: row for row in results}
    expected_keys = {
        "category_id",
        "category_key",
        "category",
        "limit",
        "spent",
        "remaining",
        "percent_used",
        "status",
    }

    assert set(by_id[food_category_id]) == expected_keys
    assert by_id[food_category_id] == {
        "category_id": food_category_id,
        "category_key": "food",
        "category": "Food",
        "limit": 300.0,
        "spent": 100.0,
        "remaining": 200.0,
        "percent_used": 33.33,
        "status": "safe",
    }
    assert set(by_id[custom_category_id]) == expected_keys
    assert by_id[custom_category_id] == {
        "category_id": custom_category_id,
        "category_key": None,
        "category": "Custom",
        "limit": 100.0,
        "spent": 101.0,
        "remaining": -1.0,
        "percent_used": 101.0,
        "status": "over",
    }


def test_get_budget_status_isolates_user_month_and_transaction_type(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận thống kê chỉ tính chi tiêu của đúng user và tháng."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    other_user_id = _create_user(db_connection, "other-user")
    expense_category_id = _create_category(
        db_connection,
        user_id,
        "Food",
    )
    other_expense_category_id = _create_category(
        db_connection,
        other_user_id,
        "Other food",
    )
    income_category_id = _create_category(
        db_connection,
        user_id,
        "Salary",
        category_type="income",
    )
    set_budget(
        db_connection,
        user_id,
        expense_category_id,
        "2026-01",
        100.0,
    )
    set_budget(
        db_connection,
        user_id,
        expense_category_id,
        "2026-02",
        200.0,
    )
    set_budget(
        db_connection,
        other_user_id,
        other_expense_category_id,
        "2026-01",
        300.0,
    )
    _add_transaction(
        db_connection,
        user_id,
        expense_category_id,
        15.0,
        "2026-01-10",
    )
    _add_transaction(
        db_connection,
        user_id,
        expense_category_id,
        25.0,
        "2026-02-10",
    )
    _add_transaction(
        db_connection,
        other_user_id,
        other_expense_category_id,
        35.0,
        "2026-01-10",
    )
    _add_transaction(
        db_connection,
        user_id,
        income_category_id,
        45.0,
        "2026-01-10",
        transaction_type="income",
    )

    results = get_budget_status(db_connection, user_id, "2026-01")

    assert len(results) == 1
    assert results[0]["category_id"] == expense_category_id
    assert results[0]["spent"] == 15.0
    assert results[0]["limit"] == 100.0


def test_get_budget_status_orders_and_returns_empty_without_budgets(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận sắp xếp theo phần trăm, rồi mã và kết quả rỗng."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_ids = [
        _create_category(db_connection, user_id, f"Category {index}")
        for index in range(4)
    ]
    assert get_budget_status(db_connection, user_id, "2026-01") == []

    for category_id in category_ids:
        set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
    _add_transaction(
        db_connection, user_id, category_ids[0], 50.0, "2026-01-01"
    )
    _add_transaction(
        db_connection, user_id, category_ids[1], 80.0, "2026-01-02"
    )
    _add_transaction(
        db_connection, user_id, category_ids[2], 80.0, "2026-01-03"
    )

    results = get_budget_status(db_connection, user_id, "2026-01")

    assert [row["category_id"] for row in results] == [
        category_ids[1],
        category_ids[2],
        category_ids[0],
        category_ids[3],
    ]
    assert get_budget_status(db_connection, user_id, "2026-02") == []


def test_get_budget_status_rounds_float_sums_before_computing_percentage(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tổng 0.1 và 0.2 được làm tròn trước khi tính tỷ lệ."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_id = _create_category(db_connection, user_id, "Food")
    set_budget(db_connection, user_id, category_id, "2026-01", 0.3)
    _add_transaction(
        db_connection, user_id, category_id, 0.1, "2026-01-10"
    )
    _add_transaction(
        db_connection, user_id, category_id, 0.2, "2026-01-11"
    )

    result = get_budget_status(db_connection, user_id, "2026-01")

    assert result[0]["spent"] == 0.3
    assert result[0]["percent_used"] == 100.0
    assert result[0]["status"] == "near"


@pytest.mark.parametrize(
    ("invalid_field", "invalid_value"),
    [
        ("month", "2026-1"),
        ("month", "2026-13"),
        ("month", ""),
        ("month", None),
        ("month", 202601),
        ("user_id", 0),
        ("user_id", True),
        ("user_id", "1"),
    ],
)
def test_get_budget_status_rejects_invalid_arguments(
    db_connection: sqlite3.Connection,
    invalid_field: str,
    invalid_value: object,
) -> None:
    """Xác nhận tham số sai bị từ chối dù chưa có ngân sách."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    target_user_id: object = user_id
    month: object = "2026-01"
    if invalid_field == "user_id":
        target_user_id = invalid_value
    else:
        month = invalid_value

    with pytest.raises(ValueError):
        get_budget_status(db_connection, target_user_id, month)


def test_get_budget_status_ignores_income_transactions_in_the_same_category(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận chỉ giao dịch expense được tính trong spent."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_id = _create_category(db_connection, user_id, "Food")
    set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        30.0,
        "2026-01-10",
    )
    db_connection.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, date) "
        "VALUES (?, ?, 'income', ?, ?)",
        (user_id, category_id, 500.0, "2026-01-11"),
    )

    result = get_budget_status(db_connection, user_id, "2026-01")

    assert len(result) == 1
    assert result[0]["spent"] == 30.0


def test_set_budget_accepts_integer_limit(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận hạn mức kiểu int được lưu và trả về dạng số tiền."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    category_id = _create_category(db_connection, user_id, "Food")

    set_budget(db_connection, user_id, category_id, "2026-01", 100)

    result = get_budget_status(db_connection, user_id, "2026-01")

    assert len(result) == 1
    assert result[0]["limit"] == 100.0


def test_set_budget_keeps_other_months_and_categories_separate(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cập nhật một ngân sách không ảnh hưởng các bộ khóa khác."""
    init_db(db_connection)
    user_id = _create_user(db_connection, "budget-user")
    first_category_id = _create_category(
        db_connection,
        user_id,
        "Food",
    )
    second_category_id = _create_category(
        db_connection,
        user_id,
        "Transport",
    )
    keys = [
        (first_category_id, "2026-01"),
        (first_category_id, "2026-02"),
        (second_category_id, "2026-01"),
        (second_category_id, "2026-02"),
    ]
    for category_id, month in keys:
        set_budget(db_connection, user_id, category_id, month, 100.0)

    original_rows = db_connection.execute(
        "SELECT id, category_id, month, limit_amount "
        "FROM budgets WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    original_ids = {
        (row["category_id"], row["month"]): row["id"]
        for row in original_rows
    }

    updated_id = set_budget(
        db_connection,
        user_id,
        first_category_id,
        "2026-01",
        125.0,
    )
    rows = db_connection.execute(
        "SELECT id, category_id, month, limit_amount "
        "FROM budgets WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    by_key = {
        (row["category_id"], row["month"]): row
        for row in rows
    }

    assert len(rows) == 4
    assert updated_id == original_ids[(first_category_id, "2026-01")]
    assert set(by_key) == set(keys)
    for key in keys:
        assert by_key[key]["id"] == original_ids[key]
        expected_limit = 125.0 if key == keys[0] else 100.0
        assert by_key[key]["limit_amount"] == expected_limit
