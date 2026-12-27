"""Các khoản lặp lại hằng tháng như tiền nhà, tiền điện thoại, lương."""

import sqlite3
from calendar import monthrange
from datetime import date

from search_index import SearchCache
from transactions import add_transaction


def add_recurring(
    conn: sqlite3.Connection,
    user_id: int,
    category_id: int,
    amount: float,
    note: str | None,
    day: int,
    today: date,
) -> int:
    """Thêm khoản lặp lại vào một ngày cố định, tính từ lần tới."""
    if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 31:
        raise ValueError("Ngày trong tháng phải từ 1 đến 31.")
    if not amount > 0:
        raise ValueError("Số tiền phải lớn hơn 0.")
    owned = conn.execute(
        "SELECT 1 FROM categories WHERE id = ? AND user_id = ?",
        (category_id, user_id),
    ).fetchone()
    if owned is None:
        raise ValueError("Danh mục không thuộc người dùng.")
    # Ngày của tháng này đã qua thì chờ tới tháng sau, không ghi bù.
    done = _month(today) if _due(today, day) < today else _month(today, -1)
    with conn:
        cursor = conn.execute(
            "INSERT INTO recurring "
            "(user_id, category_id, amount, note, day, last_month) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, category_id, amount, note, day, done),
        )
    return int(cursor.lastrowid)


def list_recurring(
    conn: sqlite3.Connection,
    user_id: int,
    today: date,
) -> list[dict]:
    """Liệt kê các khoản lặp lại kèm ngày ghi lần tới."""
    rows = conn.execute(
        "SELECT r.*, c.key, c.name, c.type FROM recurring r "
        "JOIN categories c ON c.id = r.category_id "
        "WHERE r.user_id = ? ORDER BY r.day, r.id",
        (user_id,),
    ).fetchall()
    return [
        {**dict(row), "next": _due(_after(row["last_month"]), row["day"])}
        for row in rows
    ]


def delete_recurring(
    conn: sqlite3.Connection,
    user_id: int,
    recurring_id: int,
) -> bool:
    """Ngừng lặp lại; các giao dịch đã ghi vẫn giữ nguyên."""
    with conn:
        cursor = conn.execute(
            "DELETE FROM recurring WHERE id = ? AND user_id = ?",
            (recurring_id, user_id),
        )
    return cursor.rowcount > 0


def run_recurring(
    conn: sqlite3.Connection,
    user_id: int,
    today: date,
    cache: SearchCache | None = None,
) -> int:
    """Ghi các khoản đã tới ngày, kể cả tháng lỡ mở app; trả số khoản."""
    count = 0
    for row in list_recurring(conn, user_id, today):
        due = row["next"]
        while due <= today:
            # Đánh dấu trước, để lỡ dừng giữa chừng cũng không ghi hai lần.
            with conn:
                conn.execute(
                    "UPDATE recurring SET last_month = ? WHERE id = ?",
                    (_month(due), row["id"]),
                )
            add_transaction(
                conn,
                user_id,
                row["category_id"],
                row["type"],
                row["amount"],
                row["note"],
                due.isoformat(),
                cache=cache,
            )
            count += 1
            due = _due(_after(_month(due)), row["day"])
    return count


def _month(day: date, offset: int = 0) -> str:
    """Tháng YYYY-MM của một ngày, có thể lùi hoặc tiến."""
    index = day.year * 12 + day.month - 1 + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _after(month: str) -> date:
    """Ngày đầu của tháng liền sau."""
    year, number = (int(part) for part in month.split("-"))
    return date(year + number // 12, number % 12 + 1, 1)


def _due(month: date, day: int) -> date:
    """Ngày ghi trong tháng; ngày 31 của tháng ngắn là ngày cuối tháng."""
    last = monthrange(month.year, month.month)[1]
    return month.replace(day=min(day, last))
