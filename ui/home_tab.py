"""Thẻ trang chính: tổng thu, tổng chi, số dư, giao dịch gần đây."""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import ttk

from i18n import format_money, t
from search_index import SearchCache
from stats import monthly_summary
from ui.tables import category_names, fill_tree, set_headings
from ui.theme import GREEN, RED, TEXT
from ui.widgets import make_tree


_RECENT_LIMIT = 10
_CARDS = {
    "total_income": "stats.total_income",
    "total_expense": "stats.total_expense",
    "balance": "stats.balance",
}


class HomeTab(ttk.Frame):
    """Tóm tắt tháng hiện tại."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
    ) -> None:
        """Tạo ba ô số liệu và bảng giao dịch gần đây."""
        super().__init__(parent)
        self.conn = conn
        self.user_id = user_id
        self.cache = cache
        self._month = ttk.Label(self, style="Hint.TLabel")
        self._month.pack(anchor="w", pady=(0, 10))

        cards = ttk.Frame(self)
        cards.pack(fill="x")
        self._captions: dict[str, ttk.Label] = {}
        self.figures: dict[str, ttk.Label] = {}
        for column, name in enumerate(_CARDS):
            cards.columnconfigure(column, weight=1, uniform="card")
            card = ttk.Frame(cards, style="Card.TFrame", padding=(20, 16))
            card.grid(
                row=0,
                column=column,
                sticky="nsew",
                padx=(0 if column == 0 else 12, 0),
            )
            self._captions[name] = ttk.Label(card, style="Muted.TLabel")
            self._captions[name].pack(anchor="w")
            self.figures[name] = ttk.Label(card, style="Figure.TLabel")
            self.figures[name].pack(anchor="w", pady=(6, 0))

        self._recent = ttk.Label(self, style="Heading.TLabel")
        self._recent.pack(anchor="w", pady=(22, 10))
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
        frame.pack(fill="both", expand=True)

    def refresh_texts(self) -> None:
        """Dịch lại nhãn và tiêu đề cột."""
        for name, key in _CARDS.items():
            self._captions[name].configure(text=t(key))
        self._recent.configure(text=t("home.recent"))
        set_headings(self.tree)

    def refresh_data(self) -> None:
        """Tính lại số liệu của tháng hiện tại."""
        month = date.today().strftime("%Y-%m")
        self._month.configure(text=f"{t('stats.this_month')}: {month}")
        summary = monthly_summary(self.conn, self.user_id, month)
        for name, label in self.figures.items():
            label.configure(text=format_money(summary[name]))
        self.figures["total_income"].configure(foreground=GREEN)
        self.figures["balance"].configure(
            foreground=RED if summary["balance"] < 0 else TEXT
        )
        # SearchCache trả kết quả theo ngày giảm dần (merge sort).
        fill_tree(
            self.tree,
            self.cache.search()[:_RECENT_LIMIT],
            category_names(self.conn, self.user_id),
        )
