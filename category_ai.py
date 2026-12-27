"""Tự đoán danh mục từ ghi chú bằng Naive Bayes tự cài (chương 20)."""

import math
import sqlite3
from collections import Counter

from search_index import normalize, strip_accents


# Ví dụ ban đầu để đoán được ngay khi người dùng chưa có dữ liệu.
_STARTERS = {
    "food": (
        "早餐, 午餐, 晚餐, 便當, 飲料, 珍珠奶茶, 咖啡, 牛肉麵, 飯, 火鍋, "
        "水果, 牛奶, 超市買菜, 麵包, breakfast, lunch, dinner, coffee, "
        "milk tea, snack, food, restaurant, supermarket, ăn sáng, ăn trưa, "
        "ăn tối, cơm, phở, bún, cà phê, trà sữa, đi siêu thị, trái cây, "
        "蛋餅, 雞排, 水餃, 宵夜, 甜點, 星巴克, 麥當勞, 便利商店, bánh mì, "
        "pizza, bữa ăn, nước uống, 比薩, 披薩, snacks, "
        "cafe, 飯糰, 御飯糰, 鮮奶茶"
    ),
    "transport": (
        "公車票, 捷運, 火車票, 高鐵, 計程車, 加油, 停車費, YouBike, 機車, "
        "bus, train, taxi, metro, fuel, parking, xe buýt, vé tàu, taxi, "
        "đổ xăng, gửi xe, xe máy, 客運, 機票, 悠遊卡加值, grab, uber, "
        "vé máy bay"
    ),
    "study": (
        "課本, 買書, 文具, 影印, 列印講義, 學費, 考試報名, 筆記本, book, "
        "textbook, tuition, printing, pen, exam, notebook, sách, vở, bút, "
        "in tài liệu, học phí, 原子筆, 補習班, 多益, photocopy, khóa học"
    ),
    "entertainment": (
        "看電影, 唱 KTV, 遊戲, 演唱會, 旅行, 門票, movie, game, karaoke, "
        "concert, netflix, travel, xem phim, trò chơi, ca nhạc, du lịch"
    ),
    "shopping": (
        "衣服, 外套, 鞋子, 褲子, 耳機, 手機殼, 網購, 包包, clothes, shoes, "
        "jacket, headphones, phone, shopee, T恤, 帽子, 化妝品, 蝦皮, "
        "quần áo, áo khoác, giày, túi xách, "
        "tai nghe, điện thoại"
    ),
    "other": (
        "剪頭髮, 看醫生, 藥, 房租, 水電費, 禮物, haircut, doctor, medicine, "
        "rent, gift, cắt tóc, thuốc, tiền nhà, quà, 感冒, 牙醫, 電話費, "
        "tiền điện, tiền nước, khám bệnh"
    ),
    "salary": "薪水, 月薪, 年終獎金, salary, bonus, lương tháng, thưởng",
    "parttime": "打工薪水, 兼職, 時薪, part time, shift, lương làm thêm",
    "other_income": (
        "獎學金, 紅包, 退款, 利息, scholarship, refund, học bổng, lì xì"
    ),
}
# Dữ liệu thật của người dùng quan trọng hơn ví dụ ban đầu.
_USER_WEIGHT = 3
_SMOOTHING = 0.05
_MIN_CONFIDENCE = 0.5
# Các từ đi với mọi danh mục nên không giúp phân loại.
_IGNORED = {"買", "的", "給", "和", "了", "mua", "buy", "bought"}


def _features(note: str) -> set[str]:
    """Tách ghi chú thành các từ không dấu, dùng lại của search_index."""
    return {strip_accents(token) for token in normalize(note)} - _IGNORED


class CategoryPredictor:
    """Naive Bayes đa thức: học từ ghi chú và danh mục đã lưu."""

    def __init__(self) -> None:
        """Tạo mô hình chưa học gì."""
        self._words: dict[int, Counter[str]] = {}
        self._notes: Counter[int] = Counter()
        self._vocabulary: set[str] = set()

    def learn(self, note: str | None, category_id: int, weight: int) -> None:
        """Đếm các từ của một ghi chú vào danh mục."""
        words = _features(note or "")
        if not words:
            return
        counts = self._words.setdefault(category_id, Counter())
        for word in words:
            counts[word] += weight
        self._notes[category_id] += weight
        self._vocabulary |= words

    def predict(self, note: str) -> int | None:
        """Trả danh mục có khả năng nhất, hoặc None nếu không chắc."""
        words = _features(note) & self._vocabulary
        if not words:
            return None

        # Cộng log thay vì nhân xác suất để số không bị quá nhỏ.
        total_notes = sum(self._notes.values())
        scores: dict[int, float] = {}
        for category_id, counts in self._words.items():
            score = math.log(self._notes[category_id] / total_notes)
            denominator = (
                sum(counts.values()) + _SMOOTHING * len(self._vocabulary)
            )
            for word in words:
                score += math.log((counts[word] + _SMOOTHING) / denominator)
            scores[category_id] = score

        best = max(scores, key=lambda category_id: scores[category_id])
        others = sum(
            math.exp(score - scores[best]) for score in scores.values()
        )
        return best if 1 / others >= _MIN_CONFIDENCE else None


def build_predictor(
    conn: sqlite3.Connection,
    user_id: int,
) -> CategoryPredictor:
    """Học từ ví dụ ban đầu và lịch sử giao dịch của người dùng."""
    predictor = CategoryPredictor()
    categories = conn.execute(
        "SELECT id, key FROM categories WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    for category in categories:
        for example in _STARTERS.get(category["key"], "").split(", "):
            predictor.learn(example, category["id"], 1)

    transactions = conn.execute(
        "SELECT note, category_id FROM transactions "
        "WHERE user_id = ? AND note IS NOT NULL",
        (user_id,),
    )
    for transaction in transactions:
        predictor.learn(
            transaction["note"],
            transaction["category_id"],
            _USER_WEIGHT,
        )
    return predictor
