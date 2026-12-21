import csv
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from database import init_db
from export import export_csv
from i18n import get_language, set_language, t


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp database SQLite tạm cho mỗi bài kiểm thử."""
    conn = sqlite3.connect(tmp_path / "export.db")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def restore_language() -> Iterator[None]:
    """Khôi phục ngôn ngữ giao diện sau mỗi bài kiểm thử."""
    language = get_language()
    yield
    set_language(language)


def _create_user(
    conn: sqlite3.Connection,
    username: str = "export-user",
) -> int:
    """Tạo người dùng mẫu và trả về mã."""
    cursor = conn.execute(
        "INSERT INTO users (username, password_hash, salt) "
        "VALUES (?, ?, ?)",
        (username, "hash", "salt"),
    )
    user_id = cursor.lastrowid
    assert user_id is not None
    return user_id


def _create_category(
    conn: sqlite3.Connection,
    user_id: int,
    name: str,
    category_type: str = "expense",
    key: str | None = None,
) -> int:
    """Tạo danh mục mẫu và trả về mã."""
    cursor = conn.execute(
        "INSERT INTO categories (user_id, name, key, type) "
        "VALUES (?, ?, ?, ?)",
        (user_id, name, key, category_type),
    )
    category_id = cursor.lastrowid
    assert category_id is not None
    return category_id


def _add_transaction(
    conn: sqlite3.Connection,
    user_id: int,
    category_id: int,
    amount: float,
    date: str,
    transaction_type: str = "expense",
    note: str | None = None,
) -> int:
    """Thêm giao dịch bằng SQL trực tiếp."""
    cursor = conn.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, note, date) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, category_id, transaction_type, amount, note, date),
    )
    transaction_id = cursor.lastrowid
    assert transaction_id is not None
    return transaction_id


def _read_csv(path: str | Path) -> list[list[str]]:
    """Đọc CSV UTF-8 có BOM và trả các dòng đã phân tích."""
    with open(path, encoding="utf-8-sig", newline="") as csv_file:
        return list(csv.reader(csv_file))


def test_export_writes_utf8_sig_and_fixed_header(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận file có BOM UTF-8 và header tiếng Anh cố định."""
    user_id = _create_user(db_connection)
    path = tmp_path / "transactions.csv"

    assert export_csv(db_connection, user_id, path) == 0

    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert _read_csv(path) == [["date", "type", "category", "amount", "note"]]


def test_export_returns_row_count_and_sorts_by_date_then_id(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận số dòng trả về và thứ tự ngày rồi mã giao dịch."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        2.0,
        "2026-01-02",
        note="later",
    )
    db_connection.execute(
        "INSERT INTO transactions "
        "(id, user_id, category_id, type, amount, note, date) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (30, user_id, category_id, "expense", 3.0, "higher id", "2026-01-01"),
    )
    db_connection.execute(
        "INSERT INTO transactions "
        "(id, user_id, category_id, type, amount, note, date) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (10, user_id, category_id, "expense", 1.0, "lower id", "2026-01-01"),
    )
    path = tmp_path / "sorted.csv"

    row_count = export_csv(db_connection, user_id, path)

    assert row_count == 3
    assert _read_csv(path)[1:] == [
        ["2026-01-01", "expense", "Food", "1.00", "lower id"],
        ["2026-01-01", "expense", "Food", "3.00", "higher id"],
        ["2026-01-02", "expense", "Food", "2.00", "later"],
    ]


def test_export_filters_month_inclusively_and_none_exports_all(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận lọc tháng gồm hai mốc và None xuất toàn bộ."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    for date in (
        "2025-12-31",
        "2026-01-01",
        "2026-01-31",
        "2026-02-01",
    ):
        _add_transaction(db_connection, user_id, category_id, 1.0, date)
    month_path = tmp_path / "month.csv"
    all_path = tmp_path / "all.csv"

    assert export_csv(db_connection, user_id, month_path, month="2026-01") == 2
    assert [row[0] for row in _read_csv(month_path)[1:]] == [
        "2026-01-01",
        "2026-01-31",
    ]
    assert export_csv(db_connection, user_id, all_path, month=None) == 4
    assert [row[0] for row in _read_csv(all_path)[1:]] == [
        "2025-12-31",
        "2026-01-01",
        "2026-01-31",
        "2026-02-01",
    ]


def test_export_month_filter_handles_february_boundaries(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận lọc tháng Hai đúng ở hai ranh giới."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    for date in (
        "2026-01-31",
        "2026-02-01",
        "2026-02-28",
        "2026-03-01",
    ):
        _add_transaction(db_connection, user_id, category_id, 1.0, date)
    path = tmp_path / "february.csv"

    assert export_csv(db_connection, user_id, path, month="2026-02") == 2
    assert [row[0] for row in _read_csv(path)[1:]] == [
        "2026-02-01",
        "2026-02-28",
    ]


