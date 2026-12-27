"""Đọc nội dung hóa đơn: mã QR điện tử hoặc chữ nhận dạng từ ảnh."""

import base64
import binascii
import re
import unicodedata
from datetime import date, timedelta


# Vị trí các phần trong mã QR bên trái, theo chuẩn của Bộ Tài chính Đài Loan.
_QR_LENGTH = 77
_QR_HEAD = re.compile(r"[A-Z]{2}\d{8}\d{7}.{4}[0-9A-Fa-f]{16}\d{16}")
_ENCODINGS = {"0": "cp950", "1": "utf-8", "2": "utf-8"}
_MAX_NAMES = 3

_TOTAL_WORDS = (
    "總金額", "應付金額", "應付", "實付", "總計", "總額", "合計",
    "grandtotal", "amountdue", "total", "tongcong", "tongtien", "thanhtien",
)
_NOT_TOTAL_WORDS = (
    "小計", "收現", "現金", "收您", "找零", "找您", "折扣", "稅",
    "統編", "統一編號", "電話", "subtotal", "cash", "change", "tax", "tel",
    "tienkhach", "tienthua",
)
_NOT_NAME_WORDS = (
    "收據", "範例", "發票", "證明聯", "明細", "receipt", "sample",
    "invoice", "hoadon",
)
_NUMBER = re.compile(
    r"(?<![\d.,/:-])(\d{1,3}(?:[.,]\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"(?![\d/:-])"
)
_HAN = r"[\u4e00-\u9fff]"


def _clean(text: str) -> str:
    """Bỏ khoảng trắng thừa giữa các chữ Hán do nhận dạng chữ tạo ra."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(rf"(?<={_HAN})\s+(?={_HAN})", "", text)
    text = re.sub(rf"(?<=\d)\s+(?=[年月日])|(?<=[年月])\s+(?=\d)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _key(text: str) -> str:
    """Đưa về chữ thường, không dấu, không khoảng trắng để so từ khóa."""
    plain = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(
        character
        for character in plain
        if unicodedata.category(character) != "Mn" and character != " "
    )


def _number(text: str) -> float:
    """Đổi 1,200 hoặc 35.000 thành số."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", text):
        return float(re.sub(r"[.,]", "", text))
    return float(text.replace(",", ""))


def _make_date(year: int, month: int, day: int, today: date) -> date | None:
    """Tạo ngày hợp lệ, không ở tương lai và không quá mười năm trước."""
    if year < 1000:
        year += 1911
    try:
        value = date(year, month, day)
    except ValueError:
        return None
    is_recent = today - timedelta(days=3660) < value <= today
    return value if is_recent else None


def read_invoice(codes: list[bytes], today: date) -> dict | None:
    """Đọc hai mã QR của hóa đơn điện tử; không phải thì trả None."""
    left = next(
        (
            code
            for code in codes
            if _QR_HEAD.match(code[:_QR_LENGTH].decode("ascii", "replace"))
        ),
        None,
    )
    if left is None:
        return None
    head = left[:_QR_LENGTH].decode("ascii", "replace")
    amount = int(head[29:37], 16)
    if amount == 0:
        return None
    day = _make_date(
        int(head[10:13]), int(head[13:15]), int(head[15:17]), today
    )
    right = next((code[2:] for code in codes if code[:2] == b"**"), b"")
    return {
        "amount": float(amount),
        "date": day.isoformat() if day else None,
        "note": "、".join(_item_names(left[_QR_LENGTH:], right)),
        "source": "invoice",
        "sure": True,
    }


def _item_names(tail: bytes, right: bytes) -> list[str]:
    """Lấy tên vài món đầu tiên trong mã QR."""
    parts = tail.split(b":")
    if len(parts) < 6:
        return []
    encoding = parts[4].decode("ascii", "replace")
    raw = b":".join(parts[5:]) + right
    if encoding == "2":
        try:
            raw = base64.b64decode(raw, validate=False)
        except (binascii.Error, ValueError):
            return []
    text = raw.decode(_ENCODINGS.get(encoding, "utf-8"), "replace")
    names = [_clean(name) for name in text.split(":")[::3]]
    return [name for name in names if name and "\ufffd" not in name][
        :_MAX_NAMES
    ]


def read_text(text: str, today: date) -> dict:
    """Tìm số tiền, ngày và tên cửa hàng trong chữ đọc từ ảnh."""
    lines = [line for line in map(_clean, text.splitlines()) if line]
    amount, sure = _find_total(lines)
    return {
        "amount": amount,
        "date": _find_date(lines, today),
        "note": _find_name(lines),
        "source": "text",
        "sure": sure,
    }


def _find_total(lines: list[str]) -> tuple[float | None, bool]:
    """Số ở dòng tổng cộng; không có thì lấy số lớn nhất và báo chưa chắc."""
    best: tuple[int, float] | None = None
    largest = None
    for index, line in enumerate(lines):
        key = _key(line)
        if any(word in key for word in _NOT_TOTAL_WORDS):
            continue
        rank = next(
            (i for i, word in enumerate(_TOTAL_WORDS) if word in key), None
        )
        numbers = [_number(match[1]) for match in _NUMBER.finditer(line)]
        if rank is not None and not numbers and index + 1 < len(lines):
            # Số tiền đôi khi nằm ở dòng ngay bên dưới.
            numbers = [
                _number(match[1])
                for match in _NUMBER.finditer(lines[index + 1])
            ]
        numbers = [number for number in numbers if 0 < number < 1e7]
        if not numbers:
            continue
        if rank is not None and (best is None or rank < best[0]):
            best = (rank, numbers[-1])
        elif _read_day(line) is None:
            largest = max(largest or 0, *numbers)
    return (best[1], True) if best else (largest, False)


def _read_day(line: str) -> tuple[int, int, int] | None:
    """Đọc năm, tháng, ngày theo các cách viết hay gặp."""
    match = re.search(
        r"(?<!\d)(\d{4}|1\d{2})\s?[-/.年]\s?(\d{1,2})\s?[-/.月]\s?(\d{1,2})"
        r"(?!\d)",
        line,
    )
    if match:
        return tuple(int(part) for part in match.groups())
    match = re.search(r"(?<!\d)(\d{1,2})[-/](\d{1,2})[-/](20\d{2})", line)
    if match:
        day, month, year = (int(part) for part in match.groups())
        return year, month, day
    return None


def _find_date(lines: list[str], today: date) -> str | None:
    """Ngày hợp lệ đầu tiên trên hóa đơn."""
    for line in lines:
        parts = _read_day(line)
        value = _make_date(*parts, today) if parts else None
        if value:
            return value.isoformat()
    return None


def _find_name(lines: list[str]) -> str:
    """Tên cửa hàng: dòng chữ đầu tiên không phải tiêu đề hay số."""
    for line in lines[:6]:
        letters = [character for character in line if character.isalpha()]
        if (
            len(letters) >= 3
            and not re.search(r"\d{2,}", line)
            and not any(word in _key(line) for word in _NOT_NAME_WORDS)
        ):
            return line[:40]
    return ""
