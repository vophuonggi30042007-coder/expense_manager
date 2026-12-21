import csv
import re
import sqlite3
from pathlib import Path

from i18n import t


def _safe_text(value: str | None) -> str:
    """Làm an toàn ô chữ trước CSV injection."""
    if value is None:
        return ""
    if value.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def export_csv(
    conn: sqlite3.Connection,
    user_id: int,
    path: str | Path,
    *,
    month: str | None = None,
) -> int:
    """Xuất giao dịch của người dùng ra file CSV."""
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id <= 0
    ):
        raise ValueError("user_id phải là số nguyên dương")
    if month is not None and (
        not isinstance(month, str)
        or re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month) is None
    ):
        raise ValueError("month phải có định dạng YYYY-MM hợp lệ")

    if month is None:
        rows = conn.execute(
            "SELECT t.date, t.type, c.key, c.name, t.amount, t.note "
            "FROM transactions t "
            "JOIN categories c ON c.id = t.category_id "
            "WHERE t.user_id = ? "
            "ORDER BY t.date ASC, t.id ASC",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT t.date, t.type, c.key, c.name, t.amount, t.note "
            "FROM transactions t "
            "JOIN categories c ON c.id = t.category_id "
            "WHERE t.user_id = ? AND t.date BETWEEN ? AND ? "
            "ORDER BY t.date ASC, t.id ASC",
            (user_id, f"{month}-01", f"{month}-31"),
        ).fetchall()

    with open(path, "w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["date", "type", "category", "amount", "note"])
        for date, transaction_type, key, name, amount, note in rows:
            category = t("category." + key) if key is not None else name
            writer.writerow(
                [
                    date,
                    transaction_type,
                    _safe_text(category),
                    f"{amount:.2f}",
                    _safe_text(note),
                ]
            )
    return len(rows)