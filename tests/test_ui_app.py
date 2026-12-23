import sqlite3
import time
import tkinter as tk
import warnings
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from tkinter import font as tkfont

import pytest

from auth import get_user_language, login
from budget import get_budget_status
from database import get_connection, init_db
from i18n import get_language, set_language, t
from settings import load_settings
from transactions import (
    add_category,
    add_transaction,
    list_transactions,
)
from ui.app import App
from ui.category_dialog import CategoryDialog
from ui.tables import list_categories
from ui.transaction_dialog import TransactionDialog


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    """Mở ứng dụng với database tạm; bỏ qua nếu máy không có màn hình."""
    language = get_language()
    conn = get_connection(str(tmp_path / "ui.db"))
    init_db(conn)
    window = None
    # Tcl trên Windows đôi khi lỗi khi mở nhiều cửa sổ liên tiếp.
    for attempt in range(3):
        try:
            window = App(conn, tmp_path / "settings.json")
            break
        except tk.TclError as error:
            message = str(error)
            time.sleep(0.2 * (attempt + 1))
    if window is None:
        conn.close()
        pytest.skip(f"Không mở được cửa sổ: {message}")
    # Đưa cửa sổ ra ngoài màn hình và bỏ qua nút X để không ai đóng nhầm.
    window.protocol("WM_DELETE_WINDOW", lambda: None)
    window.geometry("+5000+0")
    window.update()
    yield window
    window.destroy()
    conn.close()
    set_language(language)


def _register(app: App, username: str = "alice") -> None:
    """Đăng ký qua form."""
    view = app.view
    view.toggle_mode()
    view.username.set(username)
    view.password.set("secret123")
    view.confirm.set("secret123")
    view.submit()


def _enter(app: App) -> None:
    """Đăng ký rồi đăng nhập."""
    _register(app)
    app.view.password.set("secret123")
    app.view.submit()
    app.update()


def _add(app: App, amount: str, note: str) -> None:
    """Thêm một khoản chi hôm nay qua hộp thoại."""
    tab = app.view.transactions
    tab.add()
    dialog = _dialog(app, TransactionDialog)
    dialog.amount.set(amount)
    dialog.note.set(note)
    dialog.submit()


def _dialog(app: App, kind: type[tk.Toplevel]) -> tk.Toplevel:
    """Tìm hộp thoại đang mở."""
    children = app.view.transactions.winfo_children()
    return next(child for child in children if isinstance(child, kind))


def test_register_keeps_selected_language(app: App) -> None:
    """Xác nhận tài khoản mới giữ ngôn ngữ chọn ở màn hình đăng nhập."""
    app.change_language("zh_TW")
    _register(app, "  alice  ")
    user_id = login(app.conn, "alice", "secret123")

    assert user_id is not None
    assert get_user_language(app.conn, user_id) == "zh_TW"
    assert app.view.message.key == "auth.register_success"
    assert app.view.registering is False


def test_wrong_password_and_duplicate_user_show_errors(app: App) -> None:
    """Xác nhận hai lỗi thường gặp được báo bằng khóa dịch."""
    _register(app)
    app.view.password.set("wrong-password")
    app.view.submit()
    assert app.view.message.key == "error.login_failed"
    assert app.view.password.get() == ""
    assert app.user_id is None

    _register(app)
    assert app.view.message.key == "error.user_exists"


def test_login_language_logout(app: App) -> None:
    """Xác nhận đổi ngôn ngữ được lưu ở cả hai nơi và đăng xuất."""
    _enter(app)
    assert app.user_id is not None
    app.change_language("en")

    assert get_user_language(app.conn, app.user_id) == "en"
    assert load_settings(app.settings_path) == {"language": "en"}
    assert app.view.notebook.tab(1, "text") == t("menu.transactions")
    app.logout()
    assert app.user_id is None
    assert app.view.username.get() == ""


