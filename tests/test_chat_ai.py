import sqlite3
from collections.abc import Iterator
from datetime import date

import pytest

from budget import get_budget_status
from chat_ai import ChatAssistant
from chat_parse import Message
from database import get_connection, init_db
from i18n import set_language, t
from seed_data import seed
from transactions import add_category, load_search_cache


TODAY = date(2026, 12, 23)


@pytest.fixture(autouse=True)
def restore_language() -> Iterator[None]:
    """Đặt lại ngôn ngữ mặc định sau mỗi test."""
    yield
    set_language("vi")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    """Cung cấp database trống trong bộ nhớ."""
    connection = get_connection(":memory:")
    init_db(connection)
    yield connection
    connection.close()


def _bot(
    conn: sqlite3.Connection,
    language: str = "zh_TW",
) -> ChatAssistant:
    """Tạo trợ lý trên dữ liệu mẫu tiếng Trung."""
    set_language(language)
    user_id = seed(conn, today=TODAY, username="demo_zh")
    return ChatAssistant(conn, user_id, load_search_cache(conn, user_id))


def _newest(bot: ChatAssistant) -> dict:
    """Đọc giao dịch được thêm gần nhất."""
    row = bot.conn.execute(
        "SELECT t.*, c.key FROM transactions t "
        "JOIN categories c ON c.id = t.category_id "
        "ORDER BY t.id DESC LIMIT 1"
    ).fetchone()
    return dict(row)


def _count(bot: ChatAssistant) -> int:
    """Đếm giao dịch trong database."""
    return bot.conn.execute(
        "SELECT COUNT(*) FROM transactions"
    ).fetchone()[0]


@pytest.mark.parametrize(
    ("language", "text", "note", "amount", "key", "day"),
    [
        ("zh_TW", "午餐 120", "午餐", 120, "food", "2026-12-23"),
        ("zh_TW", "昨天搭捷運 35元", "搭捷運", 35, "transport", "2026-12-22"),
        ("zh_TW", "我今天花了250元看電影", "看電影", 250, "entertainment",
         "2026-12-23"),
        ("zh_TW", "打工薪水 6,000", "打工薪水", 6000, "parttime",
         "2026-12-23"),
        ("zh_TW", "12/20 聚餐 800", "聚餐", 800, "food", "2026-12-20"),
        ("zh_TW", "買 iPhone 15 殼 300", "買 iPhone 15 殼", 300, "shopping",
         "2026-12-23"),
        ("zh_TW", "寵物飼料 450", "寵物飼料", 450, "other", "2026-12-23"),
        ("zh_TW", "送花給媽媽 300", "送花給媽媽", 300, "other",
         "2026-12-23"),
        ("vi", "ăn trưa 120", "ăn trưa", 120, "food", "2026-12-23"),
        ("vi", "hôm qua xe buýt 30", "xe buýt", 30, "transport",
         "2026-12-22"),
        ("vi", "trà sữa 50k", "trà sữa", 50000, "food", "2026-12-23"),
        ("vi", "mình vừa mua giày hết 1.200", "mua giày", 1200, "shopping",
         "2026-12-23"),
        ("vi", "3/12 vé tàu 90", "vé tàu", 90, "transport", "2026-12-03"),
        ("en", "I spent 120 on coffee", "coffee", 120, "food", "2026-12-23"),
        ("en", "paid 45.50 for bus", "bus", 45.5, "transport", "2026-12-23"),
    ],
)
def test_records_a_sentence(
    conn: sqlite3.Connection,
    language: str,
    text: str,
    note: str,
    amount: float,
    key: str,
    day: str,
) -> None:
    """Xác nhận câu tự nhiên được tách đúng thành một giao dịch."""
    bot = _bot(conn, language)
    before = _count(bot)
    answer = bot.reply(text, today=TODAY)
    row = _newest(bot)
    assert _count(bot) == before + 1
    assert t("chat.added") in answer
    assert (row["note"], row["amount"], row["key"], row["date"]) == (
        note, amount, key, day,
    )
    assert bot.cache.get_by_id(row["id"]) is not None


def test_records_many_items_and_undo(conn: sqlite3.Connection) -> None:
    """Xác nhận một câu nhiều khoản, ngày dùng chung, hoàn tác hết."""
    bot = _bot(conn)
    before = _count(bot)
    bot.reply("昨天早餐 50，午餐 1,120，公車 30", today=TODAY)
    assert _count(bot) == before + 3
    assert _newest(bot)["date"] == "2026-12-22"
    bot.reply("復原", today=TODAY)
    assert _count(bot) == before
    assert bot.reply("復原", today=TODAY) == t("chat.nothing_to_undo")
    assert _count(bot) == before


