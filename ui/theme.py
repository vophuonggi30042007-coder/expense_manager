"""Màu, phông và kiểu ttk bo góc cho toàn ứng dụng."""

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from ui.fonts import setup_fonts


BACKGROUND = "#eef2f6"
SURFACE = "#ffffff"
TEXT = "#1b2733"
MUTED = "#5b6876"
PRIMARY = "#1757ac"
PRIMARY_DARK = "#0f4a96"
SIDEBAR = "#13253a"
SIDEBAR_ACTIVE = "#234466"
SIDEBAR_TEXT = "#c3d0de"
GREEN = "#1e7d4f"
AMBER = "#a85a00"
RED = "#b3261e"
LINE = "#d3dbe3"
STRIPE = "#f6f8fb"
SELECTED = "#d8e6f8"

_SMOOTH = 4


def scaled(widget: tk.Misc, pixels: int) -> int:
    """Đổi kích thước theo mức phóng to của màn hình (96 dpi là 100%)."""
    return round(pixels * widget.winfo_fpixels("1i") / 96)


def _rounded(
    root: tk.Misc,
    fill: str,
    border: str | None = None,
    radius: int = 8,
    size: int = 64,
) -> ImageTk.PhotoImage:
    """Vẽ ô bo góc trong suốt ở góc; vẽ to rồi thu nhỏ cho mịn."""
    big = size * _SMOOTH
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    corner = radius * _SMOOTH
    draw.rounded_rectangle((0, 0, big - 1, big - 1), corner, border or fill)
    if border is not None:
        edge = _SMOOTH
        draw.rounded_rectangle(
            (edge, edge, big - 1 - edge, big - 1 - edge),
            corner - edge,
            fill,
        )
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    photo = ImageTk.PhotoImage(image, master=root)
    # Giữ tham chiếu, nếu không ảnh bị thu hồi và widget mất hình.
    root.theme_images.append(photo)
    return photo


def _arrow(root: tk.Misc, color: str, size: int) -> ImageTk.PhotoImage:
    """Vẽ mũi tên xuống cho ô chọn."""
    big = size * _SMOOTH
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    points = [
        (big * 0.22, big * 0.38),
        (big * 0.5, big * 0.66),
        (big * 0.78, big * 0.38),
    ]
    ImageDraw.Draw(image).line(points, color, big // 9, joint="curve")
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    photo = ImageTk.PhotoImage(image, master=root)
    root.theme_images.append(photo)
    return photo


def setup_style(root: tk.Tk) -> None:
    """Đặt phông, màu và các kiểu ttk."""
    root.theme_images = []
    setup_fonts(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT)
    _setup_labels(style)
    _setup_cards(root, style)
    _setup_buttons(root, style)
    _setup_inputs(root, style)
    _setup_table(style)
    _setup_bars(root, style)


def _setup_labels(style: ttk.Style) -> None:
    """Các cỡ chữ và màu nhãn."""
    style.configure("Title.TLabel", font="AppTitle")
    style.configure("Heading.TLabel", font="AppHeading")
    style.configure("Hint.TLabel", foreground=MUTED)
    style.configure("Surface.TLabel", background=SURFACE)
    style.configure("Muted.TLabel", background=SURFACE, foreground=MUTED)
    style.configure(
        "Strong.TLabel",
        background=SURFACE,
        font="AppStrong",
    )
    style.configure(
        "Figure.TLabel",
        background=SURFACE,
        font="AppFigure",
    )
    style.configure("Side.TFrame", background=SIDEBAR)
    style.configure(
        "Side.TLabel",
        background=SIDEBAR,
        foreground=SIDEBAR_TEXT,
    )
    style.configure(
        "Brand.TLabel",
        background=SIDEBAR,
        foreground="#ffffff",
        font="AppBrand",
    )


def _setup_cards(root: tk.Misc, style: ttk.Style) -> None:
    """Khung trắng bo góc và notebook ẩn thanh thẻ."""
    style.configure("Surface.TFrame", background=SURFACE)
    style.element_create(
        "Card.border",
        "image",
        _rounded(root, SURFACE, LINE, radius=12, size=96),
        border=14,
        width=30,
        height=30,
        sticky="nswe",
    )
    style.layout("Card.TFrame", [("Card.border", {"sticky": "nswe"})])
    style.layout("Hidden.TNotebook", [("Notebook.client", {})])
    style.layout("Hidden.TNotebook.Tab", [])
    style.configure(
        "Hidden.TNotebook",
        borderwidth=0,
        padding=0,
        bordercolor=BACKGROUND,
        lightcolor=BACKGROUND,
        darkcolor=BACKGROUND,
    )


def _button(
    root: tk.Misc,
    style: ttk.Style,
    name: str,
    colors: tuple[str, str],
    border: str | None = None,
) -> None:
    """Tạo kiểu nút bo góc với màu thường và màu khi rê chuột."""
    normal, active = colors
    style.element_create(
        f"{name}.shape",
        "image",
        _rounded(root, normal, border),
        ("pressed", _rounded(root, active, border)),
        ("active", _rounded(root, active, border)),
        ("focus", _rounded(root, normal, PRIMARY)),
        border=10,
        width=24,
        height=24,
        sticky="nswe",
    )
    label = ("Button.label", {"sticky": "nswe"})
    padding = ("Button.padding", {"sticky": "nswe", "children": [label]})
    style.layout(
        f"{name}.TButton",
        [(f"{name}.shape", {"sticky": "nswe", "children": [padding]})],
    )


def _setup_buttons(root: tk.Misc, style: ttk.Style) -> None:
    """Nút thường, nút chính, nút xóa và nút trên thanh bên."""
    for name, colors, border, text in (
        ("Plain", (SURFACE, STRIPE), LINE, TEXT),
        ("Danger", (SURFACE, "#fbeceb"), LINE, RED),
        ("Primary", (PRIMARY, PRIMARY_DARK), None, "#ffffff"),
        ("Nav", (SIDEBAR, SIDEBAR_ACTIVE), None, SIDEBAR_TEXT),
        ("NavActive", (SIDEBAR_ACTIVE, SIDEBAR_ACTIVE), None, "#ffffff"),
        ("Side", (SIDEBAR, SIDEBAR_ACTIVE), SIDEBAR_ACTIVE, SIDEBAR_TEXT),
    ):
        _button(root, style, name, colors, border)
        on_side = name in ("Nav", "NavActive", "Side")
        background = SIDEBAR if on_side else BACKGROUND
        style.configure(
            f"{name}.TButton",
            background=background,
            foreground=text,
            padding=(14, 8),
            anchor="center",
            font="TkDefaultFont",
        )
        style.map(
            f"{name}.TButton",
            background=[("active", background)],
            foreground=[("active", "#ffffff" if on_side else text)],
        )
    for name in ("Nav", "NavActive"):
        style.configure(f"{name}.TButton", anchor="w", padding=(12, 10))


def _setup_inputs(root: tk.Misc, style: ttk.Style) -> None:
    """Ô nhập và ô chọn bo góc."""
    size = max(int(root.winfo_fpixels("1i") / 6), 14)
    for name, fill, border, text, arrow in (
        ("", SURFACE, LINE, TEXT, MUTED),
        ("Side.", SIDEBAR, SIDEBAR_ACTIVE, SIDEBAR_TEXT, SIDEBAR_TEXT),
    ):
        style.element_create(
            f"{name}Round.field",
            "image",
            _rounded(root, fill, border),
            ("focus", _rounded(root, fill, PRIMARY)),
            border=10,
            width=24,
            height=24,
            sticky="nswe",
        )
        style.element_create(
            f"{name}Round.arrow",
            "image",
            _arrow(root, arrow, size),
            sticky="",
        )
        area = {"sticky": "nswe"}
        entry = [("Entry.padding", {**area, "children": [
            ("Entry.textarea", area),
        ]})]
        combo = [
            (f"{name}Round.arrow", {"side": "right", "sticky": ""}),
            ("Combobox.padding", {"expand": "1", **area, "children": [
                ("Combobox.textarea", area),
            ]}),
        ]
        field = f"{name}Round.field"
        style.layout(
            f"{name}TEntry",
            [(field, {**area, "children": entry})],
        )
        style.layout(
            f"{name}TCombobox",
            [(field, {**area, "children": combo})],
        )
        for widget in ("TEntry", "TCombobox"):
            style.configure(
                f"{name}{widget}",
                background=SIDEBAR if name else BACKGROUND,
                fieldbackground=fill,
                foreground=text,
                insertcolor=TEXT,
                padding=(4, 4),
            )
        style.map(
            f"{name}TCombobox",
            foreground=[("readonly", text)],
            fieldbackground=[("readonly", fill)],
            selectbackground=[("readonly", fill)],
            selectforeground=[("readonly", text)],
        )
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", PRIMARY)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")


