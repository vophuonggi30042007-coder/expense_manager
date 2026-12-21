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


def _create_category(
    conn: sqlite3.Connection,
    user_id: int,
    name: str,
    transaction_type: str,
) -> int:
    """Tạo danh mục mẫu và trả về mã danh mục."""
    cursor = conn.execute(
        "INSERT INTO categories (user_id, name, key, type) "
        "VALUES (?, ?, ?, ?)",
        (user_id, name, None, transaction_type),
    )
    category_id = cursor.lastrowid
    assert category_id is not None
    return category_id


def _add_transaction(
    conn: sqlite3.Connection,
    user_id: int,
    category_id: int,
    transaction_type: str,
    amount: float,
    date: str,
) -> None:
    """Thêm giao dịch mẫu vào cơ sở dữ liệu."""
    conn.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, date) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, category_id, transaction_type, amount, date),
    )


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


def test_total_by_category_orders_totals_then_category_id(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tổng lớn hơn đứng trước và hòa điểm theo mã danh mục."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    first_category = _create_category(
        db_connection,
        user_id,
        "First",
        "expense",
    )
    second_category = _create_category(
        db_connection,
        user_id,
        "Second",
        "expense",
    )
    third_category = _create_category(
        db_connection,
        user_id,
        "Third",
        "expense",
    )
    _add_transaction(
        db_connection, user_id, first_category, "expense", 20.0, "2026-01-01"
    )
    _add_transaction(
        db_connection, user_id, second_category, "expense", 30.0, "2026-01-02"
    )
    _add_transaction(
        db_connection, user_id, third_category, "expense", 20.0, "2026-01-03"
    )

    results = total_by_category(db_connection, user_id, "2026-01")

    assert [row[0] for row in results] == [
        second_category,
        first_category,
        third_category,
    ]
    assert [row[3] for row in results] == [30.0, 20.0, 20.0]


