import ast
import random
import unicodedata
from collections.abc import ItemsView, Iterator, KeysView, ValuesView
from datetime import date, timedelta
from pathlib import Path

import pytest

from search_index import (
    SearchCache,
    add_to_index,
    add_to_tables,
    build_hash_tables,
    build_index,
    get_by_category,
    get_by_id,
    normalize,
    remove_from_index,
    remove_from_tables,
    search_keyword,
    search_transactions,
)


class _NoScanDict(dict[int, object]):
    """Dict proxy chặn các thao tác duyệt toàn bộ phần tử."""

    def __iter__(self) -> Iterator[int]:
        """Chặn duyệt trực tiếp các khóa."""
        raise AssertionError("quét toàn bộ id_table")

    def keys(self) -> KeysView[int]:
        """Chặn lấy toàn bộ khóa."""
        raise AssertionError("quét toàn bộ id_table")

    def values(self) -> ValuesView[object]:
        """Chặn lấy toàn bộ giá trị."""
        raise AssertionError("quét toàn bộ id_table")

    def items(self) -> ItemsView[int, object]:
        """Chặn lấy toàn bộ cặp khóa-giá trị."""
        raise AssertionError("quét toàn bộ id_table")


def _make_transaction(
    transaction_id: int,
    category_id: int,
    note: str | None,
    date: str = "2026-01-01",
    amount: float = 10.0,
) -> dict[str, int | float | str | None]:
    """Tạo giao dịch mẫu có đủ các trường cần lập chỉ mục."""
    return {
        "id": transaction_id,
        "category_id": category_id,
        "amount": amount,
        "note": note,
        "date": date,
    }


def test_normalize_vietnamese_words() -> None:
    """Xác nhận chuẩn hóa ghi chú tiếng Việt và loại bỏ dấu câu."""
    assert normalize("Cà phê, với bạn!") == ["cà", "phê", "với", "bạn"]


def test_normalize_produces_same_result_for_nfc_and_nfd() -> None:
    """Xác nhận NFC và NFD cho cùng kết quả chuẩn hóa."""
    text = "cà phê"
    decomposed = unicodedata.normalize("NFD", text)

    assert normalize(text) == normalize(decomposed) == ["cà", "phê"]


def test_normalize_chinese_characters_and_bigrams() -> None:
    """Xác nhận chuẩn hóa tiếng Trung gồm ký tự đơn và bigram."""
    assert set(normalize("咖啡")) == {"咖", "啡", "咖啡"}
    assert set(normalize("喝咖啡")) == {
        "喝",
        "咖",
        "啡",
        "喝咖",
        "咖啡",
    }


def test_normalize_mixed_latin_and_chinese_text() -> None:
    """Xác nhận chuẩn hóa văn bản trộn tiếng Việt, Trung và Anh."""
    assert set(normalize("Mua 咖啡 coffee")) == {
        "mua",
        "咖",
        "啡",
        "咖啡",
        "coffee",
    }


@pytest.mark.parametrize("text", [None, "", "   ", "!!!"])
def test_normalize_empty_or_punctuation_text(
    text: str | None,
) -> None:
    """Xác nhận văn bản rỗng hoặc chỉ có dấu câu không tạo khóa."""
    assert normalize(text) == []


def test_normalize_deduplicates_keys() -> None:
    """Xác nhận mỗi khóa chỉ xuất hiện một lần."""
    assert normalize("Cà cà, cà!") == ["cà"]


def test_build_index_matches_specification_examples() -> None:
    """Xác nhận index cho ví dụ tiếng Việt trong đặc tả."""
    transactions = [
        _make_transaction(1, 1, "Cà phê với bạn"),
        _make_transaction(2, 1, "Mua cà phê sáng"),
        _make_transaction(3, 2, "Tiền trà sữa"),
    ]
    index = build_index(transactions)

    assert search_keyword(index, "cà phê") == {1, 2}
    assert search_keyword(index, "sáng") == {2}
    assert search_keyword(index, "trà sữa") == {3}


def test_search_keyword_uses_and_and_handles_empty_or_missing_keys() -> None:
    """Xác nhận nhiều khóa dùng giao và khóa thiếu trả về tập rỗng."""
    transactions = [
        _make_transaction(1, 1, "Cà phê với bạn"),
        _make_transaction(2, 1, "Mua cà phê sáng"),
    ]
    index = build_index(transactions)

    assert search_keyword(index, "cà bạn") == {1}
    assert search_keyword(index, "không có") == set()
    assert search_keyword(index, "") == set()


