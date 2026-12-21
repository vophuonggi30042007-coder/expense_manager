import math as _math
import re as _re
import sqlite3 as _sqlite3
from datetime import datetime as _datetime

from search_index import SearchCache


_DATE_PATTERN = _re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TRANSACTION_TYPES = frozenset({"income", "expense"})
_UPDATE_COLUMNS = ("category_id", "type", "amount", "note", "date")


def _validate_id(value: object, field_name: str) -> None:
    """Kiểm tra mã định danh là số nguyên dương."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field_name} phải là số nguyên dương.")


def _validate_type(transaction_type: object) -> None:
    """Kiểm tra loại giao dịch hoặc danh mục."""
    if (
        not isinstance(transaction_type, str)
        or transaction_type not in _TRANSACTION_TYPES
    ):
        raise ValueError("Loại phải là 'income' hoặc 'expense'.")


def _validate_amount(amount: object) -> None:
    """Kiểm tra số tiền là số hữu hạn lớn hơn không."""
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("Số tiền phải là một số lớn hơn 0.")
    try:
        valid_amount = _math.isfinite(amount) and amount > 0
    except OverflowError:
        valid_amount = False
    if not valid_amount:
        raise ValueError("Số tiền phải là một số hữu hạn lớn hơn 0.")


def _validate_date(date: object) -> None:
    """Kiểm tra ngày đúng định dạng và tồn tại trên lịch."""
    if not isinstance(date, str) or _DATE_PATTERN.fullmatch(date) is None:
        raise ValueError("Ngày phải có định dạng YYYY-MM-DD.")
    try:
        _datetime.strptime(date, "%Y-%m-%d")
    except ValueError as error:
        raise ValueError("Ngày không hợp lệ.") from error


def _validate_note(note: object) -> None:
    """Kiểm tra ghi chú là chuỗi hoặc None."""
    if note is not None and not isinstance(note, str):
        raise ValueError("Ghi chú phải là chuỗi hoặc None.")


def _validate_category(
    conn: _sqlite3.Connection,
    user_id: object,
    category_id: object,
    transaction_type: object,
) -> None:
    """Kiểm tra danh mục thuộc người dùng và khớp loại giao dịch."""
    _validate_id(user_id, "user_id")
    _validate_id(category_id, "category_id")
    row = conn.execute(
        "SELECT type FROM categories WHERE id = ? AND user_id = ?",
        (category_id, user_id),
    ).fetchone()
    if row is None:
        raise ValueError("Danh mục không tồn tại hoặc không thuộc người dùng.")
    if row["type"] != transaction_type:
        raise ValueError("Loại giao dịch không khớp với loại danh mục.")


def _validate_category_name(name: object) -> None:
    """Kiểm tra tên danh mục không rỗng."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Tên danh mục không được để trống.")


def add_transaction(
    conn: _sqlite3.Connection,
    user_id: int,
    category_id: int,
    type: str,
    amount: float,
    note: str | None,
    date: str,
    *,
    cache: SearchCache | None = None,
) -> int:
    """Thêm giao dịch hợp lệ và trả về mã giao dịch."""
    _validate_id(user_id, "user_id")
    _validate_type(type)
    _validate_amount(amount)
    _validate_date(date)
    _validate_note(note)
    _validate_category(conn, user_id, category_id, type)

    with conn:
        cursor = conn.execute(
            "INSERT INTO transactions "
            "(user_id, category_id, type, amount, note, date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, category_id, type, amount, note, date),
        )
        transaction_id = cursor.lastrowid
    if transaction_id is None:
        raise RuntimeError("Không thể lấy mã giao dịch vừa tạo.")
    if cache is not None:
        transaction = _get_transaction(conn, user_id, transaction_id)
        if transaction is None:
            raise RuntimeError("Không thể đọc lại giao dịch vừa tạo.")
        cache.add(transaction)
    return transaction_id


def update_transaction(
    conn: _sqlite3.Connection,
    user_id: int,
    transaction_id: int,
    *,
    cache: SearchCache | None = None,
    **fields: object,
) -> bool:
    """Cập nhật các trường cho phép của một giao dịch."""
    _validate_id(user_id, "user_id")
    _validate_id(transaction_id, "transaction_id")
    unknown_fields = set(fields) - set(_UPDATE_COLUMNS)
    if unknown_fields:
        invalid_fields = ", ".join(sorted(unknown_fields))
        raise ValueError(f"Không thể cập nhật các trường: {invalid_fields}.")

    row = conn.execute(
        "SELECT user_id, category_id, type, amount, note, date "
        "FROM transactions WHERE id = ? AND user_id = ?",
        (transaction_id, user_id),
    ).fetchone()
    if row is None:
        return False
    if not fields:
        return True

    values: dict[str, object] = {
        "category_id": row["category_id"],
        "type": row["type"],
        "amount": row["amount"],
        "note": row["note"],
        "date": row["date"],
    }
    values.update(fields)

    _validate_type(values["type"])
    _validate_amount(values["amount"])
    _validate_date(values["date"])
    _validate_note(values["note"])
    _validate_category(
        conn,
        row["user_id"],
        values["category_id"],
        values["type"],
    )

    columns = [column for column in _UPDATE_COLUMNS if column in fields]
    assignments = ", ".join(f"{column} = ?" for column in columns)
    parameters = (
        tuple(values[column] for column in columns)
        + (transaction_id,)
    )
    parameters += (user_id,)
    with conn:
        cursor = conn.execute(
            f"UPDATE transactions SET {assignments} "
            "WHERE id = ? AND user_id = ?",
            parameters,
        )
    updated = cursor.rowcount > 0
    if updated and cache is not None:
        transaction = _get_transaction(conn, user_id, transaction_id)
        if transaction is None:
            raise RuntimeError("Không thể đọc lại giao dịch vừa cập nhật.")
        cache.replace(transaction)
    return updated


