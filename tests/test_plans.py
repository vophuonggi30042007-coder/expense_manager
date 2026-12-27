import sqlite3
from collections.abc import Iterator
from datetime import date

import pytest

from auth import register
from database import get_connection, init_db
from goals import add_goal, delete_goal, deposit, list_goals
from recurring import (
    add_recurring,
    delete_recurring,
    list_recurring,
    run_recurring,
)
from seed_data import seed
from stats import total_by_month
from transactions import list_transactions, load_search_cache


@pytest.fixture
def account() -> Iterator[tuple[sqlite3.Connection, int, int, int]]:
    """Cung cấp người dùng trống, danh mục chi và danh mục thu."""
    conn = get_connection(":memory:")
    init_db(conn)
    user_id = register(conn, "alice", "secret123")
    ids = {
        row["key"]: row["id"]
        for row in conn.execute("SELECT id, key FROM categories")
    }
    yield conn, user_id, ids["other"], ids["salary"]
    conn.close()


def _dates(conn: sqlite3.Connection, user_id: int) -> list[str]:
    """Ngày của các giao dịch, cũ trước."""
    return sorted(row["date"] for row in list_transactions(conn, user_id))


def test_recurring_waits_for_the_next_date(account: tuple) -> None:
    """Xác nhận ngày đã qua thì chờ tháng sau, đúng hôm nay thì ghi luôn."""
    conn, user_id, rent, salary = account
    today = date(2026, 12, 23)
    cache = load_search_cache(conn, user_id)
    add_recurring(conn, user_id, rent, 5000, "房租", 5, today)
    add_recurring(conn, user_id, salary, 9000, "薪水", 23, today)
    assert run_recurring(conn, user_id, today, cache) == 1
    assert run_recurring(conn, user_id, today, cache) == 0
    row = cache.search("薪水")[0]
    assert (row["type"], row["date"]) == ("income", "2026-12-23")
    next_dates = [r["next"] for r in list_recurring(conn, user_id, today)]
    assert next_dates == [date(2027, 1, 5), date(2027, 1, 23)]


def test_recurring_catches_up_and_handles_short_months(
    account: tuple,
) -> None:
    """Xác nhận ghi bù tháng không mở app; ngày 31 thành cuối tháng."""
    conn, user_id, rent, _salary = account
    add_recurring(conn, user_id, rent, 5000, None, 31, date(2026, 12, 23))
    assert run_recurring(conn, user_id, date(2027, 3, 1)) == 3
    assert _dates(conn, user_id) == ["2026-12-31", "2027-01-31", "2027-02-28"]


def test_deleting_recurring_keeps_transactions(account: tuple) -> None:
    """Xác nhận ngừng lặp lại không xóa giao dịch, không xóa của người khác."""
    conn, user_id, rent, _salary = account
    today = date(2026, 12, 23)
    key = add_recurring(conn, user_id, rent, 5000, None, 23, today)
    run_recurring(conn, user_id, today)
    assert not delete_recurring(conn, user_id + 1, key)
    assert delete_recurring(conn, user_id, key)
    assert run_recurring(conn, user_id, date(2027, 5, 1)) == 0
    assert len(_dates(conn, user_id)) == 1


@pytest.mark.parametrize(
    ("amount", "day"), [(0, 5), (-1, 5), (10, 0), (10, 32), (10, True)]
)
def test_recurring_rejects_bad_input(
    account: tuple,
    amount: float,
    day: int,
) -> None:
    """Xác nhận số tiền và ngày sai bị từ chối."""
    conn, user_id, rent, _salary = account
    with pytest.raises(ValueError):
        add_recurring(
            conn, user_id, rent, amount, None, day, date(2026, 12, 23)
        )


def test_goal_progress(account: tuple) -> None:
    """Xác nhận 10.000 trong 5 tháng, kể cả lúc chậm, trễ và xong."""
    conn, user_id, _rent, _salary = account
    today = date(2026, 12, 23)
    key = add_goal(conn, user_id, "旅行", 10000, 5, today)
    goal = list_goals(conn, user_id, today)[0]
    assert (goal["monthly"], goal["months_left"]) == (2000, 5)
    assert (goal["percent"], goal["status"]) == (0, "on_track")

    deposit(conn, user_id, key, 3000)
    february = list_goals(conn, user_id, date(2027, 2, 1))[0]
    assert (february["percent"], february["status"]) == (30, "behind")
    assert (february["monthly"], february["months_left"]) == (2334, 3)
    assert list_goals(conn, user_id, date(2027, 5, 1))[0]["status"] == "late"

    deposit(conn, user_id, key, 7000)
    done = list_goals(conn, user_id, today)[0]
    assert (done["percent"], done["status"]) == (100, "done")
    assert not delete_goal(conn, user_id + 1, key)
    assert delete_goal(conn, user_id, key)
    assert list_goals(conn, user_id, today) == []


@pytest.mark.parametrize(
    ("name", "target", "months"),
    [("", 10, 1), ("a", 0, 1), ("a", 10, 0), ("a", 10, 121), ("a", 10, True)],
)
def test_goal_rejects_bad_input(
    account: tuple,
    name: str,
    target: float,
    months: int,
) -> None:
    """Xác nhận mục tiêu thiếu tên, tiền hoặc số tháng sai bị từ chối."""
    conn, user_id, _rent, _salary = account
    with pytest.raises(ValueError):
        add_goal(conn, user_id, name, target, months, date(2026, 12, 23))


def test_demo_data_can_cover_a_year() -> None:
    """Xác nhận dữ liệu mẫu cả năm, hai tháng gần nhất không đổi."""
    conn = get_connection(":memory:")
    init_db(conn)
    user_id = seed(conn, date(2026, 12, 23), "demo_zh", 12)
    totals = dict(total_by_month(conn, user_id, "2026", "expense"))
    assert len(totals) == 12
    assert len(set(totals.values())) > 8
    assert (totals["2026-12"], totals["2026-11"]) == (11775, 7660)
    conn.close()