def test_export_isolates_other_users(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận chỉ giao dịch của người dùng được xuất."""
    user_id = _create_user(db_connection, "current-user")
    other_user_id = _create_user(db_connection, "other-user")
    category_id = _create_category(db_connection, user_id, "Food")
    other_category_id = _create_category(
        db_connection,
        other_user_id,
        "Other food",
    )
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        10.0,
        "2026-01-01",
    )
    _add_transaction(
        db_connection,
        other_user_id,
        other_category_id,
        20.0,
        "2026-01-02",
    )
    path = tmp_path / "user.csv"

    assert export_csv(db_connection, user_id, path) == 1
    assert _read_csv(path)[1:] == [
        ["2026-01-01", "expense", "Food", "10.00", ""]
    ]


def test_export_localizes_keyed_categories_and_keeps_custom_names(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
    restore_language: None,
) -> None:
    """Xác nhận danh mục có key được dịch, danh mục tự tạo giữ tên."""
    user_id = _create_user(db_connection)
    food_id = _create_category(
        db_connection,
        user_id,
        "Food",
        key="food",
    )
    custom_id = _create_category(db_connection, user_id, "My category")
    _add_transaction(db_connection, user_id, food_id, 1.0, "2026-01-01")
    _add_transaction(db_connection, user_id, custom_id, 2.0, "2026-01-02")
    path = tmp_path / "localized.csv"

    set_language("vi")
    food_label_vi = t("category.food")
    assert export_csv(db_connection, user_id, path) == 2
    assert [row[2] for row in _read_csv(path)[1:]] == [
        food_label_vi,
        "My category",
    ]

    set_language("en")
    assert export_csv(db_connection, user_id, path) == 2
    assert [row[2] for row in _read_csv(path)[1:]] == [
        t("category.food"),
        "My category",
    ]

    set_language("zh_TW")
    food_label_zh = t("category.food")
    assert food_label_vi != food_label_zh
    assert export_csv(db_connection, user_id, path) == 2
    assert [row[2] for row in _read_csv(path)[1:]] == [
        food_label_zh,
        "My category",
    ]


def test_export_preserves_date_and_type_and_formats_amount(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận định dạng tiền, giá trị type gốc và ngày nguyên vẹn."""
    user_id = _create_user(db_connection)
    expense_id = _create_category(db_connection, user_id, "Food")
    income_id = _create_category(
        db_connection,
        user_id,
        "Salary",
        category_type="income",
    )
    _add_transaction(
        db_connection,
        user_id,
        expense_id,
        12.5,
        "2026-03-04",
    )
    _add_transaction(
        db_connection,
        user_id,
        income_id,
        100.0,
        "2026-03-05",
        transaction_type="income",
    )
    path = tmp_path / "values.csv"

    assert export_csv(db_connection, user_id, path) == 2
    assert _read_csv(path)[1:] == [
        ["2026-03-04", "expense", "Food", "12.50", ""],
        ["2026-03-05", "income", "Salary", "100.00", ""],
    ]


def test_export_formats_large_and_float_amounts(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận số tiền lớn và số thực được định dạng hai chữ số."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        1234567.891,
        "2026-01-01",
    )
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        0.1 + 0.2,
        "2026-01-02",
    )
    path = tmp_path / "amounts.csv"

    assert export_csv(db_connection, user_id, path) == 2
    assert [row[3] for row in _read_csv(path)[1:]] == [
        "1234567.89",
        "0.30",
    ]


def test_export_round_trips_null_and_complex_notes(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận NULL thành rỗng và CSV giữ nguyên nội dung note phức tạp."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    note = '咖啡, "ngon"\n2'
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        1.0,
        "2026-01-01",
        note=note,
    )
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        2.0,
        "2026-01-02",
        note=None,
    )
    path = tmp_path / "notes.csv"

    assert export_csv(db_connection, user_id, path) == 2
    rows = _read_csv(path)[1:]
    assert rows[0][4] == note
    assert rows[1][4] == ""


@pytest.mark.parametrize(
    "note",
    ["=1+1", "+1", "-1", "@x", "\tx", "\nx", "\rx"],
)
def test_export_protects_note_cells_from_csv_injection(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
    note: str,
) -> None:
    """Xác nhận ký tự nguy hiểm đầu note được thêm dấu nháy đơn."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        1.0,
        "2026-01-01",
        note=note,
    )
    path = tmp_path / "note-injection.csv"

    assert export_csv(db_connection, user_id, path) == 1
    assert _read_csv(path)[1][4] == "'" + note


@pytest.mark.parametrize(
    "name",
    ["=food", "+food", "-food", "@food", "\tfood", "\nfood", "\rfood"],
)
def test_export_protects_category_cells_from_csv_injection(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
    name: str,
) -> None:
    """Xác nhận ký tự nguy hiểm đầu tên danh mục được bảo vệ."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, name)
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        1.0,
        "2026-01-01",
    )
    path = tmp_path / "category-injection.csv"

    assert export_csv(db_connection, user_id, path) == 1
    assert _read_csv(path)[1][2] == "'" + name


