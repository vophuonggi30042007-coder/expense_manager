import calendar
import re
import sqlite3
import unicodedata
from datetime import date, datetime
from decimal import Decimal

from budget import get_budget_status
from i18n import format_money, t
from search_index import strip_accents
from stats import monthly_summary, total_by_category


_MONTH_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])$"
_DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
_SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}
_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")


def _normalize_question(text: str) -> str:
    """Chuẩn hóa câu hỏi Unicode và chữ hoa thường."""
    return unicodedata.normalize("NFC", text).casefold()


_COMPARE_KEYWORDS = tuple(
    map(
        _normalize_question,
        (
            "tháng trước",
            "last month",
            "上個月",
        ),
    )
)
_BUDGET_KEYWORDS = tuple(
    map(
        _normalize_question,
        (
            "ngân sách",
            "budget",
            "預算",
        ),
    )
)
_TOP_KEYWORDS = tuple(
    map(
        _normalize_question,
        (
            "chi nhiều nhất",
            "spent the most",
            "花最多",
        ),
    )
)


def _contains_any(question: str, keywords: tuple[str, ...]) -> bool:
    """Khớp từ khóa có dấu hoặc không dấu trong câu hỏi."""
    plain = strip_accents(question)
    return any(strip_accents(keyword) in plain for keyword in keywords)


def _validate_user_id(user_id: object) -> None:
    """Kiểm tra mã người dùng là số nguyên dương."""
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id <= 0
    ):
        raise ValueError("user_id phải là số nguyên dương.")


def _validate_month(month: object) -> None:
    """Kiểm tra tháng đúng định dạng YYYY-MM."""
    if (
        not isinstance(month, str)
        or re.fullmatch(_MONTH_PATTERN, month) is None
    ):
        raise ValueError("month phải có định dạng YYYY-MM hợp lệ.")


def _resolve_today(today: object) -> date:
    """Kiểm tra ngày chỉ định hoặc trả về ngày hiện tại."""
    if today is None:
        return date.today()
    if (
        not isinstance(today, str)
        or re.fullmatch(_DATE_PATTERN, today) is None
    ):
        raise ValueError("today phải có định dạng YYYY-MM-DD hợp lệ.")
    try:
        return datetime.strptime(today, "%Y-%m-%d").date()
    except ValueError as error:
        raise ValueError("today phải là ngày hợp lệ.") from error


def _previous_month(month: str) -> str:
    """Trả tháng lịch liền trước."""
    year, month_number = (int(part) for part in month.split("-"))
    if month_number == 1:
        year -= 1
        month_number = 12
    else:
        month_number -= 1
    return f"{year:04d}-{month_number:02d}"


def _category_label(key: str | None, name: str) -> str:
    """Trả tên danh mục đã dịch hoặc tên tự tạo."""
    return t(f"category.{key}") if key is not None else name


def _message_percent(value: Decimal) -> float:
    """Làm tròn tỷ lệ thông điệp đến một chữ số."""
    return float(round(value, 1))


def _change_percent(current: Decimal, previous: Decimal) -> Decimal:
    """Tính phần trăm thay đổi chính xác."""
    return (current / previous - _ONE) * _HUNDRED


def _share_percent(part: Decimal, total: Decimal) -> Decimal:
    """Tính tỷ lệ phần trăm chính xác."""
    return part / total * _HUNDRED


def _add_alert(
    alerts: list[tuple[int, int, int, str, str, str]],
    rule: str,
    severity: str,
    category_id: int,
    message_key: str,
    *,
    key: str | None = None,
    name: str | None = None,
    **values: object,
) -> None:
    """Thêm cảnh báo đã dịch kèm khóa sắp xếp."""
    if name is not None:
        values["category"] = _category_label(key, name)
    message = t(message_key, **values)
    alerts.append(
        (
            _SEVERITY_RANK[severity],
            int(rule[1:]),
            category_id,
            rule,
            severity,
            message,
        )
    )


