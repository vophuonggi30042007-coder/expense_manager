"""Thẻ giao dịch: tìm kiếm, lọc, sắp xếp, thêm, sửa, xóa, xuất CSV."""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from export import export_csv
from i18n import format_money, t
from search_index import SearchCache
from sorting_search import sort_transactions
from transactions import delete_transaction
from ui.category_dialog import CategoryDialog
from ui.forms import month_options
from ui.tables import (
    category_names,
    fill_tree,
    list_categories,
    set_headings,
)
from ui.transaction_dialog import TransactionDialog
from ui.widgets import Message, make_tree


_SORTS = (
    ("date", True, "tx.sort_by_date", "tx.descending"),
    ("date", False, "tx.sort_by_date", "tx.ascending"),
    ("amount", True, "tx.sort_by_amount", "tx.descending"),
    ("amount", False, "tx.sort_by_amount", "tx.ascending"),
)


class TransactionsTab(ttk.Frame):
    """Danh sách giao dịch của người dùng."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
    ) -> None:
        """Tạo thanh lọc, bảng và các nút."""
        super().__init__(parent)
        self.conn = conn
        self.user_id = user_id
        self.cache = cache
        self.query = tk.StringVar()
        self._category_ids: list[int | None] = [None]
        self._months: list[str | None] = [None]

        filters = ttk.Frame(self)
        filters.pack(fill="x")
        self._labels: dict[str, ttk.Label] = {}
        self.search_entry = ttk.Entry(filters, textvariable=self.query)
        self.category_box = ttk.Combobox(filters, state="readonly", width=15)
        self.month_box = ttk.Combobox(filters, state="readonly", width=9)
        self.sort_box = ttk.Combobox(filters, state="readonly", width=27)
        for column, (key, widget) in enumerate(
            (
                ("tx.search_placeholder", self.search_entry),
                ("common.category", self.category_box),
                ("common.month", self.month_box),
                ("common.filter", self.sort_box),
            )
        ):
            self._labels[key] = ttk.Label(filters)
            self._labels[key].grid(row=0, column=column, sticky="w")
            widget.grid(
                row=1, column=column, sticky="ew", padx=(0, 10), pady=(4, 0)
            )
        filters.columnconfigure(0, weight=1)
        self._labels.pop("common.filter").configure(text="")
        self.query.trace_add("write", lambda *_args: self.refresh_rows())
        for box in (self.category_box, self.month_box, self.sort_box):
            box.bind("<<ComboboxSelected>>", self._filter_changed)

        buttons = ttk.Frame(self)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        self._buttons: dict[str, ttk.Button] = {}
        for key, command, side in (
            ("common.add", self.add, "left"),
            ("common.edit", self.edit, "left"),
            ("common.delete", self.delete, "left"),
            ("export.button", self.export, "right"),
            ("category.manage", self.manage_categories, "right"),
        ):
            button = ttk.Button(
                buttons,
                style="Plain.TButton",
                command=command,
            )
            button.pack(
                side=side,
                padx=(0, 8) if side == "left" else (8, 0),
            )
            self._buttons[key] = button
        self._buttons["common.add"].configure(style="Primary.TButton")
        self._buttons["common.delete"].configure(style="Danger.TButton")

        self.message = Message(self)
        self.message.pack(side="bottom", fill="x", pady=(6, 0))
        self.result = ttk.Label(self)
        self.result.pack(side="bottom", anchor="w", pady=(8, 0))
        frame, self.tree = make_tree(
            self,
            {
                "date": 130,
                "type": 100,
                "category": 170,
                "amount": 130,
                "note": 320,
            },
        )
        frame.pack(fill="both", expand=True, pady=(14, 0))
        self.tree.bind("<Double-1>", self._double_click)

    def refresh_texts(self) -> None:
        """Dịch lại nhãn, nút và lựa chọn sắp xếp."""
        for key, label in self._labels.items():
            label.configure(text=t(key))
        for key, button in self._buttons.items():
            button.configure(text=t(key))
        selected = max(self.sort_box.current(), 0)
        self.sort_box.configure(
            values=[f"{t(name)}: {t(order)}" for _, _, name, order in _SORTS]
        )
        self.sort_box.current(selected)
        set_headings(self.tree)
        self.message.refresh_texts()
        self.refresh_data()

    def refresh_data(self) -> None:
        """Nạp lại các bộ lọc, giữ lựa chọn cũ, rồi nạp bảng."""
        category_id = self._category_ids[max(self.category_box.current(), 0)]
        categories = list_categories(self.conn, self.user_id)
        self._category_ids = [None, *(item[0] for item in categories)]
        self.category_box.configure(
            values=[t("common.all"), *(item[1] for item in categories)]
        )
        if category_id not in self._category_ids:
            category_id = None
        self.category_box.current(self._category_ids.index(category_id))

        month = self._months[max(self.month_box.current(), 0)]
        dates = [row["date"] for row in self.cache.id_table.values()]
        options = month_options(date.today().strftime("%Y-%m"), dates)
        self._months = [None, *options]
        self.month_box.configure(values=[t("common.all"), *options])
        if month not in self._months:
            month = None
        self.month_box.current(self._months.index(month))
        self.refresh_rows()

    def _filter_changed(self, event: tk.Event) -> None:
        """Nạp lại bảng khi đổi bộ lọc hoặc cách sắp xếp."""
        event.widget.selection_clear()
        self.refresh_rows()

    def refresh_rows(self) -> None:
        """Tìm bằng inverted index, sắp xếp bằng merge sort tự cài."""
        month = self._months[max(self.month_box.current(), 0)]
        rows = self.cache.search(
            query=self.query.get(),
            category_id=self._category_ids[
                max(self.category_box.current(), 0)
            ],
            start_date=f"{month}-01" if month else None,
            end_date=f"{month}-31" if month else None,
        )
        key, reverse, _, _ = _SORTS[max(self.sort_box.current(), 0)]
        rows = sort_transactions(rows, key, reverse)
        fill_tree(self.tree, rows, category_names(self.conn, self.user_id))
        if rows:
            total = sum(
                row["amount"] if row["type"] == "income" else -row["amount"]
                for row in rows
            )
            text = t(
                "tx.search_result",
                count=len(rows),
                total=format_money(total),
            )
        else:
            text = t("tx.list_empty")
        self.result.configure(text=text)

    def _saved(self, message_key: str) -> None:
        """Báo kết quả và nạp lại bảng sau khi lưu."""
        self.refresh_data()
        self.message.show(message_key)

    def _selected(self) -> dict[str, object] | None:
        """Lấy giao dịch đang chọn từ bảng băm, tra O(1)."""
        selection = self.tree.selection()
        if not selection:
            self.message.show("error.select_row", error=True)
            return None
        return self.cache.get_by_id(int(selection[0]))

    def _double_click(self, event: tk.Event) -> None:
        """Mở form sửa khi bấm đúp vào một dòng."""
        if self.tree.identify_row(event.y):
            self.edit()

    def add(self) -> None:
        """Mở form thêm giao dịch."""
        self.message.clear()
        TransactionDialog(
            self, self.conn, self.user_id, self.cache, self._saved
        )

    def edit(self) -> None:
        """Mở form sửa giao dịch đang chọn."""
        transaction = self._selected()
        if transaction is not None:
            self.message.clear()
            TransactionDialog(
                self,
                self.conn,
                self.user_id,
                self.cache,
                self._saved,
                transaction,
            )

    def delete(self) -> None:
        """Hỏi lại rồi xóa giao dịch đang chọn."""
        transaction = self._selected()
        if transaction is None or not messagebox.askyesno(
            t("common.confirm"),
            t("tx.delete_confirm"),
            parent=self,
        ):
            return
        delete_transaction(
            self.conn,
            self.user_id,
            transaction["id"],
            cache=self.cache,
        )
        self._saved("tx.deleted")

    def manage_categories(self) -> None:
        """Mở hộp thoại danh mục."""
        self.message.clear()
        CategoryDialog(self, self.conn, self.user_id, self.refresh_data)

    def export(self) -> None:
        """Xuất CSV theo tháng đang lọc; không lọc thì xuất tất cả."""
        month = self._months[max(self.month_box.current(), 0)]
        path = filedialog.asksaveasfilename(
            parent=self,
            title=t("export.title"),
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile=f"expenses_{month or 'all'}.csv",
        )
        if not path:
            return
        try:
            export_csv(self.conn, self.user_id, path, month=month)
        except OSError:
            self.message.show("error.export_failed", error=True)
            return
        self.message.show("export.success", path=path)