def test_export_does_not_change_nonleading_formula_characters(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận ký tự công thức không ở đầu ô được giữ nguyên."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "a=1")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        1.0,
        "2026-01-01",
        note="1+1=2",
    )
    path = tmp_path / "safe-cells.csv"

    assert export_csv(db_connection, user_id, path) == 1
    row = _read_csv(path)[1]
    assert row[2] == "a=1"
    assert row[4] == "1+1=2"


def test_export_with_no_matching_transactions_writes_only_header(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận kết quả rỗng vẫn tạo file chỉ có header."""
    user_id = _create_user(db_connection)
    path = tmp_path / "empty.csv"

    assert export_csv(
        db_connection,
        user_id,
        path,
        month="2026-01",
    ) == 0
    assert _read_csv(path) == [["date", "type", "category", "amount", "note"]]


@pytest.mark.parametrize("as_string", [False, True])
def test_export_accepts_string_or_path_and_overwrites_existing_file(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
    as_string: bool,
) -> None:
    """Xác nhận nhận str hoặc Path và ghi đè nội dung cũ."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        12.5,
        "2026-01-01",
    )
    path = tmp_path / "existing.csv"
    path.write_text("old contents", encoding="utf-8")
    target: str | Path = str(path) if as_string else path

    assert export_csv(db_connection, user_id, target) == 1
    assert _read_csv(path) == [
        ["date", "type", "category", "amount", "note"],
        ["2026-01-01", "expense", "Food", "12.50", ""],
    ]


def test_export_raises_for_missing_parent_directory(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận không tự tạo thư mục đích còn thiếu."""
    user_id = _create_user(db_connection)
    path = tmp_path / "missing" / "transactions.csv"

    with pytest.raises(FileNotFoundError):
        export_csv(db_connection, user_id, path)

    assert not path.parent.exists()


@pytest.mark.parametrize(
    ("invalid_field", "invalid_value"),
    [
        ("user_id", 0),
        ("user_id", True),
        ("user_id", "1"),
        ("user_id", None),
        ("month", "2026-1"),
        ("month", "2026-13"),
        ("month", ""),
        ("month", 202601),
    ],
)
@pytest.mark.parametrize("file_exists", [False, True])
def test_export_rejects_invalid_arguments_before_touching_file(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
    invalid_field: str,
    invalid_value: object,
    file_exists: bool,
) -> None:
    """Xác nhận tham số sai bị từ chối trước khi tạo hay ghi file."""
    valid_user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, valid_user_id, "Food")
    _add_transaction(
        db_connection,
        valid_user_id,
        category_id,
        1.0,
        "2026-01-01",
    )
    path = tmp_path / "unchanged.csv"
    original_bytes = b"existing file content"
    if file_exists:
        path.write_bytes(original_bytes)

    user_id: object = valid_user_id
    month: object = None
    if invalid_field == "user_id":
        user_id = invalid_value
    else:
        month = invalid_value

    with pytest.raises(ValueError):
        export_csv(
            db_connection,
            user_id,
            path,
            month=month,
        )

    if file_exists:
        assert path.read_bytes() == original_bytes
    else:
        assert not path.exists()


def test_export_does_not_modify_database(
    db_connection: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    """Xác nhận export không thay đổi giao dịch, danh mục hay ngân sách."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        10.0,
        "2026-01-01",
    )
    db_connection.execute(
        "INSERT INTO budgets (user_id, category_id, month, limit_amount) "
        "VALUES (?, ?, ?, ?)",
        (user_id, category_id, "2026-01", 100.0),
    )
    before = db_connection.execute(
        "SELECT "
        "(SELECT COUNT(*) FROM transactions), "
        "(SELECT COUNT(*) FROM categories), "
        "(SELECT COUNT(*) FROM budgets)"
    ).fetchone()
    assert before is not None
    path = tmp_path / "read-only.csv"

    assert export_csv(db_connection, user_id, path) == 1

    after = db_connection.execute(
        "SELECT "
        "(SELECT COUNT(*) FROM transactions), "
        "(SELECT COUNT(*) FROM categories), "
        "(SELECT COUNT(*) FROM budgets)"
    ).fetchone()
    assert after is not None
    assert tuple(after) == tuple(before)
