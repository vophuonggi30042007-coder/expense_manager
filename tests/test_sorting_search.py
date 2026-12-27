import ast
import random
from pathlib import Path

import pytest

from sorting_search import (
    benchmark,
    binary_search_by_amount,
    binary_search_by_date,
    linear_search,
    slice_by_date,
    sort_transactions,
)


def _make_transactions(
    count: int,
    seed: int = 1729,
) -> list[dict[str, int | float | str]]:
    """Sinh giao dịch có ngày và số tiền trùng lặp bằng seed cố định."""
    generator = random.Random(seed)
    amounts = (0, 10, 10, 25, 25, 50.5)
    transactions = []
    for transaction_id in range(count):
        month = generator.randint(1, 3)
        day = generator.randint(1, 28)
        transactions.append(
            {
                "id": transaction_id,
                "date": f"2026-{month:02d}-{day:02d}",
                "amount": generator.choice(amounts),
            }
        )
    return transactions


def test_sort_by_amount_matches_sorted_on_random_transactions() -> None:
    """Xác nhận sắp xếp theo số tiền khớp với kết quả chuẩn."""
    transactions = _make_transactions(1000)
    expected = sorted(
        transactions,
        key=lambda transaction: transaction["amount"],
    )

    assert sort_transactions(transactions, "amount") == expected


def test_sort_by_date_matches_sorted_on_random_transactions() -> None:
    """Xác nhận sắp xếp theo ngày khớp với kết quả chuẩn."""
    transactions = _make_transactions(1000)
    expected = sorted(
        transactions,
        key=lambda transaction: transaction["date"],
    )

    assert sort_transactions(transactions, "date") == expected


def test_reverse_sort_matches_sorted_and_preserves_equal_item_order() -> None:
    """Xác nhận sắp xếp ngược khớp sorted và ổn định với giá trị trùng."""
    transactions = _make_transactions(1000)

    for key in ("amount", "date"):
        expected = sorted(
            transactions,
            key=lambda transaction: transaction[key],
            reverse=True,
        )
        actual = sort_transactions(transactions, key, reverse=True)
        assert [transaction["id"] for transaction in actual] == [
            transaction["id"] for transaction in expected
        ]


def test_sort_empty_and_single_item_returns_new_lists() -> None:
    """Xác nhận danh sách rỗng và một phần tử được sao chép."""
    empty: list[dict[str, int | float | str]] = []
    single = [{"id": 1, "date": "2026-01-01", "amount": 10}]

    empty_result = sort_transactions(empty, "amount")
    single_result = sort_transactions(single, "amount")

    assert empty_result == []
    assert empty_result is not empty
    assert single_result == single
    assert single_result is not single


def test_sort_is_stable_for_equal_amounts_in_both_directions() -> None:
    """Xác nhận phần tử trùng số tiền giữ thứ tự ban đầu."""
    transactions = [
        {"id": 10, "date": "2026-01-01", "amount": 2},
        {"id": 11, "date": "2026-01-02", "amount": 1},
        {"id": 12, "date": "2026-01-03", "amount": 2},
        {"id": 13, "date": "2026-01-04", "amount": 1},
        {"id": 14, "date": "2026-01-05", "amount": 2},
    ]

    ascending = sort_transactions(transactions, "amount")
    descending = sort_transactions(transactions, "amount", reverse=True)

    assert [transaction["id"] for transaction in ascending] == [
        11,
        13,
        10,
        12,
        14,
    ]
    assert [transaction["id"] for transaction in descending] == [
        10,
        12,
        14,
        11,
        13,
    ]


def test_sort_does_not_modify_input_and_returns_a_different_list() -> None:
    """Xác nhận sắp xếp không sửa danh sách đầu vào."""
    transactions = _make_transactions(100)
    original = transactions.copy()

    result = sort_transactions(transactions, "date")

    assert transactions == original
    assert result is not transactions


def test_sort_rejects_unknown_key() -> None:
    """Xác nhận khóa sắp xếp không hỗ trợ bị từ chối."""
    with pytest.raises(ValueError):
        sort_transactions(_make_transactions(5), "username")


def test_sort_handles_large_ordered_reversed_and_equal_inputs() -> None:
    """Xác nhận các đầu vào lớn không gây lỗi đệ quy."""
    ordered = [
        {"id": value, "date": "2026-01-01", "amount": value}
        for value in range(5000)
    ]
    reversed_transactions = list(reversed(ordered))
    equal_amounts = [
        {"id": value, "date": "2026-01-01", "amount": 1}
        for value in range(5000)
    ]

    assert sort_transactions(ordered, "amount") == ordered
    assert sort_transactions(reversed_transactions, "amount") == ordered
    assert sort_transactions(equal_amounts, "amount") == equal_amounts
    assert sort_transactions(
        equal_amounts,
        "amount",
        reverse=True,
    ) == equal_amounts


def test_binary_search_by_date_returns_first_duplicate() -> None:
    """Xác nhận tìm kiếm ngày trùng trả về vị trí đầu tiên."""
    transactions = [
        {"id": 1, "date": "2026-01-01", "amount": 1},
        {"id": 2, "date": "2026-01-03", "amount": 2},
        {"id": 3, "date": "2026-01-05", "amount": 3},
        {"id": 4, "date": "2026-01-05", "amount": 4},
    ]

    assert binary_search_by_date(transactions, "2026-01-05") == 2


