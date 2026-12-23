"""Hộp thoại thêm và sửa giao dịch."""

import sqlite3
import tkinter as tk
from collections.abc import Callable
from datetime import date
from tkinter import ttk

from category_ai import build_predictor
from i18n import format_money, get_language, t
from search_index import SearchCache
from transactions import add_transaction, update_transaction
from ui.forms import is_valid_date, parse_amount
from ui.tables import list_categories
from ui.theme import BACKGROUND
from ui.widgets import Message, place_dialog


class TransactionDialog(tk.Toplevel):
    """Form giao dịch; transaction=None là thêm mới."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
        on_saved: Callable[[str], None],
        transaction: dict[str, object] | None = None,
    ) -> None:
        """Tạo form và điền dữ liệu cũ khi sửa."""
        super().__init__(parent, background=BACKGROUND)
        self.conn = conn
        self.user_id = user_id
        self.cache = cache
        self._on_saved = on_saved
        self._transaction = transaction
        old = transaction or {}
        self.type = tk.StringVar(value=old.get("type", "expense"))
        self.amount = tk.StringVar(
            value=format_money(old["amount"]) if old else ""
        )
        self.date = tk.StringVar(
            value=old.get("date", date.today().isoformat())
        )
        self.note = tk.StringVar(value=old.get("note") or "")
        self._category_ids: list[int] = []
        # Đang sửa hoặc người dùng đã tự chọn thì AI không đổi nữa.
        self._chosen_by_user = transaction is not None
        self._predictor = build_predictor(conn, user_id)

        self.title(t("tx.edit_title" if old else "tx.add_title"))
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        body = ttk.Frame(self, padding=24)
        body.pack()
        types = ttk.Frame(body)
        for value in ("expense", "income"):
            ttk.Radiobutton(
                types,
                text=t(f"common.{value}"),
                value=value,
                variable=self.type,
                command=self._choose_type,
            ).pack(side="left", padx=(0, 16))
        self.category_box = ttk.Combobox(body, state="readonly", width=30)
        self.category_box.bind("<<ComboboxSelected>>", self._choose_category)
        note_entry = ttk.Entry(body, textvariable=self.note, width=32)
        rows = (
            ("common.note", note_entry),
            ("common.type", types),
            ("common.category", self.category_box),
            ("common.amount", ttk.Entry(body, textvariable=self.amount)),
            ("common.date", ttk.Entry(body, textvariable=self.date)),
        )
        for index, (key, widget) in enumerate(rows):
            ttk.Label(body, text=t(key)).grid(
                row=index, column=0, sticky="w", padx=(0, 16), pady=6
            )
            widget.grid(row=index, column=1, sticky="ew", pady=6)
        self.message = Message(body)
        self.message.configure(wraplength=380)
        self.message.grid(row=5, column=0, columnspan=2, sticky="w")
        buttons = ttk.Frame(body)
        buttons.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons,
            text=t("common.cancel"),
            style="Plain.TButton",
            command=self.destroy,
        ).pack(side="left", padx=8)
        ttk.Button(
            buttons,
            text=t("common.save"),
            style="Primary.TButton",
            command=self.submit,
        ).pack(side="left")

        self.load_categories()
        if old:
            self.category_box.current(
                self._category_ids.index(old["category_id"])
            )
        self.bind("<Return>", lambda _event: self.submit())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.note.trace_add("write", lambda *_args: self.suggest_category())
        note_entry.focus_set()
        place_dialog(self, parent)

    def load_categories(self) -> None:
        """Nạp danh mục khớp loại thu hoặc chi đang chọn."""
        categories = list_categories(
            self.conn,
            self.user_id,
            self.type.get(),
        )
        self._category_ids = [category_id for category_id, _ in categories]
        self.category_box.configure(values=[name for _, name in categories])
        self.category_box.current(0)

    def _choose_type(self) -> None:
        """Đổi loại thu hoặc chi theo ý người dùng."""
        self.load_categories()
        self._choose_category()

    def _choose_category(self, _event: object = None) -> None:
        """Ghi nhận người dùng tự chọn, AI không ghi đè."""
        self.category_box.selection_clear()
        self._chosen_by_user = True
        self.message.clear()

    def suggest_category(self) -> None:
        """Để AI chọn danh mục theo ghi chú đang gõ."""
        if self._chosen_by_user:
            return
        category_id = self._predictor.predict(self.note.get())
        if category_id is None:
            self.message.clear()
            return
        row = self.conn.execute(
            "SELECT type FROM categories WHERE id = ?",
            (category_id,),
        ).fetchone()
        self.type.set(row["type"])
        self.load_categories()
        self.category_box.current(self._category_ids.index(category_id))
        self.message.show("tx.ai_category", category=self.category_box.get())

    def submit(self) -> None:
        """Kiểm tra dữ liệu rồi lưu giao dịch."""
        day = self.date.get().strip()
        amount = parse_amount(self.amount.get(), get_language())
        if amount is None:
            self.message.show("error.invalid_amount", error=True)
            return
        if not is_valid_date(day):
            self.message.show("error.invalid_date", error=True)
            return

        fields = {
            "category_id": self._category_ids[self.category_box.current()],
            "type": self.type.get(),
            "amount": amount,
            "note": self.note.get().strip() or None,
            "date": day,
        }
        try:
            if self._transaction is None:
                add_transaction(
                    self.conn,
                    self.user_id,
                    cache=self.cache,
                    **fields,
                )
                result = "tx.added"
            else:
                update_transaction(
                    self.conn,
                    self.user_id,
                    self._transaction["id"],
                    cache=self.cache,
                    **fields,
                )
                result = "tx.updated"
        except sqlite3.Error:
            self.message.show("error.db", error=True)
            return
        self.destroy()
        self._on_saved(result)
