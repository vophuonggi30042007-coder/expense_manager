import unicodedata
from typing import Any as _Any

from sorting_search import sort_transactions


_Transaction = dict[str, _Any]


def _is_han(character: str) -> bool:
    """Kiểm tra ký tự thuộc các khối chữ Hán được hỗ trợ."""
    code_point = ord(character)
    return 0x4E00 <= code_point <= 0x9FFF or 0x3400 <= code_point <= 0x4DBF


def normalize(text: str | None) -> list[str]:
    """Chuẩn hóa văn bản và tạo khóa Latin, ký tự Hán cùng bigram."""
    if not isinstance(text, str):
        return []

    normalized_text = unicodedata.normalize("NFC", text).lower()
    tokens: list[str] = []
    seen: set[str] = set()
    latin_word: list[str] = []
    previous_han: str | None = None

    def add_token(token: str) -> None:
        """Thêm khóa nếu chưa xuất hiện để giữ thứ tự ổn định."""
        if token and token not in seen:
            seen.add(token)
            tokens.append(token)

    for character in normalized_text:
        if _is_han(character):
            if latin_word:
                add_token("".join(latin_word))
                latin_word.clear()
            add_token(character)
            # Bigram chỉ ghép hai ký tự Hán đứng liền nhau trong văn bản.
            if previous_han is not None:
                add_token(previous_han + character)
            previous_han = character
            continue

        category = unicodedata.category(character)
        if category.startswith(("L", "N", "M")):
            latin_word.append(character)
        else:
            if latin_word:
                add_token("".join(latin_word))
                latin_word.clear()
        previous_han = None

    if latin_word:
        add_token("".join(latin_word))
    return tokens


def build_index(
    transactions: list[_Transaction],
) -> dict[str, set[int]]:
    """Xây inverted index từ ghi chú với cập nhật trung bình O(1) mỗi khóa."""
    index: dict[str, set[int]] = {}
    for transaction in transactions:
        add_to_index(index, transaction)
    return index


def add_to_index(
    index: dict[str, set[int]],
    transaction: _Transaction,
) -> None:
    """Thêm mã giao dịch vào các khóa của ghi chú."""
    transaction_id = transaction["id"]
    # Inverted index ánh xạ mỗi khóa ghi chú sang tập mã giao dịch chứa khóa đó.
    for token in normalize(transaction.get("note")):
        index.setdefault(token, set()).add(transaction_id)


def remove_from_index(
    index: dict[str, set[int]],
    transaction: _Transaction,
) -> None:
    """Gỡ giao dịch khỏi index và xóa khóa không còn được dùng."""
    transaction_id = transaction["id"]
    for token in normalize(transaction.get("note")):
        transaction_ids = index.get(token)
        if transaction_ids is None:
            continue
        transaction_ids.discard(transaction_id)
        if not transaction_ids:
            del index[token]


def search_keyword(
    index: dict[str, set[int]],
    query: str,
) -> set[int]:
    """Tìm giao điểm khóa; tra mỗi khóa trung bình O(1)."""
    tokens = normalize(query)
    if not tokens:
        return set()

    matches: list[set[int]] = []
    for token in tokens:
        transaction_ids = index.get(token)
        if transaction_ids is None:
            return set()
        matches.append(transaction_ids)

    # Bắt đầu từ tập nhỏ nhất để giảm số phần tử cần giao.
    result = set(min(matches, key=len))
    for transaction_ids in matches:
        result.intersection_update(transaction_ids)
    return result


def build_hash_tables(
    transactions: list[_Transaction],
) -> tuple[dict[int, list[int]], dict[int, _Transaction]]:
    """Xây hai bảng băm, tra cứu mã hoặc danh mục trung bình O(1)."""
    category_table: dict[int, list[int]] = {}
    id_table: dict[int, _Transaction] = {}
    for transaction in transactions:
        add_to_tables(category_table, id_table, transaction)
    return category_table, id_table


def add_to_tables(
    category_table: dict[int, list[int]],
    id_table: dict[int, _Transaction],
    transaction: _Transaction,
) -> None:
    """Thêm giao dịch vào bảng mã và bảng danh mục."""
    transaction_id = transaction["id"]
    category_id = transaction["category_id"]
    transaction_ids = category_table.setdefault(category_id, [])
    if transaction_id not in transaction_ids:
        transaction_ids.append(transaction_id)
    id_table[transaction_id] = transaction


def remove_from_tables(
    category_table: dict[int, list[int]],
    id_table: dict[int, _Transaction],
    transaction_id: int,
) -> bool:
    """Xóa giao dịch khỏi hai bảng băm; tra mã trung bình O(1)."""
    transaction = id_table.pop(transaction_id, None)
    if transaction is None:
        return False

    category_id = transaction["category_id"]
    transaction_ids = category_table.get(category_id)
    if transaction_ids is not None and transaction_id in transaction_ids:
        transaction_ids.remove(transaction_id)
        if not transaction_ids:
            del category_table[category_id]
    return True


def get_by_id(
    id_table: dict[int, _Transaction],
    transaction_id: int,
) -> _Transaction | None:
    """Tra giao dịch theo mã với độ phức tạp trung bình O(1)."""
    return id_table.get(transaction_id)


def get_by_category(
    category_table: dict[int, list[int]],
    id_table: dict[int, _Transaction],
    category_id: int,
) -> list[_Transaction]:
    """Tra giao dịch theo danh mục trong O(1 + k), với k kết quả."""
    return [
        id_table[transaction_id]
        for transaction_id in category_table.get(category_id, [])
        if transaction_id in id_table
    ]


def search_transactions(
    index: dict[str, set[int]],
    category_table: dict[int, list[int]],
    id_table: dict[int, _Transaction],
    query: str | None = None,
    category_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[_Transaction]:
    """Kết hợp bộ lọc index, danh mục và ngày rồi sắp xếp kết quả."""
    candidate_ids = set(id_table)

    if query is not None and normalize(query):
        candidate_ids.intersection_update(search_keyword(index, query))
    if category_id is not None:
        candidate_ids.intersection_update(category_table.get(category_id, []))
    if start_date is not None or end_date is not None:
        date_ids = {
            transaction_id
            for transaction_id, transaction in id_table.items()
            if (start_date is None or transaction["date"] >= start_date)
            and (end_date is None or transaction["date"] <= end_date)
        }
        candidate_ids.intersection_update(date_ids)

    if not candidate_ids:
        return []

    matches = [
        transaction
        for transaction_id, transaction in id_table.items()
        if transaction_id in candidate_ids
    ]
    return sort_transactions(matches, "date", reverse=True)
