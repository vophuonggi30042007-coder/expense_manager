"""Widget dùng chung của giao diện."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from i18n import available_languages, get_language, t
from ui.theme import BACKGROUND, GREEN, RED, STRIPE, scaled


class Message(tk.Label):
    """Dòng thông báo lưu theo khóa dịch để đổi ngôn ngữ được."""

    def __init__(self, parent: tk.Misc, background: str = BACKGROUND) -> None:
        """Tạo dòng thông báo rỗng."""
        super().__init__(
            parent,
            background=background,
            anchor="w",
            justify="left",
            wraplength=640,
        )
        self.key: str | None = None
        self._values: dict[str, object] = {}

    def show(self, key: str, *, error: bool = False, **values: object) -> None:
        """Hiện thông báo theo khóa dịch."""
        self.key = key
        self._values = values
        self.configure(foreground=RED if error else GREEN)
        self.refresh_texts()

    def clear(self) -> None:
        """Xóa thông báo."""
        self.key = None
        self.configure(text="")

    def refresh_texts(self) -> None:
        """Dịch lại thông báo đang hiện."""
        if self.key is not None:
            self.configure(text=t(self.key, **self._values))


class LanguageBox(ttk.Combobox):
    """Ô chọn ngôn ngữ hiện tên bản địa."""

    def __init__(
        self,
        parent: tk.Misc,
        on_change: Callable[[str], None],
        style: str = "TCombobox",
    ) -> None:
        """Tạo ô chọn và gọi on_change với mã ngôn ngữ mới."""
        self._codes = list(available_languages())
        super().__init__(
            parent,
            state="readonly",
            width=12,
            style=style,
            values=list(available_languages().values()),
        )
        self._on_change = on_change
        self.refresh_texts()
        self.bind("<<ComboboxSelected>>", self._changed)

    def _changed(self, _event: object = None) -> None:
        """Báo mã ngôn ngữ vừa chọn."""
        self.selection_clear()
        self._on_change(self._codes[self.current()])

    def refresh_texts(self) -> None:
        """Chọn đúng ngôn ngữ đang dùng."""
        self.current(self._codes.index(get_language()))


def make_tree(
    parent: tk.Misc,
    columns: dict[str, int],
    height: int = 10,
) -> tuple[ttk.Frame, ttk.Treeview]:
    """Tạo bảng trong thẻ trắng có thanh cuộn; cột amount căn phải."""
    card = ttk.Frame(parent, style="Card.TFrame", padding=(12, 6))
    tree = ttk.Treeview(
        card,
        columns=tuple(columns),
        show="headings",
        height=height,
        selectmode="browse",
    )
    for name, width in columns.items():
        anchor = "e" if name == "amount" else "w"
        tree.column(
            name,
            width=scaled(parent, width),
            anchor=anchor,
            stretch=name == "note",
        )
        tree.heading(name, anchor=anchor)
    tree.tag_configure("stripe", background=STRIPE)
    tree.tag_configure("income", foreground=GREEN)
    scrollbar = ttk.Scrollbar(
        card,
        command=tree.yview,
        style="Card.Vertical.TScrollbar",
    )
    tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return card, tree


class ScrollFrame(ttk.Frame):
    """Khung cuộn dọc; đặt nội dung vào thuộc tính body."""

    def __init__(self, parent: tk.Misc) -> None:
        """Tạo vùng cuộn có body rộng bằng khung."""
        super().__init__(parent)
        self._canvas = tk.Canvas(
            self,
            background=BACKGROUND,
            highlightthickness=0,
        )
        scrollbar = ttk.Scrollbar(self, command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scrollbar.set)
        self.body = ttk.Frame(self._canvas)
        window = self._canvas.create_window(
            0, 0, window=self.body, anchor="nw"
        )
        self.body.bind("<Configure>", self._resize)
        self._canvas.bind(
            "<Configure>",
            lambda event: self._canvas.itemconfigure(
                window, width=event.width
            ),
        )
        scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)
        # Chỉ nhận con lăn chuột khi con trỏ đang ở trong khung này.
        self.bind("<Enter>", lambda _event: self._bind_wheel())
        self.bind(
            "<Leave>",
            lambda _event: self.unbind_all("<MouseWheel>"),
        )

    def _resize(self, _event: object = None) -> None:
        """Cập nhật vùng cuộn khi nội dung đổi kích thước."""
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _bind_wheel(self) -> None:
        """Nối con lăn chuột với khung này."""
        self.bind_all("<MouseWheel>", self._wheel)

    def _wheel(self, event: tk.Event) -> None:
        """Cuộn nội dung nếu dài hơn khung."""
        first, last = self._canvas.yview()
        if (first, last) != (0.0, 1.0):
            self._canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


def place_dialog(dialog: tk.Toplevel, parent: tk.Misc) -> None:
    """Đặt hộp thoại giữa cửa sổ chính và khóa cửa sổ đó."""
    root = parent.winfo_toplevel()
    dialog.update_idletasks()
    left = root.winfo_rootx()
    left += (root.winfo_width() - dialog.winfo_reqwidth()) // 2
    top = root.winfo_rooty()
    top += (root.winfo_height() - dialog.winfo_reqheight()) // 3
    dialog.geometry(f"+{max(left, 0)}+{max(top, 0)}")
    dialog.wait_visibility()
    dialog.grab_set()
