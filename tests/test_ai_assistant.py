import sqlite3
import unicodedata
from collections.abc import Iterator
from pathlib import Path

import pytest

from ai_assistant import analyze, ask
from budget import get_budget_status, set_budget
from database import init_db
from i18n import format_money, get_language, set_language, t


@pytest.fixture
def db_connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Cung cấp database SQLite tạm cho mỗi bài kiểm thử."""
    conn = sqlite3.connect(tmp_path / "assistant.db")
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
    username: str = "assistant-user",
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
) -> int:
    """Thêm giao dịch bằng SQL trực tiếp."""
    cursor = conn.execute(
        "INSERT INTO transactions "
        "(user_id, category_id, type, amount, date) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, category_id, transaction_type, amount, date),
    )
    transaction_id = cursor.lastrowid
    assert transaction_id is not None
    return transaction_id


def _alerts_for_rule(
    alerts: list[dict[str, str]],
    rule: str,
) -> list[dict[str, str]]:
    """Lọc cảnh báo theo mã luật."""
    return [alert for alert in alerts if alert["rule"] == rule]


def _category_label(name: str, key: str | None) -> str:
    """Trả nhãn danh mục theo ngôn ngữ hiện tại."""
    return t(f"category.{key}") if key is not None else name


def _setup_ask_data(
    conn: sqlite3.Connection,
) -> tuple[int, int, int, int]:
    """Tạo dữ liệu chi tiêu, ngân sách và lịch sử hai tháng."""
    user_id = _create_user(conn)
    food_id = _create_category(conn, user_id, "Food", key="food")
    transport_id = _create_category(
        conn,
        user_id,
        "Transport",
        key="transport",
    )
    custom_id = _create_category(conn, user_id, "Custom")
    set_budget(conn, user_id, food_id, "2026-01", 100.0)
    set_budget(conn, user_id, transport_id, "2026-01", 100.0)
    set_budget(conn, user_id, custom_id, "2026-01", 500.0)
    _add_transaction(conn, user_id, food_id, 100.0, "2025-12-10")
    _add_transaction(conn, user_id, food_id, 150.0, "2026-01-10")
    _add_transaction(conn, user_id, transport_id, 100.0, "2025-12-11")
    _add_transaction(conn, user_id, transport_id, 50.0, "2026-01-11")
    _add_transaction(conn, user_id, custom_id, 300.0, "2026-01-12")
    return user_id, food_id, transport_id, custom_id


def _setup_comparison_data(
    conn: sqlite3.Connection,
    trend: str,
) -> tuple[int, int]:
    """Tạo tháng hiện tại, tháng trước và danh mục chỉ có tháng này."""
    user_id = _create_user(conn)
    food_id = _create_category(conn, user_id, "Food", key="food")
    other_id = _create_category(conn, user_id, "Transport", key="transport")
    current_only_id = _create_category(conn, user_id, "Current only")
    if trend == "up":
        food_current = 150.0
        other_current = 120.0
    else:
        food_current = 50.0
        other_current = 110.0
    _add_transaction(conn, user_id, food_id, 100.0, "2025-12-10")
    _add_transaction(conn, user_id, food_id, food_current, "2026-01-10")
    _add_transaction(conn, user_id, other_id, 100.0, "2025-12-11")
    _add_transaction(conn, user_id, other_id, other_current, "2026-01-11")
    _add_transaction(conn, user_id, current_only_id, 500.0, "2026-01-12")
    return user_id, food_id


def _expected_budget_answer(
    conn: sqlite3.Connection,
    user_id: int,
    month: str,
) -> str:
    """Dựng câu trả lời ngân sách theo thứ tự trạng thái."""
    statuses = get_budget_status(conn, user_id, month)
    lines = [
        t(
            "answer.remaining_budget",
            category=_category_label(
                str(status["category"]),
                status["category_key"],
            ),
            remaining=format_money(float(status["remaining"])),
        )
        for status in statuses
    ]
    return "\n".join(lines)


def _table_counts(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """Đếm giao dịch, ngân sách và danh mục."""
    row = conn.execute(
        "SELECT "
        "(SELECT COUNT(*) FROM transactions), "
        "(SELECT COUNT(*) FROM budgets), "
        "(SELECT COUNT(*) FROM categories)"
    ).fetchone()
    assert row is not None
    return row[0], row[1], row[2]


@pytest.mark.parametrize(
    ("amount", "has_r1", "has_r2"),
    [
        (79.99, False, False),
        (80.0, True, False),
        (100.0, True, False),
        (100.01, False, True),
    ],
)
def test_analyze_r1_and_r2_use_budget_status(
    db_connection: sqlite3.Connection,
    amount: float,
    has_r1: bool,
    has_r2: bool,
) -> None:
    """Xác nhận R1 và R2 dựa trên các ngưỡng trạng thái ngân sách."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        amount,
        "2026-01-10",
    )

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r1 = _alerts_for_rule(alerts, "R1")
    r2 = _alerts_for_rule(alerts, "R2")

    assert bool(r1) is has_r1
    assert bool(r2) is has_r2
    if has_r1:
        assert r1[0]["severity"] == "warning"
        assert r1[0]["message"] == t(
            "alert.near_budget",
            category="Food",
            percent=round(amount, 1),
        )
    if has_r2:
        assert r2[0]["severity"] == "critical"
        assert r2[0]["message"] == t(
            "alert.over_budget",
            category="Food",
            percent=round(amount, 1),
        )