def analyze(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
    *,
    today: str | None = None,
) -> list[dict[str, str]]:
    """Phân tích các quy tắc cảnh báo của tháng."""
    _validate_user_id(user_id)
    _validate_month(month)
    current_day = _resolve_today(today)

    current_expenses = total_by_category(conn, user_id, month, "expense")
    previous_expenses = total_by_category(
        conn,
        user_id,
        _previous_month(month),
        "expense",
    )
    budget_statuses = get_budget_status(conn, user_id, month)
    summary = monthly_summary(conn, user_id, month)
    alerts: list[tuple[int, int, int, str, str, str]] = []

    for status in budget_statuses:
        category_id = int(status["category_id"])
        percent = _message_percent(Decimal(str(status["percent_used"])))
        if status["status"] == "near":
            _add_alert(
                alerts, "R1", "warning", category_id, "alert.near_budget",
                key=status["category_key"], name=str(status["category"]),
                percent=percent,
            )
        elif status["status"] == "over":
            _add_alert(
                alerts, "R2", "critical", category_id, "alert.over_budget",
                key=status["category_key"], name=str(status["category"]),
                percent=percent,
            )

    current_by_id = {
        category_id: Decimal(str(total))
        for category_id, _, _, total in current_expenses
    }
    for category_id, key, name, previous_total in previous_expenses:
        previous_amount = Decimal(str(previous_total))
        if previous_amount <= _ZERO:
            continue
        current_amount = current_by_id.get(category_id, _ZERO)
        change_percent = _change_percent(current_amount, previous_amount)
        if change_percent > Decimal("30"):
            _add_alert(
                alerts, "R3", "warning", category_id, "alert.spike",
                key=key, name=name, percent=_message_percent(change_percent),
            )

    total_expense = Decimal(str(summary["total_expense"]))
    if total_expense > _ZERO:
        for category_id, key, name, amount in current_expenses:
            share = _share_percent(Decimal(str(amount)), total_expense)
            if share > Decimal("40"):
                _add_alert(
                    alerts, "R4", "info", category_id, "alert.dominant",
                    key=key, name=name, percent=_message_percent(share),
                )

    total_income = Decimal(str(summary["total_income"]))
    if total_expense > total_income:
        _add_alert(
            alerts, "R5", "critical", 0, "alert.expense_over_income",
            diff=format_money(float(total_expense - total_income)),
        )

    if month == current_day.strftime("%Y-%m"):
        days_in_month = calendar.monthrange(
            current_day.year,
            current_day.month,
        )[1]
        elapsed_days = Decimal(current_day.day)
        month_days = Decimal(days_in_month)
        for status in budget_statuses:
            if status["status"] == "over":
                continue
            spent = Decimal(str(status["spent"]))
            limit_amount = Decimal(str(status["limit"]))
            forecast = spent / elapsed_days * month_days
            if forecast > limit_amount:
                _add_alert(
                    alerts, "R6", "warning", int(status["category_id"]),
                    "alert.forecast_over", key=status["category_key"],
                    name=str(status["category"]),
                    forecast=format_money(float(forecast)),
                    limit=format_money(float(limit_amount)),
                )

    alerts.sort(key=lambda alert: alert[:3])
    return [
        {"rule": rule, "severity": severity, "message": message}
        for _, _, _, rule, severity, message in alerts
    ]


def _compare_answer(
    conn: sqlite3.Connection,
    user_id: int,
    current_month: str,
) -> str:
    """Tạo câu trả lời so sánh với tháng trước."""
    current_rows = total_by_category(conn, user_id, current_month, "expense")
    previous_rows = total_by_category(
        conn, user_id, _previous_month(current_month), "expense"
    )
    if not previous_rows:
        return t("chart.no_data")

    current_by_id = {
        category_id: Decimal(str(total))
        for category_id, _, _, total in current_rows
    }
    changes: list[tuple[Decimal, int, Decimal, str | None, str]] = []
    for category_id, key, name, previous_total in previous_rows:
        previous_amount = Decimal(str(previous_total))
        if previous_amount <= _ZERO:
            continue
        current_amount = current_by_id.get(category_id, _ZERO)
        change = _change_percent(current_amount, previous_amount)
        changes.append((abs(change), category_id, change, key, name))
    if not changes:
        return t("chart.no_data")

    changes.sort(key=lambda item: (-item[0], item[1]))
    _, _, change, key, name = changes[0]
    direction = t("answer.up") if change > _ZERO else t("answer.down")
    return t(
        "answer.compare",
        category=_category_label(key, name),
        direction=direction,
        percent=_message_percent(abs(change)),
    )


def ask(
    conn: sqlite3.Connection,
    user_id: int,
    question: str,
    *,
    today: str | None = None,
) -> str:
    """Trả lời câu hỏi bằng cách khớp từ khóa."""
    _validate_user_id(user_id)
    if not isinstance(question, str):
        raise ValueError("question phải là chuỗi.")
    current_day = _resolve_today(today)
    normalized_question = _normalize_question(question)
    current_month = current_day.strftime("%Y-%m")

    if _contains_any(normalized_question, _COMPARE_KEYWORDS):
        return _compare_answer(conn, user_id, current_month)

    if _contains_any(normalized_question, _BUDGET_KEYWORDS):
        statuses = get_budget_status(conn, user_id, current_month)
        if not statuses:
            return t("chart.no_data")
        return "\n".join(
            t(
                "answer.remaining_budget",
                category=_category_label(
                    status["category_key"],
                    str(status["category"]),
                ),
                remaining=format_money(float(status["remaining"])),
            )
            for status in statuses
        )

    if _contains_any(normalized_question, _TOP_KEYWORDS):
        expenses = total_by_category(conn, user_id, current_month, "expense")
        if not expenses:
            return t("chart.no_data")
        summary = monthly_summary(conn, user_id, current_month)
        total_expense = Decimal(str(summary["total_expense"]))
        if total_expense <= _ZERO:
            return t("chart.no_data")
        _, key, name, amount = expenses[0]
        percent = _share_percent(Decimal(str(amount)), total_expense)
        return t(
            "answer.top_category",
            category=_category_label(key, name),
            amount=format_money(float(amount)),
            percent=_message_percent(percent),
        )

    return t("answer.unknown")