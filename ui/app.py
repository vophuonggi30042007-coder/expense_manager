"""Cửa sổ chính, chuyển màn hình và đổi ngôn ngữ."""

import sqlite3
import sys
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import messagebox

from auth import set_user_language
from i18n import get_language, set_language, t
from settings import load_settings, save_settings
from ui.fonts import apply_language_font
from ui.login_view import LoginView
from ui.main_view import MainView
from ui.theme import BACKGROUND, scaled, setup_style


class App(tk.Tk):
    """Ứng dụng quản lý chi tiêu."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        settings_path: str | Path = "settings.json",
    ) -> None:
        """Mở cửa sổ và hiện màn hình đăng nhập."""
        super().__init__()
        self.conn = conn
        self.settings_path = settings_path
        self.user_id: int | None = None
        self.view: LoginView | MainView | None = None
        set_language(load_settings(settings_path)["language"])
        setup_style(self)
        self.configure(background=BACKGROUND)
        self.title(t("app.title"))
        width = min(scaled(self, 1220), self.winfo_screenwidth() - 40)
        height = min(scaled(self, 780), self.winfo_screenheight() - 100)
        self.geometry(f"{width}x{height}")
        self.minsize(
            min(scaled(self, 1060), width),
            min(scaled(self, 640), height),
        )
        self.show_login()

    def _replace_view(self, view: LoginView | MainView) -> None:
        """Hủy màn hình cũ và hiện màn hình mới."""
        if self.view is not None:
            self.view.destroy()
        self.view = view
        apply_language_font(self, get_language())
        view.pack(fill="both", expand=True)

    def show_login(self) -> None:
        """Hiện màn hình đăng nhập."""
        self._replace_view(
            LoginView(self, self.conn, self.show_main, self.change_language)
        )

    def show_main(self, user_id: int, username: str) -> None:
        """Hiện trang chính của người dùng vừa đăng nhập."""
        self.user_id = user_id
        self.title(t("app.title"))
        self._replace_view(
            MainView(
                self,
                self.conn,
                user_id,
                username,
                self.change_language,
                self.logout,
            )
        )

    def logout(self) -> None:
        """Đăng xuất và quay lại màn hình đăng nhập."""
        self.user_id = None
        self.show_login()

    def change_language(self, code: str) -> None:
        """Đổi ngôn ngữ ngay và lưu lựa chọn."""
        set_language(code)
        apply_language_font(self, code)
        self.title(t("app.title"))
        if self.view is not None:
            self.view.refresh_texts()
        try:
            save_settings({"language": code}, self.settings_path)
        except OSError:
            # Không ghi được file thì vẫn dùng ngôn ngữ mới trong phiên này.
            pass
        if self.user_id is not None:
            set_user_language(self.conn, self.user_id, code)

    def report_callback_exception(
        self,
        exc: type[BaseException],
        val: BaseException,
        tb: object,
    ) -> None:
        """Báo lỗi dễ hiểu thay vì để chương trình dừng."""
        traceback.print_exception(exc, val, tb, file=sys.stderr)
        is_database_error = isinstance(val, sqlite3.Error)
        key = "error.db" if is_database_error else "error.unexpected"
        messagebox.showerror(t("app.title"), t(key), parent=self)