def test_search_keyword_is_case_insensitive() -> None:
    """Xác nhận tìm kiếm không phân biệt chữ hoa và chữ thường."""
    index = build_index(
        [
            _make_transaction(1, 1, "Cà phê với bạn"),
            _make_transaction(2, 1, "Mua cà phê sáng"),
        ]
    )

    assert search_keyword(index, "CÀ PHÊ") == {1, 2}


def test_chinese_keyword_search_uses_contiguous_bigrams() -> None:
    """Xác nhận bigram Trung chỉ khớp các ký tự liền kề."""
    index = build_index(
        [
            _make_transaction(1, 1, "喝咖啡"),
            _make_transaction(2, 1, "咖啡豆"),
            _make_transaction(3, 1, "茶"),
        ]
    )

    assert search_keyword(index, "咖啡") == {1, 2}
    assert search_keyword(index, "咖") == {1, 2}
    assert search_keyword(index, "啡豆") == {2}
    assert search_keyword(index, "咖豆") == set()


def test_english_keyword_search_is_case_insensitive() -> None:
    """Xác nhận tìm từ tiếng Anh không phân biệt chữ hoa thường."""
    index = build_index([_make_transaction(1, 1, "Coffee with friend")])

    assert search_keyword(index, "coffee") == {1}
    assert search_keyword(index, "COFFEE") == {1}


def test_add_to_index_updates_immediately_and_accepts_none_note() -> None:
    """Xác nhận thêm index ngay lập tức và bỏ qua ghi chú None."""
    index: dict[str, set[int]] = {}
    transaction = _make_transaction(1, 1, "Cà phê sáng")

    add_to_index(index, transaction)
    assert search_keyword(index, "cà phê") == {1}

    add_to_index(index, _make_transaction(2, 1, None))
    assert search_keyword(index, "cà phê") == {1}


def test_remove_from_index_removes_empty_keys_and_preserves_other_items(
) -> None:
    """Xác nhận xóa index bỏ khóa mồ côi và giữ giao dịch còn lại."""
    first = _make_transaction(1, 1, "alpha shared")
    second = _make_transaction(2, 1, "shared beta")
    index = build_index([first, second])

    remove_from_index(index, first)

    assert search_keyword(index, "alpha") == set()
    assert search_keyword(index, "shared") == {2}
    assert search_keyword(index, "beta") == {2}
    assert "alpha" not in index
    remove_from_index(index, _make_transaction(3, 1, "absent"))
    assert search_keyword(index, "shared") == {2}


def test_editing_note_removes_old_keys_and_adds_new_keys() -> None:
    """Xác nhận thay ghi chú bằng cách xóa index cũ rồi thêm index mới."""
    old_transaction = _make_transaction(1, 1, "old note")
    new_transaction = _make_transaction(1, 1, "new note")
    index = build_index([old_transaction])

    remove_from_index(index, old_transaction)
    add_to_index(index, new_transaction)

    assert search_keyword(index, "old") == set()
    assert search_keyword(index, "new") == {1}


def test_search_keyword_returns_a_copy_of_matching_ids() -> None:
    """Xác nhận sửa tập kết quả không làm thay đổi index."""
    index = build_index([_make_transaction(1, 1, "cà phê")])

    result = search_keyword(index, "cà phê")
    result.clear()

    assert search_keyword(index, "cà phê") == {1}


def test_hash_tables_build_and_retrieve_transactions() -> None:
    """Xác nhận tạo bảng băm và tra cứu theo mã hoặc danh mục."""
    first = _make_transaction(1, 10, "Food")
    second = _make_transaction(2, 10, "Snack")
    third = _make_transaction(3, 20, "Bus")
    category_table, id_table = build_hash_tables([first, second, third])

    assert category_table == {10: [1, 2], 20: [3]}
    assert get_by_id(id_table, 1) == first
    assert get_by_id(id_table, 999) is None
    assert get_by_category(category_table, id_table, 10) == [first, second]
    assert get_by_category(category_table, id_table, 999) == []


def test_add_and_remove_from_hash_tables() -> None:
    """Xác nhận thêm và xóa giao dịch khỏi hai bảng băm."""
    category_table: dict[int, list[int]] = {}
    id_table: dict[int, dict] = {}
    transaction = _make_transaction(1, 10, "Coffee")

    add_to_tables(category_table, id_table, transaction)
    assert get_by_id(id_table, 1) == transaction
    assert get_by_category(category_table, id_table, 10) == [transaction]

    assert remove_from_tables(category_table, id_table, 1)
    assert get_by_id(id_table, 1) is None
    assert get_by_category(category_table, id_table, 10) == []
    assert not remove_from_tables(category_table, id_table, 999)


