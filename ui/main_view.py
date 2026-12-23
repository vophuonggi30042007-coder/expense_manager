"""Khung sau đăng nhập, gồm năm thẻ chức năng."""

import sqlite3
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from i18n import t
from transactions import load_search_cache
from ui.assistant_tab import AssistantTab
from ui.budget_tab import BudgetTab
from ui.home_tab import HomeTab
from ui.icons import make_icon
from ui.stats_tab import StatsTab
from ui.theme import SIDEBAR_TEXT, scaled
from ui.transactions_tab import TransactionsTab
from ui.widgets import LanguageBox


_SIDEBAR_WIDTH = 190


class MainView(ttk.Frame):
    """Trang chính với thanh bên và các thẻ."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        username: str,
        on_language: Callable[[str], None],
        on_logout: Callable[[], None],
    ) -> None:
        """Nạp dữ liệu tìm kiếm của người dùng và tạo các thẻ."""
        super().__init__(parent)
        self.username = username
        # Một cache dùng chung: index và bảng băm trong bộ nhớ (chương 14).
        self.cache = load_search_cache(conn, user_id)

        sidebar = ttk.Frame(self, style="Side.TFrame", padding=(16, 24))
        sidebar.pack(side="left", fill="y")
        self._brand = ttk.Label(
            sidebar,
            style="Brand.TLabel",
            wraplength=scaled(self, _SIDEBAR_WIDTH),
        )
        self._brand.pack(anchor="w", padx=8, pady=(0, 24))
        self._logout = ttk.Button(
            sidebar,
            style="Side.TButton",
            command=on_logout,
        )
        self._logout.pack(side="bottom", fill="x")
        self.language_box = LanguageBox(
            sidebar,
            on_language,
            "Side.TCombobox",
        )
        self.language_box.pack(side="bottom", fill="x", pady=(10, 10))
        ttk.Label(sidebar, style="Side.TLabel", text=username).pack(
            side="bottom", anchor="w", padx=8
        )

        content = ttk.Frame(self, padding=(28, 24, 28, 20))
        content.pack(side="left", fill="both", expand=True)
        self._title = ttk.Label(content, style="Title.TLabel")
        self._title.pack(anchor="w", pady=(0, 16))
        self.notebook = ttk.Notebook(content, style="Hidden.TNotebook")
        self.notebook.pack(fill="both", expand=True)
        self.home = HomeTab(self.notebook, conn, user_id, self.cache)
        self.transactions = TransactionsTab(
            self.notebook, conn, user_id, self.cache
        )
        self.stats = StatsTab(self.notebook, conn, user_id, self.cache)
        self.budget = BudgetTab(self.notebook, conn, user_id)
        self.assistant = AssistantTab(
            self.notebook, conn, user_id, self.cache
        )
        self.tabs = {
            "menu.home": self.home,
            "menu.transactions": self.transactions,
            "menu.statistics": self.stats,
            "menu.budget": self.budget,
            "menu.assistant": self.assistant,
        }
        icon_size = scaled(self, 19)
        self._icons = {}
        self._nav: dict[str, ttk.Button] = {}
        for key, tab in self.tabs.items():
            self.notebook.add(tab)
            self._icons[key] = (
                make_icon(self, key, SIDEBAR_TEXT, icon_size),
                make_icon(self, key, "#ffffff", icon_size),
            )
            self._nav[key] = ttk.Button(
                sidebar,
                compound="left",
                width=17,
                command=lambda target=tab: self.notebook.select(target),
            )
            self._nav[key].pack(fill="x", pady=2)
        self.refresh_texts()
        self.notebook.bind(
            "<<NotebookTabChanged>>",
            lambda _event: self.refresh_current(),
        )

    def refresh_current(self) -> None:
        """Tô sáng mục đang mở và nạp lại dữ liệu của nó."""
        current = list(self.tabs)[self.notebook.index("current")]
        for key, button in self._nav.items():
            active = key == current
            button.configure(
                style="NavActive.TButton" if active else "Nav.TButton",
                image=self._icons[key][active],
            )
        self._title.configure(
            text=t("auth.welcome", username=self.username)
            if current == "menu.home"
            else t(current)
        )
        self.tabs[current].refresh_data()

    def refresh_texts(self) -> None:
        """Dịch lại thanh bên và mọi thẻ."""
        self._brand.configure(text=t("app.title"))
        self._logout.configure(text=t("common.logout"))
        self.language_box.refresh_texts()
        for key, tab in self.tabs.items():
            self.notebook.tab(tab, text=t(key))
            self._nav[key].configure(text=t(key))
            tab.refresh_texts()
        self.refresh_current()
