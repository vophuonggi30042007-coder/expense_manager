from datetime import date

import pytest

from receipt import read_invoice, read_text


TODAY = date(2026, 12, 23)


def _left(items: bytes, code: str = "1", total: int = 100) -> bytes:
    """Tạo mã QR bên trái theo đúng chuẩn, số liệu tự đặt."""
    head = (
        "AB12345678" "1151221" "1234" f"{total:08X}" f"{total:08X}"
        "00000000" "12345678" + "A" * 22 + "=="
    )
    return f"{head}:**********:2:2:{code}:".encode() + items


@pytest.mark.parametrize(
    ("code", "encoding"),
    [("1", "utf-8"), ("0", "cp950")],
)
def test_invoice_code(code: str, encoding: str) -> None:
    """Xác nhận đọc đúng số tiền hệ 16, ngày Dân Quốc và tên món."""
    items = "飯糰:1:45:鮮奶茶:1:55".encode(encoding)
    result = read_invoice([b"**", _left(items, code)], TODAY)
    assert result == {
        "amount": 100.0,
        "date": "2026-12-21",
        "note": "飯糰、鮮奶茶",
        "source": "invoice",
        "sure": True,
    }


def test_invoice_items_continue_in_the_right_code() -> None:
    """Xác nhận tên món nối sang mã QR bên phải."""
    left = _left("飯糰:1:45:".encode())
    right = "**鮮奶茶:1:55".encode()
    result = read_invoice([left, right], TODAY)
    assert result is not None
    assert result["note"] == "飯糰、鮮奶茶"


@pytest.mark.parametrize(
    "codes",
    [[], [b"https://example.com"], [b"**"], [_left(b"", total=0)]],
)
def test_other_codes_are_ignored(codes: list[bytes]) -> None:
    """Xác nhận mã QR khác không bị coi là hóa đơn."""
    assert read_invoice(codes, TODAY) is None


@pytest.mark.parametrize(
    ("text", "amount", "day", "note"),
    [
        ("範例 收據\n好 日 子 早 餐 店\n2026/12/22 08:15\n蛋 餅 35\n"
         "合計 110\n收 現 200\n找 零 90", 110, "2026-12-22", "好日子早餐店"),
        ("小 島 文 具\n日 期 :2026-12-20\n小 計 115\n總 計 NTS 115",
         115, "2026-12-20", "小島文具"),
        ("CAFE BLUE\n115 年 12 月 18 日 14:20\n拿 鐵 咖啡 120\n"
         "總 金 額 $1,200\n信用 卡 1,200", 1200, "2026-12-18", "CAFE BLUE"),
        ("BOOK NOOK\n2026-12-19\nNotebook 85.00\nSubtotal 85.00\n"
         "TOTAL 105.00\nCASH 200.00\nCHANGE 95.00", 105, "2026-12-19",
         "BOOK NOOK"),
        ("Quán Cà Phê\nNgày 18/12/2026\nCà phê 35.000\nTổng cộng 70.000\n"
         "Tiền khách đưa 100.000", 70000, "2026-12-18", "Quán Cà Phê"),
        ("麵店\n合計\n250", 250, None, ""),
        ("水果行\n蘋果 60\n香蕉 45", 60, None, "水果行"),
        ("", None, None, ""),
    ],
)
def test_text_from_a_photo(
    text: str,
    amount: float | None,
    day: str | None,
    note: str,
) -> None:
    """Xác nhận lấy dòng tổng cộng, không lấy tiền khách đưa."""
    result = read_text(text, TODAY)
    assert (result["amount"], result["date"], result["note"]) == (
        amount, day, note,
    )


def test_missing_total_is_not_sure() -> None:
    """Xác nhận không có dòng tổng cộng thì báo là chưa chắc."""
    assert read_text("蘋果 60\n香蕉 45", TODAY)["sure"] is False
    assert read_text("蘋果 60\n合計 60", TODAY)["sure"] is True


def test_future_date_is_ignored() -> None:
    """Xác nhận ngày đọc nhầm ở tương lai thì bỏ qua."""
    assert read_text("2027/01/05\n合計 10", TODAY)["date"] is None
