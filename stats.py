import re
import sqlite3


_MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
_YEAR_PATTERN = r"^\d{4}$"


def _validate_user_id(user_id: object) -> None:
    """Kiểm tra mã người dùng là số nguyên dương."""
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id <= 0
    ):
        raise ValueError("user_id phải là số nguyên dương.")


def _validate_month(month: object) -> None:
    """Kiểm tra tháng có định dạng YYYY-MM hợp lệ."""
    if (
        not isinstance(month, str)
        or re.fullmatch(_MONTH_PATTERN, month) is None
    ):
        raise ValueError("month phải có định dạng YYYY-MM hợp lệ.")


def _validate_year(year: object) -> str:
    """Kiểm tra năm có đúng bốn chữ số và trả về dạng chuỗi."""
    if isinstance(year, bool):
        raise ValueError("year phải gồm đúng bốn chữ số.")
    year_text = str(year)
    if re.fullmatch(_YEAR_PATTERN, year_text) is None:
        raise ValueError("year phải gồm đúng bốn chữ số.")
    return year_text


def _validate_transaction_type(type: object) -> None:
    """Kiểm tra loại giao dịch hợp lệ trước truy vấn."""
    if not isinstance(type, str) or type not in {"income", "expense"}:
        raise ValueError("Loại giao dịch phải là 'income' hoặc 'expense'.")


def total_by_category(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
    type: str = "expense",
) -> list[tuple[int, str | None, str, float]]:
    """Tổng hợp chi tiêu hoặc thu nhập theo danh mục trong tháng."""
    _validate_user_id(user_id)
    _validate_month(month)
    _validate_transaction_type(type)
    rows = conn.execute(
        "SELECT c.id, c.key, c.name, SUM(t.amount) AS total "
        "FROM transactions t "
        "JOIN categories c ON c.id = t.category_id "
        "WHERE t.user_id = ? AND t.type = ? "
        "AND t.date BETWEEN ? AND ? "
        "GROUP BY c.id, c.key, c.name "
        "ORDER BY ROUND(SUM(t.amount), 2) DESC, c.id ASC",
        (user_id, type, f"{month}-01", f"{month}-31"),
    ).fetchall()
    return [
        (
            row["id"],
            row["key"],
            row["name"],
            round(float(row["total"]), 2),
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
    _validate_user_id(user_id)
    year_text = _validate_year(year)
    _validate_transaction_type(type)
    rows = conn.execute(
        "SELECT substr(t.date, 1, 7) AS month, SUM(t.amount) AS total "
        "FROM transactions t "
        "WHERE t.user_id = ? AND t.type = ? "
        "AND t.date BETWEEN ? AND ? "
        "GROUP BY substr(t.date, 1, 7) "
        "ORDER BY month ASC",
        (user_id, type, f"{year_text}-01-01", f"{year_text}-12-31"),
    ).fetchall()
    return [(row["month"], round(float(row["total"]), 2)) for row in rows]


def monthly_summary(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
) -> dict[str, float]:
    """Tổng hợp tổng thu, tổng chi và số dư của một tháng."""
    _validate_user_id(user_id)
    _validate_month(month)
    row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) "
        "AS total_income, "
        "COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) "
        "AS total_expense "
        "FROM transactions "
        "WHERE user_id = ? AND date BETWEEN ? AND ?",
        (user_id, f"{month}-01", f"{month}-31"),
    ).fetchone()
    total_income = round(float(row["total_income"]), 2)
    total_expense = round(float(row["total_expense"]), 2)
    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "balance": round(total_income - total_expense, 2),
    }
