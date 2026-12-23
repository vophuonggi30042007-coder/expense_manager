"""Thẻ trợ lý: cảnh báo theo luật và ô chat."""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import ttk

from ai_assistant import analyze
from chat_ai import ChatAssistant
from i18n import t
from search_index import SearchCache
from ui.theme import AMBER, GREEN, PRIMARY, RED, SURFACE, TEXT
from ui.widgets import ScrollFrame


_COLORS = {"critical": RED, "warning": AMBER, "info": PRIMARY}
_EXAMPLES = (
    "assistant.example_add",
    "assistant.example_spent",
    "assistant.example_afford",
    "assistant.example_daily",
    "assistant.example_saving",
    "assistant.example_compare",
)


class AssistantTab(ttk.Frame):
    """Agent theo luật: đọc dữ liệu, xét luật, đưa ra cảnh báo."""

    def __init__(
        self,
        parent: tk.Misc,
        conn: sqlite3.Connection,
        user_id: int,
        cache: SearchCache,
    ) -> None:
        """Tạo vùng cảnh báo bên trái và chat bên phải."""
        super().__init__(parent)
        self.conn = conn
        self.user_id = user_id
        self.question = tk.StringVar()
        self.chat = ChatAssistant(conn, user_id, cache)
        # Lưu câu trả lời, vì trả lời lại sẽ ghi giao dịch thêm lần nữa.
        self.messages: list[tuple[str, str]] = []
        self.rowconfigure(1, weight=1)
        for column in (0, 1):
            self.columnconfigure(column, weight=1, uniform="half")

        self._alerts_title = ttk.Label(self, style="Heading.TLabel")
        self._alerts_title.grid(row=0, column=0, sticky="w", pady=(0, 10))
        self._alerts = ScrollFrame(self)
        self._alerts.grid(row=1, column=0, sticky="nsew", padx=(0, 16))

        self._ask_title = ttk.Label(self, style="Heading.TLabel")
        self._ask_title.grid(row=0, column=1, sticky="w", pady=(0, 10))
        panel = ttk.Frame(self)
        panel.grid(row=1, column=1, sticky="nsew")
        form = ttk.Frame(panel)
        form.pack(fill="x", pady=(0, 8))
        self._ask_button = ttk.Button(
            form,
            style="Primary.TButton",
            command=self.submit,
        )
        self._ask_button.pack(side="right", padx=(8, 0))
        entry = ttk.Entry(form, textvariable=self.question)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _event: self.submit())
        self._examples = []
        examples = ttk.Frame(panel)
        examples.pack(fill="x")
        for column in (0, 1):
            examples.columnconfigure(column, weight=1, uniform="half")
        for index, key in enumerate(_EXAMPLES):
            button = ttk.Button(
                examples,
                style="Plain.TButton",
                command=lambda name=key: self.submit(t(name)),
            )
            button.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0, 6) if index % 2 == 0 else 0,
                pady=(0, 6),
            )
            self._examples.append((key, button))
        log_card = ttk.Frame(panel, style="Card.TFrame", padding=8)
        log_card.pack(fill="both", expand=True, pady=(6, 0))
        self.log = tk.Text(
            log_card,
            background=SURFACE,
            foreground=TEXT,
            relief="flat",
            highlightthickness=0,
            font="TkDefaultFont",
            wrap="word",
            width=20,
            height=8,
            padx=14,
            pady=12,
            state="disabled",
        )
        self.log.tag_configure("question", foreground=PRIMARY, spacing1=8)
        self.log.pack(fill="both", expand=True)

    def refresh_texts(self) -> None:
        """Dịch lại tiêu đề, nút và câu hỏi mẫu."""
        self._alerts_title.configure(text=t("assistant.alerts"))
        self._ask_title.configure(text=t("chat.placeholder"))
        self._ask_button.configure(text=t("assistant.ask_button"))
        for key, button in self._examples:
            button.configure(text=t(key))

    def refresh_data(self) -> None:
        """Phân tích lại tháng này và vẽ lại cảnh báo."""
        for child in self._alerts.body.winfo_children():
            child.destroy()
        alerts = analyze(
            self.conn,
            self.user_id,
            date.today().strftime("%Y-%m"),
        )
        if not alerts:
            self._add_alert(None, t("assistant.no_alerts"), GREEN)
        for alert in alerts:
            severity = alert["severity"]
            self._add_alert(
                t(f"assistant.severity.{severity}"),
                alert["message"],
                _COLORS[severity],
            )

    def _add_alert(self, title: str | None, text: str, color: str) -> None:
        """Vẽ một cảnh báo, màu chữ theo mức độ."""
        card = ttk.Frame(
            self._alerts.body,
            style="Card.TFrame",
            padding=(18, 12),
        )
        card.pack(fill="x", pady=(0, 8), padx=(0, 8))
        if title is not None:
            ttk.Label(
                card,
                text=title,
                style="Strong.TLabel",
                foreground=color,
            ).pack(anchor="w")
        label = ttk.Label(card, text=text, style="Surface.TLabel")
        label.pack(anchor="w", fill="x")
        card.bind(
            "<Configure>",
            lambda event: label.configure(wraplength=event.width - 48),
        )

    def submit(self, question: str | None = None) -> None:
        """Gửi câu truyền vào hoặc câu trong ô nhập cho trợ lý."""
        text = (question or self.question.get()).strip()
        if not text:
            return
        self.question.set("")
        self.messages.append((text, self.chat.reply(text)))
        self._render_log()
        # Câu chat có thể thêm giao dịch nên cảnh báo cũng thay đổi.
        self.refresh_data()

    def _render_log(self) -> None:
        """Hiện lại toàn bộ cuộc chat."""
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        for question, answer in self.messages:
            self.log.insert("end", f"{question}\n", "question")
            self.log.insert("end", f"{answer}\n")
        self.log.configure(state="disabled")
        self.log.see("end")
