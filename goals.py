"""Mục tiêu tiết kiệm: để dành một số tiền trong vài tháng."""

import math
import sqlite3
from datetime import date


_MAX_MONTHS = 120


def add_goal(
    conn: sqlite3.Connection,
    user_id: int,
    name: str,
    target: float,
    months: int,
    today: date,
) -> int:
    """Tạo mục tiêu, tính cả tháng này là tháng đầu tiên."""
    if not name.strip():
        raise ValueError("Tên mục tiêu không được để trống.")
    if not target > 0:
        raise ValueError("Số tiền phải lớn hơn 0.")
    if (
        isinstance(months, bool)
        or not isinstance(months, int)
        or not 1 <= months <= _MAX_MONTHS
    ):
        raise ValueError("Số tháng phải từ 1 đến 120.")
    with conn:
        cursor = conn.execute(
            "INSERT INTO goals (user_id, name, target, months, start_month) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, name.strip(), target, months, today.strftime("%Y-%m")),
        )
    return int(cursor.lastrowid)


def deposit(
    conn: sqlite3.Connection,
    user_id: int,
    goal_id: int,
    amount: float,
) -> bool:
    """Bỏ thêm tiền vào mục tiêu."""
    if not amount > 0:
        raise ValueError("Số tiền phải lớn hơn 0.")
    with conn:
        cursor = conn.execute(
            "UPDATE goals SET saved = ROUND(saved + ?, 2) "
            "WHERE id = ? AND user_id = ?",
            (amount, goal_id, user_id),
        )
    return cursor.rowcount > 0


def delete_goal(
    conn: sqlite3.Connection,
    user_id: int,
    goal_id: int,
) -> bool:
    """Xóa mục tiêu."""
    with conn:
        cursor = conn.execute(
            "DELETE FROM goals WHERE id = ? AND user_id = ?",
            (goal_id, user_id),
        )
    return cursor.rowcount > 0


def list_goals(
    conn: sqlite3.Connection,
    user_id: int,
    today: date,
) -> list[dict]:
    """Tiến độ từng mục tiêu và số tiền cần để dành mỗi tháng."""
    rows = conn.execute(
        "SELECT * FROM goals WHERE user_id = ? ORDER BY id",
        (user_id,),
    ).fetchall()
    return [_progress(dict(row), today) for row in rows]


def _progress(goal: dict, today: date) -> dict:
    """Tính phần còn thiếu, số tháng còn lại và trạng thái."""
    year, month = (int(part) for part in goal["start_month"].split("-"))
    passed = (today.year - year) * 12 + today.month - month
    left = max(goal["months"] - passed, 0)
    missing = round(max(goal["target"] - goal["saved"], 0), 2)
    # Đến đầu tháng này đáng lẽ đã để dành được chừng này.
    expected = goal["target"] * min(passed / goal["months"], 1)
    if missing == 0:
        status = "done"
    elif left == 0:
        status = "late"
    else:
        status = "on_track" if goal["saved"] >= expected else "behind"
    return {
        **goal,
        "missing": missing,
        "months_left": left,
        "monthly": math.ceil(missing / left) if left else missing,
        "percent": round(min(goal["saved"] / goal["target"], 1) * 100, 1),
        "status": status,
    }
