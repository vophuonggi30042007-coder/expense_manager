"""Cầu nối cho bản web: gọi các module Python của ứng dụng trong trình duyệt.

Bản web dùng lại nguyên code tìm kiếm, sắp xếp, SQL và AI. Chỉ phần màn hình
được viết lại bằng HTML, vì Tkinter không chạy trong trình duyệt.
"""

import hashlib
import hmac
import json
from datetime import date


def _pbkdf2_hmac(
    name: str,
    password: bytes,
    salt: bytes,
    iterations: int,
) -> bytes:
    """Bản Python của PBKDF2, vì Python trong trình duyệt không có sẵn."""
    block = hmac.new(password, salt + b"\x00\x00\x00\x01", name).digest()
    result = int.from_bytes(block, "big")
    for _ in range(iterations - 1):
        block = hmac.new(password, block, name).digest()
        result ^= int.from_bytes(block, "big")
    return result.to_bytes(len(block), "big")


if not hasattr(hashlib, "pbkdf2_hmac"):
    hashlib.pbkdf2_hmac = _pbkdf2_hmac

import auth
from ai_assistant import analyze, ask
from budget import get_budget_status, set_budget
from category_ai import build_predictor
from database import get_connection, init_db
from export import export_csv
from i18n import format_date, format_money, get_language, set_language, t
from seed_data import seed
from sorting_search import sort_transactions
from stats import monthly_summary, total_by_category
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
)


# Bản web chỉ có tài khoản mẫu, không có mật khẩu thật cần bảo vệ.
auth._PBKDF2_ITERATIONS = 1
_conn = get_connection(":memory:")
init_db(_conn)
_user_id = seed(_conn, username="demo_zh")
_cache = load_search_cache(_conn, _user_id)


def _this_month() -> str:
    """Trả tháng hiện tại."""
    return date.today().strftime("%Y-%m")


def _categories(category_type: str | None = None) -> list[dict]:
    """Liệt kê danh mục với nhãn đã dịch."""
    rows = _conn.execute(
        "SELECT id, key, name, type FROM categories "
        "WHERE user_id = ? ORDER BY type, id",
        (_user_id,),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "key": row["key"],
            "type": row["type"],
            "label": category_label(row["key"], row["name"]),
        }
        for row in rows
        if category_type in (None, row["type"])
    ]


def _rows(transactions: list[dict]) -> list[dict]:
    """Định dạng giao dịch để hiện lên bảng."""
    categories = {item["id"]: item for item in _categories()}
    return [
        {
            "id": row["id"],
            "date": format_date(row["date"]),
            "type": row["type"],
            "typeLabel": t(f"common.{row['type']}"),
            "category": categories[row["category_id"]]["label"],
            "key": categories[row["category_id"]]["key"],
            "amount": format_money(row["amount"]),
            "note": row["note"] or "",
        }
        for row in transactions
    ]


def language(code: str) -> None:
    """Đổi ngôn ngữ."""
    set_language(code)


def _change(now: float, before: float) -> float | None:
    """Phần trăm thay đổi so với tháng trước, None nếu tháng trước là 0."""
    return round((now / before - 1) * 100, 1) if before else None


def home() -> dict:
    """Số liệu của trang chính, so với tháng trước."""
    month = _this_month()
    summary = monthly_summary(_conn, _user_id, month)
    before = monthly_summary(_conn, _user_id, shift_month(month, -1))
    statuses = get_budget_status(_conn, _user_id, month)
    limit = sum(row["limit"] for row in statuses)
    spent = sum(row["spent"] for row in statuses)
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
        "budgetLeft": format_money(round(limit - spent, 2)),
        "budgetNegative": spent > limit,
        "budgetUsed": round(spent / limit * 100, 1) if limit else None,
        "rows": _rows(_cache.search()[:5]),
        "slices": stats(month)["slices"],
        "budgets": budgets(month)["items"][:4],
        "alerts": analyze(_conn, _user_id, month),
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
    key: str,
    reverse: bool,
) -> dict:
    """Tìm bằng inverted index, sắp xếp bằng merge sort tự cài."""
    rows = _cache.search(
        query=query,
        category_id=category_id,
        start_date=f"{month}-01" if month else None,
        end_date=f"{month}-31" if month else None,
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
        "result": text if rows else t("tx.list_empty"),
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
    return {
        "previous": previous_month,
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
    return {
        "months": [shift_month(current, 1 - step) for step in range(13)],
        "categories": _categories("expense"),
        "items": [
            {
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


def assistant(questions: list[str]) -> dict:
    """Cảnh báo theo luật và câu trả lời cho các câu đã hỏi."""
    return {
        "alerts": analyze(_conn, _user_id, _this_month()),
        "answers": [
            {"question": text, "answer": ask(_conn, _user_id, text)}
            for text in questions
        ],
    }


_ACTIONS = {
    action.__name__: action
    for action in (
        language, home, filters, search, transaction, suggest, save,
        remove, csv_text, stats, budgets, save_budget, assistant,
    )
}


def call(name: str, arguments: str) -> str:
    """Nhận lời gọi từ JavaScript, trao đổi bằng JSON."""
    return json.dumps(_ACTIONS[name](*json.loads(arguments)))
