"""Vẽ biểu tượng của thanh bên bằng Pillow, không cần file ảnh."""

import tkinter as tk

from PIL import Image, ImageDraw, ImageTk


_CANVAS = 96
_STROKE = 8


def _draw(name: str, draw: ImageDraw.ImageDraw, color: str) -> None:
    """Vẽ một biểu tượng nét mảnh trên khung 96x96."""
    line = {"fill": color, "width": _STROKE, "joint": "curve"}
    outline = {"outline": color, "width": _STROKE}
    if name == "menu.home":
        draw.line([(12, 46), (48, 14), (84, 46)], **line)
        draw.line([(22, 42), (22, 82), (74, 82), (74, 42)], **line)
    elif name == "menu.transactions":
        for top in (24, 48, 72):
            draw.ellipse((12, top - 6, 24, top + 6), fill=color)
            draw.line([(36, top), (84, top)], **line)
    elif name == "menu.statistics":
        for left, top in ((14, 50), (40, 18), (66, 36)):
            draw.rounded_rectangle((left, top, left + 16, 82), 4, color)
    elif name == "menu.budget":
        draw.rounded_rectangle((10, 24, 86, 80), 10, **outline)
        draw.line([(12, 42), (84, 42)], **line)
        draw.line([(58, 62), (72, 62)], **line)
    else:
        draw.rounded_rectangle((10, 16, 86, 66), 12, **outline)
        draw.polygon([(26, 62), (26, 86), (50, 62)], color)
        for left in (30, 48, 66):
            draw.ellipse((left - 5, 36, left + 5, 46), fill=color)


def make_icon(
    root: tk.Misc,
    name: str,
    color: str,
    size: int,
) -> ImageTk.PhotoImage:
    """Tạo biểu tượng nền trong suốt cho nút menu."""
    # Chừa khoảng trống bên phải để chữ không dính vào hình.
    gap = size // 2
    image = Image.new("RGBA", (_CANVAS, _CANVAS), (0, 0, 0, 0))
    _draw(name, ImageDraw.Draw(image), color)
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    padded = Image.new("RGBA", (size + gap, size), (0, 0, 0, 0))
    padded.paste(image, (0, 0))
    return ImageTk.PhotoImage(padded, master=root)
