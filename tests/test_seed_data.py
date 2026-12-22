from datetime import date
from pathlib import Path

import pytest

from ai_assistant import analyze
from auth import get_user_language
from database import get_connection, init_db
from seed_data import seed
from sorting_search import benchmark_keyword
from transactions import list_transactions, load_search_cache


@pytest.mark.parametrize(
    "today",
    [date(2026, 12, 23), date(2026, 12, 1), date(2027, 2, 28)],
)
def test_seed_creates_demo_data(tmp_path: Path, today: date) -> None:
    """Xác nhận dữ liệu demo đủ ba tháng, đủ cảnh báo, không ở tương lai."""
    conn = get_connection(str(tmp_path / "seed.db"))
    init_db(conn)
    try:
        user_id = seed(conn, today)
        dates = [row["date"] for row in list_transactions(conn, user_id)]
        assert max(dates) <= today.isoformat()
        assert len({day[:7] for day in dates}) == 3

        alerts = analyze(
            conn,
            user_id,
            today.strftime("%Y-%m"),
            today=today.isoformat(),
        )
        assert len({alert["rule"] for alert in alerts}) >= 4
        cache = load_search_cache(conn, user_id)
        for keyword in ("cà phê", "咖啡", "coffee"):
            assert cache.search(keyword)

        with pytest.raises(ValueError):
            seed(conn, today)
    finally:
        conn.close()


def test_chinese_account_has_no_vietnamese_notes(tmp_path: Path) -> None:
    """Xác nhận tài khoản tiếng Trung dùng ghi chú và ngôn ngữ Trung."""
    conn = get_connection(str(tmp_path / "seed.db"))
    init_db(conn)
    try:
        seed(conn)
        user_id = seed(conn, username="demo_zh")
        assert get_user_language(conn, user_id) == "zh_TW"
        for row in list_transactions(conn, user_id):
            assert any("\u4e00" <= char <= "\u9fff" for char in row["note"])
            assert not set("ăâđêôơưĂÂĐÊÔƠƯ") & set(row["note"])
        assert load_search_cache(conn, user_id).search("咖啡")
    finally:
        conn.close()


def test_benchmark_keyword_returns_timings() -> None:
    """Xác nhận benchmark từ khóa trả đủ số liệu cho từng n."""
    results = benchmark_keyword((50, 100))

    assert list(results) == [50, 100]
    for timings in results.values():
        assert set(timings) == {"build", "index", "linear"}
        assert all(seconds >= 0 for seconds in timings.values())


@pytest.mark.parametrize("sizes", [(), (0,), (True,), ("5",)])
def test_benchmark_keyword_rejects_invalid_sizes(sizes: tuple) -> None:
    """Xác nhận kích thước sai bị từ chối."""
    with pytest.raises(ValueError):
        benchmark_keyword(sizes)
