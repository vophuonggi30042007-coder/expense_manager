"""Màn hình đăng nhập và đăng ký."""

import sqlite3
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from auth import get_user_language, login, register, set_user_language
from i18n import get_language, set_language, t
from ui.forms import validate_login, validate_registration
from ui.theme import SIDEBAR, scaled
from ui.widgets import LanguageBox, Message


_BARS = (0.42, 0.6, 0.5, 0.78, 0.64, 1.0, 0.7)


class LoginView(ttk.Frame):
    """Form đăng nhập, chuyển được sang đăng ký."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        on_login: Callable[[int, str], None],
        on_language: Callable[[str], None],
    ) -> None:
        """Tạo form ở chế độ đăng nhập."""
        super().__init__(parent)
        self.conn = conn
        self._on_login = on_login
        self.registering = False
        self.username = tk.StringVar()
        self.password = tk.StringVar()
        self.confirm = tk.StringVar()

        self._art = tk.Canvas(
            self,
            background=SIDEBAR,
            highlightthickness=0,
            width=scaled(parent, 440),
        )
        self._art.pack(side="left", fill="y")
        self._art.bind("<Configure>", lambda _event: self._draw_art())
        side = ttk.Frame(self)
        side.pack(side="left", fill="both", expand=True)
        self.language_box = LanguageBox(side, on_language)
        self.language_box.pack(anchor="ne", padx=24, pady=20)

        card = ttk.Frame(side)
        card.place(relx=0.5, rely=0.5, anchor="center")
        self._title = ttk.Label(card, style="Title.TLabel")
        self._title.pack(anchor="w", pady=(0, 22))
        self._username_label, self.username_entry = self._field(
            card, self.username
        )
        self._password_label, self.password_entry = self._field(
            card, self.password, secret=True
        )
        self._confirm_box = ttk.Frame(card)
        self._confirm_label, self.confirm_entry = self._field(
            self._confirm_box, self.confirm, secret=True
        )
        self.message = Message(card)
        self.message.configure(wraplength=340)
        self.message.pack(anchor="w", pady=(2, 8))
        self._submit = ttk.Button(
            card,
            style="Primary.TButton",
            command=self.submit,
        )
        self._submit.pack(fill="x")
        self._switch_label = ttk.Label(card, style="Hint.TLabel")
        self._switch_label.pack(pady=(18, 4))
        self._switch = ttk.Button(
            card,
            style="Plain.TButton",
            command=self.toggle_mode,
        )
        self._switch.pack(fill="x")

        for entry in (
            self.username_entry,
            self.password_entry,
            self.confirm_entry,
        ):
            entry.bind("<Return>", lambda _event: self.submit())
        self.refresh_texts()
        self.username_entry.focus_set()

    @staticmethod
    def _field(
        parent: tk.Misc,
        variable: tk.StringVar,
        secret: bool = False,
    ) -> tuple[ttk.Label, ttk.Entry]:
        """Tạo nhãn và ô nhập xếp dọc."""
        label = ttk.Label(parent)
        label.pack(anchor="w")
        entry = ttk.Entry(
            parent,
            textvariable=variable,
            width=36,
            show="•" if secret else "",
        )
        entry.pack(fill="x", pady=(4, 12))
        return label, entry

    def _draw_art(self) -> None:
        """Vẽ tên ứng dụng và hình cột chi tiêu ở nửa trái."""
        art = self._art
        width, height = art.winfo_width(), art.winfo_height()
        art.delete("all")
        art.create_text(
            48,
            64,
            anchor="nw",
            text=t("app.title"),
            fill="#ffffff",
            width=width - 96,
            font="AppArt",
        )
        step = (width - 96) / len(_BARS)
        for index, share in enumerate(_BARS):
            left = 48 + index * step
            top = height - 64 - share * height * 0.42
            color = "#5b9be6" if share == max(_BARS) else "#2b4d70"
            art.create_rectangle(
                left,
                top,
                left + step * 0.62,
                height - 64,
                fill=color,
                outline="",
            )
        art.create_line(
            48, height - 64, width - 48, height - 64, fill="#46688b"
        )

    def refresh_texts(self) -> None:
        """Dịch lại nhãn, giữ nguyên dữ liệu đang nhập."""
        action = "auth.register" if self.registering else "auth.login"
        other = "auth.login" if self.registering else "auth.register"
        hint = (
            "auth.have_account" if self.registering else "auth.no_account"
        )
        self._title.configure(text=t(action))
        self._draw_art()
        self._username_label.configure(text=t("auth.username"))
        self._password_label.configure(text=t("auth.password"))
        self._confirm_label.configure(text=t("auth.confirm_password"))
        self._submit.configure(text=t(action))
        self._switch_label.configure(text=t(hint))
        self._switch.configure(text=t(other))
        self.language_box.refresh_texts()
        self.message.refresh_texts()

    def toggle_mode(self) -> None:
        """Chuyển giữa đăng nhập và đăng ký."""
        self.registering = not self.registering
        self.password.set("")
        self.confirm.set("")
        self.message.clear()
        if self.registering:
            self._confirm_box.pack(fill="x", before=self.message)
        else:
            self._confirm_box.pack_forget()
        self.refresh_texts()

    def submit(self) -> None:
        """Gửi form theo chế độ hiện tại."""
        if self.registering:
            self._register()
        else:
            self._login()

    def _login(self) -> None:
        """Kiểm tra tài khoản và chuyển sang trang chính."""
        username = self.username.get().strip()
        password = self.password.get()
        error = validate_login(username, password)
        if error is not None:
            self.message.show(error, error=True)
            return
        try:
            user_id = login(self.conn, username, password)
            if user_id is None:
                self.password.set("")
                self.message.show("error.login_failed", error=True)
                return
            language = get_user_language(self.conn, user_id)
        except sqlite3.Error:
            self.message.show("error.db", error=True)
            return
        set_language(language)
        self._on_login(user_id, username)

    def _register(self) -> None:
        """Tạo tài khoản rồi quay lại chế độ đăng nhập."""
        username = self.username.get().strip()
        password = self.password.get()
        error = validate_registration(
            username,
            password,
            self.confirm.get(),
        )
        if error is not None:
            self.message.show(error, error=True)
            return
        try:
            user_id = register(self.conn, username, password)
            # Giữ ngôn ngữ đang chọn, vì register mặc định lưu tiếng Việt.
            set_user_language(self.conn, user_id, get_language())
        except ValueError:
            self.message.show("error.user_exists", error=True)
            return
        except sqlite3.Error:
            self.message.show("error.db", error=True)
            return
        self.toggle_mode()
        self.message.show("auth.register_success")
        self.password_entry.focus_set()
