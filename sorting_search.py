import random
import time
from collections.abc import Callable


Transaction = dict[str, int | float | str]


def sort_transactions(
    transactions: list[Transaction],
    key: str,
    reverse: bool = False,
) -> list[Transaction]:
    """Sắp xếp ổn định theo ngày hoặc số tiền trong O(n log n)."""
    if key not in {"date", "amount"}:
        raise ValueError("key chỉ nhận 'date' hoặc 'amount'.")

    def merge_sort(items: list[Transaction]) -> list[Transaction]:
        """Chia đôi và trộn ổn định các phần tử theo khóa đã chọn."""
        if len(items) <= 1:
            return items.copy()

        # Chia danh sách thành hai nửa cho đến khi mỗi nửa có tối đa
        # một phần tử.
        middle = len(items) // 2
        left = merge_sort(items[:middle])
        right = merge_sort(items[middle:])

        # Trộn hai nửa đã sắp xếp, luôn ưu tiên nửa trái khi khóa bằng nhau.
        merged: list[Transaction] = []
        left_index = 0
        right_index = 0
        while left_index < len(left) and right_index < len(right):
            left_value = left[left_index][key]
            right_value = right[right_index][key]
            if (
                left_value >= right_value
                if reverse
                else left_value <= right_value
            ):
                merged.append(left[left_index])
                left_index += 1
            else:
                merged.append(right[right_index])
                right_index += 1

        # Thêm các phần tử còn lại theo thứ tự ban đầu của từng nửa.
        merged.extend(left[left_index:])
        merged.extend(right[right_index:])
        return merged

    return merge_sort(transactions.copy())


def binary_search_by_date(
    sorted_list: list[Transaction],
    target_date: str,
) -> int:
    """Tìm vị trí đầu tiên của ngày trong O(log n)."""
    lo = 0
    hi = len(sorted_list)
    # Thu hẹp đoạn tìm kiếm đến cận dưới của ngày cần tìm.
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_list[mid]["date"] < target_date:
            lo = mid + 1
        else:
            hi = mid

    # Xác nhận cận dưới nằm trong danh sách và có đúng ngày cần tìm.
    if lo < len(sorted_list) and sorted_list[lo]["date"] == target_date:
        return lo
    return -1


def binary_search_by_amount(
    sorted_list: list[Transaction],
    target_amount: float,
) -> int:
    """Tìm vị trí đầu tiên của số tiền trong O(log n)."""
    lo = 0
    hi = len(sorted_list)
    # Thu hẹp đoạn tìm kiếm đến cận dưới của số tiền cần tìm.
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_list[mid]["amount"] < target_amount:
            lo = mid + 1
        else:
            hi = mid

    # Xác nhận cận dưới nằm trong danh sách và có đúng số tiền cần tìm.
    if lo < len(sorted_list) and sorted_list[lo]["amount"] == target_amount:
        return lo
    return -1


def _first_position(
    sorted_list: list[Transaction],
    target_date: str,
    after: bool,
) -> tuple[int, int]:
    """Vị trí đầu tiên có ngày >= hoặc > target_date, và số lần so sánh."""
    lo = 0
    hi = len(sorted_list)
    steps = 0
    while lo < hi:
        mid = (lo + hi) // 2
        steps += 1
        day = sorted_list[mid]["date"]
        # Mỗi lần so sánh bỏ được một nửa số giao dịch còn lại.
        if day < target_date or (after and day == target_date):
            lo = mid + 1
        else:
            hi = mid
    return lo, steps


def slice_by_date(
    sorted_list: list[Transaction],
    start_date: str | None,
    end_date: str | None,
) -> tuple[list[Transaction], int]:
    """Lấy khoảng ngày bằng hai lần tìm nhị phân, kèm số lần so sánh.

    Danh sách phải xếp ngày tăng dần; None là không giới hạn đầu đó.
    """
    start, end, steps = 0, len(sorted_list), 0
    if start_date is not None:
        start, count = _first_position(sorted_list, start_date, False)
        steps += count
    if end_date is not None:
        end, count = _first_position(sorted_list, end_date, True)
        steps += count
    return sorted_list[start:end], steps


