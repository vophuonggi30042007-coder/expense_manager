"""Các câu trả lời chỉ đọc dữ liệu của trợ lý chat."""

import calendar
import sqlite3
from collections import defaultdict

from ai_assistant import analyze, ask
from budget import get_budget_status
from category_ai import build_predictor
from chat_parse import Message
from i18n import format_date, format_money, t
from search_index import SearchCache
from stats import monthly_summary, total_by_category


_MAX_ROWS = 5


def compare_total(
    conn: sqlite3.Connection,
    user_id: int,
    previous: str,
    month: str,
) -> tuple[float, float, str]:
    """Trả tổng chi hai tháng và một câu so sánh."""
    before = monthly_summary(conn, user_id, previous)["total_expense"]
    now = monthly_summary(conn, user_id, month)["total_expense"]
    if before == 0:
        name = "stats.total_no_previous"
    elif now == before:
        name = "stats.total_same"
    else:
        name = "stats.total_more" if now > before else "stats.total_less"
    text = t(
        name,
        prev=previous,
        curr=month,
        amount=format_money(abs(now - before)),
        percent=round(abs(now / before - 1) * 100, 1) if before else 0,
    )
    return before, now, text


class ChatAnswers:
    """Tính câu trả lời từ SQL, inverted index và Naive Bayes."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
    ) -> None:
        """Dùng chung database và chỉ mục tìm kiếm với cả ứng dụng."""
        self.conn = conn
        self.user_id = user_id
        self.cache = cache

    def _categories(self) -> dict[int, sqlite3.Row]:
        """Đọc các danh mục của người dùng."""
        rows = self.conn.execute(
            "SELECT id, key, name, type FROM categories WHERE user_id = ?",
            (self.user_id,),
        )
        return {row["id"]: row for row in rows}

    def _label(self, category_id: int) -> str:
        """Trả tên danh mục theo ngôn ngữ đang dùng."""
        row = self._categories()[category_id]
        return t(f"category.{row['key']}") if row["key"] else row["name"]

    def _custom_category(self, message: Message) -> int | None:
        """Tìm danh mục tự tạo được gọi tên trong câu."""
        return next(
            (
                category_id
                for category_id, row in self._categories().items()
                if row["key"] is None
                and row["name"].lower() in message.text.lower()
            ),
            None,
        )

    def _named_category(self, message: Message) -> int | None:
        """Tìm danh mục được gọi tên, ưu tiên danh mục tự tạo."""
        custom = self._custom_category(message)
        key = message.category_key()
        if custom is not None or key is None:
            return custom
        return self._default_category(key)

    def _guess(self, text: str) -> int | None:
        """Đoán danh mục từ nội dung bằng Naive Bayes."""
        return build_predictor(self.conn, self.user_id).predict(text)

    def _default_category(self, key: str) -> int:
        """Tìm danh mục có sẵn theo khóa."""
        return next(
            category_id
            for category_id, row in self._categories().items()
            if row["key"] == key
        )

    def _status(self, category_id: int, month: str) -> dict | None:
        """Trạng thái ngân sách của một danh mục."""
        return next(
            (
                row
                for row in get_budget_status(self.conn, self.user_id, month)
                if row["category_id"] == category_id
            ),
            None,
        )

    def _period(self, message: Message) -> str:
        """Tên khoảng thời gian để đưa vào câu trả lời."""
        if message.period == "day":
            return format_date(message.start.isoformat())
        if message.period == "month":
            return t(
                "chat.period.month",
                year=message.start.year,
                month=message.start.month,
            )
        return t(f"chat.period.{message.period}")

    def _search(self, message: Message, **filters: object) -> list[dict]:
        """Tìm giao dịch trong khoảng thời gian bằng inverted index."""
        return self.cache.search(
            start_date=message.start.isoformat(),
            end_date=message.end.isoformat(),
            **filters,
        )

    def _spent(self, message: Message) -> str:
        """Tính tổng theo danh mục, theo từ khóa hoặc tất cả."""
        kind = "income" if message.has("income") else "expense"
        category_id = self._named_category(message)
        name = t(f"common.{kind}")
        topic = message.topic()
        rows: list[dict] = []
        if category_id is None and topic:
            rows = self._search(message, query=topic)
            name = topic
            if not rows:
                category_id = self._guess(topic)
        if category_id is not None:
            rows = self._search(message, category_id=category_id)
            name = self._label(category_id)
        elif not topic:
            rows = [
                row for row in self._search(message) if row["type"] == kind
            ]
        period = self._period(message)
        if not rows:
            return t("chat.no_match", period=period, name=name)
        show_date = message.day is None
        lines = [t(
            "chat.total",
            period=period,
            name=name,
            count=len(rows),
            total=format_money(sum(row["amount"] for row in rows)),
        )]
        if message.has("find") or len(rows) <= _MAX_ROWS:
            lines += [
                f"・{format_date(row['date']) + ' ' if show_date else ''}"
                f"{row['note'] or self._label(row['category_id'])} "
                f"{format_money(row['amount'])}"
                for row in rows[:_MAX_ROWS]
            ]
            if len(rows) > _MAX_ROWS:
                lines.append("…")
        return "\n".join(lines)

    def _top(self, message: Message) -> str:
        """Danh mục chi nhiều nhất trong khoảng thời gian được hỏi."""
        totals: defaultdict[int, float] = defaultdict(float)
        for row in self._search(message):
            if row["type"] == "expense":
                totals[row["category_id"]] += row["amount"]
        if not totals:
            return t("chart.no_data")
        best = max(totals, key=lambda category_id: totals[category_id])
        return t(
            "chat.top",
            period=self._period(message),
            category=self._label(best),
            amount=format_money(totals[best]),
            percent=round(totals[best] / sum(totals.values()) * 100, 1),
        )

    def _budget(self, message: Message) -> str:
        """Ngân sách còn lại của một hoặc mọi danh mục."""
        category_id = self._named_category(message)
        month = message.today.strftime("%Y-%m")
        status = category_id and self._status(category_id, month)
        if status:
            return t(
                "answer.remaining_budget",
                category=self._label(category_id),
                remaining=format_money(status["remaining"]),
            )
        return ask(
            self.conn,
            self.user_id,
            "budget",
            today=message.today.isoformat(),
        )

    def _balance(self, message: Message) -> str:
        """Thu, chi và số dư; gọi tên danh mục thì trả ngân sách."""
        if self._named_category(message) is not None:
            return self._budget(message)
        totals = {"income": 0.0, "expense": 0.0}
        for row in self._search(message):
            totals[row["type"]] += row["amount"]
        return t(
            "chat.balance",
            period=self._period(message),
            income=format_money(totals["income"]),
            expense=format_money(totals["expense"]),
            balance=format_money(
                round(totals["income"] - totals["expense"], 2)
            ),
        )

    def _afford(self, message: Message) -> str:
        """Có nên mua không: xét ngân sách danh mục và số dư tháng này."""
        month = message.today.strftime("%Y-%m")
        amount = message.amount
        category_id = (
            self._named_category(message) or self._guess(message.topic())
        )
        status = category_id and self._status(category_id, month)
        balance = monthly_summary(self.conn, self.user_id, month)["balance"]
        after = round(balance - amount, 2)
        reasons = []
        over_budget = False
        if status:
            remaining = round(status["remaining"] - amount, 2)
            over_budget = remaining < 0
            reasons.append(t(
                "chat.afford_over" if over_budget else "chat.afford_within",
                category=self._label(category_id),
                remaining=format_money(status["remaining"]),
                after=format_money(abs(remaining)),
            ))
        reasons.append(t(
            "chat.afford_balance", after=format_money(after)
        ))
        verdict = (
            "chat.afford_no" if over_budget or (not status and after < 0)
            else "chat.afford_careful" if after < 0
            else "chat.afford_yes"
        )
        return "\n".join([
            t(verdict, amount=format_money(amount)), *reasons
        ])

    def _daily(self, message: Message) -> str:
        """Số tiền mỗi ngày còn được chi để không vượt ngân sách."""
        today = message.today
        category_id = self._named_category(message)
        rows = [
            row
            for row in get_budget_status(
                self.conn, self.user_id, today.strftime("%Y-%m")
            )
            if category_id in (None, row["category_id"])
        ]
        if not rows:
            return t("chart.no_data")
        remaining = round(sum(row["remaining"] for row in rows), 2)
        days = calendar.monthrange(today.year, today.month)[1] - today.day + 1
        return t(
            "chat.daily" if remaining > 0 else "chat.daily_none",
            days=days,
            remaining=format_money(remaining),
            daily=format_money(max(remaining, 0) // days),
        )

    def _forecast(self, message: Message) -> str:
        """Dự báo tổng chi cuối tháng theo tốc độ hiện tại."""
        today = message.today
        summary = monthly_summary(
            self.conn, self.user_id, today.strftime("%Y-%m")
        )
        days = calendar.monthrange(today.year, today.month)[1]
        forecast = round(summary["total_expense"] / today.day * days)
        return t(
            "chat.forecast",
            spent=format_money(summary["total_expense"]),
            forecast=format_money(forecast),
            income=format_money(summary["total_income"]),
        )

    def _saving(self, message: Message) -> str:
        """Gợi ý giảm các khoản tăng nhiều nhất so với tháng trước."""
        month = message.today.strftime("%Y-%m")
        last_month = Message("last month", message.today)
        before = {
            row[0]: row[3]
            for row in total_by_category(
                self.conn, self.user_id, last_month.start.strftime("%Y-%m")
            )
        }
        extra = sorted(
            (
                (round(row[3] - before.get(row[0], 0), 2), row[0])
                for row in total_by_category(self.conn, self.user_id, month)
                if row[3] > before.get(row[0], 0)
            ),
            reverse=True,
        )[:2]
        if not extra:
            alerts = analyze(
                self.conn, self.user_id, month,
                today=message.today.isoformat(),
            )
            return (
                alerts[0]["message"] if alerts
                else t("assistant.no_alerts")
            )
        lines = [
            t(
                "chat.saving_item",
                category=self._label(category_id),
                amount=format_money(amount),
            )
            for amount, category_id in extra
        ]
        total = format_money(sum(amount for amount, _ in extra))
        return "\n".join([*lines, t("chat.saving_total", total=total)])
