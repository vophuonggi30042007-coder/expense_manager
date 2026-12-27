import sqlite3


def get_connection(db_path: str = "expense.db") -> sqlite3.Connection:
    """Mở kết nối SQLite với hỗ trợ khóa ngoại và hàng dạng Row."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Tạo các bảng và chỉ mục cần thiết nếu chưa tồn tại."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'vi',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            key TEXT,
            type TEXT NOT NULL CHECK (type IN ('income', 'expense')),
            UNIQUE (user_id, name, type)
        );

        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            type TEXT NOT NULL CHECK (type IN ('income', 'expense')),
            amount REAL NOT NULL CHECK (amount > 0),
            note TEXT,
            date TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            month TEXT NOT NULL,
            limit_amount REAL NOT NULL CHECK (limit_amount > 0),
            UNIQUE (user_id, category_id, month)
        );

        CREATE TABLE IF NOT EXISTS recurring (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            amount REAL NOT NULL CHECK (amount > 0),
            note TEXT,
            day INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
            last_month TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            target REAL NOT NULL CHECK (target > 0),
            saved REAL NOT NULL DEFAULT 0,
            months INTEGER NOT NULL CHECK (months > 0),
            start_month TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_tx_user_date
            ON transactions(user_id, date);
        CREATE INDEX IF NOT EXISTS idx_tx_user_category
            ON transactions(user_id, category_id);
        """
    )