def test_search_transactions_combines_filters_and_sorts_by_date() -> None:
    """Xác nhận kết hợp từ khóa, danh mục, khoảng ngày và thứ tự ngày."""
    transactions = [
        _make_transaction(1, 10, "Cà phê sáng", "2026-01-05"),
        _make_transaction(2, 10, "Cà phê", "2026-01-15"),
        _make_transaction(3, 20, "Cà phê", "2026-01-20"),
        _make_transaction(4, 10, "Cà phê", "2026-01-31"),
        _make_transaction(5, 10, "Mua sữa", "2026-01-16"),
        _make_transaction(6, 10, "Cà phê", "2026-02-01"),
    ]
    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)

    filtered = search_transactions(
        index,
        category_table,
        id_table,
        query="cà phê",
        category_id=10,
        start_date="2026-01-05",
        end_date="2026-01-31",
    )
    category_only = search_transactions(
        index,
        category_table,
        id_table,
        category_id=10,
    )

    assert [transaction["id"] for transaction in filtered] == [4, 2, 1]
    assert [
        transaction["id"] for transaction in category_only
    ] == [6, 4, 5, 2, 1]


def test_search_keyword_matches_brute_force_for_random_notes() -> None:
    """Đối chiếu tìm kiếm index với duyệt tuần tự trên 500 ghi chú."""
    generator = random.Random(2468)
    words = (
        "cà",
        "phê",
        "với",
        "bạn",
        "mua",
        "sáng",
        "trà",
        "sữa",
        "coffee",
        "tea",
        "food",
        "bus",
    )
    transactions = []
    for transaction_id in range(500):
        note = " ".join(
            generator.choices(words, k=generator.randint(1, 6))
        )
        transactions.append(_make_transaction(transaction_id, 1, note))
    index = build_index(transactions)

    for _ in range(25):
        query_words = generator.sample(words, k=generator.randint(1, 2))
        query = " ".join(query_words)
        required_keys = set(normalize(query))
        expected = {
            transaction["id"]
            for transaction in transactions
            if required_keys <= set(normalize(transaction["note"]))
        }

        assert search_keyword(index, query) == expected


def test_search_index_module_avoids_sqlite_and_builtin_sort_calls() -> None:
    """Xác nhận module không import SQLite hoặc gọi hàm sắp xếp dựng sẵn."""
    module_path = Path(__file__).resolve().parents[1] / "search_index.py"
    syntax_tree = ast.parse(module_path.read_text(encoding="utf-8"))

    for node in ast.walk(syntax_tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id != "sorted"
            if isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"sort", "sorted"}
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".", maxsplit=1)[0] != "sqlite3"
        elif isinstance(node, ast.ImportFrom):
            module_name = (node.module or "").split(".", maxsplit=1)[0]
            assert module_name != "sqlite3"


@pytest.mark.parametrize("query", [None, "", "   ", "!!!"])
def test_search_transactions_ignores_empty_queries(
    query: str | None,
) -> None:
    """Xác nhận query rỗng chỉ áp dụng bộ lọc danh mục."""
    transactions = [
        _make_transaction(1, 10, "Cà phê sáng", "2026-01-05"),
        _make_transaction(2, 10, "Cà phê", "2026-01-15"),
        _make_transaction(3, 20, "Cà phê", "2026-01-20"),
        _make_transaction(4, 10, "Cà phê", "2026-01-31"),
        _make_transaction(5, 10, "Mua sữa", "2026-01-16"),
        _make_transaction(6, 10, "Cà phê", "2026-02-01"),
    ]
    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)

    results = search_transactions(
        index,
        category_table,
        id_table,
        query=query,
        category_id=10,
    )

    assert [transaction["id"] for transaction in results] == [6, 4, 5, 2, 1]


def test_search_transactions_returns_empty_for_missing_query_or_category(
) -> None:
    """Xác nhận query không khớp và danh mục vắng đều cho kết quả rỗng."""
    transactions = [_make_transaction(1, 10, "Cà phê", "2026-01-15")]
    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)

    assert search_transactions(
        index,
        category_table,
        id_table,
        query="không tồn tại",
    ) == []
    assert search_transactions(
        index,
        category_table,
        id_table,
        category_id=999,
    ) == []


