"""Cầu nối cho bản web: gọi các module Python của ứng dụng trong trình duyệt.

Bản web dùng lại nguyên code tìm kiếm, sắp xếp, SQL và AI. Chỉ phần màn hình
được viết lại bằng HTML, vì Tkinter không chạy trong trình duyệt.
"""

import hashlib
import json
import random
import sqlite3
import time
from collections.abc import Callable
from datetime import date, timedelta


def _pbkdf2_hmac(
    name: str,
    password: bytes,
    salt: bytes,
    iterations: int,
) -> bytes:
    """Bản Python của PBKDF2, vì Python trong trình duyệt không có sẵn."""
    size = hashlib.new(name).block_size
    if len(password) > size:
        password = hashlib.new(name, password).digest()
    key = password.ljust(size, b"\x00")
    # Băm sẵn hai khóa rồi chép lại, nhanh hơn tạo HMAC mới mỗi vòng.
    inner = hashlib.new(name, bytes(byte ^ 0x36 for byte in key))
    outer = hashlib.new(name, bytes(byte ^ 0x5C for byte in key))

    def mac(data: bytes) -> bytes:
        """Tính một lần HMAC."""
        first, second = inner.copy(), outer.copy()
        first.update(data)
        second.update(first.digest())
        return second.digest()

    block = mac(salt + b"\x00\x00\x00\x01")
    result = int.from_bytes(block, "big")
    for _ in range(iterations - 1):
        block = mac(block)
        result ^= int.from_bytes(block, "big")
    return result.to_bytes(len(block), "big")


if not hasattr(hashlib, "pbkdf2_hmac"):
    hashlib.pbkdf2_hmac = _pbkdf2_hmac

import auth
from ai_assistant import analyze
from budget import get_budget_status, set_budget
from category_ai import build_predictor
from chat_ai import ChatAssistant
from chat_answers import compare_total
from database import get_connection, init_db
from export import export_csv
from goals import add_goal, delete_goal, deposit, list_goals
from i18n import format_date, format_money, get_language, set_language, t
from receipt import read_invoice, read_text
from recurring import (
    add_recurring,
    delete_recurring,
    list_recurring,
    run_recurring,
)
from seed_data import ACCOUNTS, PASSWORD, seed
from sorting_search import (
    binary_search_by_date,
    linear_search,
    slice_by_date,
    sort_transactions,
)
from stats import monthly_summary, total_by_category, total_by_month
from transactions import (
    add_transaction,
    delete_transaction,
    load_search_cache,
    update_transaction,
)
from ui.forms import (
    category_label,
    is_valid_date,
    month_options,
    parse_amount,
    shift_month,
    validate_login,
    validate_registration,
)


# JavaScript chép file này vào IndexedDB nên tải lại trang vẫn còn.
_accounts = get_connection("/app/accounts.db")
init_db(_accounts)
_saved_changes = _accounts.total_changes
_conn = _user_id = _cache = _chat = None
_messages: list[dict] = []


def _open(conn: sqlite3.Connection, user_id: int, username: str) -> dict:
    """Mở dữ liệu của một người dùng cho mọi màn hình."""
    global _conn, _user_id, _cache, _chat, _messages
    _conn = conn
    _user_id = user_id
    _cache = load_search_cache(conn, user_id)
    _chat = ChatAssistant(conn, user_id, _cache)
    _messages = []
    return {
        "recorded": run_recurring(conn, user_id, date.today(), _cache),
        "username": username,
        "language": get_language(),
        "demo": conn is not _accounts,
    }


def demo(username: str = "demo_zh") -> dict:
    """Mở tài khoản mẫu trong bộ nhớ, luôn là dữ liệu ban đầu."""
    conn = get_connection(":memory:")
    init_db(conn)
    # Mật khẩu mẫu ai cũng biết nên không cần băm nhiều vòng.
    iterations, auth._PBKDF2_ITERATIONS = auth._PBKDF2_ITERATIONS, 1
    try:
        user_id = seed(conn, username=username, months=12)
    finally:
        auth._PBKDF2_ITERATIONS = iterations
    _seed_plans(conn, user_id)
    return _open(conn, user_id, username)


def _seed_plans(conn: sqlite3.Connection, user_id: int) -> None:
    """Thêm khoản lặp lại và mục tiêu mẫu, chưa ghi vào tháng này."""
    ids = {
        row["key"]: row["id"]
        for row in conn.execute(
            "SELECT id, key FROM categories WHERE user_id = ?", (user_id,)
        )
    }
    today = date.today()
    month_end = date.fromisoformat(
        f"{shift_month(_this_month(), 1)}-01"
    ) - timedelta(days=1)
    for key, amount, note, day in (
        ("other", 4500, "房租", 5),
        ("other", 499, "手機費", 12),
        ("parttime", 6000, "打工薪水", 15),
    ):
        add_recurring(conn, user_id, ids[key], amount, note, day, month_end)
    goal_id = add_goal(conn, user_id, "日本旅行", 10000, 5, today)
    deposit(conn, user_id, goal_id, 3000)


