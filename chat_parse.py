"""Đọc ý định, ngày, số tiền và ghi chú trong câu chat (chương 20)."""

import re
import unicodedata
from datetime import date, timedelta

from i18n import get_language
from search_index import strip_accents


# Mẫu viết không dấu, chữ thường, vì câu được đưa về dạng đó trước khi so.
_INTENTS = {
    "undo": "復原|取消|刪掉剛才|undo|hoan tac|huy",
    "afford": (
        "買得起|能買|可以買|能不能買|該買|夠不夠|夠錢|can i buy|afford|"
        "enough|mua duoc|du tien|nen mua"
    ),
    "buy": "買|buy|mua",
    "budget": "預算|上限|budget|limit|ngan sach|han muc",
    "daily": "每天|每日|per day|a day|every day|daily|moi ngay|mot ngay",
    "saving": "省錢|省下|怎麼省|節省|存錢|save|saving|tiet kiem|giam chi",
    "forecast": (
        "月底|預測|預計|end of the month|forecast|predict|cuoi thang|"
        "du doan|du kien"
    ),
    "compare": "比(?!薩)|compare|compared|so voi|so sanh",
    "set": "設|調整|set|dat|dieu chinh",
    "change": (
        "改成|改為|換成|應該是|不對|change to|change it to|should be|"
        "sua thanh|doi thanh|chuyen thanh|phai la"
    ),
    "top": "最多|最大|the most|biggest|nhieu nhat|lon nhat",
    "left": "還剩|剩下|剩多少|餘額|結餘|left|remaining|balance|con lai|so du",
    "how_much": (
        "多少|幾元|總共|合計|how much|total|bao nhieu|tong cong|tong"
    ),
    "find": "找|搜尋|查詢|find|search|show|list|tim|liet ke",
    "income": (
        "收入|收到|賺|領到|income|earn|earned|received|got paid|thu nhap|"
        "nhan duoc|nhan|kiem duoc"
    ),
    "question": "\\?|嗎|什麼|怎麼|what|how|khong|the nao|sao",
}
# Từ đệm bị bỏ khi lấy nội dung chính của câu hỏi.
_FILLERS = (
    "我|你|幫|請|的|了|在|是|這筆|花費|花|支出|消費|開銷|錢|買|用|共|類別|"
    "一共|交易|紀錄|有沒有|哪些|費|i|did|do|does|have|my|me|on|for|in|the|"
    "a|is|was|of|spend|spent|spending|money|transactions?|please|and|any|"
    "toi|minh|da|chi tieu|chi|tieu|het|cho|vao|trong|tien|giao dich|la|"
    "cac|khoan|cai"
)
_HEAD_WORDS = (
    "我|花了|用了|付了|還有|i|spent|paid|on|for|bought|and|"
    "toi|minh|da|vua|chi|va"
)
_TAIL_WORDS = "花了|用了|付了|共|for|on|het|ton"
_CATEGORY_WORDS = {
    "food": "飲食|伙食|吃喝|an uong|food",
    "transport": "交通|di lai|transport",
    "study": "學習|hoc tap|study",
    "entertainment": "娛樂|giai tri|entertainment",
    "shopping": "購物|mua sam|shopping",
    "other_income": "其他收入|thu nhap khac|other income",
    "other": "其他|khac|other",
    "salary": "薪水|luong|salary",
    "parttime": "打工|兼職|lam them|part-time|part time",
}
_DAYS_AGO = (
    (0, "今天|今日|今早|今晚|today|tonight|hom nay|sang nay|toi nay"),
    (1, "昨天|昨日|昨晚|yesterday|last night|hom qua|toi qua"),
    (2, "前天|hom kia"),
)
_PERIODS = (
    ("last_week", "上週|上周|上個禮拜|上禮拜|last week|tuan truoc"),
    ("this_week", "這週|這周|本週|這個禮拜|這禮拜|this week|tuan nay"),
    ("last_month", "上個月|上月|last month|thang truoc"),
    ("this_month", "這個月|本月|this month|thang nay"),
    ("this_year", "今年|this year|nam nay"),
)
_UNITS = {
    "k": 1000, "千": 1000, "nghin": 1000, "ngan": 1000,
    "萬": 10000, "trieu": 1000000,
}
_AMOUNT = re.compile(
    r"(?P<before>nt\$|ntd|twd|\$|花了|付了|(?<!買)花)?\s*"
    r"(?P<number>\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+(?:[.,]\d{1,2})?(?!\d))\s*"
    r"(?P<unit>千|萬|(?:k|nghin|ngan|trieu)(?![a-z]))?\s*"
    r"(?P<after>塊錢|塊|元|(?:nt|ntd|twd|dong|vnd|usd)(?![a-z]))?"
)


