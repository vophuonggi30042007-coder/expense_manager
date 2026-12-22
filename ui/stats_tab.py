"""Thẻ thống kê: biểu đồ tròn và so sánh hai tháng."""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from charts import plot_category_pie, plot_month_comparison
from i18n import format_money, t
from search_index import SearchCache
from stats import monthly_summary, total_by_category
from ui.chart_style import (
    style_columns,
    style_pie,
    use_readable_fonts,
)
from ui.forms import category_label, month_options, shift_month
from ui.tables import list_categories


class StatsTab(ttk.Frame):
    """Biểu đồ chi tiêu của tháng được chọn."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
    ) -> None:
        """Tạo ô chọn tháng, dòng tổng và vùng biểu đồ."""
        super().__init__(parent)
        self.conn = conn
        self.user_id = user_id
        self.cache = cache
        self.month = tk.StringVar(value=date.today().strftime("%Y-%m"))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 14))
        self._month_label = ttk.Label(bar)
        self._month_label.pack(side="left", padx=(0, 8))
        self.month_box = ttk.Combobox(
            bar,
            state="readonly",
            textvariable=self.month,
            width=10,
        )
        self.month_box.pack(side="left")
        self.month_box.bind(
            "<<ComboboxSelected>>",
            lambda _event: self.refresh_data(),
        )
        self.summary = ttk.Label(bar)
        self.summary.pack(side="right")
        self._charts = ttk.Frame(self)
        self._charts.pack(fill="both", expand=True)
        self._charts.rowconfigure(0, weight=1)
        for column in (0, 1):
            self._charts.columnconfigure(column, weight=1, uniform="chart")
        self.figures: list[Figure] = []

    def refresh_texts(self) -> None:
        """Dịch lại nhãn; biểu đồ được vẽ lại khi thẻ mở."""
        self._month_label.configure(text=t("common.month"))

    def _expenses(self, month: str) -> list[tuple[str, float]]:
        """Lấy tổng chi theo danh mục với nhãn đã dịch."""
        totals = total_by_category(self.conn, self.user_id, month)
        merged: dict[str, float] = {}
        for _, key, name, total in totals:
            # Danh mục tự tạo có thể trùng nhãn với danh mục mặc định.
            label = category_label(key, name)
            merged[label] = merged.get(label, 0.0) + total
        return list(merged.items())

    def refresh_data(self) -> None:
        """Tính lại bằng SQL và vẽ lại hai biểu đồ."""
        dates = [row["date"] for row in self.cache.id_table.values()]
        self.month_box.selection_clear()
        self.month_box.configure(
            values=month_options(date.today().strftime("%Y-%m"), dates)
        )
        month = self.month.get()
        previous = shift_month(month, -1)
        summary = monthly_summary(self.conn, self.user_id, month)
        self.summary.configure(
            text="      ".join(
                f"{t('stats.' + name)}: {format_money(summary[name])}"
                for name in ("total_income", "total_expense", "balance")
            )
        )

        expenses = self._expenses(month)
        pie = plot_category_pie(expenses, t("chart.pie_title", month=month))
        labels = list(
            dict.fromkeys(
                label
                for _, label in list_categories(
                    self.conn, self.user_id, "expense"
                )
            )
        )
        style_pie(pie, [labels.index(label) for label, _ in expenses])
        columns = plot_month_comparison(
            dict(self._expenses(previous)),
            dict(expenses),
            previous,
            month,
        )
        style_columns(
            columns,
            t("chart.bar_title", prev=previous, curr=month),
        )
        self._show([pie, columns])

    def _show(self, figures: list[Figure]) -> None:
        """Thay biểu đồ cũ bằng biểu đồ mới."""
        for child in self._charts.winfo_children():
            child.destroy()
        self.figures = figures
        for column, figure in enumerate(figures):
            use_readable_fonts(figure)
            figure.set_layout_engine("constrained")
            # Cỡ ban đầu nhỏ để khung tự co giãn theo cửa sổ.
            figure.set_size_inches(3, 3)
            card = ttk.Frame(self._charts, style="Card.TFrame", padding=12)
            card.grid(
                row=0,
                column=column,
                sticky="nsew",
                padx=(0, 6) if column == 0 else (6, 0),
            )
            canvas = FigureCanvasTkAgg(figure, master=card)
            canvas.get_tk_widget().pack(fill="both", expand=True)
            canvas.draw_idle()
