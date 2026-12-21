import ast
import warnings
from collections.abc import Iterator
from pathlib import Path

import matplotlib
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.patches import Wedge

import charts
from i18n import get_language, set_language, t


@pytest.fixture
def restore_language() -> Iterator[None]:
    """Khôi phục ngôn ngữ hiện tại sau mỗi kiểm thử."""
    language = get_language()
    yield
    set_language(language)


def test_calc_percentages_rounds_and_distributes_remainder() -> None:
    """Xác nhận phần trăm được làm tròn và tổng luôn bằng 100."""
    thirds = charts.calc_percentages([("A", 1.0), ("B", 1.0), ("C", 1.0)])
    assert round(sum(thirds), 1) == 100.0

    uneven_shares = charts.calc_percentages([("A", 1.0), ("B", 2.0)])
    assert uneven_shares == [33.3, 66.7]
    assert charts.calc_percentages([("B", 2.0), ("A", 1.0)]) == [
        66.7,
        33.3,
    ]

    shares = charts.calc_percentages(
        [("A", 30.0), ("B", 20.0), ("C", 50.0)]
    )
    assert shares == [30.0, 20.0, 50.0]
    assert charts.calc_percentages([]) == []
    assert charts.calc_percentages([("A", 0.0), ("B", 0.0)]) == []


@pytest.mark.parametrize(
    ("language", "expected_label"),
    [("vi", "Ăn uống"), ("en", "Food")],
)
def test_pie_chart_uses_translated_category_labels(
    language: str,
    expected_label: str,
    restore_language: None,
) -> None:
    """Xác nhận nhãn biểu đồ lấy từ khóa danh mục đã dịch."""
    set_language(language)
    translated_label = t("category.food")
    assert translated_label == expected_label

    figure = charts.plot_category_pie(
        [(translated_label, 30.0), ("Danh mục tự tạo", 70.0)],
        "Title",
    )

    assert any(
        text.get_text() == expected_label for text in figure.axes[0].texts
    )
    assert any(
        text.get_text() == "Danh mục tự tạo"
        for text in figure.axes[0].texts
    )


def test_plot_category_pie_returns_figure_with_one_wedge_per_category(
) -> None:
    """Xác nhận biểu đồ tròn có một Figure, Axes và wedge cho mỗi danh mục."""
    figure = charts.plot_category_pie(
        [("A", 30.0), ("B", 20.0), ("C", 50.0)],
        "Title",
    )

    assert isinstance(figure, Figure)
    assert len(figure.axes) == 1
    assert sum(
        isinstance(patch, Wedge) for patch in figure.axes[0].patches
    ) == 3


def test_plot_category_pie_shows_percentages_and_explodes_largest_wedge(
) -> None:
    """Xác nhận nhãn phần trăm và lát lớn nhất được tách khỏi tâm."""
    figure = charts.plot_category_pie(
        [("A", 30.0), ("B", 20.0), ("C", 50.0)],
        "Title",
    )
    axes = figure.axes[0]
    text_labels = {text.get_text() for text in axes.texts}
    wedges = [patch for patch in axes.patches if isinstance(patch, Wedge)]

    assert {"30.0%", "20.0%", "50.0%"}.issubset(text_labels)
    assert len(wedges) == 3
    assert wedges[0].center == (0.0, 0.0)
    assert wedges[1].center == (0.0, 0.0)
    assert wedges[2].center != (0.0, 0.0)


def test_plot_category_pie_shows_translated_message_when_empty(
    restore_language: None,
) -> None:
    """Xác nhận biểu đồ rỗng vẫn hợp lệ và hiển thị thông báo đã dịch."""
    figure = charts.plot_category_pie([], "Title")

    assert isinstance(figure, Figure)
    assert len(figure.axes) == 1
    assert not any(
        isinstance(patch, Wedge) for patch in figure.axes[0].patches
    )
    assert any(
        text.get_text() == t("chart.no_data")
        for text in figure.axes[0].texts
    )


