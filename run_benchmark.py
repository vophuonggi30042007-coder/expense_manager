"""Chạy benchmark và lưu biểu đồ benchmark.png cho báo cáo."""

from pathlib import Path

from matplotlib.figure import Figure

from sorting_search import benchmark, benchmark_keyword
from ui.chart_style import use_readable_fonts


def main() -> None:
    """Đo hai phép tìm và vẽ trên trục logarit."""
    print("依日期搜尋（秒）：")
    by_date = benchmark()
    print("\n關鍵字搜尋（秒）：")
    by_keyword = benchmark_keyword()

    figure = Figure(figsize=(11, 4.5), layout="constrained")
    left, right = figure.subplots(1, 2)
    for axes, title, results, series in (
        (
            left,
            "依日期搜尋",
            by_date,
            (("linear", "線性搜尋 O(n)"), ("binary", "二分搜尋 O(log n)")),
        ),
        (
            right,
            "關鍵字搜尋",
            by_keyword,
            (("linear", "線性搜尋 O(n)"), ("index", "反向索引")),
        ),
    ):
        sizes = list(results)
        for name, label in series:
            seconds = [results[size][name] for size in sizes]
            axes.plot(sizes, seconds, marker="o", label=label)
        axes.set(
            title=title,
            xlabel="交易筆數",
            ylabel="時間（秒）",
            xscale="log",
            yscale="log",
        )
        axes.legend()
    use_readable_fonts(figure)
    path = Path(__file__).resolve().parent / "benchmark.png"
    figure.savefig(path, dpi=150)
    print(f"\n已儲存圖表：{path}")


if __name__ == "__main__":
    main()
