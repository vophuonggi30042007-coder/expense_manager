"""Trợ lý chat: chọn ý định, ghi chi tiêu, đặt ngân sách (chương 20)."""

from datetime import date

from ai_assistant import ask
from budget import get_budget_status, set_budget
from chat_answers import ChatAnswers, compare_total
from chat_parse import Message, split_items
from i18n import format_date, format_money, t
from transactions import (
    add_transaction,
    delete_transaction,
    update_transaction,
)


class ChatAssistant(ChatAnswers):
    """Đọc câu người dùng gõ, chọn ý định rồi làm việc tương ứng."""

    # Các giao dịch của lần ghi gần nhất, để hoàn tác hoặc sửa danh mục.
    _last_ids: tuple[int, ...] = ()

    def reply(self, text: str, *, today: date | None = None) -> str:
        """Trả lời một câu; có thể thêm giao dịch hoặc đặt ngân sách."""
        today = today or date.today()
        items = [Message(part, today) for part in split_items(text)]
        if len(items) > 1 and all(map(self._is_entry, items)):
            for item in items[1:]:
                # "昨天早餐 50，午餐 60": ngày ở đầu dùng cho cả câu.
                item.day = item.day or items[0].day
            return self._add(items)

        message = Message(text, today)
        has = message.has
        if has("undo") and (
            message.amount is None or message.starts_with("undo")
        ):
            return self._undo()
        if message.bad_date:
            return t("error.invalid_date")
        if message.amount is not None:
            if has("budget") and (has("set") or not message.is_question):
                return self._set_budget(message)
            if has("afford") or (has("buy") and message.is_question):
                return self._afford(message)
            if self._is_entry(message):
                return self._add([message])
            if not message.is_question:
                amount = format_money(message.amount)
                return t("chat.need_note", amount=amount)
        elif has("change") and self._last_ids:
            return self._change_category(message)
        for intent, action in (
            ("daily", self._daily),
            ("saving", self._saving),
            ("forecast", self._forecast),
            ("compare", self._compare),
            ("budget", self._budget),
            ("top", self._top),
            ("left", self._balance),
            ("how_much", self._spent),
            ("find", self._spent),
        ):
            if has(intent):
                return action(message)
        return t("chat.help")

    @staticmethod
    def _is_entry(message: Message) -> bool:
        """Câu kể đủ số tiền và nội dung thì ghi thành giao dịch."""
        return (
            message.amount is not None
            and not message.bad_date
            and not message.is_question
            and not any(map(message.has, ("budget", "afford")))
            and bool(message.note())
        )

    def _compare(self, message: Message) -> str:
        """So sánh tổng chi và danh mục đổi nhiều nhất với tháng trước."""
        last_month = Message("last month", message.today).start
        _before, _now, text = compare_total(
            self.conn,
            self.user_id,
            last_month.strftime("%Y-%m"),
            message.today.strftime("%Y-%m"),
        )
        today = message.today.isoformat()
        detail = ask(self.conn, self.user_id, "last month", today=today)
        return text if detail == t("chart.no_data") else f"{text}\n{detail}"

    def _entry_category(self, message: Message) -> int:
        """Chọn danh mục cho khoản mới, không chắc thì để vào mục khác."""
        category_id = (
            self._custom_category(message)
            or self._guess(message.note())
            or self._named_category(message)
        )
        is_income = message.has("income")
        if category_id is None or (
            is_income
            and self._categories()[category_id]["type"] == "expense"
        ):
            return self._default_category(
                "other_income" if is_income else "other"
            )
        return category_id

    def _add(self, messages: list[Message]) -> str:
        """Thêm mỗi khoản thành một giao dịch rồi báo lại."""
        lines = [t("chat.added")]
        added = []
        touched = {}
        for message in messages:
            category_id = self._entry_category(message)
            category_type = self._categories()[category_id]["type"]
            day = (message.day or message.today).isoformat()
            added.append(add_transaction(
                self.conn,
                self.user_id,
                category_id,
                category_type,
                message.amount,
                message.note(),
                day,
                cache=self.cache,
            ))
            touched[category_id, day[:7]] = None
            lines.append(t(
                "chat.added_item",
                note=message.note(),
                amount=format_money(message.amount),
                type=t(f"common.{category_type}"),
                category=self._label(category_id),
                date=format_date(day),
            ))
        self._last_ids = tuple(added)
        for category_id, month in touched:
            lines += self._budget_warning(category_id, month)
        lines.append(t("chat.fix_hint"))
        return "\n".join(lines)

    def _budget_warning(self, category_id: int, month: str) -> list[str]:
        """Nhắc ngay nếu danh mục vừa ghi sắp vượt hoặc đã vượt."""
        return [
            "⚠️ " + t(
                f"alert.{row['status']}_budget",
                category=self._label(category_id),
                percent=round(row["percent_used"], 1),
            )
            for row in get_budget_status(self.conn, self.user_id, month)
            if row["category_id"] == category_id and row["status"] != "safe"
        ]

    def _undo(self) -> str:
        """Xóa lần ghi gần nhất bằng chat, không xóa giao dịch khác."""
        rows = [
            row for row in map(self.cache.get_by_id, self._last_ids) if row
        ]
        self._last_ids = ()
        if not rows:
            return t("chat.nothing_to_undo")
        for row in rows:
            delete_transaction(
                self.conn, self.user_id, row["id"], cache=self.cache
            )
        return "\n".join([t("chat.undone")] + [
            f"・{row['note']} {format_money(row['amount'])}" for row in rows
        ])

    def _change_category(self, message: Message) -> str:
        """Sửa danh mục vừa ghi; lần sau Naive Bayes sẽ đoán theo."""
        category_id = self._named_category(message)
        row = self.cache.get_by_id(self._last_ids[-1])
        if category_id is None or row is None:
            return t("chat.need_new_category")
        update_transaction(
            self.conn,
            self.user_id,
            row["id"],
            cache=self.cache,
            category_id=category_id,
            type=self._categories()[category_id]["type"],
        )
        return t(
            "chat.changed",
            note=row["note"],
            category=self._label(category_id),
        )

    def _set_budget(self, message: Message) -> str:
        """Đặt hạn mức tháng này cho danh mục được gọi tên."""
        category_id = self._named_category(message)
        if (
            category_id is None
            or self._categories()[category_id]["type"] != "expense"
        ):
            return t("chat.need_category")
        month = message.today.strftime("%Y-%m")
        set_budget(
            self.conn, self.user_id, category_id, month, message.amount
        )
        status = self._status(category_id, month)
        return t(
            "chat.budget_set",
            category=self._label(category_id),
            limit=format_money(status["limit"]),
            spent=format_money(status["spent"]),
        )