def test_add_to_tables_does_not_duplicate_transaction_ids() -> None:
    """Xác nhận thêm lặp một giao dịch không lặp mã trong danh mục."""
    category_table: dict[int, list[int]] = {}
    id_table: dict[int, dict] = {}
    transaction = _make_transaction(1, 10, "Coffee")

    add_to_tables(category_table, id_table, transaction)
    add_to_tables(category_table, id_table, transaction)

    assert category_table[10].count(1) == 1


def test_search_index_module_imports_sort_transactions() -> None:
    """Xác nhận module dùng sort_transactions để sắp xếp kết quả."""
    module_path = Path(__file__).resolve().parents[1] / "search_index.py"
    syntax_tree = ast.parse(module_path.read_text(encoding="utf-8"))
    imports_sort_function = False

    for node in ast.walk(syntax_tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "sorting_search"
        ):
            imports_sort_function = imports_sort_function or any(
                alias.name == "sort_transactions" for alias in node.names
            )
        elif isinstance(node, ast.Import):
            imports_sort_function = imports_sort_function or any(
                alias.name == "sorting_search" for alias in node.names
            )

    assert imports_sort_function


def test_search_cache_builds_from_transactions() -> None:
    """Xác nhận cache khởi tạo index từ danh sách giao dịch."""
    transactions = [
        _make_transaction(1, 10, "Cà phê sáng"),
        _make_transaction(2, 20, "Mua cà phê"),
        _make_transaction(3, 10, "Trà sữa"),
    ]
    cache = SearchCache(transactions)

    assert {transaction["id"] for transaction in cache.search("cà phê")} == {
        1,
        2,
    }


def test_search_cache_add_and_remove_updates_search_results() -> None:
    """Xác nhận thêm và xóa cập nhật kết quả tìm kiếm ngay."""
    cache = SearchCache()
    transaction = _make_transaction(1, 10, "Cà phê sáng")

    cache.add(transaction)
    assert {item["id"] for item in cache.search("cà phê")} == {1}
    assert cache.remove(1)
    assert cache.search("cà phê") == []
    assert not cache.remove(999)


def test_search_cache_replace_updates_note_index() -> None:
    """Xác nhận thay ghi chú gỡ khóa cũ và thêm khóa mới."""
    cache = SearchCache([_make_transaction(1, 10, "ghi chú cũ")])

    cache.replace(_make_transaction(1, 10, "ghi chú mới"))

    assert cache.search("cũ") == []
    assert {item["id"] for item in cache.search("mới")} == {1}


def test_search_cache_replace_moves_transaction_between_categories() -> None:
    """Xác nhận thay danh mục chuyển giao dịch sang bảng danh mục mới."""
    cache = SearchCache([_make_transaction(1, 10, "Cà phê")])

    cache.replace(_make_transaction(1, 20, "Cà phê"))

    assert cache.get_by_category(10) == []
    assert [item["id"] for item in cache.get_by_category(20)] == [1]


def test_search_cache_matches_search_transactions() -> None:
    """Xác nhận cache cho cùng kết quả với hàm tìm kiếm độc lập."""
    transactions = [
        _make_transaction(1, 10, "Cà phê sáng", "2026-01-05"),
        _make_transaction(2, 10, "Cà phê", "2026-01-15"),
        _make_transaction(3, 20, "Cà phê", "2026-01-20"),
        _make_transaction(4, 10, "Mua sữa", "2026-01-16"),
    ]
    cache = SearchCache(transactions)
    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)

    expected = search_transactions(
        index,
        category_table,
        id_table,
        query="cà phê",
        category_id=10,
        start_date="2026-01-01",
        end_date="2026-01-31",
    )
    actual = cache.search(
        query="cà phê",
        category_id=10,
        start_date="2026-01-01",
        end_date="2026-01-31",
    )

    assert actual == expected


def test_search_cache_add_accepts_none_note() -> None:
    """Xác nhận add bỏ qua ghi chú None nhưng vẫn lưu giao dịch."""
    cache = SearchCache()
    transaction = _make_transaction(1, 10, None)

    cache.add(transaction)

    assert [item["id"] for item in cache.search()] == [1]
    assert cache.search("không có") == []