def linear_search(
    transactions: list[Transaction],
    predicate: Callable[[Transaction], bool],
) -> list[Transaction]:
    """Trả các giao dịch thỏa điều kiện bằng cách tìm tuyến tính O(n)."""
    matches: list[Transaction] = []
    for transaction in transactions:
        if predicate(transaction):
            matches.append(transaction)
    return matches


def benchmark(
    n_values: tuple[int, ...] = (1000, 10000, 100000),
) -> dict[int, dict[str, float]]:
    """Đo thời gian sắp xếp, tìm tuyến tính và nhị phân."""
    if not n_values:
        raise ValueError("n_values không được rỗng.")
    if any(
        isinstance(size, bool) or not isinstance(size, int) or size <= 0
        for size in n_values
    ):
        raise ValueError("Mọi kích thước phải là số nguyên dương.")

    generator = random.Random(2024)
    target_date = "2026-06-15"
    results: dict[int, dict[str, float]] = {}

    for size in n_values:
        transactions: list[Transaction] = []
        for transaction_id in range(size):
            month = generator.randint(1, 12)
            day = generator.randint(1, 28)
            amount = generator.randint(1, 10000) / 100
            transactions.append(
                {
                    "id": transaction_id,
                    "date": f"2026-{month:02d}-{day:02d}",
                    "amount": amount,
                }
            )

        start = time.perf_counter()
        sorted_transactions = sort_transactions(transactions, "date")
        sort_seconds = time.perf_counter() - start

        start = time.perf_counter()
        linear_search(
            transactions,
            lambda transaction: transaction["date"] == target_date,
        )
        linear_seconds = time.perf_counter() - start

        start = time.perf_counter()
        binary_search_by_date(sorted_transactions, target_date)
        binary_seconds = time.perf_counter() - start

        results[size] = {
            "sort": float(sort_seconds),
            "linear": float(linear_seconds),
            "binary": float(binary_seconds),
        }

    print("n\tsort\tlinear\tbinary")
    for size, timings in results.items():
        print(
            f"{size}\t{timings['sort']:.6f}\t"
            f"{timings['linear']:.6f}\t{timings['binary']:.6f}"
        )
    return results


def benchmark_keyword(
    n_values: tuple[int, ...] = (1000, 10000, 100000),
) -> dict[int, dict[str, float]]:
    """Đo tìm từ khóa bằng inverted index và bằng tìm tuyến tính."""
    # Nhập tại đây để tránh vòng: search_index đã nhập sorting_search.
    from search_index import build_index, search_keyword

    if not n_values:
        raise ValueError("n_values không được rỗng.")
    if any(
        isinstance(size, bool) or not isinstance(size, int) or size <= 0
        for size in n_values
    ):
        raise ValueError("Mọi kích thước phải là số nguyên dương.")

    generator = random.Random(2024)
    words = ("cơm", "trưa", "xe", "buýt", "sách", "áo", "phim", "siêu", "thị")
    keyword = "咖啡"
    results: dict[int, dict[str, float]] = {}
    for size in n_values:
        # Khoảng 10 ghi chú chứa từ khóa, dù n lớn đến đâu.
        step = max(size // 10, 1)
        transactions: list[Transaction] = [
            {
                "id": number,
                "note": " ".join(generator.choices(words, k=4))
                + (f" {keyword}" if number % step == 0 else ""),
            }
            for number in range(size)
        ]

        start = time.perf_counter()
        index = build_index(transactions)
        build_seconds = time.perf_counter() - start

        start = time.perf_counter()
        found = search_keyword(index, keyword)
        index_seconds = time.perf_counter() - start

        start = time.perf_counter()
        matches = linear_search(
            transactions,
            lambda transaction: keyword in transaction["note"].lower(),
        )
        linear_seconds = time.perf_counter() - start

        if found != {transaction["id"] for transaction in matches}:
            raise RuntimeError("Hai cách tìm cho kết quả khác nhau.")
        results[size] = {
            "build": float(build_seconds),
            "index": float(index_seconds),
            "linear": float(linear_seconds),
        }

    print("n\tbuild\tindex\tlinear")
    for size, timings in results.items():
        print(
            f"{size}\t{timings['build']:.6f}\t"
            f"{timings['index']:.6f}\t{timings['linear']:.6f}"
        )
    return results