def test_plot_month_comparison_draws_two_groups_with_missing_values_as_zero(
    restore_language: None,
) -> None:
    """Xác nhận hai nhóm cột chứa đúng dữ liệu và giá trị thiếu bằng không."""
    figure = charts.plot_month_comparison(
        {"Food": 30.0, "Transport": 20.0},
        {"Food": 10.0, "Other": 5.0},
        "Month A",
        "Month B",
    )

    assert isinstance(figure, Figure)
    assert len(figure.axes) == 1
    axes = figure.axes[0]
    containers = axes.containers
    assert len(containers) == 2
    labels = [label.get_text() for label in axes.get_xticklabels()]
    first_heights = [patch.get_height() for patch in containers[0]]
    second_heights = [patch.get_height() for patch in containers[1]]

    assert dict(zip(labels, first_heights)) == {
        "Food": 30.0,
        "Transport": 20.0,
        "Other": 0.0,
    }
    assert dict(zip(labels, second_heights)) == {
        "Food": 10.0,
        "Transport": 0.0,
        "Other": 5.0,
    }
    legend = axes.get_legend()
    assert legend is not None
    assert [text.get_text() for text in legend.get_texts()] == [
        "Month A",
        "Month B",
    ]
    assert axes.get_ylabel() == t("chart.y_label")
    assert axes.get_title() == t(
        "chart.bar_title",
        prev="Month A",
        curr="Month B",
    )


def test_charts_module_does_not_import_pyplot_or_call_show() -> None:
    """Xác nhận module không phụ thuộc pyplot và không mở cửa sổ biểu đồ."""
    source_path = Path(charts.__file__)
    tree = ast.parse(source_path.read_text(encoding="utf-8"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(
                alias.name != "matplotlib.pyplot" for alias in node.names
            )
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "matplotlib.pyplot"
        elif isinstance(node, ast.Call):
            function = node.func
            assert not (
                isinstance(function, ast.Attribute) and function.attr == "show"
            )
            assert not (
                isinstance(function, ast.Name) and function.id == "show"
            )


def test_chinese_labels_use_configured_fonts_without_missing_glyph_warning(
    restore_language: None,
) -> None:
    (
        """Xác nhận font chữ Hán được dùng và vẽ không phát cảnh báo """
        """thiếu glyph."""
    )
    font_lists = [
        value
        for name, value in vars(charts).items()
        if name.isupper()
        and isinstance(value, (list, tuple))
        and "Microsoft JhengHei" in value
    ]
    assert font_lists
    fonts = list(font_lists[0])
    assert fonts == [
        "Microsoft JhengHei",
        "PingFang TC",
        "Noto Sans CJK TC",
        "DejaVu Sans",
    ]

    cjk_fonts = fonts[:3]
    installed_fonts: list[str] = []
    for font in cjk_fonts:
        try:
            findfont(FontProperties(family=font), fallback_to_default=False)
        except ValueError:
            continue
        installed_fonts.append(font)
    if not installed_fonts:
        pytest.skip("Không có font nào trong danh sách được cài đặt.")

    previous_fonts = list(matplotlib.rcParams["font.sans-serif"])
    previous_unicode_minus = matplotlib.rcParams["axes.unicode_minus"]
    previous_language = get_language()
    try:
        set_language("zh_TW")
        figure = charts.plot_category_pie([("咖啡", 1.0)], "咖啡")
        assert all(
            font in matplotlib.rcParams["font.sans-serif"] for font in fonts
        )
        assert matplotlib.rcParams["axes.unicode_minus"] is False
        canvas = FigureCanvasAgg(figure)
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            canvas.draw()
    finally:
        matplotlib.rcParams["font.sans-serif"] = previous_fonts
        matplotlib.rcParams["axes.unicode_minus"] = previous_unicode_minus
        set_language(previous_language)
