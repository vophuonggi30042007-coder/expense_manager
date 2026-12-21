import json
import re
from datetime import datetime
from pathlib import Path


_LANGUAGE_CODES = ("vi", "en", "zh_TW")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ENGLISH_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _read_language_file(code: str) -> dict[str, str]:
    """Đọc dữ liệu dịch từ file JSON của một ngôn ngữ."""
    path = Path(__file__).resolve().parent / "locales" / f"{code}.json"
    with path.open(encoding="utf-8") as language_file:
        translations: dict[str, str] = json.load(language_file)
    return translations


def _validate_language_code(code: str) -> None:
    """Từ chối mã ngôn ngữ không được hỗ trợ."""
    if code not in _LANGUAGE_CODES:
        raise ValueError(f"Mã ngôn ngữ không được hỗ trợ: {code}")


class _PreserveMissing(dict[str, object]):
    """Giữ nguyên placeholder không có giá trị truyền vào."""

    def __missing__(self, key: str) -> str:
        """Trả placeholder gốc khi thiếu tham số."""
        return "{" + key + "}"


_translations: dict[str, dict[str, str]] = {
    code: _read_language_file(code) for code in _LANGUAGE_CODES
}
_current_language = "vi"


def load_language(code: str) -> None:
    """Nạp lại dữ liệu dịch của một ngôn ngữ được hỗ trợ."""
    _validate_language_code(code)
    translations = _read_language_file(code)
    _translations[code] = translations


def set_language(code: str) -> None:
    """Chọn ngôn ngữ hiện tại."""
    global _current_language
    load_language(code)
    _current_language = code


def get_language() -> str:
    """Trả về mã ngôn ngữ hiện tại."""
    return _current_language


def t(key: str, **kwargs: object) -> str:
    """Lấy chuỗi dịch và thay các tham số có giá trị."""
    translated = _translations[_current_language].get(key)
    if translated is None:
        translated = _translations["en"].get(key)
    if translated is None:
        return key

    try:
        return translated.format_map(_PreserveMissing(kwargs))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return translated


def available_languages() -> dict[str, str]:
    """Trả về mã và tên bản địa của các ngôn ngữ được hỗ trợ."""
    return {
        "vi": "Tiếng Việt",
        "en": "English",
        "zh_TW": "繁體中文",
    }


def format_money(amount: float) -> str:
    """Định dạng số tiền theo ngôn ngữ hiện tại."""
    rounded_amount = round(amount, 2)
    integer_amount = int(rounded_amount)
    if rounded_amount == integer_amount:
        formatted = f"{integer_amount:,}"
    else:
        formatted = f"{rounded_amount:,.2f}"

    if _current_language == "vi":
        formatted = formatted.replace(",", "\0").replace(".", ",").replace(
            "\0",
            ".",
        )
    return formatted


def format_date(date_str: str) -> str:
    """Định dạng ngày YYYY-MM-DD theo ngôn ngữ hiện tại."""
    if (
        not isinstance(date_str, str)
        or _DATE_PATTERN.fullmatch(date_str) is None
    ):
        raise ValueError("Ngày phải có định dạng YYYY-MM-DD.")
    try:
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError as error:
        raise ValueError("Ngày không hợp lệ.") from error

    if _current_language == "vi":
        return parsed_date.strftime("%d/%m/%Y")
    if _current_language == "en":
        month = _ENGLISH_MONTHS[parsed_date.month - 1]
        return f"{month} {parsed_date.day}, {parsed_date.year}"
    return f"{parsed_date.year}年{parsed_date.month}月{parsed_date.day}日"
