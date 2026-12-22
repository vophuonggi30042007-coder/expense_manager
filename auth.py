import hashlib as _hashlib
import hmac as _hmac
import secrets as _secrets
import sqlite3 as _sqlite3

from i18n import available_languages


_PBKDF2_ITERATIONS = 600_000


def _validate_user_id(user_id: object) -> None:
    """Kiểm tra mã người dùng là số nguyên dương."""
    if (
        not isinstance(user_id, int)
        or isinstance(user_id, bool)
        or user_id <= 0
    ):
        raise ValueError("user_id phải là số nguyên dương.")


def register(
    conn: _sqlite3.Connection,
    username: str,
    password: str,
) -> int:
    """Đăng ký người dùng và tạo các danh mục mặc định."""
    if not username or not username.strip():
        raise ValueError("Tên đăng nhập không được để trống.")
    if not password:
        raise ValueError("Mật khẩu không được để trống.")
    if len(password) < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")

    salt = _secrets.token_hex(16)
    password_hash = _hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        _PBKDF2_ITERATIONS,
    ).hex()

    categories = (
        ("Ăn uống", "expense", "food"),
        ("Đi lại", "expense", "transport"),
        ("Học tập", "expense", "study"),
        ("Giải trí", "expense", "entertainment"),
        ("Mua sắm", "expense", "shopping"),
        ("Khác", "expense", "other"),
        ("Lương", "income", "salary"),
        ("Làm thêm", "income", "parttime"),
        ("Thu nhập khác", "income", "other_income"),
    )

    conn.execute("SAVEPOINT register_user")
    try:
        existing_user = conn.execute(
            "SELECT id FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if existing_user is not None:
            raise ValueError("Tên đăng nhập đã tồn tại.")

        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, salt) "
            "VALUES (?, ?, ?)",
            (username, password_hash, salt),
        )
        user_id = cursor.lastrowid
        if user_id is None:
            raise RuntimeError("Không thể lấy mã người dùng vừa tạo.")

        conn.executemany(
            "INSERT INTO categories (user_id, name, type, key) "
            "VALUES (?, ?, ?, ?)",
            (
                (user_id, name, category_type, key)
                for name, category_type, key in categories
            ),
        )
        conn.execute("RELEASE SAVEPOINT register_user")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT register_user")
        conn.execute("RELEASE SAVEPOINT register_user")
        raise

    return user_id


def login(
    conn: _sqlite3.Connection,
    username: str,
    password: str,
) -> int | None:
    """Xác thực thông tin đăng nhập và trả về mã người dùng."""
    if not username or not password:
        return None

    row = conn.execute(
        "SELECT id, password_hash, salt FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    if row is None:
        return None

    password_hash = _hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(row[2]),
        _PBKDF2_ITERATIONS,
    ).hex()
    if not _hmac.compare_digest(row[1], password_hash):
        return None
    return row[0]


def get_user_language(
    conn: _sqlite3.Connection,
    user_id: int,
) -> str:
    """Trả về ngôn ngữ đã lưu của người dùng."""
    _validate_user_id(user_id)
    row = conn.execute(
        "SELECT language FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        raise ValueError("Người dùng không tồn tại.")
    return row[0]


def set_user_language(
    conn: _sqlite3.Connection,
    user_id: int,
    code: str,
) -> bool:
    """Cập nhật ngôn ngữ đã lưu của người dùng."""
    _validate_user_id(user_id)
    if not isinstance(code, str) or code not in available_languages():
        raise ValueError("Mã ngôn ngữ không được hỗ trợ.")

    with conn:
        cursor = conn.execute(
            "UPDATE users SET language = ? WHERE id = ?",
            (code, user_id),
        )
    return cursor.rowcount > 0
