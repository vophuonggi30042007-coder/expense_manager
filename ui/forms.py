"""Kiểm tra dữ liệu nhập và hàm phụ, không phụ thuộc tkinter."""

import re
from datetime import datetime

from i18n import t


_MIN_PASSWORD_LENGTH = 6


def validate_login(username: str, password: str) -> str | None:
    """Trả khóa lỗi của form đăng nhập hoặc None nếu hợp lệ."""
    if not username.strip() or not password:
        return "error.required"
    return None


def validate_registration(
    username: str,
    password: str,
    confirm: str,
) -> str | None:
    """Trả khóa lỗi của form đăng ký hoặc None nếu hợp lệ."""
    if not username.strip() or not password or not confirm:
        return "error.required"
    if len(password) < _MIN_PASSWORD_LENGTH:
        return "error.password_short"
    if password != confirm:
        return "error.password_mismatch"
    return None


def parse_amount(text: str, language: str) -> float | None:
    """Đọc số tiền theo cách viết của ngôn ngữ; sai thì trả None.

    Tiếng Việt viết 1.234,5 còn tiếng Anh và tiếng Trung viết 1,234.5.
    """
    value = text.strip()
    group, decimal = (".", ",") if language == "vi" else (",", ".")
    grouped = (
        rf"[0-9]{{1,3}}(\{group}[0-9]{{3}})+(\{decimal}[0-9]+)?"
    )
    if re.fullmatch(grouped, value):
        value = value.replace(group, "").replace(decimal, ".")
    elif re.fullmatch(rf"[0-9]+(\{decimal}[0-9]+)?", value):
        value = value.replace(decimal, ".")
    elif not re.fullmatch(r"[0-9]+\.[0-9]{1,2}", value):
        return None

    amount = round(float(value), 2)
    if amount <= 0 or amount > 1e12:
        return None
    return amount


def is_valid_date(text: str) -> bool:
    """Kiểm tra ngày dạng YYYY-MM-DD và có thật trên lịch."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return False
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def shift_month(month: str, offset: int) -> str:
    """Dịch tháng YYYY-MM đi một số tháng, âm là lùi lại."""
    year, number = (int(part) for part in month.split("-"))
    index = year * 12 + number - 1 + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_options(current: str, dates: list[str]) -> list[str]:
    """Liệt kê 12 tháng gần nhất và các tháng có giao dịch, mới trước."""
    months = {shift_month(current, -offset) for offset in range(12)}
    months.update(date[:7] for date in dates)
    return sorted(months, reverse=True)


def category_label(key: str | None, name: str) -> str:
    """Trả tên danh mục đã dịch hoặc tên người dùng tự đặt."""
    return t(f"category.{key}") if key is not None else name
