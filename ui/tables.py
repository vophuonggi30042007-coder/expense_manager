"""Hiện giao dịch lên bảng, dùng chung cho nhiều thẻ."""

import sqlite3
from tkinter import ttk

from i18n import format_date, format_money, t
from ui.forms import category_label


_HEADINGS = {
    "date": "common.date",
    "type": "common.type",
    "category": "common.category",
    "amount": "common.amount",
    "note": "common.note",
}

# Cột số tiền căn phải, chừa khoảng cách với cột ghi chú.
_GAP = "    "


def list_categories(
    conn: sqlite3.Connection,
    user_id: int,
    category_type: str | None = None,
) -> list[tuple[int, str]]:
    """Trả (mã, nhãn đã dịch) các danh mục của người dùng."""
    rows = conn.execute(
        "SELECT id, key, name, type FROM categories "
        "WHERE user_id = ? ORDER BY type, id",
        (user_id,),
    ).fetchall()
    return [
        (row["id"], category_label(row["key"], row["name"]))
        for row in rows
        if category_type is None or row["type"] == category_type
    ]


def category_names(
    conn: sqlite3.Connection,
    user_id: int,
) -> dict[int, str]:
    """Trả bảng tra mã danh mục sang nhãn đã dịch."""
    return dict(list_categories(conn, user_id))


def set_headings(tree: ttk.Treeview) -> None:
    """Dịch tiêu đề các cột của bảng giao dịch."""
    for column, key in _HEADINGS.items():
        gap = _GAP if column == "amount" else ""
        tree.heading(column, text=t(key) + gap)


def fill_tree(
    tree: ttk.Treeview,
    transactions: list[dict[str, object]],
    names: dict[int, str],
) -> None:
    """Thay toàn bộ dòng của bảng; iid là mã giao dịch."""
    tree.delete(*tree.get_children())
    for index, transaction in enumerate(transactions):
        # Bảng chỉ có một dòng cho mỗi giao dịch nên gộp ghi chú lại.
        note = " ".join(str(transaction["note"] or "").split())
        tree.insert(
            "",
            "end",
            iid=str(transaction["id"]),
            values=(
                format_date(transaction["date"]),
                t(f"common.{transaction['type']}"),
                names.get(transaction["category_id"], ""),
                format_money(transaction["amount"]) + _GAP,
                note,
            ),
            tags=(
                transaction["type"],
                "stripe" if index % 2 else "",
            ),
        )