def delete_transaction(
    conn: _sqlite3.Connection,
    user_id: int,
    transaction_id: int,
    *,
    cache: SearchCache | None = None,
) -> bool:
    """Xóa giao dịch và báo nếu mã không tồn tại."""
    _validate_id(user_id, "user_id")
    _validate_id(transaction_id, "transaction_id")
    with conn:
        cursor = conn.execute(
            "DELETE FROM transactions WHERE id = ? AND user_id = ?",
            (transaction_id, user_id),
        )
    deleted = cursor.rowcount > 0
    if deleted and cache is not None:
        cache.remove(transaction_id)
    return deleted


def list_transactions(
    conn: _sqlite3.Connection,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    category_id: int | None = None,
) -> list[dict[str, object]]:
    """Liệt kê giao dịch người dùng theo ngày giảm dần."""
    _validate_id(user_id, "user_id")
    if start_date is not None:
        _validate_date(start_date)
    if end_date is not None:
        _validate_date(end_date)
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise ValueError("Ngày bắt đầu không được sau ngày kết thúc.")
    if category_id is not None:
        _validate_id(category_id, "category_id")

    conditions = ["user_id = ?"]
    parameters: list[object] = [user_id]
    if start_date is not None:
        conditions.append("date >= ?")
        parameters.append(start_date)
    if end_date is not None:
        conditions.append("date <= ?")
        parameters.append(end_date)
    if category_id is not None:
        conditions.append("category_id = ?")
        parameters.append(category_id)

    rows = conn.execute(
        "SELECT * FROM transactions WHERE "
        + " AND ".join(conditions)
        + " ORDER BY date DESC, id DESC",
        tuple(parameters),
    ).fetchall()
    return [dict(row) for row in rows]


def _get_transaction(
    conn: _sqlite3.Connection,
    user_id: int,
    transaction_id: int,
) -> dict[str, object] | None:
    """Đọc một giao dịch của đúng người dùng thành dict."""
    row = conn.execute(
        "SELECT * FROM transactions WHERE id = ? AND user_id = ?",
        (transaction_id, user_id),
    ).fetchone()
    return dict(row) if row is not None else None


def load_search_cache(
    conn: _sqlite3.Connection,
    user_id: int,
) -> SearchCache:
    """Tạo cache tìm kiếm từ giao dịch của một người dùng."""
    return SearchCache(list_transactions(conn, user_id))


def add_category(
    conn: _sqlite3.Connection,
    user_id: int,
    name: str,
    type: str,
) -> int:
    """Thêm danh mục tự tạo với key rỗng."""
    _validate_id(user_id, "user_id")
    _validate_category_name(name)
    normalized_name = name.strip()
    _validate_type(type)

    user = conn.execute(
        "SELECT id FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        raise ValueError("Người dùng không tồn tại.")
    duplicate = conn.execute(
        "SELECT id FROM categories WHERE user_id = ? "
        "AND name = ? AND type = ?",
        (user_id, normalized_name, type),
    ).fetchone()
    if duplicate is not None:
        raise ValueError("Tên danh mục đã tồn tại.")

    with conn:
        cursor = conn.execute(
            "INSERT INTO categories (user_id, name, type, key) "
            "VALUES (?, ?, ?, NULL)",
            (user_id, normalized_name, type),
        )
        category_id = cursor.lastrowid
    if category_id is None:
        raise RuntimeError("Không thể lấy mã danh mục vừa tạo.")
    return category_id


def rename_category(
    conn: _sqlite3.Connection,
    category_id: int,
    new_name: str,
) -> bool:
    """Đổi tên danh mục nếu tên mới chưa được sử dụng."""
    _validate_id(category_id, "category_id")
    _validate_category_name(new_name)
    normalized_name = new_name.strip()

    category = conn.execute(
        "SELECT user_id, type FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    if category is None:
        return False
    duplicate = conn.execute(
        "SELECT id FROM categories "
        "WHERE user_id = ? AND name = ? AND type = ? AND id != ?",
        (
            category["user_id"],
            normalized_name,
            category["type"],
            category_id,
        ),
    ).fetchone()
    if duplicate is not None:
        raise ValueError("Tên danh mục đã tồn tại.")

    with conn:
        cursor = conn.execute(
            "UPDATE categories SET name = ? WHERE id = ?",
            (normalized_name, category_id),
        )
    return cursor.rowcount > 0


def delete_category(
    conn: _sqlite3.Connection,
    category_id: int,
) -> bool:
    """Xóa danh mục nếu chưa có giao dịch."""
    _validate_id(category_id, "category_id")
    category = conn.execute(
        "SELECT id FROM categories WHERE id = ?",
        (category_id,),
    ).fetchone()
    if category is None:
        return False

    transaction = conn.execute(
        "SELECT id FROM transactions WHERE category_id = ? LIMIT 1",
        (category_id,),
    ).fetchone()
    if transaction is not None:
        raise ValueError("Không thể xóa danh mục đang có giao dịch.")

    try:
        with conn:
            cursor = conn.execute(
                "DELETE FROM categories WHERE id = ?",
                (category_id,),
            )
    except _sqlite3.IntegrityError as error:
        raise ValueError(
            "Không thể xóa danh mục đang được sử dụng."
        ) from error
    return cursor.rowcount > 0