def test_transaction_add_search_edit(app: App) -> None:
    """Xác nhận thêm, tìm và sửa giao dịch đến tận database."""
    _enter(app)
    _add(app, "35.000", "Cà phê sáng")
    _add(app, "120", "咖啡")
    tab = app.view.transactions
    tab.query.set("cà phê")
    rows = tab.tree.get_children()
    assert len(rows) == 1

    tab.tree.selection_set(rows[0])
    tab.edit()
    dialog = _dialog(app, TransactionDialog)
    assert dialog.amount.get() == "35.000"
    dialog.amount.set("0")
    dialog.submit()
    assert dialog.message.key == "error.invalid_amount"
    dialog.amount.set("40.000")
    dialog.submit()

    amounts = {
        row["amount"] for row in list_transactions(app.conn, app.user_id)
    }
    assert amounts == {40000.0, 120.0}


def test_delete_asks_before_removing(
    app: App,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận chỉ xóa khi người dùng đồng ý."""
    _enter(app)
    _add(app, "50", "test")
    tab = app.view.transactions
    tab.delete()
    assert tab.message.key == "error.select_row"

    for answer, remaining in ((False, 1), (True, 0)):
        monkeypatch.setattr(
            "ui.transactions_tab.messagebox.askyesno",
            lambda *_args, value=answer, **_kwargs: value,
        )
        tab.tree.selection_set(tab.tree.get_children()[0])
        tab.delete()
        rows = list_transactions(app.conn, app.user_id)
        assert len(rows) == remaining


def test_export_success_and_locked_file(
    app: App,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận xuất CSV và báo lỗi khi không ghi được file."""
    _enter(app)
    _add(app, "50", "test")
    tab = app.view.transactions
    path = tmp_path / "out.csv"
    monkeypatch.setattr(
        "ui.transactions_tab.filedialog.asksaveasfilename",
        lambda **_kwargs: str(path),
    )
    tab.export()
    assert path.exists()
    assert tab.message.key == "export.success"

    def locked(*_args: object, **_kwargs: object) -> int:
        """Mô phỏng file đang mở bằng Excel."""
        raise PermissionError

    monkeypatch.setattr("ui.transactions_tab.export_csv", locked)
    tab.export()
    assert tab.message.key == "error.export_failed"


def test_custom_category_lifecycle(app: App) -> None:
    """Xác nhận thêm, trùng tên, đổi tên và xóa danh mục tự tạo."""
    _enter(app)
    app.view.transactions.manage_categories()
    dialog = _dialog(app, CategoryDialog)
    dialog.name.set("Thú cưng")
    dialog.add()
    dialog.name.set("Thú cưng")
    dialog.add()
    assert dialog.message.key == "error.category_exists"

    row = dialog.tree.get_children()[0]
    dialog.tree.selection_set(row)
    dialog.name.set("Mèo")
    dialog.rename()
    assert dialog.tree.set(row, "name") == "Mèo"
    dialog.tree.selection_set(row)
    dialog.delete()
    assert dialog.tree.get_children() == ()


def test_budget_saved_for_current_month(app: App) -> None:
    """Xác nhận hạn mức nhập trên giao diện vào database."""
    _enter(app)
    tab = app.view.budget
    tab.refresh_data()
    tab.limit.set("abc")
    tab.save()
    assert tab.message.key == "error.invalid_amount"
    tab.limit.set("5.000")
    tab.save()

    month = date.today().strftime("%Y-%m")
    statuses = get_budget_status(app.conn, app.user_id, month)
    assert [status["limit"] for status in statuses] == [5000.0]


@pytest.mark.parametrize("language", ["vi", "en", "zh_TW"])
def test_every_tab_works_in_every_language(app: App, language: str) -> None:
    """Xác nhận mọi thẻ mở được và câu hỏi mẫu được trợ lý hiểu."""
    _enter(app)
    app.change_language(language)
    _add(app, "50", "test")
    for index in range(5):
        app.view.notebook.select(index)
        app.update()
    assert len(app.view.stats.figures) == 2

    assistant = app.view.assistant
    names = (
        "top", "budget", "compare", "add", "spent", "afford", "daily",
        "saving",
    )
    for name in names:
        assistant.submit(t(f"assistant.example_{name}"))
    answers = [answer for _question, answer in assistant.messages]
    assert t("chat.help") not in answers
    assert t("chat.added") in assistant.log.get("1.0", "end")
    # Mở lại thẻ không được ghi thêm giao dịch.
    count = len(app.view.cache.search())
    assistant.refresh_texts()
    assistant.refresh_data()
    assert len(app.view.cache.search()) == count == 2


def test_database_error_does_not_crash(
    app: App,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Xác nhận lỗi database được báo bằng thông báo đã dịch."""
    shown: list[str] = []
    monkeypatch.setattr(
        "ui.app.messagebox.showerror",
        lambda _title, text, **_kwargs: shown.append(text),
    )
    error = sqlite3.OperationalError("database is locked")
    app.report_callback_exception(type(error), error, None)
    assert shown == [t("error.db")]


def test_statistics_accepts_percent_sign_in_category_name(app: App) -> None:
    """Xác nhận tên danh mục có dấu % không làm hỏng biểu đồ."""
    _enter(app)
    add_category(app.conn, app.user_id, "Giảm 50%", "expense")
    tab = app.view.transactions
    tab.add()
    dialog = _dialog(app, TransactionDialog)
    dialog.category_box.current(len(dialog.category_box["values"]) - 1)
    dialog.amount.set("90")
    dialog.submit()
    _add(app, "10", "test")

    app.view.stats.refresh_data()
    axes = app.view.stats.figures[0].axes[0]
    texts = [text.get_text() for text in axes.texts]
    assert "Giảm 50%" in texts


@pytest.mark.parametrize("language", ["vi", "en", "zh_TW"])
def test_chart_fonts_have_every_character(app: App, language: str) -> None:
    """Xác nhận biểu đồ không hiện ô vuông thay cho chữ có dấu, chữ Hán."""
    _enter(app)
    app.change_language(language)
    add_category(app.conn, app.user_id, "Sữa ỷ ệ 咖啡", "expense")
    category_id = list_categories(app.conn, app.user_id, "expense")[-1][0]
    today = date.today().isoformat()
    add_transaction(
        app.conn, app.user_id, category_id, "expense", 50.0, None, today
    )
    app.view.stats.refresh_data()

    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Glyph")
        for figure in app.view.stats.figures:
            figure.canvas.draw()


def test_font_follows_language(app: App) -> None:
    """Xác nhận đổi sang tiếng Trung rồi về thì phông trở lại như cũ."""
    font = tkfont.nametofont("TkDefaultFont", root=app)
    original = font.cget("family")
    app.change_language("zh_TW")
    installed = {name.lower() for name in tkfont.families(app)}
    if "microsoft jhenghei ui" in installed:
        assert font.cget("family") == "Microsoft JhengHei UI"
    app.change_language("vi")
    assert font.cget("family") == original


def test_ai_selects_category_until_user_chooses(app: App) -> None:
    """Xác nhận AI chọn theo ghi chú nhưng không ghi đè người dùng."""
    _enter(app)
    app.view.transactions.add()
    dialog = _dialog(app, TransactionDialog)
    dialog.note.set("機車加油")
    assert dialog.category_box.get() == t("category.transport")
    assert dialog.message.key == "tx.ai_category"
    dialog.note.set("打工薪水")
    assert dialog.type.get() == "income"
    assert dialog.category_box.get() == t("category.parttime")
    dialog.note.set("學校午餐")
    assert dialog.type.get() == "expense"
    assert dialog.category_box.get() == t("category.food")

    dialog.category_box.current(4)
    dialog.category_box.event_generate("<<ComboboxSelected>>")
    chosen = dialog.category_box.get()
    dialog.note.set("機車加油")
    assert dialog.category_box.get() == chosen
    dialog.amount.set("90")
    dialog.submit()
    row = list_transactions(app.conn, app.user_id)[0]
    assert (row["note"], row["amount"]) == ("機車加油", 90.0)

    app.view.transactions.add()
    again = _dialog(app, TransactionDialog)
    again.note.set("機車加油")
    assert again.category_box.get() == chosen


def test_editing_note_keeps_saved_category(app: App) -> None:
    """Xác nhận sửa ghi chú của giao dịch cũ không đổi danh mục."""
    _enter(app)
    _add(app, "50", "學校午餐")
    tab = app.view.transactions
    tab.tree.selection_set(tab.tree.get_children()[0])
    tab.edit()
    dialog = _dialog(app, TransactionDialog)
    before = dialog.category_box.get()
    dialog.note.set("機車加油")
    assert dialog.category_box.get() == before