def sign_in(username: str, password: str) -> dict:
    """Đăng nhập tài khoản riêng hoặc tài khoản mẫu."""
    username = username.strip()
    error = validate_login(username, password)
    if error:
        return {"error": error}
    if username in ACCOUNTS and password == PASSWORD:
        return demo(username)
    user_id = auth.login(_accounts, username, password)
    if user_id is None:
        return {"error": "error.login_failed"}
    set_language(auth.get_user_language(_accounts, user_id))
    return _open(_accounts, user_id, username)


def sign_up(username: str, password: str, confirm: str) -> dict:
    """Tạo tài khoản riêng rồi đăng nhập luôn."""
    username = username.strip()
    error = validate_registration(username, password, confirm)
    if error:
        return {"error": error}
    taken = _accounts.execute(
        "SELECT 1 FROM users WHERE username = ?", (username,)
    ).fetchone()
    if taken or username in ACCOUNTS:
        return {"error": "error.user_exists"}
    user_id = auth.register(_accounts, username, password)
    auth.set_user_language(_accounts, user_id, get_language())
    return _open(_accounts, user_id, username)


def resume(username: str) -> dict | None:
    """Mở lại tài khoản đang đăng nhập khi tải lại trang."""
    row = _accounts.execute(
        "SELECT id FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is None:
        return None
    set_language(auth.get_user_language(_accounts, row["id"]))
    return _open(_accounts, row["id"], username)


def sign_out() -> None:
    """Về tài khoản mẫu; trang cũ còn lưu trong trình duyệt vẫn gọi tên này."""
    demo()


def _this_month() -> str:
    """Trả tháng hiện tại."""
    return date.today().strftime("%Y-%m")


def _categories(category_type: str | None = None) -> list[dict]:
    """Liệt kê danh mục với nhãn đã dịch và số thứ tự màu."""
    rows = _conn.execute(
        "SELECT id, key, name, type FROM categories "
        "WHERE user_id = ? ORDER BY type, id",
        (_user_id,),
    ).fetchall()
    positions = {"expense": 0, "income": 0}
    result = []
    for row in rows:
        result.append({
            "id": row["id"],
            "key": row["key"],
            "type": row["type"],
            "label": category_label(row["key"], row["name"]),
            "color": positions[row["type"]],
        })
        positions[row["type"]] += 1
    return [
        item for item in result if category_type in (None, item["type"])
    ]


def _rows(transactions: list[dict]) -> list[dict]:
    """Định dạng giao dịch để hiện thành danh sách."""
    categories = {item["id"]: item for item in _categories()}
    return [
        {
            "id": row["id"],
            "day": row["date"],
            "date": format_date(row["date"]),
            "type": row["type"],
            "category": categories[row["category_id"]]["label"],
            "key": categories[row["category_id"]]["key"],
            "color": categories[row["category_id"]]["color"],
            "amount": format_money(row["amount"]),
            "note": row["note"] or "",
        }
        for row in transactions
    ]


def _day_totals(transactions: list[dict]) -> dict[str, str]:
    """Thu trừ chi của từng ngày, để ghi ở đầu mỗi ngày."""
    totals: dict[str, float] = {}
    for row in transactions:
        value = row["amount"] if row["type"] == "income" else -row["amount"]
        totals[row["date"]] = totals.get(row["date"], 0) + value
    return {
        day: format_money(round(total, 2)) for day, total in totals.items()
    }


def language(code: str) -> None:
    """Đổi ngôn ngữ, tài khoản riêng thì nhớ cho lần sau."""
    set_language(code)
    if _conn is _accounts:
        auth.set_user_language(_accounts, _user_id, code)


def _change(now: float, before: float) -> float | None:
    """Phần trăm thay đổi so với tháng trước, None nếu tháng trước là 0."""
    return round((now / before - 1) * 100, 1) if before else None


def home() -> dict:
    """Số liệu của trang chính, so với tháng trước."""
    month = _this_month()
    summary = monthly_summary(_conn, _user_id, month)
    before = monthly_summary(_conn, _user_id, shift_month(month, -1))
    recent = _cache.search()[:10]
    return {
        "month": month,
        "income": format_money(summary["total_income"]),
        "expense": format_money(summary["total_expense"]),
        "balance": format_money(summary["balance"]),
        "incomeChange": _change(
            summary["total_income"], before["total_income"]
        ),
        "expenseChange": _change(
            summary["total_expense"], before["total_expense"]
        ),
        "balanceBefore": format_money(before["balance"]),
        "negative": summary["balance"] < 0,
        "rows": _rows(recent),
        "days": _day_totals(recent),
    }


def filters() -> dict:
    """Danh mục và tháng cho các ô chọn."""
    dates = [row["date"] for row in _cache.id_table.values()]
    return {
        "categories": _categories(),
        "months": month_options(_this_month(), dates),
        "today": date.today().isoformat(),
    }


def search(
    query: str,
    category_id: int | None,
    month: str | None,
    start: str | None,
    end: str | None,
    key: str,
    reverse: bool,
) -> dict:
    """Tìm bằng inverted index, lọc ngày bằng binary search, merge sort."""
    if start and end and start > end:
        return {
            "rows": [],
            "days": {},
            "result": t("error.invalid_range"),
            "steps": "",
        }
    if month:
        start, end = f"{month}-01", f"{month}-31"
    rows = _cache.search(query=query, category_id=category_id)
    steps_text = ""
    if start or end:
        by_date = sort_transactions(rows, "date")
        rows, steps = slice_by_date(by_date, start or None, end or None)
        steps_text = t(
            "tx.search_steps", binary=steps, linear=len(by_date)
        )
    rows = sort_transactions(rows, key, reverse)
    total = sum(
        row["amount"] if row["type"] == "income" else -row["amount"]
        for row in rows
    )
    text = t(
        "tx.search_result",
        count=len(rows),
        total=format_money(total),
    )
    return {
        "rows": _rows(rows),
        "days": _day_totals(rows),
        "result": text if rows else t("tx.list_empty"),
        "steps": steps_text,
    }


def speed_test(size: int) -> dict:
    """So sánh tìm tuần tự với tìm nhị phân trên dữ liệu ngẫu nhiên."""
    generator = random.Random(size)
    transactions = [
        {
            "date": f"2026-{generator.randint(1, 12):02d}-"
            f"{generator.randint(1, 28):02d}",
        }
        for _ in range(size)
    ]
    target = "2026-06-15"

    def measure(action: Callable[[], object], times: int) -> float:
        """Thời gian trung bình của một lần chạy, tính bằng mili giây."""
        start = time.perf_counter()
        for _ in range(times):
            action()
        return (time.perf_counter() - start) * 1000 / times

    ordered: list[dict] = []
    sort_time = measure(
        lambda: ordered.extend(sort_transactions(transactions, "date")), 1
    )
    linear_time = measure(
        lambda: linear_search(ordered, lambda row: row["date"] == target),
        max(1, 20_000 // size),
    )
    # Một lần tìm nhị phân quá nhanh nên phải chạy nhiều lần mới đo được.
    binary_time = measure(
        lambda: binary_search_by_date(ordered, target), 2000
    )
    _rows_found, steps = slice_by_date(ordered, target, None)
    return {
        "size": f"{size:,}",
        "sort": f"{sort_time:,.1f}",
        "linearSteps": f"{size:,}",
        "linear": f"{linear_time:,.3f}",
        "binarySteps": steps,
        "binary": f"{binary_time:,.4f}",
        "times": f"{linear_time / max(binary_time, 1e-6):,.0f}",
    }


def transaction(transaction_id: int) -> dict:
    """Lấy một giao dịch từ bảng băm để sửa."""
    row = _cache.get_by_id(transaction_id)
    return {**row, "amount": format_money(row["amount"])}


def suggest(note: str) -> dict | None:
    """Đoán danh mục từ ghi chú bằng Naive Bayes."""
    category_id = build_predictor(_conn, _user_id).predict(note)
    return next(
        (item for item in _categories() if item["id"] == category_id),
        None,
    )


def save(transaction_id: int | None, form: dict) -> dict:
    """Kiểm tra rồi thêm hoặc sửa giao dịch."""
    amount = parse_amount(form["amount"], get_language())
    if amount is None:
        return {"error": "error.invalid_amount"}
    if not is_valid_date(form["date"]):
        return {"error": "error.invalid_date"}
    fields = {
        "category_id": form["category_id"],
        "type": form["type"],
        "amount": amount,
        "note": form["note"].strip() or None,
        "date": form["date"],
    }
    if transaction_id is None:
        add_transaction(_conn, _user_id, cache=_cache, **fields)
        return {"message": "tx.added"}
    update_transaction(
        _conn, _user_id, transaction_id, cache=_cache, **fields
    )
    return {"message": "tx.updated"}


def remove(transaction_id: int) -> None:
    """Xóa giao dịch."""
    delete_transaction(_conn, _user_id, transaction_id, cache=_cache)


def csv_text(month: str | None) -> str:
    """Xuất CSV và trả nội dung để tải về."""
    path = "/tmp/expenses.csv"
    export_csv(_conn, _user_id, path, month=month)
    with open(path, encoding="utf-8", newline="") as csv_file:
        return csv_file.read()


def stats(month: str) -> dict:
    """Tổng theo danh mục của tháng được chọn và tháng trước."""
    previous_month = shift_month(month, -1)
    summary = monthly_summary(_conn, _user_id, month)
    current = total_by_category(_conn, _user_id, month)
    previous = total_by_category(_conn, _user_id, previous_month)
    total = sum(row[3] for row in current)
    # Mỗi danh mục giữ một màu, theo vị trí chứ không theo số tiền.
    positions = {
        item["id"]: index
        for index, item in enumerate(_categories("expense"))
    }
    before = {row[0]: row[3] for row in previous}
    now = {row[0]: row[3] for row in current}
    labels = {
        row[0]: category_label(row[1], row[2])
        for row in [*current, *previous]
    }
    total_before, total_now, comparison = compare_total(
        _conn, _user_id, previous_month, month
    )
    return {
        "previous": previous_month,
        "total": {
            "before": total_before,
            "now": total_now,
            "beforeText": format_money(total_before),
            "nowText": format_money(total_now),
            "comparison": comparison,
        },
        "income": format_money(summary["total_income"]),
        "expense": format_money(summary["total_expense"]),
        "balance": format_money(summary["balance"]),
        "slices": [
            {
                "label": labels[row[0]],
                "key": row[1],
                "share": row[3] / total,
                "percent": f"{row[3] / total * 100:.1f}%",
                "amount": format_money(row[3]),
                "color": positions[row[0]],
            }
            for row in current
        ],
        "bars": [
            {
                "label": label,
                "before": before.get(category_id, 0),
                "now": now.get(category_id, 0),
                "beforeText": format_money(before.get(category_id, 0)),
                "nowText": format_money(now.get(category_id, 0)),
            }
            for category_id, label in labels.items()
        ],
    }


def budgets(month: str) -> dict:
    """Trạng thái ngân sách trong tháng."""
    current = _this_month()
    categories = _categories("expense")
    colors = {item["id"]: item["color"] for item in categories}
    return {
        "months": [shift_month(current, 1 - step) for step in range(13)],
        "categories": categories,
        "items": [
            {
                "category_id": row["category_id"],
                "color": colors[row["category_id"]],
                "label": category_label(row["category_key"], row["category"]),
                "key": row["category_key"],
                "status": row["status"],
                "percent": row["percent_used"],
                "limit": format_money(row["limit"]),
                "spent": format_money(row["spent"]),
                "remaining": format_money(row["remaining"]),
            }
            for row in get_budget_status(_conn, _user_id, month)
        ],
    }


def save_budget(category_id: int, month: str, text: str) -> dict:
    """Đặt hạn mức."""
    limit = parse_amount(text, get_language())
    if limit is None:
        return {"error": "error.invalid_amount"}
    set_budget(_conn, _user_id, category_id, month, limit)
    return {"message": "budget.saved"}


def assistant() -> dict:
    """Cảnh báo theo luật và cuộc chat."""
    return {
        "alerts": analyze(_conn, _user_id, _this_month()),
        "messages": _messages,
    }


def chat(text: str) -> None:
    """Gửi một câu cho trợ lý và lưu câu trả lời."""
    _messages.append({"question": text, "answer": _chat.reply(text)})


def scan(codes: list[str], text: str) -> dict:
    """Hiểu mã QR hoặc chữ đọc từ ảnh hóa đơn, chưa lưu gì."""
    today = date.today()
    found = read_invoice(list(map(bytes.fromhex, codes)), today)
    found = found or read_text(text, today)
    guess = suggest(found["note"]) or suggest(text)
    amount = found["amount"]
    return {
        **found,
        "amount": format_money(amount) if amount else "",
        "date": found["date"] or today.isoformat(),
        "category": guess if guess and guess["type"] == "expense" else None,
    }


def trend(year: str | None) -> dict:
    """Thu và chi từng tháng trong năm, từ tháng đầu tiên có dữ liệu."""
    today = date.today()
    years = {row["date"][:4] for row in _cache.id_table.values()}
    years = sorted(years | {str(today.year)}, reverse=True)
    year = year if year in years else years[0]
    income = dict(total_by_month(_conn, _user_id, year, "income"))
    expense = dict(total_by_month(_conn, _user_id, year, "expense"))
    used = sorted({*income, *expense})
    months = []
    if used:
        last = max(used[-1], _this_month() if year == years[0] else "")
        months = [
            f"{year}-{number:02d}"
            for number in range(1, 13)
            if used[0] <= f"{year}-{number:02d}" <= last
        ]
    return {
        "year": year,
        "years": years,
        "months": [
            {
                "month": month,
                "income": income.get(month, 0),
                "expense": expense.get(month, 0),
                "incomeText": format_money(income.get(month, 0)),
                "expenseText": format_money(expense.get(month, 0)),
                "balanceText": format_money(
                    round(income.get(month, 0) - expense.get(month, 0), 2)
                ),
            }
            for month in months
        ],
    }


def plans() -> dict:
    """Các khoản lặp lại và mục tiêu tiết kiệm."""
    today = date.today()
    categories = _categories()
    colors = {item["id"]: item["color"] for item in categories}
    return {
        "categories": categories,
        "recurring": [
            {
                "id": row["id"],
                "color": colors[row["category_id"]],
                "key": row["key"],
                "type": row["type"],
                "label": row["note"]
                or category_label(row["key"], row["name"]),
                "amount": format_money(row["amount"]),
                "when": t(
                    "recurring.next",
                    day=row["day"],
                    date=format_date(row["next"].isoformat()),
                ),
            }
            for row in list_recurring(_conn, _user_id, today)
        ],
        "goals": [
            {
                "id": row["id"],
                "name": row["name"],
                "percent": row["percent"],
                "status": row["status"],
                "saved": t(
                    "goal.saved_of",
                    saved=format_money(row["saved"]),
                    target=format_money(row["target"]),
                ),
                "monthly": t(
                    "goal.monthly",
                    months=row["months_left"],
                    amount=format_money(row["monthly"]),
                ) if row["status"] in ("on_track", "behind") else "",
            }
            for row in list_goals(_conn, _user_id, today)
        ],
    }


def save_recurring(
    category_id: int,
    text: str,
    note: str,
    day: int,
) -> dict:
    """Thêm khoản lặp lại; đúng hôm nay thì ghi luôn."""
    amount = parse_amount(text, get_language())
    if amount is None:
        return {"error": "error.invalid_amount"}
    today = date.today()
    add_recurring(
        _conn, _user_id, category_id, amount, note.strip() or None, day, today
    )
    run_recurring(_conn, _user_id, today, _cache)
    return {"message": "recurring.saved"}


def remove_recurring(recurring_id: int) -> dict:
    """Ngừng một khoản lặp lại."""
    delete_recurring(_conn, _user_id, recurring_id)
    return {"message": "recurring.stopped"}


def save_goal(name: str, text: str, months: str) -> dict:
    """Tạo mục tiêu tiết kiệm."""
    target = parse_amount(text, get_language())
    if not name.strip():
        return {"error": "error.required"}
    if target is None:
        return {"error": "error.invalid_amount"}
    if not months.strip().isdecimal() or not 1 <= int(months) <= 120:
        return {"error": "error.invalid_months"}
    add_goal(_conn, _user_id, name, target, int(months), date.today())
    return {"message": "goal.created"}


def add_deposit(goal_id: int, text: str) -> dict:
    """Bỏ thêm tiền vào mục tiêu."""
    amount = parse_amount(text, get_language())
    if amount is None:
        return {"error": "error.invalid_amount"}
    deposit(_conn, _user_id, goal_id, amount)
    return {"message": "goal.deposited"}


def remove_goal(goal_id: int) -> dict:
    """Xóa mục tiêu."""
    delete_goal(_conn, _user_id, goal_id)
    return {"message": "goal.deleted"}


_ACTIONS = {
    action.__name__: action
    for action in (
        demo, sign_in, sign_up, sign_out, resume, language, home, filters,
        search, transaction, suggest, save, remove, csv_text,
        stats, budgets, save_budget, assistant, chat, scan, trend, plans,
        save_recurring, remove_recurring, save_goal, add_deposit,
        remove_goal, speed_test,
    )
}


def call(name: str, arguments: str) -> str:
    """Nhận lời gọi từ JavaScript, báo kèm có dữ liệu cần lưu không."""
    global _saved_changes
    result = _ACTIONS[name](*json.loads(arguments))
    changed = _accounts.total_changes != _saved_changes
    _saved_changes = _accounts.total_changes
    return json.dumps({"result": result, "changed": changed})