def test_search_cache_remove_uses_stored_record_after_input_mutation() -> None:
    """Xác nhận remove gỡ theo bản ghi đang lưu sau khi dict đầu vào đổi."""
    transaction = _make_transaction(1, 10, "ghi chú cũ")
    cache = SearchCache([transaction])

    transaction["note"] = "ghi chú mới"
    assert cache.remove(transaction["id"])
    assert cache.search("cũ") == []
    assert cache.search("mới") == []


def test_search_cache_replace_uses_mutated_original_dict() -> None:
    """Xác nhận replace xử lý cả dict đã bị đổi nội dung tại chỗ."""
    transaction = _make_transaction(1, 10, "ghi chú cũ")
    cache = SearchCache([transaction])

    transaction["note"] = "ghi chú mới"
    cache.replace(transaction)

    assert cache.search("cũ") == []
    assert [item["id"] for item in cache.search("mới")] == [1]


def test_search_cache_replace_with_missing_id_behaves_as_add() -> None:
    """Xác nhận replace giao dịch mới hoạt động như add."""
    cache = SearchCache()
    transaction = _make_transaction(1, 10, "giao dịch mới")

    cache.replace(transaction)

    assert [item["id"] for item in cache.search("mới")] == [1]
    assert cache.get_by_id(1)["id"] == 1


def test_search_cache_returns_copies_of_stored_results() -> None:
    """Xác nhận sửa bản sao trả về không làm đổi dữ liệu cache."""
    cache = SearchCache([_make_transaction(1, 10, "cà phê")])

    search_result = cache.search()[0]
    search_result["note"] = "bị sửa"
    id_result = cache.get_by_id(1)
    id_result["note"] = "cũng bị sửa"

    assert cache.get_by_id(1)["note"] == "cà phê"
    assert [item["id"] for item in cache.search("cà phê")] == [1]


def test_search_cache_replace_updates_date_amount_and_date_filter() -> None:
    """Xác nhận replace đổi ngày, số tiền và phạm vi ngày tìm kiếm."""
    cache = SearchCache(
        [_make_transaction(1, 10, "Cà phê", "2026-01-10", 10.0)]
    )

    cache.replace(
        _make_transaction(1, 10, "Cà phê", "2026-02-20", 25.0)
    )

    stored = cache.get_by_id(1)
    assert stored["date"] == "2026-02-20"
    assert stored["amount"] == 25.0
    assert [item["id"] for item in cache.search(
        start_date="2026-02-01",
        end_date="2026-02-28",
    )] == [1]
    assert cache.search(
        start_date="2026-01-01",
        end_date="2026-01-31",
    ) == []


def test_search_transactions_does_not_scan_all_transactions_when_filtered(
) -> None:
    """Xác nhận bộ lọc dùng index và bảng danh mục thay vì quét id_table."""
    transactions = []
    start_date = date(2026, 1, 1)
    for transaction_id in range(200):
        note = "cà phê" if transaction_id % 10 == 0 else "ghi chú thường"
        transaction_date = start_date + timedelta(days=transaction_id % 28)
        transactions.append(
            _make_transaction(
                transaction_id,
                transaction_id % 4,
                note,
                transaction_date.isoformat(),
            )
        )

    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)
    no_scan = _NoScanDict(id_table)
    filters = (
        {"query": "cà phê"},
        {"category_id": 2},
        {
            "query": "cà phê",
            "category_id": 0,
            "start_date": "2026-01-05",
            "end_date": "2026-01-20",
        },
    )

    for filter_values in filters:
        expected = search_transactions(
            index,
            category_table,
            id_table,
            **filter_values,
        )
        actual = search_transactions(
            index,
            category_table,
            no_scan,
            **filter_values,
        )

        assert [transaction["id"] for transaction in actual] == [
            transaction["id"] for transaction in expected
        ]


def test_search_transactions_without_filters_returns_everything() -> None:
    (
        """Xác nhận không có bộ lọc thì trả toàn bộ giao dịch theo ngày """
        """giảm dần."""
    )
    transactions = [
        _make_transaction(1, 10, "note", "2026-01-03"),
        _make_transaction(2, 20, "note", "2026-01-01"),
        _make_transaction(3, 10, "note", "2026-01-02"),
        _make_transaction(4, 20, "note", "2026-01-03"),
    ]
    index = build_index(transactions)
    category_table, id_table = build_hash_tables(transactions)

    results = search_transactions(index, category_table, id_table)
    expected = sorted(
        transactions,
        key=lambda transaction: transaction["date"],
        reverse=True,
    )

    assert [transaction["id"] for transaction in results] == [
        transaction["id"] for transaction in expected
    ]