def test_total_by_category_ties_use_rounded_totals(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tổng 0.3 bằng nhau xếp theo mã danh mục sau khi làm tròn."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    category_a = _create_category(db_connection, user_id, "A", "expense")
    category_b = _create_category(db_connection, user_id, "B", "expense")
    _add_transaction(
        db_connection, user_id, category_a, "expense", 0.3, "2026-01-10"
    )
    _add_transaction(
        db_connection, user_id, category_b, "expense", 0.1, "2026-01-11"
    )
    _add_transaction(
        db_connection, user_id, category_b, "expense", 0.2, "2026-01-12"
    )

    results = total_by_category(db_connection, user_id, "2026-01")

    assert [row[0] for row in results] == [category_a, category_b]
    assert [row[3] for row in results] == [0.3, 0.3]


def test_statistics_isolate_users_and_periods(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận thống kê theo đúng người dùng, tháng và năm."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    other_user_id = db_connection.execute(
        "INSERT INTO users (username, password_hash, salt) "
        "VALUES (?, ?, ?)",
        ("other-user", "hash", "salt"),
    ).lastrowid
    assert other_user_id is not None
    expense_category = _create_category(
        db_connection,
        user_id,
        "Food",
        "expense",
    )
    income_category = _create_category(
        db_connection,
        user_id,
        "Salary",
        "income",
    )
    other_category = _create_category(
        db_connection,
        other_user_id,
        "Other food",
        "expense",
    )

    _add_transaction(
        db_connection, user_id, expense_category, "expense", 10.0, "2026-01-10"
    )
    _add_transaction(
        db_connection, user_id, income_category, "income", 40.0, "2026-01-15"
    )
    _add_transaction(
        db_connection, user_id, expense_category, "expense", 20.0, "2026-02-10"
    )
    _add_transaction(
        db_connection, user_id, expense_category, "expense", 30.0, "2025-01-10"
    )
    _add_transaction(
        db_connection,
        other_user_id,
        other_category,
        "expense",
        99.0,
        "2026-01-10",
    )

    assert total_by_category(
        db_connection,
        user_id,
        "2026-01",
    ) == [(expense_category, None, "Food", 10.0)]
    assert total_by_month(
        db_connection,
        user_id,
        "2026",
        "expense",
    ) == [("2026-01", 10.0), ("2026-02", 20.0)]
    assert monthly_summary(db_connection, user_id, "2026-01") == {
        "total_income": 40.0,
        "total_expense": 10.0,
        "balance": 30.0,
    }


def test_statistics_validate_type_and_income_filter(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận chỉ nhận hai loại và lọc đúng thu nhập."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    expense_category = _create_category(
        db_connection,
        user_id,
        "Food",
        "expense",
    )
    income_category = _create_category(
        db_connection,
        user_id,
        "Salary",
        "income",
    )
    _add_transaction(
        db_connection, user_id, expense_category, "expense", 15.0, "2026-01-10"
    )
    _add_transaction(
        db_connection, user_id, income_category, "income", 100.0, "2026-01-11"
    )

    assert total_by_category(
        db_connection,
        user_id,
        "2026-01",
        "income",
    ) == [(income_category, None, "Salary", 100.0)]
    assert total_by_month(
        db_connection,
        user_id,
        "2026",
        "income",
    ) == [("2026-01", 100.0)]
    with pytest.raises(ValueError):
        total_by_category(db_connection, user_id, "2026-01", "x")
    with pytest.raises(ValueError):
        total_by_month(db_connection, user_id, "2026", "x")


@pytest.mark.parametrize(
    "month",
    ["2026-1", "2026-13", "2026-00", "2026-01-15", "%", "", None, 202601],
)
def test_month_statistics_reject_invalid_month(
    db_connection: sqlite3.Connection,
    month: object,
) -> None:
    """Xác nhận hàm thống kê tháng từ chối giá trị không phải YYYY-MM."""
    init_db(db_connection)
    user_id = _create_user(db_connection)

    with pytest.raises(ValueError):
        total_by_category(db_connection, user_id, month)
    with pytest.raises(ValueError):
        monthly_summary(db_connection, user_id, month)


@pytest.mark.parametrize(
    "year",
    ["26", "20261", "%", "", "abcd", None],
)
def test_total_by_month_rejects_invalid_year(
    db_connection: sqlite3.Connection,
    year: object,
) -> None:
    """Xác nhận total_by_month từ chối năm không đúng bốn chữ số."""
    init_db(db_connection)
    user_id = _create_user(db_connection)

    with pytest.raises(ValueError):
        total_by_month(db_connection, user_id, year, "expense")


def test_monthly_summary_rounds_totals_before_calculating_balance(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tổng tiền và số dư được làm tròn về hai chữ số."""
    init_db(db_connection)
    user_id = _create_user(db_connection)
    expense_category = _create_category(
        db_connection,
        user_id,
        "Food",
        "expense",
    )
    income_category = _create_category(
        db_connection,
        user_id,
        "Salary",
        "income",
    )
    _add_transaction(
        db_connection, user_id, income_category, "income", 0.3, "2026-01-10"
    )
    _add_transaction(
        db_connection, user_id, expense_category, "expense", 0.1, "2026-01-11"
    )
    _add_transaction(
        db_connection, user_id, expense_category, "expense", 0.2, "2026-01-12"
    )

    summary = monthly_summary(db_connection, user_id, "2026-01")

    assert summary["total_expense"] == 0.3
    assert summary["balance"] == 0.0


def test_statistics_for_month_without_data_return_empty_and_zero_values(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận tháng không có giao dịch trả danh sách rỗng và tổng bằng 0."""
    init_db(db_connection)
    user_id = _create_user(db_connection)

    assert total_by_category(db_connection, user_id, "2026-01") == []
    assert monthly_summary(db_connection, user_id, "2026-01") == {
        "total_income": 0.0,
        "total_expense": 0.0,
        "balance": 0.0,
    }
