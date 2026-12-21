import sqlite3


def _validate_transaction_type(type: str) -> None:
    """Kiểm tra loại giao dịch hợp lệ trước truy vấn."""
    if type not in {"income", "expense"}:
        raise ValueError("Loại giao dịch phải là 'income' hoặc 'expense'.")


def total_by_category(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
    type: str = "expense",
) -> list[tuple[int, str | None, str, float]]:
    """Tổng hợp chi tiêu hoặc thu nhập theo danh mục trong tháng."""
    _validate_transaction_type(type)
    rows = conn.execute(
        "SELECT c.id, c.key, c.name, SUM(t.amount) AS total "
        "FROM transactions t "
        "JOIN categories c ON c.id = t.category_id "
        "WHERE t.user_id = ? AND t.type = ? AND t.date LIKE ? || '%' "
        "GROUP BY c.id, c.key, c.name "
        "ORDER BY total DESC",
        (user_id, type, month),
    ).fetchall()
    return [
        (
            row["id"],
            row["key"],
            row["name"],
            float(row["total"]),
        )
        for row in rows
    ]


def total_by_month(
    conn: sqlite3.Connection,
    user_id: int,
    year: str,
    type: str,
) -> list[tuple[str, float]]:
    """Tổng hợp theo từng tháng trong một năm."""
    _validate_transaction_type(type)
    rows = conn.execute(
        "SELECT substr(t.date, 1, 7) AS month, SUM(t.amount) AS total "
        "FROM transactions t "
        "WHERE t.user_id = ? AND t.type = ? "
        "AND t.date LIKE ? "
        "GROUP BY substr(t.date, 1, 7) "
        "ORDER BY month ASC",
        (user_id, type, f"{year}%"),
    ).fetchall()
    return [(row["month"], float(row["total"])) for row in rows]


def monthly_summary(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
) -> dict[str, float]:
    """Tổng hợp tổng thu, tổng chi và số dư của một tháng."""
    row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) "
        "AS total_income, "
        "COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) "
        "AS total_expense "
        "FROM transactions "
        "WHERE user_id = ? AND date LIKE ? || '%' ",
        (user_id, month),
    ).fetchone()
    total_income = float(row["total_income"])
    total_expense = float(row["total_expense"])
    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "balance": total_income - total_expense,
    }