def _setup_table(style: ttk.Style) -> None:
    """Bảng phẳng, không viền."""
    style.layout(
        "Treeview",
        [("Treeview.treearea", {"sticky": "nswe"})],
    )
    style.configure(
        "Treeview",
        background=SURFACE,
        fieldbackground=SURFACE,
        borderwidth=0,
    )
    style.map(
        "Treeview",
        background=[("selected", SELECTED)],
        foreground=[("selected", TEXT)],
    )
    style.configure(
        "Treeview.Heading",
        background=SURFACE,
        foreground=MUTED,
        relief="flat",
        borderwidth=0,
        padding=(4, 8),
        font="AppColumn",
    )
    style.map("Treeview.Heading", background=[("active", SURFACE)])


def _setup_bars(root: tk.Misc, style: ttk.Style) -> None:
    """Thanh cuộn mảnh và thanh tiến độ bo tròn."""
    style.layout(
        "Vertical.TScrollbar",
        [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"}),
        ]})],
    )
    for name, trough in (("", BACKGROUND), ("Card.", SURFACE)):
        style.configure(
            f"{name}Vertical.TScrollbar",
            background="#c3ccd6",
            troughcolor=trough,
            bordercolor=trough,
            lightcolor="#c3ccd6",
            darkcolor="#c3ccd6",
            gripcount=0,
            arrowsize=10,
            relief="flat",
        )
        # Thanh cuộn tự ẩn khi nội dung vừa khung.
        hidden = [("disabled", trough)]
        style.map(
            f"{name}Vertical.TScrollbar",
            background=[*hidden, ("active", MUTED)],
            lightcolor=hidden,
            darkcolor=hidden,
        )
    trough = _rounded(root, "#e4e9ef", radius=4, size=10)
    for status, color in (("safe", GREEN), ("near", AMBER), ("over", RED)):
        name = f"{status}.Horizontal"
        for part, image in (
            ("trough", trough),
            ("pbar", _rounded(root, color, radius=4, size=10)),
        ):
            style.element_create(
                f"{name}.Bar.{part}",
                "image",
                image,
                border=4,
                sticky="ew",
            )
        style.layout(
            f"{name}.TProgressbar",
            [(f"{name}.Bar.trough", {"sticky": "nswe", "children": [
                (f"{name}.Bar.pbar", {"side": "left", "sticky": "ns"}),
            ]})],
        )
        style.configure(f"{name}.TProgressbar", background=SURFACE)
