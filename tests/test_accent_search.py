import unicodedata
from pathlib import Path

import pytest

from ai_assistant import ask
from database import get_connection, init_db
from i18n import t
from search_index import SearchCache, build_index, remove_from_index
from seed_data import seed


_NOTES = {
    1: "Cà phê với bạn",
    2: "ca phe sang",
    3: "Tiền điện tháng này",
    4: "咖啡 coffee",
    5: "Cá kho",
}


def _transaction(transaction_id: int, note: str) -> dict[str, object]:
    """Tạo giao dịch mẫu."""
    return {
        "id": transaction_id,
        "category_id": 1,
        "amount": 10.0,
        "note": note,
        "date": "2026-01-01",
    }


def _search(query: str) -> set[int]:
    """Tìm trong các ghi chú mẫu và trả tập mã."""
    cache = SearchCache(
        [_transaction(number, note) for number, note in _NOTES.items()]
    )
    return {item["id"] for item in cache.search(query)}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("ca phe", {1, 2}),
        ("CA PHE", {1, 2}),
        ("cà phê", {1}),
        ("cà phe", {1}),
        ("ca", {1, 2, 5}),
        ("cá", {5}),
        ("tien dien", {3}),
        ("điện", {3}),
        ("咖啡", {4}),
        ("coffee", {4}),
        ("tra sua", set()),
    ],
)
def test_search_with_and_without_accents(
    query: str,
    expected: set[int],
) -> None:
    """Xác nhận gõ không dấu tìm rộng, gõ có dấu tìm chính xác."""
    assert _search(query) == expected
    assert _search(unicodedata.normalize("NFD", query)) == expected


def test_removing_transaction_clears_unaccented_keys() -> None:
    """Xác nhận xóa giao dịch thì khóa không dấu cũng bị gỡ."""
    transaction = _transaction(1, "Tiền điện")
    index = build_index([transaction])
    assert {"tiền", "tien", "điện", "dien"} == set(index)
    remove_from_index(index, transaction)
    assert index == {}


@pytest.mark.parametrize(
    ("plain", "accented"),
    [
        ("thang nay toi CHI NHIEU NHAT cho gi", "chi nhiều nhất"),
        ("ngan sach con lai", "ngân sách"),
        ("so voi thang truoc", "tháng trước"),
    ],
)
def test_assistant_understands_questions_without_accents(
    tmp_path: Path,
    plain: str,
    accented: str,
) -> None:
    """Xác nhận trợ lý hiểu câu hỏi gõ không dấu."""
    conn = get_connection(str(tmp_path / "ask.db"))
    init_db(conn)
    try:
        user_id = seed(conn)
        answer = ask(conn, user_id, plain)
        assert answer == ask(conn, user_id, accented)
        assert answer != t("answer.unknown")
    finally:
        conn.close()
