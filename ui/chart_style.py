"""Chỉnh màu và nét cho biểu đồ do charts.py vẽ."""

import re

from matplotlib.figure import Figure
from matplotlib.font_manager import fontManager
from matplotlib.patches import Wedge
from matplotlib.text import Text

from ui.theme import LINE, MUTED, TEXT


# Thứ tự màu đã kiểm tra cho người mù màu; mỗi danh mục giữ một màu.
_SLICES = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
_EXTRA = "#8a96a3"
# Trên các màu đậm này thì dùng chữ trắng, còn lại dùng chữ đen.
_DARK_FILLS = {"#257de0", "#008a17", "#6a4ce2"}
_PERCENT = re.compile(r"[0-9]+\.[0-9]%")
_PREVIOUS = "#84b9f3"
_CURRENT = "#1757ac"

# JhengHei thiếu chữ Việt, Segoe UI thiếu chữ Hán, nên phải dùng cả hai.
_FONTS = (
    "Segoe UI",
    "Arial",
    "DejaVu Sans",
    "Microsoft JhengHei",
    "PingFang TC",
    "Noto Sans CJK TC",
    "Noto Sans CJK JP",
)


def use_readable_fonts(figure: Figure) -> None:
    """Gán danh sách phông; chữ nào thiếu thì tự lấy ở phông kế tiếp."""
    installed = {font.name for font in fontManager.ttflist}
    families = [name for name in _FONTS if name in installed]
    for axes in figure.axes:
        axes.tick_params(labelfontfamily=families)
    for text in figure.findobj(Text):
        text.set_fontfamily(families)


def style_pie(figure: Figure, positions: list[int]) -> None:
    """Tô màu lát theo vị trí danh mục, không theo thứ hạng số tiền."""
    axes = figure.axes[0]
    axes.set_title(axes.get_title(), color=TEXT, fontsize=12, pad=24)
    wedges = [patch for patch in axes.patches if isinstance(patch, Wedge)]
    colors = [
        _SLICES[position] if position < len(_SLICES) else _EXTRA
        for position in positions
    ]
    for wedge, color in zip(wedges, colors):
        wedge.set(facecolor=color, edgecolor="#ffffff", linewidth=2)
    for text in axes.texts:
        text.set_color(TEXT)
    if not wedges:
        return
    # Chữ trong biểu đồ gồm nhãn danh mục và phần trăm do autopct tạo.
    values = [
        text for text in axes.texts if _PERCENT.fullmatch(text.get_text())
    ]
    labels = [text for text in axes.texts if text not in values]
    for wedge, color, value, label in zip(wedges, colors, values, labels):
        value.set_color("#ffffff" if color in _DARK_FILLS else "#0b0b0b")
        value.set_fontsize(10)
        # Lát quá mỏng thì chuyển số ra cạnh nhãn cho dễ đọc.
        if wedge.theta2 - wedge.theta1 < 16:
            label.set_text(f"{label.get_text()} {value.get_text()}")
            value.set_text("")


def style_columns(figure: Figure, title: str) -> None:
    """Bỏ khung thừa, thêm lưới mờ và hai sắc độ xanh cho hai tháng."""
    axes = figure.axes[0]
    axes.set_title(title, color=TEXT, fontsize=12, pad=14)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(LINE)
    axes.set_axisbelow(True)
    axes.grid(axis="y", color="#e7ebef", linewidth=0.8)
    axes.tick_params(colors=MUTED, length=0)
    axes.tick_params(axis="x", labelrotation=30)
    axes.yaxis.label.set_color(MUTED)
    axes.yaxis.set_major_formatter(lambda value, _pos: f"{value:g}")
    for container, color in zip(axes.containers, (_PREVIOUS, _CURRENT)):
        for bar in container:
            bar.set(facecolor=color, edgecolor="#ffffff", linewidth=1.5)
    legend = axes.legend(frameon=False)
    for text in legend.get_texts():
        text.set_color(TEXT)
