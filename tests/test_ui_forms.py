import pytest

from ui.forms import (
    is_valid_date,
    month_options,
    parse_amount,
    shift_month,
    validate_login,
    validate_registration,
)


@pytest.mark.parametrize(
    ("username", "password", "expected"),
    [
        ("alice", "secret", None),
        ("   ", "secret", "error.required"),
        ("alice", "", "error.required"),
    ],
)
def test_validate_login(
    username: str,
    password: str,
    expected: str | None,
) -> None:
    """Xác nhận form đăng nhập báo thiếu thông tin."""
    assert validate_login(username, password) == expected


@pytest.mark.parametrize(
    ("password", "confirm", "expected"),
    [
        ("secret", "secret", None),
        ("", "", "error.required"),
        ("12345", "54321", "error.password_short"),
        ("secret", "secret ", "error.password_mismatch"),
    ],
)
def test_validate_registration(
    password: str,
    confirm: str,
    expected: str | None,
) -> None:
    """Xác nhận thứ tự lỗi của form đăng ký."""
    assert validate_registration("alice", password, confirm) == expected


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        ("35000", "vi", 35000.0),
        ("35.000", "vi", 35000.0),
        ("1.234,5", "vi", 1234.5),
        ("12.5", "vi", 12.5),
        ("35,000", "en", 35000.0),
        ("1,234.5", "zh_TW", 1234.5),
        (" 80 ", "en", 80.0),
        ("0", "vi", None),
        ("0,001", "vi", None),
        ("-5", "vi", None),
        ("abc", "en", None),
        ("", "en", None),
        ("nan", "en", None),
        ("1,2,3", "en", None),
        ("１２", "zh_TW", None),
    ],
)
def test_parse_amount(
    text: str,
    language: str,
    expected: float | None,
) -> None:
    """Xác nhận đọc số tiền theo cách viết từng ngôn ngữ."""
    assert parse_amount(text, language) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-02-28", True),
        ("2026-02-29", False),
        ("2026-2-8", False),
        ("", False),
    ],
)
def test_is_valid_date(text: str, expected: bool) -> None:
    """Xác nhận ngày đúng dạng và có thật."""
    assert is_valid_date(text) is expected


def test_month_helpers_cross_year() -> None:
    """Xác nhận dịch tháng qua năm và danh sách tháng mới trước."""
    assert shift_month("2026-01", -1) == "2025-12"
    assert shift_month("2026-12", 1) == "2027-01"
    options = month_options("2026-03", ["2020-05-01", "2026-03-02"])
    assert options[0] == "2026-03"
    assert options[-1] == "2020-05"
    assert len(options) == 13
