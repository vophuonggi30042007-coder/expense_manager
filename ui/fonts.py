"""Phông chữ có tên, đổi theo ngôn ngữ ngay khi đang chạy."""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk


# Phông mặc định của Windows không có chữ Hán, hệ thống sẽ lấy phông xấu.
_CHINESE_FAMILIES = (
    "Microsoft JhengHei UI",
    "Microsoft JhengHei",
    "PingFang TC",
    "Noto Sans CJK TC",
)
_BASE_FONTS = ("TkDefaultFont", "TkTextFont", "TkHeadingFont")
_BOLD_FONTS = {
    "AppColumn": 10,
    "AppStrong": 11,
    "AppHeading": 13,
    "AppBrand": 14,
    "AppTitle": 20,
    "AppFigure": 22,
    "AppArt": 26,
}


def setup_fonts(root: tk.Tk) -> None:
    """Tạo các phông có tên; giữ tham chiếu để không bị thu hồi."""
    default = tkfont.nametofont("TkDefaultFont", root=root)
    root.theme_family = default.actual("family")
    root.theme_fonts = [
        tkfont.nametofont(name, root=root) for name in _BASE_FONTS
    ]
    for font in root.theme_fonts:
        font.configure(size=11)
    for name, size in _BOLD_FONTS.items():
        root.theme_fonts.append(
            tkfont.Font(
                root=root,
                name=name,
                family=root.theme_family,
                size=size,
                weight="bold",
            )
        )


def apply_language_font(root: tk.Tk, language: str) -> None:
    """Dùng phông chữ Hán cho tiếng Trung, phông gốc cho tiếng khác."""
    family = root.theme_family
    if language == "zh_TW":
        installed = set(tkfont.families(root))
        family = next(
            (name for name in _CHINESE_FAMILIES if name in installed),
            family,
        )
    for font in root.theme_fonts:
        font.configure(family=family)
    line_height = root.theme_fonts[0].metrics("linespace")
    ttk.Style(root).configure("Treeview", rowheight=line_height + 16)
