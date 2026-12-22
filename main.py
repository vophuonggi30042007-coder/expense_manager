"""Điểm khởi động của ứng dụng quản lý chi tiêu."""

from pathlib import Path

from database import get_connection, init_db
from ui.app import App


BASE_DIR = Path(__file__).resolve().parent


def _enable_sharp_text() -> None:
    """Bật chữ nét trên màn hình Windows có phóng to."""
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass


def main() -> None:
    """Mở database, chạy giao diện và đóng kết nối khi thoát."""
    _enable_sharp_text()
    conn = get_connection(str(BASE_DIR / "expense.db"))
    try:
        init_db(conn)
        App(conn, BASE_DIR / "settings.json").mainloop()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
