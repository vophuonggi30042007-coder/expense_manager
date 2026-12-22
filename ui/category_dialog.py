"""Hộp thoại quản lý danh mục tự tạo."""

import sqlite3
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from i18n import t
from transactions import add_category, delete_category, rename_category
from ui.theme import BACKGROUND
from ui.widgets import Message, place_dialog


class CategoryDialog(tk.Toplevel):
    """Thêm, đổi tên và xóa danh mục người dùng tự tạo."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        on_changed: Callable[[], None],
    ) -> None:
        """Tạo danh sách và các nút."""
        super().__init__(parent, background=BACKGROUND)
        self.conn = conn
        self.user_id = user_id
        self._on_changed = on_changed
        self.name = tk.StringVar()
        self.type = tk.StringVar(value="expense")

        self.title(t("category.manage"))
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        body = ttk.Frame(self, padding=24)
        body.pack()
        ttk.Label(body, text=t("category.custom_hint")).pack(anchor="w")
        card = ttk.Frame(body, style="Card.TFrame", padding=(12, 6))
        card.pack(fill="x", pady=10)
        self.tree = ttk.Treeview(
            card,
            columns=("name", "type"),
            show="headings",
            height=7,
            selectmode="browse",
        )
        self.tree.heading("name", text=t("common.category"), anchor="w")
        self.tree.heading("type", text=t("common.type"), anchor="w")
        self.tree.column("name", width=280)
        self.tree.column("type", width=140)
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>", self._fill_name)

        form = ttk.Frame(body)
        form.pack(fill="x")
        ttk.Entry(form, textvariable=self.name, width=26).pack(side="left")
        for value in ("expense", "income"):
            ttk.Radiobutton(
                form,
                text=t(f"common.{value}"),
                value=value,
                variable=self.type,
            ).pack(side="left", padx=(12, 0))
        self.message = Message(body)
        self.message.configure(wraplength=420)
        self.message.pack(anchor="w", pady=8)
        buttons = ttk.Frame(body)
        buttons.pack(fill="x")
        for key, command in (
            ("category.add", self.add),
            ("category.rename", self.rename),
            ("category.delete", self.delete),
        ):
            ttk.Button(
                buttons,
                text=t(key),
                style="Plain.TButton",
                command=command,
            ).pack(side="left", padx=(0, 8))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.reload()
        place_dialog(self, parent)

    def reload(self) -> None:
        """Nạp lại danh sách danh mục tự tạo."""
        self.tree.delete(*self.tree.get_children())
        rows = self.conn.execute(
            "SELECT id, name, type FROM categories "
            "WHERE user_id = ? AND key IS NULL ORDER BY type, id",
            (self.user_id,),
        ).fetchall()
        for row in rows:
            self.tree.insert(
                "",
                "end",
                iid=str(row["id"]),
                values=(row["name"], t(f"common.{row['type']}")),
            )
        if not rows and self.message.key is None:
            self.message.show("category.empty")

    def _fill_name(self, _event: object = None) -> None:
        """Đưa tên danh mục đang chọn vào ô nhập."""
        selection = self.tree.selection()
        if selection:
            self.name.set(self.tree.set(selection[0], "name"))

    def _run(self, action: Callable[[], object], error_key: str) -> None:
        """Chạy thao tác, báo lỗi đã dịch hoặc nạp lại danh sách."""
        try:
            action()
        except ValueError:
            self.message.show(error_key, error=True)
            return
        except sqlite3.Error:
            self.message.show("error.db", error=True)
            return
        self.name.set("")
        self.message.clear()
        self.reload()
        self._on_changed()

    def _selected_id(self) -> int | None:
        """Trả mã danh mục đang chọn, báo lỗi nếu chưa chọn."""
        selection = self.tree.selection()
        if not selection:
            self.message.show("error.select_row", error=True)
            return None
        return int(selection[0])

    def add(self) -> None:
        """Thêm danh mục từ ô nhập."""
        name = self.name.get().strip()
        if not name:
            self.message.show("error.required", error=True)
            return
        self._run(
            lambda: add_category(
                self.conn, self.user_id, name, self.type.get()
            ),
            "error.category_exists",
        )

    def rename(self) -> None:
        """Đổi tên danh mục đang chọn."""
        category_id = self._selected_id()
        name = self.name.get().strip()
        if category_id is None:
            return
        if not name:
            self.message.show("error.required", error=True)
            return
        self._run(
            lambda: rename_category(self.conn, category_id, name),
            "error.category_exists",
        )

    def delete(self) -> None:
        """Xóa danh mục đang chọn nếu chưa được dùng."""
        category_id = self._selected_id()
        if category_id is not None:
            self._run(
                lambda: delete_category(self.conn, category_id),
                "category.in_use",
            )