def test_learns_from_a_correction(conn: sqlite3.Connection) -> None:
    """Xác nhận sửa danh mục xong thì lần sau đoán theo."""
    bot = _bot(conn)
    bot.reply("寵物飼料 450", today=TODAY)
    assert _newest(bot)["key"] == "other"
    bot.reply("改成購物", today=TODAY)
    assert _newest(bot)["key"] == "shopping"
    bot.reply("寵物玩具 100", today=TODAY)
    assert _newest(bot)["key"] == "shopping"


def test_warns_when_over_budget(conn: sqlite3.Connection) -> None:
    """Xác nhận ghi xong là báo ngay nếu danh mục đã vượt ngân sách."""
    answer = _bot(conn).reply("午餐 120", today=TODAY)
    assert "108.8%" in answer


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("上個月飲食花多少？", "4,230"),
        ("昨天花了多少", "480"),
        ("10月花最多的是什麼", "4,230"),
        ("這個月花最多的是什麼？", "6,405"),
        ("上個月找咖啡", "690"),
        ("吃飯花多少錢", "6,405"),
        ("這個月收入多少", "9,500"),
        ("我還剩多少錢", "-2,275"),
        ("飲食預算還剩多少", "-405"),
        ("每天可以花多少？", "119"),
        ("怎麼省錢？", "4,105"),
        ("月底會花多少", "15,871"),
        ("跟上個月相比如何？", "4,115（+53.7%）"),
        ("跟上個月相比如何？", "214.4%"),
    ],
)
def test_answers_come_from_the_data(
    conn: sqlite3.Connection,
    text: str,
    expected: str,
) -> None:
    """Xác nhận câu trả lời có đúng con số và không ghi gì thêm."""
    bot = _bot(conn)
    before = _count(bot)
    assert expected in bot.reply(text, today=TODAY)
    assert _count(bot) == before


def test_afford_uses_budget_and_balance(conn: sqlite3.Connection) -> None:
    """Xác nhận ba mức trả lời cho câu hỏi có nên mua không."""
    bot = _bot(conn)
    before = _count(bot)
    careful = bot.reply("可以買 500 的書嗎？", today=TODAY)
    assert t("chat.afford_careful", amount="500") in careful
    over = bot.reply("可以買 2000 的鞋子嗎", today=TODAY)
    assert t("chat.afford_no", amount="2,000") in over
    assert _count(bot) == before
    bot.reply("打工薪水 9000", today=TODAY)
    good = bot.reply("可以買 500 的書嗎？", today=TODAY)
    assert t("chat.afford_yes", amount="500") in good


def test_sets_a_budget(conn: sqlite3.Connection) -> None:
    """Xác nhận đặt hạn mức bằng chat và hỏi lại khi thiếu danh mục."""
    bot = _bot(conn)
    bot.reply("飲食預算設成 7000", today=TODAY)
    limits = {
        row["category_key"]: row["limit"]
        for row in get_budget_status(conn, bot.user_id, "2026-12")
    }
    assert limits["food"] == 7000
    assert bot.reply("預算 7000", today=TODAY) == t("chat.need_category")
    bot.reply("飲食預算 9000 夠嗎", today=TODAY)
    status = get_budget_status(conn, bot.user_id, "2026-12")
    assert 9000 not in [row["limit"] for row in status]


def test_finds_custom_category_by_name(conn: sqlite3.Connection) -> None:
    """Xác nhận danh mục tự tạo cũng gọi tên được."""
    bot = _bot(conn)
    category_id = add_category(conn, bot.user_id, "寵物", "expense")
    bot.reply("寵物 300", today=TODAY)
    assert _newest(bot)["category_id"] == category_id


@pytest.mark.parametrize(
    "text",
    ["", "   ", "???", "你好", "'; DROP TABLE users; --", "午餐", "0"],
)
def test_unclear_text_changes_nothing(
    conn: sqlite3.Connection,
    text: str,
) -> None:
    """Xác nhận câu không rõ chỉ nhận hướng dẫn."""
    bot = _bot(conn)
    before = _count(bot)
    assert bot.reply(text, today=TODAY) == t("chat.help")
    assert _count(bot) == before


def test_asks_for_missing_or_wrong_parts(conn: sqlite3.Connection) -> None:
    """Xác nhận thiếu nội dung hoặc sai ngày thì hỏi lại, không ghi."""
    bot = _bot(conn)
    before = _count(bot)
    assert bot.reply("120", today=TODAY) == t("chat.need_note", amount="120")
    answer = bot.reply("2026-13-45 午餐 80", today=TODAY)
    assert answer == t("error.invalid_date")
    assert _count(bot) == before


def test_message_reads_periods() -> None:
    """Xác nhận các khoảng thời gian, kể cả qua năm."""
    january = date(2026, 1, 5)
    message = Message("last month", january)
    assert (message.start, message.end) == (
        date(2025, 12, 1), date(2025, 12, 31),
    )
    assert Message("12月花多少", january).start == date(2025, 12, 1)
    week = Message("上週花多少", TODAY)
    assert (week.start, week.end) == (date(2026, 12, 14), date(2026, 12, 20))
