import math
import re
import sqlite3

from stats import total_by_category


_MONTH_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])$"


def _validate_id(value: object, field_name: str) -> None:
    """Kiểm tra mã định danh là số nguyên dương."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field_name} phải là số nguyên dương.")


def _validate_month(month: object) -> None:
    """Kiểm tra tháng đúng định dạng YYYY-MM."""
    if (
        not isinstance(month, str)
        or re.fullmatch(_MONTH_PATTERN, month) is None
    ):
        raise ValueError("month phải có định dạng YYYY-MM hợp lệ.")


def _validate_limit(limit_amount: object) -> None:
    """Kiểm tra hạn mức là số hữu hạn lớn hơn không."""
    if (
        isinstance(limit_amount, bool)
        or not isinstance(limit_amount, (int, float))
    ):
        raise ValueError("limit_amount phải là số hữu hạn lớn hơn 0.")
    try:
        valid_limit = math.isfinite(limit_amount) and limit_amount > 0
    except OverflowError:
        valid_limit = False
    if not valid_limit:
        raise ValueError("limit_amount phải là số hữu hạn lớn hơn 0.")


def set_budget(
    conn: sqlite3.Connection,
    user_id: int,
    category_id: int,
    month: str,
    limit_amount: int | float,
) -> int:
    """Đặt hoặc cập nhật hạn mức và trả mã bản ghi."""
    _validate_id(user_id, "user_id")
    _validate_id(category_id, "category_id")
    _validate_month(month)
    _validate_limit(limit_amount)

    category = conn.execute(
        "SELECT type FROM categories WHERE id = ? AND user_id = ?",
        (category_id, user_id),
    ).fetchone()
    if category is None or category[0] != "expense":
        raise ValueError("Danh mục phải thuộc người dùng và là loại expense.")

    with conn:
        conn.execute(
            "INSERT INTO budgets "
            "(user_id, category_id, month, limit_amount) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, category_id, month) "
            "DO UPDATE SET limit_amount = excluded.limit_amount",
            (user_id, category_id, month, limit_amount),
        )

    row = conn.execute(
        "SELECT id FROM budgets "
        "WHERE user_id = ? AND category_id = ? AND month = ?",
        (user_id, category_id, month),
    ).fetchone()
    if row is None:
        raise RuntimeError("Không thể đọc lại mã ngân sách vừa lưu.")
    return int(row[0])


def get_budget_status(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
) -> list[dict[str, int | float | str | None]]:
    """Trả trạng thái hạn mức theo danh mục trong tháng."""
    _validate_id(user_id, "user_id")
    _validate_month(month)

    budget_rows = conn.execute(
        "SELECT b.category_id, c.key, c.name, b.limit_amount "
        "FROM budgets b "
        "JOIN categories c "
        "ON c.id = b.category_id AND c.user_id = b.user_id "
        "WHERE b.user_id = ? AND b.month = ?",
        (user_id, month),
    ).fetchall()
    if not budget_rows:
        return []

    expenses = total_by_category(conn, user_id, month, "expense")
    spent_by_category = {
        category_id: spent
        for category_id, _, _, spent in expenses
    }

    results: list[dict[str, int | float | str | None]] = []
    for row in budget_rows:
        category_id = int(row["category_id"])
        limit_amount = float(row["limit_amount"])
        spent = float(spent_by_category.get(category_id, 0.0))
        percent_used = round(spent / limit_amount * 100, 2)
        if percent_used < 80:
            status = "safe"
        elif percent_used <= 100:
            status = "near"
        else:
            status = "over"

        results.append(
            {
                "category_id": category_id,
                "category_key": row["key"],
                "category": row["name"],
                "limit": limit_amount,
                "spent": spent,
                "remaining": round(limit_amount - spent, 2),
                "percent_used": percent_used,
                "status": status,
            }
        )

    results.sort(
        key=lambda result: (
            -float(result["percent_used"]),
            int(result["category_id"]),
        )
    )
    return results
