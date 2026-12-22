"""Thẻ ngân sách: đặt hạn mức và thanh tiến độ."""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import ttk

from budget import get_budget_status, set_budget
from i18n import format_money, get_language, t
from ui.forms import category_label, parse_amount, shift_month
from ui.tables import list_categories
from ui.theme import AMBER, GREEN, RED
from ui.widgets import Message, ScrollFrame


_COLORS = {"safe": GREEN, "near": AMBER, "over": RED}


class BudgetTab(ttk.Frame):
    """Hạn mức theo danh mục trong tháng được chọn."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
    ) -> None:
        """Tạo form đặt hạn mức và danh sách tiến độ."""
        super().__init__(parent)
        self.conn = conn
        self.user_id = user_id
        current = date.today().strftime("%Y-%m")
        self.month = tk.StringVar(value=current)
        self.limit = tk.StringVar()
        self._category_ids: list[int] = []

        form = ttk.Frame(self)
        form.pack(fill="x")
        # Cho đặt trước ngân sách của tháng sau.
        self.month_box = ttk.Combobox(
            form,
            state="readonly",
            textvariable=self.month,
            width=10,
            values=[shift_month(current, 1 - step) for step in range(13)],
        )
        self.category_box = ttk.Combobox(form, state="readonly", width=20)
        limit_entry = ttk.Entry(form, textvariable=self.limit, width=18)
        self._labels: dict[str, ttk.Label] = {}
        for column, (key, widget) in enumerate(
            (
                ("common.month", self.month_box),
                ("common.category", self.category_box),
                ("budget.limit", limit_entry),
            )
        ):
            self._labels[key] = ttk.Label(form)
            self._labels[key].grid(row=0, column=column, sticky="w")
            widget.grid(row=1, column=column, padx=(0, 12), pady=(4, 0))
        self._save = ttk.Button(
            form,
            style="Primary.TButton",
            command=self.save,
        )
        self._save.grid(row=1, column=3, pady=(4, 0))
        self.month_box.bind("<<ComboboxSelected>>", self._month_changed)
        limit_entry.bind("<Return>", lambda _event: self.save())
        self.message = Message(self)
        self.message.pack(fill="x", pady=(8, 8))
        self._list = ScrollFrame(self)
        self._list.pack(fill="both", expand=True)

    def refresh_texts(self) -> None:
        """Dịch lại nhãn và thông báo."""
        for key, label in self._labels.items():
            label.configure(text=t(key))
        self._save.configure(text=t("budget.set_limit"))
        self.message.refresh_texts()

    def _month_changed(self, _event: object = None) -> None:
        """Nạp hạn mức của tháng vừa chọn."""
        self.month_box.selection_clear()
        self.message.clear()
        self.refresh_data()

    def refresh_data(self) -> None:
        """Nạp lại danh mục chi và thanh tiến độ."""
        selected = max(self.category_box.current(), 0)
        categories = list_categories(self.conn, self.user_id, "expense")
        self._category_ids = [item[0] for item in categories]
        self.category_box.configure(values=[item[1] for item in categories])
        self.category_box.current(min(selected, len(categories) - 1))

        for child in self._list.body.winfo_children():
            child.destroy()
        statuses = get_budget_status(
            self.conn,
            self.user_id,
            self.month.get(),
        )
        if not statuses:
            ttk.Label(self._list.body, text=t("common.no_data")).pack(
                anchor="w", pady=20
            )
        for status in statuses:
            self._add_row(status)

    def _add_row(self, status: dict[str, object]) -> None:
        """Vẽ một danh mục với thanh tiến độ và trạng thái."""
        row = ttk.Frame(
            self._list.body,
            style="Card.TFrame",
            padding=(20, 14),
        )
        row.pack(fill="x", pady=(0, 8), padx=(0, 8))
        state = status["status"]
        percent = status["percent_used"]
        ttk.Label(
            row,
            text=category_label(status["category_key"], status["category"]),
            style="Strong.TLabel",
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            row,
            text=f"{t('budget.status_' + state)}: {percent:.1f}%",
            style="Surface.TLabel",
            foreground=_COLORS[state],
        ).grid(row=0, column=1, sticky="e")
        ttk.Progressbar(
            row,
            style=f"{state}.Horizontal.TProgressbar",
            maximum=100,
            value=min(percent, 100),
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=8)
        details = "      ".join(
            f"{t('budget.' + name)}: {format_money(status[name])}"
            for name in ("spent", "limit", "remaining")
        )
        ttk.Label(row, text=details, style="Muted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w"
        )
        row.columnconfigure(0, weight=1)

    def save(self) -> None:
        """Đặt hoặc cập nhật hạn mức của danh mục đang chọn."""
        limit = parse_amount(self.limit.get(), get_language())
        if limit is None:
            self.message.show("error.invalid_amount", error=True)
            return
        try:
            set_budget(
                self.conn,
                self.user_id,
                self._category_ids[self.category_box.current()],
                self.month.get(),
                limit,
            )
        except sqlite3.Error:
            self.message.show("error.db", error=True)
            return
        self.limit.set("")
        self.message.show("budget.saved")
        self.refresh_data()
