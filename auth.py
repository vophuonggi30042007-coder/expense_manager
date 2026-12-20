import hashlib as _hashlib
import hmac as _hmac
import secrets as _secrets
import sqlite3 as _sqlite3


_PBKDF2_ITERATIONS = 600_000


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