def fold(text: str) -> str:
    """Bỏ dấu và đổi chữ thường, giữ nguyên độ dài để giữ vị trí."""
    result = []
    for character in text:
        plain = strip_accents(character.lower())
        result.append(plain if len(plain) == 1 else character)
    return "".join(result)


def _pattern(words: str) -> re.Pattern[str]:
    """Ghép các từ thành mẫu, từ Latin phải đứng riêng."""
    parts = sorted(words.split("|"), key=len, reverse=True)
    return re.compile("|".join(
        rf"(?<![a-z]){word}(?![a-z])" if word[0].isascii() else word
        for word in parts
    ))


_INTENT_PATTERNS = {name: _pattern(w) for name, w in _INTENTS.items()}
_INTENT_PATTERNS["question"] = re.compile(_INTENTS["question"])
_CATEGORY_PATTERNS = {k: _pattern(w) for k, w in _CATEGORY_WORDS.items()}
_DAY_PATTERNS = [(days, _pattern(words)) for days, words in _DAYS_AGO]
_PERIOD_PATTERNS = [(name, _pattern(words)) for name, words in _PERIODS]
_FILLER_PATTERN = _pattern(_FILLERS)
_HEAD_PATTERN = _pattern(_HEAD_WORDS)
_TAIL_PATTERN = re.compile(rf"(?:{_pattern(_TAIL_WORDS).pattern})$")
_SEPARATORS = re.compile(r"[，、；;\n]|,(?!\d)")
_MAX_AMOUNT = 1e12


