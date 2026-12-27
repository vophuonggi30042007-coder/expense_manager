"""Tạo tài khoản demo có dữ liệu ba tháng để trình bày."""

import sqlite3
from calendar import monthrange
from datetime import date
from pathlib import Path

from auth import register, set_user_language
from budget import set_budget
from database import get_connection, init_db
from transactions import add_transaction


PASSWORD = "demo123"
# Tên tài khoản và ngôn ngữ; app không dịch ghi chú nên mỗi tiếng một bộ.
ACCOUNTS = {"demo": "vi", "demo_zh": "zh_TW"}
# Mỗi dòng: danh mục, ghi chú, số tiền của tháng này và của tháng trước.
_ITEMS = (
    ("salary", "Tiền sinh hoạt gia đình gửi", 8000, 8000),
    ("food", "Cơm trưa ở trường", 780, 720),
    ("transport", "Vé xe buýt", 300, 320),
    ("food", "咖啡和蛋糕", 185, 160),
    ("study", "Sách thuật toán", 650, 640),
    ("food", "Cà phê với bạn", 240, 150),
    ("shopping", "Áo khoác mùa đông", 1380, 900),
    ("food", "Bữa tối cuối tuần", 1260, 880),
    ("entertainment", "Movie night", 320, 330),
    ("food", "Đi siêu thị", 1850, 1240),
    ("transport", "YouBike 和捷運", 260, 280),
    ("food", "Lẩu sinh nhật bạn", 980, 0),
    ("parttime", "Lương làm thêm", 1500, 6000),
    ("other", "Cắt tóc", 350, 350),
    ("food", "Coffee beans", 420, 380),
    ("study", "Phí in tài liệu", 180, 210),
    ("shopping", "Tai nghe", 1450, 0),
    ("food", "午餐便當", 690, 700),
    ("entertainment", "Karaoke", 480, 400),
)
# Ghi chú tiếng Trung, cùng thứ tự với _ITEMS.
_CHINESE_NOTES = (
    "家裡給的生活費",
    "學校午餐",
    "公車票",
    "咖啡和蛋糕",
    "演算法課本",
    "和朋友喝咖啡",
    "冬季外套",
    "週末晚餐",
    "看電影",
    "超市買菜",
    "YouBike 和捷運",
    "朋友生日火鍋",
    "打工薪水",
    "剪頭髮",
    "咖啡豆",
    "列印講義",
    "耳機",
    "午餐便當",
    "唱 KTV",
)
# Tháng càng xa thì chi khác đi một chút, để biểu đồ cả năm có lên xuống.
_TREND = (1, 1, 1, 0.92, 1.1, 0.84, 1.18, 0.95, 0.78, 1.05, 0.9, 1.25)
_BUDGETS = {
    "food": 6000,
    "shopping": 3000,
    "transport": 1200,
    "study": 1500,
}


def _months_back(today: date, offset: int) -> date:
    """Trả ngày cuối của tháng lùi offset tháng, tháng này là hôm nay."""
    if offset == 0:
        return today
    index = today.year * 12 + today.month - 1 - offset
    year, month = index // 12, index % 12 + 1
    return date(year, month, monthrange(year, month)[1])


def seed(
    conn: sqlite3.Connection,
    today: date | None = None,
    username: str = "demo",
    months: int = 3,
) -> int:
    """Tạo tài khoản mẫu có months tháng dữ liệu; đã có thì ném ValueError."""
    today = today or date.today()
    language = ACCOUNTS[username]
    user_id = register(conn, username, PASSWORD)
    set_user_language(conn, user_id, language)
    categories = {
        row["key"]: (row["id"], row["type"])
        for row in conn.execute(
            "SELECT id, key, type FROM categories WHERE user_id = ?",
            (user_id,),
        )
    }
    for offset in reversed(range(months)):
        last = _months_back(today, offset)
        for index, (key, note, current, previous) in enumerate(_ITEMS):
            amount = current if offset == 0 else previous
            if offset > 2 and key != "salary":
                amount = round(amount * _TREND[offset % 12] / 5) * 5
            if amount == 0:
                continue
            if language == "zh_TW":
                note = _CHINESE_NOTES[index]
            # Rải đều các ngày đã qua, không có giao dịch ở tương lai.
            day = 1 + index * last.day // len(_ITEMS)
            category_id, category_type = categories[key]
            add_transaction(
                conn,
                user_id,
                category_id,
                category_type,
                float(amount),
                note,
                last.replace(day=day).isoformat(),
            )
        month = last.strftime("%Y-%m")
        for key, limit in _BUDGETS.items():
            set_budget(conn, user_id, categories[key][0], month, limit)
    return user_id


def main() -> None:
    """Thêm các tài khoản mẫu vào expense.db cạnh file này."""
    path = Path(__file__).resolve().parent / "expense.db"
    conn = get_connection(str(path))
    try:
        init_db(conn)
        for username in ACCOUNTS:
            try:
                seed(conn, username=username)
            except ValueError:
                print(f"Tài khoản '{username}' đã có sẵn, giữ nguyên.")
            else:
                print(f"Đã tạo tài khoản: {username} / {PASSWORD}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