def test_binary_search_by_date_returns_minus_one_for_missing_values() -> None:
    """Xác nhận tìm kiếm ngày thiếu và danh sách rỗng trả về -1."""
    transactions = [
        {"id": 1, "date": "2026-01-01", "amount": 1},
        {"id": 2, "date": "2026-01-03", "amount": 2},
        {"id": 3, "date": "2026-01-05", "amount": 3},
    ]

    assert binary_search_by_date(transactions, "2025-12-31") == -1
    assert binary_search_by_date(transactions, "2026-01-02") == -1
    assert binary_search_by_date(transactions, "2026-01-06") == -1
    assert binary_search_by_date([], "2026-01-01") == -1


def test_binary_search_by_amount_returns_first_duplicate() -> None:
    """Xác nhận tìm kiếm số tiền trùng trả về vị trí đầu tiên."""
    transactions = [
        {"id": 1, "date": "2026-01-01", "amount": 1},
        {"id": 2, "date": "2026-01-02", "amount": 3},
        {"id": 3, "date": "2026-01-03", "amount": 5},
        {"id": 4, "date": "2026-01-04", "amount": 5},
    ]

    assert binary_search_by_amount(transactions, 5) == 2


def test_binary_search_by_amount_returns_minus_one_for_missing_values(
) -> None:
    """Xác nhận tìm kiếm số tiền thiếu và danh sách rỗng trả về -1."""
    transactions = [
        {"id": 1, "date": "2026-01-01", "amount": 1},
        {"id": 2, "date": "2026-01-02", "amount": 3},
        {"id": 3, "date": "2026-01-03", "amount": 5},
    ]

    assert binary_search_by_amount(transactions, 0) == -1
    assert binary_search_by_amount(transactions, 2) == -1
    assert binary_search_by_amount(transactions, 6) == -1
    assert binary_search_by_amount([], 1) == -1


def test_binary_search_matches_linear_first_match_for_random_values() -> None:
    """Đối chiếu binary search với vòng lặp tìm phần tử đầu tiên."""
    transactions = _make_transactions(200, seed=8642)
    by_date = sorted(transactions, key=lambda transaction: transaction["date"])
    by_amount = sorted(
        transactions,
        key=lambda transaction: transaction["amount"],
    )

    for transaction in transactions:
        target_date = transaction["date"]
        expected_date_index = -1
        for index, candidate in enumerate(by_date):
            if candidate["date"] == target_date:
                expected_date_index = index
                break
        assert binary_search_by_date(
            by_date,
            target_date,
        ) == expected_date_index

        target_amount = transaction["amount"]
        expected_amount_index = -1
        for index, candidate in enumerate(by_amount):
            if candidate["amount"] == target_amount:
                expected_amount_index = index
                break
        assert binary_search_by_amount(by_amount, target_amount) == (
            expected_amount_index
        )


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2026-01-03", "2026-01-05"),
        ("2026-01-03", None),
        (None, "2026-01-05"),
        (None, None),
        ("2027-01-01", None),
        (None, "2025-01-01"),
        ("2026-01-05", "2026-01-05"),
    ],
)
def test_slice_by_date_matches_linear_filter(
    start: str | None,
    end: str | None,
) -> None:
    """Xác nhận cắt nhị phân giống lọc từng dòng, với ít lần so sánh hơn."""
    transactions = [
        {"id": index, "date": f"2026-01-{index // 40 + 1:02d}"}
        for index in range(400)
    ]
    rows, steps = slice_by_date(transactions, start, end)
    assert rows == [
        row
        for row in transactions
        if (start is None or row["date"] >= start)
        and (end is None or row["date"] <= end)
    ]
    assert steps <= 18
    assert slice_by_date([], start, end) == ([], 0)


def test_linear_search_preserves_order_and_returns_empty_for_no_matches(
) -> None:
    """Xác nhận tìm tuyến tính trả đúng phần tử theo thứ tự đầu vào."""
    transactions = _make_transactions(30)
    expected = [
        transaction
        for transaction in transactions
        if transaction["amount"] >= 25
    ]

    assert linear_search(
        transactions,
        lambda transaction: transaction["amount"] >= 25,
    ) == expected
    assert linear_search(transactions, lambda transaction: False) == []


def test_sorting_module_does_not_use_builtin_sort_or_search_imports() -> None:
    """Xác nhận module không gọi sorted, sort hoặc import bisect, heapq."""
    module_path = Path(__file__).resolve().parents[1] / "sorting_search.py"
    syntax_tree = ast.parse(module_path.read_text(encoding="utf-8"))

    for node in ast.walk(syntax_tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id != "sorted"
            if isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"sort", "sorted"}
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".", maxsplit=1)[0] not in {
                    "bisect",
                    "heapq",
                }
        elif isinstance(node, ast.ImportFrom):
            module_name = (node.module or "").split(".", maxsplit=1)[0]
            assert module_name not in {"bisect", "heapq"}


def test_benchmark_returns_timing_values_for_each_input_size() -> None:
    """Xác nhận benchmark trả các số đo hợp lệ cho từng kích thước."""
    results = benchmark(n_values=(100, 500))

    assert set(results) == {100, 500}
    for timings in results.values():
        assert set(timings) == {"sort", "linear", "binary"}
        assert all(
            isinstance(value, float) and value >= 0
            for value in timings.values()
        )


@pytest.mark.parametrize(
    "n_values",
    [
        (),
        (0,),
        (-1,),
        (1.5,),
    ],
)
def test_benchmark_rejects_empty_or_invalid_sizes(
    n_values: tuple[object, ...],
) -> None:
    """Xác nhận benchmark từ chối kích thước không hợp lệ."""
    with pytest.raises(ValueError):
        benchmark(n_values)