def _month_range(day: date, offset: int = 0) -> tuple[date, date]:
    """Trả ngày đầu và ngày cuối của tháng cách day offset tháng."""
    index = day.year * 12 + day.month - 1 + offset
    first = date(index // 12, index % 12 + 1, 1)
    after = date((index + 1) // 12, (index + 1) % 12 + 1, 1)
    return first, after - timedelta(days=1)


def _make_date(year: int, month: int, day: int) -> date | None:
    """Tạo ngày, thử đổi chỗ ngày và tháng; vẫn sai thì trả None."""
    for first, second in ((month, day), (day, month)):
        try:
            return date(year, first, second)
        except ValueError:
            continue
    return None


def split_items(text: str) -> list[str]:
    """Tách câu ghi nhiều khoản như 早餐 50，午餐 120."""
    text = unicodedata.normalize("NFC", text)
    return [part for part in _SEPARATORS.split(text) if part.strip()]


class Message:
    """Một câu chat đã tách thành ngày, khoảng thời gian, số tiền."""

    def __init__(self, text: str, today: date) -> None:
        """Chuẩn hóa câu rồi lần lượt lấy từng phần thông tin ra."""
        self.text = unicodedata.normalize("NFKC", text).strip()
        self.today = today
        self.plain = fold(self.text)
        # Phần đã hiểu được thay bằng dấu cách để không đọc lại lần hai.
        self._rest = list(self.text)
        self.day: date | None = None
        self.bad_date = False
        self.period = "this_month"
        self.start, self.end = _month_range(today)
        self._read_day()
        self._read_period()
        if self.has("find") and self.period == "this_month":
            self.period = "all"
            self.start, self.end = date.min, date.max
        self.amount = self._read_amount()

    def starts_with(self, intent: str) -> bool:
        """Câu có bắt đầu bằng từ khóa của ý định này không."""
        return _INTENT_PATTERNS[intent].match(self.plain) is not None

    def has(self, intent: str) -> bool:
        """Câu có chứa từ khóa của ý định này không."""
        return _INTENT_PATTERNS[intent].search(self.plain) is not None

    @property
    def is_question(self) -> bool:
        """Câu hỏi thì không được ghi thành giao dịch mới."""
        return any(map(self.has, ("question", "how_much", "find")))

    def category_key(self) -> str | None:
        """Tìm danh mục mặc định được nhắc tên trong câu."""
        for key, pattern in _CATEGORY_PATTERNS.items():
            if pattern.search(self.plain):
                return key
        return None

    def note(self) -> str:
        """Ghi chú của giao dịch: câu gốc bỏ ngày, số tiền và từ đệm."""
        text = re.sub(r"\s+", " ", "".join(self._rest))
        previous = None
        while text != previous:
            previous = text
            text = text.strip(" ,.;:!?，。、；：！？~-")
            head = _HEAD_PATTERN.match(fold(text))
            if head:
                text = text[head.end():]
            tail = _TAIL_PATTERN.search(fold(text))
            if tail:
                text = text[:tail.start()]
        return text

    def topic(self) -> str:
        """Nội dung cần tìm: câu gốc bỏ mọi từ khóa và từ đệm."""
        text = "".join(self._rest)
        for pattern in (*_INTENT_PATTERNS.values(), _FILLER_PATTERN):
            for match in pattern.finditer(fold(text)):
                start, end = match.span()
                text = text[:start] + " " * (end - start) + text[end:]
        return " ".join(re.findall(r"\w+", text))

    def _cut(self, match: re.Match[str]) -> None:
        """Đánh dấu phần đã đọc xong."""
        for index in range(*match.span()):
            self._rest[index] = " "

    def _set_day(self, day: date) -> None:
        """Đặt khoảng thời gian là đúng một ngày."""
        self.day = self.start = self.end = day
        self.period = "day"

    def _read_day(self) -> None:
        """Đọc ngày viết bằng số hoặc bằng chữ như hôm qua."""
        plain = self.plain
        match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", plain)
        numbers = [int(part) for part in match.groups()] if match else None
        has_year = match is not None
        if match is None:
            match = re.search(
                r"(\d{1,2})月(\d{1,2})[日號]?|"
                r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)",
                plain,
            )
            if match:
                first, second = (int(x) for x in match.groups() if x)
                # Tiếng Việt viết ngày trước tháng.
                if match.group(3) and get_language() == "vi":
                    first, second = second, first
                numbers = [self.today.year, first, second]
        if match and numbers:
            self._cut(match)
            day = _make_date(*numbers)
            # Ngày không ghi năm mà còn xa thì là của năm trước.
            soon = self.today + timedelta(days=31)
            if day and day > soon and not has_year:
                day = _make_date(day.year - 1, day.month, day.day)
            if day is None:
                self.bad_date = True
            else:
                self._set_day(day)
            return
        for days, pattern in _DAY_PATTERNS:
            match = pattern.search(plain)
            if match:
                self._set_day(self.today - timedelta(days=days))
                self._cut(match)
                return

    def _read_period(self) -> None:
        """Đọc khoảng thời gian như tuần này hoặc 10月."""
        if self.day is not None:
            return
        for name, pattern in _PERIOD_PATTERNS:
            match = pattern.search(self.plain)
            if match is None:
                continue
            self._cut(match)
            self.period = name
            monday = self.today - timedelta(days=self.today.weekday())
            if name == "last_month":
                self.start, self.end = _month_range(self.today, -1)
            elif name == "this_week":
                self.start, self.end = monday, monday + timedelta(days=6)
            elif name == "last_week":
                self.start = monday - timedelta(days=7)
                self.end = monday - timedelta(days=1)
            elif name == "this_year":
                self.start = date(self.today.year, 1, 1)
                self.end = date(self.today.year, 12, 31)
            return
        match = re.search(
            r"(?<!\d)(1[0-2]|[1-9])月|thang (1[0-2]|[1-9])(?!\d)", self.plain
        )
        if match:
            month = int(match.group(1) or match.group(2))
            year = self.today.year - (month > self.today.month)
            self.start, self.end = _month_range(date(year, month, 1))
            self.period = "month"
            self._cut(match)

    def _read_amount(self) -> float | None:
        """Đọc số tiền: ưu tiên số có đơn vị tiền, rồi đến số lớn nhất."""
        best: tuple[bool, float] | None = None
        chosen = None
        for match in _AMOUNT.finditer(fold("".join(self._rest))):
            number = match["number"]
            if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number):
                number = re.sub("[.,]", "", number)
            value = float(number.replace(",", "."))
            value *= _UNITS.get(match["unit"] or "", 1)
            marked = bool(match["before"] or match["after"] or match["unit"])
            if 0 < value <= _MAX_AMOUNT and (
                best is None or (marked, value) > best
            ):
                best, chosen = (marked, value), match
        if chosen is None:
            return None
        self._cut(chosen)
        return round(best[1], 2)