def test_analyze_r3_uses_calendar_previous_month_and_strict_threshold(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận R3 so sánh với tháng lịch liền trước, kể cả qua năm."""
    user_id = _create_user(db_connection)
    food_id = _create_category(db_connection, user_id, "Food")
    current_only_id = _create_category(
        db_connection,
        user_id,
        "Current only",
    )
    _add_transaction(db_connection, user_id, food_id, 100.0, "2025-12-10")
    _add_transaction(db_connection, user_id, food_id, 130.0, "2026-01-10")

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    assert _alerts_for_rule(alerts, "R3") == []

    _add_transaction(db_connection, user_id, food_id, 1.0, "2026-01-11")
    _add_transaction(
        db_connection,
        user_id,
        current_only_id,
        500.0,
        "2026-01-12",
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r3 = _alerts_for_rule(alerts, "R3")

    assert len(r3) == 1
    assert r3[0]["severity"] == "warning"
    assert r3[0]["message"] == t(
        "alert.spike",
        category="Food",
        percent=31.0,
    )


def test_analyze_r4_uses_strict_category_share_threshold(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận R4 chỉ áp dụng khi tỷ trọng vượt quá 40%."""
    user_id = _create_user(db_connection)
    category_a = _create_category(db_connection, user_id, "A")
    category_b = _create_category(db_connection, user_id, "B")
    _add_transaction(db_connection, user_id, category_a, 40.0, "2026-01-10")
    _add_transaction(db_connection, user_id, category_b, 60.0, "2026-01-11")

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    message_a_at_40 = t(
        "alert.dominant",
        category="A",
        percent=40.0,
    )
    assert all(
        alert["message"] != message_a_at_40
        for alert in _alerts_for_rule(alerts, "R4")
    )

    db_connection.execute(
        "UPDATE transactions SET amount = ? "
        "WHERE user_id = ? AND category_id = ?",
        (41.0, user_id, category_a),
    )
    db_connection.execute(
        "UPDATE transactions SET amount = ? "
        "WHERE user_id = ? AND category_id = ?",
        (59.0, user_id, category_b),
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r4_a = [
        alert
        for alert in _alerts_for_rule(alerts, "R4")
        if alert["message"]
        == t("alert.dominant", category="A", percent=41.0)
    ]
    assert len(r4_a) == 1
    assert r4_a[0]["severity"] == "info"


def test_analyze_returns_empty_when_there_is_no_expense(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận không có chi tiêu thì không có cảnh báo."""
    user_id = _create_user(db_connection)

    assert analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    ) == []


def test_analyze_r5_compares_expenses_with_income(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận R5 chỉ báo khi tổng chi lớn hơn tổng thu."""
    user_id = _create_user(db_connection)
    expense_id = _create_category(db_connection, user_id, "Food")
    income_id = _create_category(
        db_connection,
        user_id,
        "Salary",
        category_type="income",
    )
    expense_transaction_id = _add_transaction(
        db_connection,
        user_id,
        expense_id,
        101.0,
        "2026-01-10",
    )
    income_transaction_id = _add_transaction(
        db_connection,
        user_id,
        income_id,
        100.0,
        "2026-01-11",
        transaction_type="income",
    )

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r5 = _alerts_for_rule(alerts, "R5")
    assert len(r5) == 1
    assert r5[0]["severity"] == "critical"
    assert r5[0]["message"] == t(
        "alert.expense_over_income",
        diff=format_money(1.0),
    )

    db_connection.execute(
        "UPDATE transactions SET amount = ? WHERE id = ?",
        (100.0, expense_transaction_id),
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    assert _alerts_for_rule(alerts, "R5") == []

    db_connection.execute(
        "DELETE FROM transactions WHERE id = ?",
        (income_transaction_id,),
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r5 = _alerts_for_rule(alerts, "R5")
    assert len(r5) == 1
    assert r5[0]["message"] == t(
        "alert.expense_over_income",
        diff=format_money(100.0),
    )


def test_analyze_r6_forecasts_only_current_month_and_non_over_budgets(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận R6 dự báo đúng và chỉ cho tháng hiện tại chưa over."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    transaction_id = _add_transaction(
        db_connection,
        user_id,
        category_id,
        100.0,
        "2026-01-10",
    )
    set_budget(db_connection, user_id, category_id, "2026-01", 300.0)

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-01-10",
    )
    r6 = _alerts_for_rule(alerts, "R6")
    assert len(r6) == 1
    assert r6[0]["severity"] == "warning"
    assert r6[0]["message"] == t(
        "alert.forecast_over",
        category="Food",
        forecast=format_money(310.0),
        limit=format_money(300.0),
    )

    db_connection.execute(
        "UPDATE transactions SET amount = ? WHERE id = ?",
        (96.0, transaction_id),
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-01-10",
    )
    assert _alerts_for_rule(alerts, "R6") == []

    db_connection.execute(
        "UPDATE transactions SET amount = ? WHERE id = ?",
        (100.0, transaction_id),
    )
    set_budget(db_connection, user_id, category_id, "2026-01", 310.0)
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-01-10",
    )
    assert _alerts_for_rule(alerts, "R6") == []

    set_budget(db_connection, user_id, category_id, "2026-01", 120.0)
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-01-10",
    )
    assert _alerts_for_rule(alerts, "R1")
    r6 = _alerts_for_rule(alerts, "R6")
    assert len(r6) == 1
    assert r6[0]["message"] == t(
        "alert.forecast_over",
        category="Food",
        forecast=format_money(310.0),
        limit=format_money(120.0),
    )

    set_budget(db_connection, user_id, category_id, "2026-01", 90.0)
    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-01-10",
    )
    assert _alerts_for_rule(alerts, "R2")
    assert _alerts_for_rule(alerts, "R6") == []

    set_budget(db_connection, user_id, category_id, "2026-02", 120.0)
    _add_transaction(
        db_connection,
        user_id,
        category_id,
        100.0,
        "2026-02-10",
    )
    alerts = analyze(
        db_connection,
        user_id,
        "2026-02",
        today="2026-01-10",
    )
    assert _alerts_for_rule(alerts, "R6") == []


def test_analyze_orders_alerts_by_severity_then_rule_then_category_id(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cảnh báo sắp theo severity, rule và mã danh mục."""
    user_id = _create_user(db_connection)
    category_a = _create_category(db_connection, user_id, "A")
    category_b = _create_category(db_connection, user_id, "B")
    income_id = _create_category(
        db_connection,
        user_id,
        "Income",
        category_type="income",
    )
    set_budget(db_connection, user_id, category_a, "2026-01", 100.0)
    set_budget(db_connection, user_id, category_b, "2026-01", 100.0)
    _add_transaction(db_connection, user_id, category_a, 101.0, "2026-01-10")
    _add_transaction(db_connection, user_id, category_b, 80.0, "2026-01-11")
    _add_transaction(db_connection, user_id, category_a, 75.0, "2025-12-10")
    _add_transaction(
        db_connection,
        user_id,
        income_id,
        50.0,
        "2026-01-12",
        transaction_type="income",
    )

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )

    assert [alert["rule"] for alert in alerts] == [
        "R2",
        "R5",
        "R1",
        "R3",
        "R4",
        "R4",
    ]


def test_analyze_orders_same_rule_by_category_id(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận cùng luật thì mã danh mục nhỏ hơn đứng trước."""
    user_id = _create_user(db_connection)
    first_category = _create_category(db_connection, user_id, "Zulu")
    second_category = _create_category(db_connection, user_id, "Alpha")
    for category_id in (first_category, second_category):
        set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
        _add_transaction(
            db_connection,
            user_id,
            category_id,
            80.0,
            "2026-01-10",
        )

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    r1 = _alerts_for_rule(alerts, "R1")

    assert [alert["message"] for alert in r1] == [
        t("alert.near_budget", category="Zulu", percent=80.0),
        t("alert.near_budget", category="Alpha", percent=80.0),
    ]


def test_analyze_alert_dicts_have_exact_keys_and_valid_severity(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận mỗi cảnh báo có đúng ba khóa và severity hợp lệ."""
    user_id = _create_user(db_connection)
    category_id = _create_category(db_connection, user_id, "Food")
    set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
    _add_transaction(db_connection, user_id, category_id, 80.0, "2026-01-10")

    alerts = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )

    assert alerts
    for alert in alerts:
        assert set(alert) == {"rule", "severity", "message"}
        assert alert["severity"] in {"info", "warning", "critical"}


def test_analyze_isolates_other_users(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận ngân sách và giao dịch người khác không tạo cảnh báo."""
    user_id = _create_user(db_connection, "current-user")
    other_user_id = _create_user(db_connection, "other-user")
    other_category = _create_category(
        db_connection,
        other_user_id,
        "Other food",
    )
    set_budget(db_connection, other_user_id, other_category, "2026-01", 100.0)
    _add_transaction(
        db_connection,
        other_user_id,
        other_category,
        150.0,
        "2026-01-10",
    )

    assert analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    ) == []


def test_analyze_translates_default_and_custom_category_names(
    db_connection: sqlite3.Connection,
    restore_language: None,
) -> None:
    """Xác nhận nhãn mặc định được dịch còn danh mục tự tạo giữ tên."""
    user_id = _create_user(db_connection)
    food_id = _create_category(
        db_connection,
        user_id,
        "Food",
        key="food",
    )
    custom_id = _create_category(db_connection, user_id, "Custom")
    for category_id in (food_id, custom_id):
        set_budget(db_connection, user_id, category_id, "2026-01", 100.0)
        _add_transaction(
            db_connection,
            user_id,
            category_id,
            80.0,
            "2026-01-10",
        )

    set_language("vi")
    alerts_vi = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    messages_vi = [
        alert["message"] for alert in _alerts_for_rule(alerts_vi, "R1")
    ]
    assert messages_vi == [
        t("alert.near_budget", category=t("category.food"), percent=80.0),
        t("alert.near_budget", category="Custom", percent=80.0),
    ]

    set_language("en")
    alerts_en = analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    messages_en = [
        alert["message"] for alert in _alerts_for_rule(alerts_en, "R1")
    ]
    assert messages_en == [
        t("alert.near_budget", category=t("category.food"), percent=80.0),
        t("alert.near_budget", category="Custom", percent=80.0),
    ]


@pytest.mark.parametrize(
    ("invalid_field", "invalid_value"),
    [
        ("month", "2026-1"),
        ("month", None),
        ("user_id", 0),
        ("user_id", True),
        ("user_id", "1"),
        ("today", "2026-1-5"),
    ],
)
def test_analyze_rejects_invalid_arguments(
    db_connection: sqlite3.Connection,
    invalid_field: str,
    invalid_value: object,
) -> None:
    """Xác nhận analyze từ chối tháng, mã người dùng và ngày sai."""
    user_id = _create_user(db_connection)
    target_user_id: object = user_id
    month: object = "2026-01"
    today: object = "2026-03-01"
    if invalid_field == "month":
        month = invalid_value
    elif invalid_field == "user_id":
        target_user_id = invalid_value
    else:
        today = invalid_value

    with pytest.raises(ValueError):
        analyze(
            db_connection,
            target_user_id,
            month,
            today=today,
        )


@pytest.mark.parametrize(
    ("question",),
    [
        ("Which category have I spent the most on?",),
        ("Tháng này tôi chi nhiều nhất cho gì?",),
        ("這個月花最多的是什麼？",),
        ("SPENT THE MOST",),
    ],
)
def test_ask_recognizes_top_category_keywords_in_all_languages(
    db_connection: sqlite3.Connection,
    question: str,
    restore_language: None,
) -> None:
    """Xác nhận từ khóa chi nhiều nhất nhận diện cả ba ngôn ngữ."""
    user_id, _, _, _ = _setup_ask_data(db_connection)
    set_language("en")

    answer = ask(
        db_connection,
        user_id,
        question,
        today="2026-01-20",
    )

    assert answer == t(
        "answer.top_category",
        category="Custom",
        amount=format_money(300.0),
        percent=60.0,
    )


@pytest.mark.parametrize(
    ("language", "question"),
    [
        ("en", "budget"),
        ("vi", "ngân sách"),
        ("zh_TW", "預算"),
    ],
)
def test_ask_budget_returns_one_localized_line_per_current_budget(
    db_connection: sqlite3.Connection,
    language: str,
    question: str,
    restore_language: None,
) -> None:
    """Xác nhận câu hỏi ngân sách trả các dòng theo thứ tự trạng thái."""
    user_id, _, _, _ = _setup_ask_data(db_connection)
    set_language(language)

    answer = ask(
        db_connection,
        user_id,
        question,
        today="2026-01-20",
    )

    assert answer == _expected_budget_answer(
        db_connection,
        user_id,
        "2026-01",
    )


def test_ask_budget_without_spending_shows_full_limit(
    db_connection: sqlite3.Connection,
    restore_language: None,
) -> None:
    """Xác nhận ngân sách không có chi tiêu vẫn hiển thị toàn hạn mức."""
    user_id = _create_user(db_connection)
    food_id = _create_category(
        db_connection,
        user_id,
        "Food",
        key="food",
    )
    set_budget(db_connection, user_id, food_id, "2026-01", 100.0)
    set_language("vi")

    answer = ask(
        db_connection,
        user_id,
        "budget",
        today="2026-01-20",
    )

    assert answer == _expected_budget_answer(
        db_connection,
        user_id,
        "2026-01",
    )
    assert answer != t("chart.no_data")


@pytest.mark.parametrize(
    ("language", "question"),
    [
        ("en", "last month"),
        ("vi", "tháng trước"),
        ("zh_TW", "上個月"),
    ],
)
@pytest.mark.parametrize("trend", ["up", "down"])
def test_ask_compare_returns_largest_absolute_change(
    db_connection: sqlite3.Connection,
    language: str,
    question: str,
    trend: str,
    restore_language: None,
) -> None:
    """Xác nhận so sánh chọn thay đổi lớn nhất và bỏ qua tháng trước bằng 0."""
    user_id, food_id = _setup_comparison_data(db_connection, trend)
    set_language(language)

    answer = ask(
        db_connection,
        user_id,
        question,
        today="2026-01-20",
    )

    assert answer == t(
        "answer.compare",
        category=t("category.food"),
        direction=t(f"answer.{trend}"),
        percent=50.0,
    )


def test_ask_compare_when_current_month_has_no_expense(
    db_connection: sqlite3.Connection,
    restore_language: None,
) -> None:
    """Xác nhận tháng không chi được so với tổng chi tháng trước."""
    user_id = _create_user(db_connection)
    food_id = _create_category(db_connection, user_id, "Food", key="food")
    set_language("vi")
    _add_transaction(
        db_connection,
        user_id,
        food_id,
        100.0,
        "2025-12-10",
    )

    answer = ask(
        db_connection,
        user_id,
        "last month",
        today="2026-01-20",
    )

    assert answer == t(
        "answer.compare",
        category=t("category.food"),
        direction=t("answer.down"),
        percent=100.0,
    )


def test_ask_keyword_priority_prefers_compare_then_budget(
    db_connection: sqlite3.Connection,
    restore_language: None,
) -> None:
    """Xác nhận so sánh ưu tiên ngân sách và ngân sách ưu tiên top category."""
    user_id, _, _, _ = _setup_ask_data(db_connection)

    compare_answer = ask(
        db_connection,
        user_id,
        "budget and last month",
        today="2026-01-20",
    )
    assert compare_answer == t(
        "answer.compare",
        category=t("category.food"),
        direction=t("answer.up"),
        percent=50.0,
    )

    budget_answer = ask(
        db_connection,
        user_id,
        "budget and spent the most",
        today="2026-01-20",
    )
    assert budget_answer == _expected_budget_answer(
        db_connection,
        user_id,
        "2026-01",
    )


@pytest.mark.parametrize(
    ("language", "question"),
    [
        ("en", "last month"),
        ("vi", "ngân sách"),
        ("zh_TW", "花最多"),
    ],
)
def test_ask_returns_no_data_message_when_answer_data_is_missing(
    db_connection: sqlite3.Connection,
    language: str,
    question: str,
    restore_language: None,
) -> None:
    """Xác nhận câu hỏi đã nhận diện nhưng không có dữ liệu trả no-data."""
    user_id = _create_user(db_connection)
    set_language(language)

    assert ask(
        db_connection,
        user_id,
        question,
        today="2026-01-20",
    ) == t("chart.no_data")


@pytest.mark.parametrize("question", ["unknown request", ""])
def test_ask_returns_unknown_for_unrecognized_questions(
    db_connection: sqlite3.Connection,
    question: str,
    restore_language: None,
) -> None:
    """Xác nhận câu hỏi không nhận ra trả bản dịch unknown."""
    user_id = _create_user(db_connection)

    assert ask(
        db_connection,
        user_id,
        question,
        today="2026-01-20",
    ) == t("answer.unknown")


@pytest.mark.parametrize("question", [None, 42])
def test_ask_rejects_non_string_questions(
    db_connection: sqlite3.Connection,
    question: object,
) -> None:
    """Xác nhận question không phải chuỗi gây ValueError."""
    user_id = _create_user(db_connection)

    with pytest.raises(ValueError):
        ask(
            db_connection,
            user_id,
            question,
            today="2026-01-20",
        )


@pytest.mark.parametrize("today", ["2026-1-5", "", 20260120])
def test_ask_rejects_invalid_today(
    db_connection: sqlite3.Connection,
    today: object,
) -> None:
    """Xác nhận ask từ chối ngày hiện tại sai định dạng."""
    user_id = _create_user(db_connection)

    with pytest.raises(ValueError):
        ask(
            db_connection,
            user_id,
            "budget",
            today=today,
        )


def test_ask_matches_decomposed_unicode_keywords(
    db_connection: sqlite3.Connection,
    restore_language: None,
) -> None:
    """Xác nhận từ khóa NFD cho cùng kết quả với dạng NFC."""
    user_id, _, _, _ = _setup_ask_data(db_connection)
    set_language("vi")
    nfc_question = "ngân sách"
    nfd_question = unicodedata.normalize("NFD", nfc_question)

    nfc_answer = ask(
        db_connection,
        user_id,
        nfc_question,
        today="2026-01-20",
    )
    nfd_answer = ask(
        db_connection,
        user_id,
        nfd_question,
        today="2026-01-20",
    )

    assert nfc_answer == _expected_budget_answer(
        db_connection,
        user_id,
        "2026-01",
    )
    assert nfd_answer == nfc_answer


def test_ask_top_category_breaks_ties_by_category_id(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận top category hòa điểm chọn mã danh mục nhỏ hơn."""
    user_id = _create_user(db_connection)
    first_category_id = _create_category(
        db_connection,
        user_id,
        "First",
    )
    second_category_id = _create_category(
        db_connection,
        user_id,
        "Second",
    )
    _add_transaction(
        db_connection,
        user_id,
        first_category_id,
        100.0,
        "2026-01-10",
    )
    _add_transaction(
        db_connection,
        user_id,
        second_category_id,
        100.0,
        "2026-01-11",
    )

    answer = ask(
        db_connection,
        user_id,
        "spent the most",
        today="2026-01-20",
    )

    assert answer == t(
        "answer.top_category",
        category="First",
        amount=format_money(100.0),
        percent=50.0,
    )


def test_analyze_and_ask_do_not_modify_database(
    db_connection: sqlite3.Connection,
) -> None:
    """Xác nhận hai hàm chỉ đọc không thay đổi bảng nghiệp vụ."""
    user_id, _, _, _ = _setup_ask_data(db_connection)
    before = _table_counts(db_connection)

    analyze(
        db_connection,
        user_id,
        "2026-01",
        today="2026-03-01",
    )
    ask(
        db_connection,
        user_id,
        "spent the most",
        today="2026-01-20",
    )

    assert _table_counts(db_connection) == before
