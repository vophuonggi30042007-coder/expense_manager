import json
import re
from collections.abc import Iterator
from pathlib import Path

import i18n
import pytest
from i18n import (
    available_languages,
    format_date,
    format_money,
    get_language,
    load_language,
    set_language,
    t,
)


@pytest.fixture(autouse=True)
def reset_language_after_test() -> Iterator[None]:
    """Đặt lại ngôn ngữ mặc định sau mỗi bài kiểm thử."""
    yield
    set_language("vi")


def _load_locale(code: str) -> dict[str, str]:
    """Đọc dữ liệu JSON của một ngôn ngữ."""
    locale_path = (
        Path(__file__).resolve().parents[1]
        / "locales"
        / f"{code}.json"
    )
    with locale_path.open(encoding="utf-8") as locale_file:
        return json.load(locale_file)


def test_default_language_is_vietnamese() -> None:
    """Xác nhận ngôn ngữ mặc định là tiếng Việt."""
    assert get_language() == "vi"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("vi", "Ngân sách"),
        ("en", "Budget"),
        ("zh_TW", "預算"),
    ],
)
def test_menu_budget_translation(code: str, expected: str) -> None:
    """Xác nhận khóa menu.budget có bản dịch ở cả ba ngôn ngữ."""
    set_language(code)

    assert t("menu.budget") == expected


def test_translation_formats_named_parameters() -> None:
    """Xác nhận tham số được thay vào chuỗi dịch."""
    set_language("vi")

    translated = t("alert.over_budget", category="Ăn uống", percent=120)

    assert "Ăn uống" in translated
    assert "120" in translated


def test_missing_translation_key_returns_key() -> None:
    """Xác nhận khóa không tồn tại được trả về nguyên văn."""
    key = "test.missing.translation"

    assert t(key) == key


def test_missing_local_translation_falls_back_to_english(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận khóa thiếu trong tiếng Việt được lấy từ tiếng Anh."""
    set_language("vi")
    key = "menu.budget"
    monkeypatch.delitem(i18n._translations["vi"], key)

    assert t(key) == _load_locale("en")[key]


def test_load_language_rejects_unknown_code() -> None:
    """Xác nhận mã ngôn ngữ không hỗ trợ bị từ chối."""
    with pytest.raises(ValueError):
        load_language("fr")


def test_available_languages_returns_all_three_native_names() -> None:
    """Xác nhận danh sách ngôn ngữ và tên bản địa chính xác."""
    assert available_languages() == {
        "vi": "Tiếng Việt",
        "en": "English",
        "zh_TW": "繁體中文",
    }


@pytest.mark.parametrize(
    ("code", "integer", "decimal"),
    [
        ("vi", "1.500.000", "1.500.000,50"),
        ("en", "1,500,000", "1,500,000.50"),
        ("zh_TW", "1,500,000", "1,500,000.50"),
    ],
)
def test_format_money_for_each_language(
    code: str,
    integer: str,
    decimal: str,
) -> None:
    """Xác nhận định dạng số nguyên và số lẻ theo ngôn ngữ."""
    set_language(code)

    assert format_money(1_500_000) == integer
    assert format_money(1_500_000.5) == decimal


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("vi", "15/01/2026"),
        ("en", "Jan 15, 2026"),
        ("zh_TW", "2026年1月15日"),
    ],
)
def test_format_date_for_each_language(code: str, expected: str) -> None:
    """Xác nhận định dạng ngày theo từng ngôn ngữ."""
    set_language(code)

    assert format_date("2026-01-15") == expected


def test_locale_files_have_identical_key_sets() -> None:
    """Xác nhận ba file locale có cùng một bộ khóa."""
    locale_keys = {
        code: set(_load_locale(code))
        for code in ("vi", "en", "zh_TW")
    }

    assert locale_keys["vi"] == locale_keys["en"] == locale_keys["zh_TW"]


def test_vietnamese_placeholders_exist_in_other_locales() -> None:
    """Xác nhận tham số của tiếng Việt có trong các bản dịch tương ứng."""
    vietnamese = _load_locale("vi")
    english = _load_locale("en")
    traditional_chinese = _load_locale("zh_TW")

    for key, vietnamese_text in vietnamese.items():
        placeholders = set(
            re.findall(
                r"\{([A-Za-z_][A-Za-z0-9_]*)\}",
                vietnamese_text,
            )
        )
        english_placeholders = set(
            re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", english[key])
        )
        chinese_placeholders = set(
            re.findall(
                r"\{([A-Za-z_][A-Za-z0-9_]*)\}",
                traditional_chinese[key],
            )
        )
        assert placeholders <= english_placeholders, key
        assert placeholders <= chinese_placeholders, key


def test_set_language_rejects_unknown_code_without_changing_current_language(
) -> None:
    """Xác nhận mã không hợp lệ không làm đổi ngôn ngữ hiện tại."""
    set_language("en")

    with pytest.raises(ValueError):
        set_language("fr")

    assert get_language() == "en"


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "0"),
        (999, "999"),
        (1000, "1.000"),
        (2500.0, "2.500"),
        (-1500, "-1.500"),
        (1234.5, "1.234,50"),
        (10.999, "11"),
    ],
)
def test_format_money_in_vietnamese(amount: float, expected: str) -> None:
    """Xác nhận định dạng tiền Việt cho các số nguyên, lẻ và âm."""
    set_language("vi")

    assert format_money(amount) == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("vi", "05/01/2026"),
        ("en", "Jan 5, 2026"),
        ("zh_TW", "2026年1月5日"),
    ],
)
def test_format_date_uses_unpadded_day(code: str, expected: str) -> None:
    """Xác nhận ngày 5 tháng 1 được định dạng theo từng ngôn ngữ."""
    set_language(code)

    assert format_date("2026-01-05") == expected


@pytest.mark.parametrize(
    "date_str",
    [
        "2026-02-30",
        "15/01/2026",
        "2026-1-5",
        "",
    ],
)
def test_format_date_rejects_invalid_input(date_str: str) -> None:
    """Xác nhận ngày sai định dạng hoặc không tồn tại bị từ chối."""
    with pytest.raises(ValueError):
        format_date(date_str)


def test_translation_keeps_missing_named_parameter_placeholder() -> None:
    """Xác nhận tham số bị thiếu vẫn giữ nguyên placeholder."""
    set_language("vi")

    translated = t("alert.over_budget", category="Ăn uống")

    assert "{percent}" in translated
