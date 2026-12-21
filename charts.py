from decimal import Decimal, ROUND_FLOOR

import matplotlib
from matplotlib.figure import Figure

from i18n import t


_CJK_FONTS = [
    "Microsoft JhengHei",
    "PingFang TC",
    "Noto Sans CJK TC",
    "DejaVu Sans",
]


def calc_percentages(data: list[tuple[str, float]]) -> list[float]:
    """Tính phần trăm một chữ số, giữ thứ tự và phân bổ phần dư."""
    values = [Decimal(str(value)) for _, value in data]
    total = sum(values, Decimal("0"))
    if not data or total == 0:
        return []

    tenths = [value * Decimal(1000) / total for value in values]
    whole_tenths = [
        int(value.to_integral_value(rounding=ROUND_FLOOR))
        for value in tenths
    ]
    remainder = 1000 - sum(whole_tenths)
    remainder_order = sorted(
        range(len(data)),
        key=lambda index: (
            -(tenths[index] - whole_tenths[index]),
            index,
        ),
    )
    for index in remainder_order[:remainder]:
        whole_tenths[index] += 1

    return [value / 10 for value in whole_tenths]


def _configure_fonts() -> None:
    """Thiết lập font hỗ trợ tiếng Trung và dấu âm."""
    matplotlib.rcParams["font.sans-serif"] = list(_CJK_FONTS)
    matplotlib.rcParams["axes.unicode_minus"] = False


def plot_category_pie(
    data: list[tuple[str, float]],
    title: str,
) -> Figure:
    """Tạo Figure biểu đồ tròn theo tỷ lệ danh mục."""
    _configure_fonts()
    figure = Figure()
    axes = figure.subplots()
    axes.set_title(title)

    total = sum(value for _, value in data)
    if not data or total == 0:
        axes.axis("off")
        axes.text(
            0.5,
            0.5,
            t("chart.no_data"),
            horizontalalignment="center",
            verticalalignment="center",
            transform=axes.transAxes,
        )
        return figure

    labels = [label for label, _ in data]
    values = [value for _, value in data]
    largest_index = max(range(len(values)), key=values.__getitem__)
    explode = [0.0] * len(values)
    explode[largest_index] = 0.08
    axes.pie(
        values,
        labels=labels,
        autopct="%1.1f%%",
        explode=explode,
    )
    axes.axis("equal")
    return figure


def plot_month_comparison(
    prev: dict[str, float],
    curr: dict[str, float],
    prev_label: str,
    curr_label: str,
) -> Figure:
    """Tạo Figure cột nhóm để so sánh hai tháng."""
    _configure_fonts()
    figure = Figure()
    axes = figure.subplots()

    categories = list(prev)
    categories.extend(category for category in curr if category not in prev)
    prev_values = [prev.get(category, 0.0) for category in categories]
    curr_values = [curr.get(category, 0.0) for category in categories]
    positions = list(range(len(categories)))
    bar_width = 0.4
    axes.bar(
        [position - bar_width / 2 for position in positions],
        prev_values,
        bar_width,
        label=prev_label,
    )
    axes.bar(
        [position + bar_width / 2 for position in positions],
        curr_values,
        bar_width,
        label=curr_label,
    )
    axes.set_xticks(positions)
    axes.set_xticklabels(categories)
    axes.set_ylabel(t("chart.y_label"))
    axes.set_title(
        t("chart.bar_title", prev=prev_label, curr=curr_label)
    )
    axes.legend()
    return figure