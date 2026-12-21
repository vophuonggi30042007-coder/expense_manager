import random
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from auth import register
from database import get_connection, init_db
from search_index import SearchCache, normalize
from transactions import (
    add_category,
    add_transaction,
    delete_category,
    delete_transaction,
    load_search_cache,
    list_transactions,
    rename_category,
    update_transaction,
)


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp cơ sở dữ liệu tạm đã khởi tạo cho mỗi bài kiểm thử."""
    conn = get_connection(str(tmp_path / "test.db"))
    init_db(conn)
    try:
        yield conn
    finally:
        conn.close()


def _create_user(
    conn: sqlite3.Connection,
    username: str,
) -> tuple[int, dict[str, int]]:
    """Tạo người dùng cùng ánh xạ key danh mục sang mã danh mục."""
    user_id = register(conn, username, "secret123")
    rows = conn.execute(
        "SELECT id, key FROM categories WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    categories = {row["key"]: row["id"] for row in rows}
    return user_id, categories


@pytest.fixture
def user_data(
    db_connection: sqlite3.Connection,
) -> tuple[int, dict[str, int]]:
    """Cung cấp người dùng thử và các danh mục mặc định."""
    return _create_user(db_connection, "alice")


def test_add_transaction_returns_id(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận thêm giao dịch thành công trả về mã giao dịch."""
    user_id, categories = user_data

    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    row = db_connection.execute(
        "SELECT id FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert transaction_id == row["id"]


def test_update_transaction_changes_amount_and_note(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể sửa số tiền và ghi chú giao dịch."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert update_transaction(
        db_connection,
        user_id,
        transaction_id,
        amount=25.0,
        note="Updated lunch",
    )
    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 25.0
    assert row["note"] == "Updated lunch"


def test_delete_transaction_removes_it_and_missing_id_returns_false(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận xóa giao dịch và xử lý mã không tồn tại."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert delete_transaction(db_connection, user_id, transaction_id)
    assert list_transactions(db_connection, user_id) == []
    assert not delete_transaction(db_connection, user_id, transaction_id)


def test_list_transactions_returns_only_users_transactions(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận danh sách chứa đúng các giao dịch của người dùng."""
    user_id, categories = user_data
    first_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    second_id = add_transaction(
        db_connection,
        user_id,
        categories["transport"],
        "expense",
        5.0,
        "Bus",
        "2026-01-16",
    )

    transactions = list_transactions(db_connection, user_id)

    assert {transaction["id"] for transaction in transactions} == {
        first_id,
        second_id,
    }


@pytest.mark.parametrize("amount", [0, -1])
def test_add_transaction_rejects_nonpositive_amount(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
    amount: float,
) -> None:
    """Xác nhận số tiền bằng hoặc nhỏ hơn không bị từ chối."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            amount,
            "Invalid amount",
            "2026-01-15",
        )


@pytest.mark.parametrize(
    "date",
    [
        "01/15/2026",
        "2026-1-15",
        "2026-02-30",
    ],
)
def test_add_transaction_rejects_invalid_date(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
    date: str,
) -> None:
    """Xác nhận ngày sai định dạng hoặc không tồn tại bị từ chối."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            12.5,
            "Invalid date",
            date,
        )


def test_add_transaction_rejects_another_users_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận không thể dùng danh mục thuộc người dùng khác."""
    user_id, _ = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")

    assert other_user_id != user_id
    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            other_categories["food"],
            "expense",
            12.5,
            "Lunch",
            "2026-01-15",
        )


def test_add_transaction_rejects_mismatched_category_type(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận loại giao dịch phải khớp loại danh mục."""
    user_id, categories = user_data

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["salary"],
            "expense",
            12.5,
            "Salary",
            "2026-01-15",
        )


def test_list_transactions_includes_both_date_range_boundaries(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận lọc ngày bao gồm cả hai mốc và sắp xếp giảm dần."""
    user_id, categories = user_data
    dates = (
        "2026-01-09",
        "2026-01-10",
        "2026-01-12",
        "2026-01-15",
        "2026-01-16",
    )
    transaction_ids = [
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            10.0,
            date,
            date,
        )
        for date in dates
    ]

    transactions = list_transactions(
        db_connection,
        user_id,
        start_date="2026-01-10",
        end_date="2026-01-15",
    )

    assert [transaction["date"] for transaction in transactions] == [
        "2026-01-15",
        "2026-01-12",
        "2026-01-10",
    ]
    assert {transaction["id"] for transaction in transactions} == {
        transaction_ids[1],
        transaction_ids[2],
        transaction_ids[3],
    }


def test_list_transactions_filters_by_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể lọc giao dịch theo danh mục."""
    user_id, categories = user_data
    food_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    add_transaction(
        db_connection,
        user_id,
        categories["transport"],
        "expense",
        5.0,
        "Bus",
        "2026-01-16",
    )
    second_food_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        8.0,
        "Coffee",
        "2026-01-17",
    )

    transactions = list_transactions(
        db_connection,
        user_id,
        category_id=categories["food"],
    )

    assert {transaction["id"] for transaction in transactions} == {
        food_id,
        second_food_id,
    }


def test_add_and_rename_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận có thể thêm và đổi tên danh mục."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "Thú cưng",
        "expense",
    )

    assert rename_category(db_connection, category_id, "Chăm sóc thú cưng")
    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Chăm sóc thú cưng"


def test_category_with_transactions_cannot_be_deleted_but_empty_category_can(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận chỉ xóa được danh mục chưa có giao dịch."""
    user_id, categories = user_data
    add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    with pytest.raises(ValueError):
        delete_category(db_connection, categories["food"])

    assert delete_category(db_connection, categories["parttime"])
    row = db_connection.execute(
        "SELECT id FROM categories WHERE id = ?",
        (categories["parttime"],),
    ).fetchone()
    assert row is None


def test_list_transactions_does_not_show_another_users_transactions(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận danh sách không lộ giao dịch của người dùng khác."""
    user_id, categories = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")
    own_transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )
    add_transaction(
        db_connection,
        other_user_id,
        other_categories["food"],
        "expense",
        50.0,
        "Other lunch",
        "2026-01-16",
    )

    transactions = list_transactions(db_connection, user_id)

    assert [transaction["id"] for transaction in transactions] == [
        own_transaction_id,
    ]


def test_update_transaction_rejects_negative_amount_without_changing_data(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận số tiền âm bị từ chối và dữ liệu giao dịch được giữ nguyên."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    with pytest.raises(ValueError):
        update_transaction(db_connection, user_id, transaction_id, amount=-5.0)

    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 12.5
    assert row["note"] == "Lunch"


def test_update_transaction_rejects_invalid_date(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận ngày không đúng định dạng bị từ chối khi sửa."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    with pytest.raises(ValueError):
        update_transaction(
            db_connection,
            user_id,
            transaction_id,
            date="2026-02-30",
        )


def test_update_transaction_returns_false_for_missing_id(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận sửa giao dịch không tồn tại trả về False."""
    user_id, _ = user_data
    assert not update_transaction(db_connection, user_id, 99999, amount=20.0)


def test_add_category_trims_surrounding_whitespace(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên danh mục được cắt khoảng trắng ở hai đầu."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "  Thú cưng  ",
        "expense",
    )

    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Thú cưng"


def test_add_category_rejects_duplicate_name_after_trimming(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên trùng sau khi cắt khoảng trắng bị từ chối."""
    user_id, _ = user_data
    add_category(db_connection, user_id, "Thú cưng", "expense")

    with pytest.raises(ValueError):
        add_category(db_connection, user_id, "Thú cưng ", "expense")


def test_rename_category_trims_surrounding_whitespace(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận tên mới được cắt khoảng trắng ở hai đầu."""
    user_id, _ = user_data
    category_id = add_category(
        db_connection,
        user_id,
        "Thú cưng",
        "expense",
    )

    assert rename_category(db_connection, category_id, "  Chăm sóc  ")
    row = db_connection.execute(
        "SELECT name FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    assert row is not None
    assert row["name"] == "Chăm sóc"


def test_update_transaction_returns_false_for_another_user_without_changes(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận người dùng khác không thể sửa giao dịch."""
    user_id, categories = user_data
    other_user_id, _ = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert not update_transaction(
        db_connection,
        other_user_id,
        transaction_id,
        amount=50.0,
    )
    row = db_connection.execute(
        "SELECT amount, note FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None
    assert row["amount"] == 12.5
    assert row["note"] == "Lunch"


def test_delete_transaction_returns_false_for_another_user(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận người dùng khác không thể xóa giao dịch."""
    user_id, categories = user_data
    other_user_id, _ = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Lunch",
        "2026-01-15",
    )

    assert not delete_transaction(db_connection, other_user_id, transaction_id)
    row = db_connection.execute(
        "SELECT id FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()
    assert row is not None


def test_add_transaction_updates_search_cache(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận thêm giao dịch cập nhật cache ngay sau khi lưu."""
    user_id, categories = user_data
    cache = SearchCache()

    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "cà phê sáng",
        "2026-01-15",
        cache=cache,
    )

    assert [item["id"] for item in cache.search("cà phê")] == [transaction_id]


def test_update_transaction_updates_cached_note_and_category(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận sửa ghi chú và danh mục cập nhật cache."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "ghi chú cũ",
        "2026-01-15",
    )
    cache = load_search_cache(db_connection, user_id)

    assert update_transaction(
        db_connection,
        user_id,
        transaction_id,
        cache=cache,
        note="ghi chú mới",
    )
    assert cache.search("cũ") == []
    assert [item["id"] for item in cache.search("mới")] == [transaction_id]

    assert update_transaction(
        db_connection,
        user_id,
        transaction_id,
        cache=cache,
        category_id=categories["transport"],
    )
    assert cache.get_by_category(categories["food"]) == []
    assert [
        item["id"] for item in cache.get_by_category(categories["transport"])
    ] == [
        transaction_id,
    ]


def test_delete_transaction_removes_it_from_search_cache(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận xóa giao dịch gỡ nó khỏi cache."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "cà phê",
        "2026-01-15",
    )
    cache = load_search_cache(db_connection, user_id)

    assert delete_transaction(
        db_connection,
        user_id,
        transaction_id,
        cache=cache,
    )
    assert cache.search("cà phê") == []
    assert cache.get_by_id(transaction_id) is None


def test_failed_add_and_unauthorized_update_leave_cache_unchanged(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận lỗi thêm hoặc sửa trái quyền không đổi cache."""
    user_id, categories = user_data
    cached_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "giao dịch của tôi",
        "2026-01-15",
    )
    cache = load_search_cache(db_connection, user_id)
    original_cache = {
        transaction["id"]: (
            transaction["category_id"],
            transaction["amount"],
            transaction["note"],
            transaction["date"],
        )
        for transaction in cache.search()
    }
    other_user_id, other_categories = _create_user(db_connection, "bob")
    other_transaction_id = add_transaction(
        db_connection,
        other_user_id,
        other_categories["food"],
        "expense",
        20.0,
        "giao dịch khác",
        "2026-01-16",
    )

    with pytest.raises(ValueError):
        add_transaction(
            db_connection,
            user_id,
            categories["food"],
            "expense",
            -1,
            "invalid",
            "2026-01-17",
            cache=cache,
        )
    assert {
        transaction["id"]: (
            transaction["category_id"],
            transaction["amount"],
            transaction["note"],
            transaction["date"],
        )
        for transaction in cache.search()
    } == original_cache

    assert not update_transaction(
        db_connection,
        user_id,
        other_transaction_id,
        cache=cache,
        note="không được sửa",
    )
    assert {
        transaction["id"]: (
            transaction["category_id"],
            transaction["amount"],
            transaction["note"],
            transaction["date"],
        )
        for transaction in cache.search()
    } == original_cache
    assert cache.get_by_id(cached_id) is not None


def test_load_search_cache_only_loads_the_requested_users_transactions(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận cache chỉ chứa giao dịch của người dùng được chọn."""
    user_id, categories = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")
    own_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "giao dịch riêng",
        "2026-01-15",
    )
    other_id = add_transaction(
        db_connection,
        other_user_id,
        other_categories["food"],
        "expense",
        20.0,
        "giao dịch của người khác",
        "2026-01-16",
    )

    cache = load_search_cache(db_connection, user_id)

    assert cache.get_by_id(own_id) is not None
    assert cache.get_by_id(other_id) is None
    assert cache.search("giao dịch") == [cache.get_by_id(own_id)]


def test_random_transaction_changes_keep_cache_in_sync(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Đối chiếu cache với cơ sở dữ liệu sau 60 thao tác ngẫu nhiên."""
    user_id, categories = user_data
    generator = random.Random(631)
    words = ("coffee", "cà", "phê", "bus", "tea", "mua", "food", "sữa")
    category_ids = (categories["food"], categories["transport"])
    cache = SearchCache()

    for _ in range(60):
        current_transactions = list_transactions(db_connection, user_id)
        operation = generator.choice(("add", "update", "delete"))
        if not current_transactions or operation == "add":
            note = " ".join(
                generator.choices(words, k=generator.randint(1, 4))
            )
            add_transaction(
                db_connection,
                user_id,
                generator.choice(category_ids),
                "expense",
                float(generator.randint(1, 100)),
                note,
                f"2026-02-{generator.randint(1, 28):02d}",
                cache=cache,
            )
        elif operation == "update":
            transaction = generator.choice(current_transactions)
            note = " ".join(
                generator.choices(words, k=generator.randint(1, 4))
            )
            update_transaction(
                db_connection,
                user_id,
                transaction["id"],
                cache=cache,
                note=note,
                category_id=generator.choice(category_ids),
            )
        else:
            transaction = generator.choice(current_transactions)
            delete_transaction(
                db_connection,
                user_id,
                transaction["id"],
                cache=cache,
            )

    database_transactions = list_transactions(db_connection, user_id)
    queries = ["coffee", "cà phê", "bus tea", "missing"]
    queries.extend(
        " ".join(generator.sample(words, k=generator.randint(1, 2)))
        for _ in range(20)
    )
    for query in queries:
        required_keys = set(normalize(query))
        expected_ids = {
            transaction["id"]
            for transaction in database_transactions
            if required_keys <= set(normalize(transaction["note"]))
        }
        actual_ids = {
            transaction["id"] for transaction in cache.search(query)
        }
        assert actual_ids == expected_ids


def test_update_transaction_updates_cached_amount_and_date(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận sửa số tiền và ngày cập nhật cache."""
    user_id, categories = user_data
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "Cà phê",
        "2026-01-10",
    )
    cache = load_search_cache(db_connection, user_id)

    assert update_transaction(
        db_connection,
        user_id,
        transaction_id,
        cache=cache,
        amount=30.0,
        date="2026-02-20",
    )
    stored = cache.get_by_id(transaction_id)
    assert stored["amount"] == 30.0
    assert stored["date"] == "2026-02-20"
    assert [item["id"] for item in cache.search(
        start_date="2026-02-01",
        end_date="2026-02-28",
    )] == [transaction_id]
    assert cache.search(
        start_date="2026-01-01",
        end_date="2026-01-31",
    ) == []


def test_invalid_updates_leave_search_cache_unchanged(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận số tiền, ngày hoặc danh mục sai không đổi cache."""
    user_id, categories = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "ghi chú cũ",
        "2026-01-15",
    )
    cache = load_search_cache(db_connection, user_id)

    with pytest.raises(ValueError):
        update_transaction(
            db_connection,
            user_id,
            transaction_id,
            cache=cache,
            amount=-1,
            note="ghi chú mới",
        )
    with pytest.raises(ValueError):
        update_transaction(
            db_connection,
            user_id,
            transaction_id,
            cache=cache,
            date="2026-02-30",
            note="ghi chú mới",
        )
    with pytest.raises(ValueError):
        update_transaction(
            db_connection,
            user_id,
            transaction_id,
            cache=cache,
            category_id=other_categories["food"],
            note="ghi chú mới",
        )

    assert [item["id"] for item in cache.search("cũ")] == [transaction_id]
    assert cache.search("mới") == []


def test_delete_transaction_false_results_leave_cache_unchanged(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """Xác nhận mã sai hoặc giao dịch người khác không đổi cache."""
    user_id, categories = user_data
    other_user_id, other_categories = _create_user(db_connection, "bob")
    transaction_id = add_transaction(
        db_connection,
        user_id,
        categories["food"],
        "expense",
        12.5,
        "ghi chú giữ nguyên",
        "2026-01-15",
    )
    other_transaction_id = add_transaction(
        db_connection,
        other_user_id,
        other_categories["food"],
        "expense",
        20.0,
        "giao dịch người khác",
        "2026-01-16",
    )
    cache = load_search_cache(db_connection, user_id)

    assert not delete_transaction(
        db_connection,
        user_id,
        99999,
        cache=cache,
    )
    assert not delete_transaction(
        db_connection,
        user_id,
        other_transaction_id,
        cache=cache,
    )
    assert [
        item["id"] for item in cache.search("giữ nguyên")
    ] == [transaction_id]
    assert cache.get_by_id(other_transaction_id) is None


def test_random_transaction_changes_match_database_and_categories(
    db_connection: sqlite3.Connection,
    user_data: tuple[int, dict[str, int]],
) -> None:
    """So sánh cache và danh sách sau chuỗi thao tác ngẫu nhiên seed 77."""
    user_id, categories = user_data
    generator = random.Random(77)
    words = ("coffee", "cà", "phê", "bus", "tea", "mua", "food", "sữa")
    category_ids = (categories["food"], categories["transport"])
    cache = SearchCache()

    for _ in range(60):
        current = list_transactions(db_connection, user_id)
        operation = generator.choice(("add", "update", "delete"))
        if not current or operation == "add":
            note = " ".join(
                generator.choices(words, k=generator.randint(1, 4))
            )
            add_transaction(
                db_connection,
                user_id,
                generator.choice(category_ids),
                "expense",
                float(generator.randint(1, 100)),
                note,
                f"2026-03-{generator.randint(1, 28):02d}",
                cache=cache,
            )
        elif operation == "update":
            transaction = generator.choice(current)
            note = " ".join(
                generator.choices(words, k=generator.randint(1, 4))
            )
            update_transaction(
                db_connection,
                user_id,
                transaction["id"],
                cache=cache,
                note=note,
                category_id=generator.choice(category_ids),
                amount=float(generator.randint(1, 100)),
            )
        else:
            transaction = generator.choice(current)
            delete_transaction(
                db_connection,
                user_id,
                transaction["id"],
                cache=cache,
            )

    database_transactions = list_transactions(db_connection, user_id)
    expected_cache = {
        transaction["id"]: (
            transaction["category_id"],
            transaction["amount"],
            transaction["note"],
            transaction["date"],
        )
        for transaction in database_transactions
    }
    actual_cache = {
        transaction["id"]: (
            transaction["category_id"],
            transaction["amount"],
            transaction["note"],
            transaction["date"],
        )
        for transaction in cache.search()
    }
    assert actual_cache == expected_cache

    for category_id in category_ids:
        database_category = list_transactions(
            db_connection,
            user_id,
            category_id=category_id,
        )
        cache_category = cache.search(category_id=category_id)
        assert {item["id"] for item in cache_category} == {
            item["id"] for item in database_category
        }
