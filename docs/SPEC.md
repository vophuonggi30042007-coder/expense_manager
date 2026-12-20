# Đặc tả dự án: Quản lý chi tiêu cá nhân

Tài liệu này dùng làm đầu vào cho GitHub Copilot. Mỗi module có mô tả, hàm cần viết và quy tắc rõ ràng để sinh code theo từng bước.

## 1. Tổng quan

Ứng dụng desktop giúp người dùng ghi lại thu nhập và chi tiêu, tìm kiếm giao dịch nhanh, xem thống kê bằng biểu đồ và nhận cảnh báo từ trợ lý AI dựa trên luật.

Dự án là đồ án cuối kỳ, kết hợp 4 phần kiến thức:

| Chương | Nội dung | Áp dụng trong dự án |
| --- | --- | --- |
| 14 | File Structure | Inverted index tìm theo từ khóa, hash table tra theo danh mục / mã giao dịch |
| 8, 9 | Algorithms & Efficiency | Sắp xếp, binary search, so sánh Big-O với tìm tuyến tính |
| 15 | Databases | SQLite, truy vấn thống kê bằng SQL |
| 20 | Artificial Intelligence | Cảnh báo ngân sách thông minh, AI Financial Assistant (agent theo luật) |

## 2. Công nghệ

- Ngôn ngữ: Python 3.10 trở lên.
- Cơ sở dữ liệu: SQLite qua thư viện chuẩn `sqlite3`.
- Giao diện: Tkinter (thư viện chuẩn). Có thể thay bằng CLI nếu cần đơn giản hơn.
- Biểu đồ: `matplotlib`, nhúng vào Tkinter bằng `FigureCanvasTkAgg`.
- Băm mật khẩu: `hashlib` (SHA-256 kèm salt) hoặc `bcrypt`.
- Xuất báo cáo: thư viện chuẩn `csv`.
- Không dùng framework nặng. Mỗi file tối đa khoảng 300 dòng.

## 3. Cấu trúc thư mục

```
expense_manager/
├── main.py                 # điểm chạy chương trình
├── database.py             # kết nối SQLite, tạo bảng, hàm truy vấn
├── auth.py                 # đăng ký, đăng nhập
├── transactions.py         # thêm, sửa, xóa, liệt kê giao dịch
├── search_index.py         # inverted index + hash table (Chương 14)
├── sorting_search.py       # sắp xếp, binary search, benchmark (Chương 8, 9)
├── statistics.py           # truy vấn thống kê SQL (Chương 15)
├── charts.py               # biểu đồ tròn, biểu đồ cột
├── budget.py               # quản lý ngân sách
├── ai_assistant.py         # cảnh báo và gợi ý (Chương 20)
├── export.py               # xuất báo cáo CSV
├── i18n.py                 # đa ngôn ngữ vi, en, zh_TW
├── locales/                # vi.json, en.json, zh_TW.json
├── ui/                     # các màn hình Tkinter
└── tests/                  # kiểm thử từng module
```

## 4. Thiết kế cơ sở dữ liệu (SQLite)

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'vi',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('income', 'expense')),
    UNIQUE (user_id, name, type)
);

CREATE TABLE transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    type TEXT NOT NULL CHECK (type IN ('income', 'expense')),
    amount REAL NOT NULL CHECK (amount > 0),
    note TEXT,
    date TEXT NOT NULL,            -- định dạng YYYY-MM-DD
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    month TEXT NOT NULL,           -- định dạng YYYY-MM
    limit_amount REAL NOT NULL CHECK (limit_amount > 0),
    UNIQUE (user_id, category_id, month)
);

CREATE INDEX idx_tx_user_date ON transactions(user_id, date);
CREATE INDEX idx_tx_user_category ON transactions(user_id, category_id);
```

Danh mục mặc định khi tạo tài khoản mới:

- Chi tiêu: Ăn uống, Đi lại, Học tập, Giải trí, Mua sắm, Khác.
- Thu nhập: Lương, Làm thêm, Khác.

## 5. Chức năng cơ bản

### 5.1 Đăng ký và đăng nhập (`auth.py`)

- `register(username: str, password: str) -> int`: kiểm tra username chưa tồn tại, mật khẩu tối thiểu 6 ký tự, sinh salt ngẫu nhiên, lưu hash, tạo danh mục mặc định, trả về `user_id`.
- `login(username: str, password: str) -> int | None`: trả về `user_id` nếu đúng, ngược lại trả về `None`.
- Không bao giờ lưu mật khẩu dạng văn bản thường.

### 5.2 Quản lý thu nhập và chi tiêu (`transactions.py`)

- `add_transaction(user_id, category_id, type, amount, note, date) -> int`
- `update_transaction(conn, user_id, transaction_id, **fields) -> bool`
- `delete_transaction(conn, user_id, transaction_id) -> bool`
- `list_transactions(user_id, start_date=None, end_date=None, category_id=None) -> list[dict]`
- Kiểm tra dữ liệu đầu vào: số tiền lớn hơn 0, ngày đúng định dạng, danh mục thuộc đúng người dùng.
- Giao dịch không thuộc `user_id` hoặc không tồn tại thì trả về `False`.
- Sau mỗi thao tác thêm, sửa, xóa phải cập nhật lại inverted index và hash table trong bộ nhớ (xem mục 6).

### 5.3 Phân loại giao dịch

- Mỗi giao dịch thuộc đúng một danh mục.
- Người dùng có thể thêm, đổi tên, xóa danh mục tự tạo. Không cho xóa danh mục đang có giao dịch.
- Tên danh mục được cắt khoảng trắng hai đầu trước khi kiểm tra trùng và lưu.

## 6. Tìm kiếm theo từ khóa (Chương 14)

File: `search_index.py`. Cài đặt thủ công, không dùng thư viện tìm kiếm có sẵn, để thể hiện kiến thức môn học.

### 6.1 Inverted index

- Cấu trúc: `dict[str, set[int]]`, ánh xạ từ khóa sang tập mã giao dịch.
- `normalize(text) -> list[str]`: chuyển chữ thường, bỏ dấu câu, tách từ theo khoảng trắng. Giữ nguyên dấu tiếng Việt.
- `build_index(transactions) -> dict`: xây index từ ghi chú của tất cả giao dịch.
- `add_to_index(index, transaction)` và `remove_from_index(index, transaction)`: cập nhật tăng dần.
- `search_keyword(index, query) -> set[int]`: nếu có nhiều từ, trả về giao giao điểm (AND) các tập kết quả.

Ví dụ:

| Ghi chú | Mã |
| --- | --- |
| Cà phê với bạn | 1 |
| Mua cà phê sáng | 2 |
| Tiền trà sữa | 3 |

Index tạo ra: `cà` → {1, 2}, `phê` → {1, 2}, `trà` → {3}, `sữa` → {3}. Tìm "cà phê" cho kết quả {1, 2}.

### 6.2 Hash table

- Dùng `dict` của Python làm hash table.
- `category_table: dict[int, list[int]]`: từ `category_id` sang danh sách mã giao dịch.
- `id_table: dict[int, dict]`: từ mã giao dịch sang bản ghi giao dịch.
- Tra cứu theo danh mục hoặc theo mã giao dịch có độ phức tạp O(1).

### 6.3 Kết hợp bộ lọc

Cho phép tìm "cà phê" trong danh mục "Ăn uống" của tháng này: lấy giao điểm giữa kết quả inverted index, kết quả hash theo danh mục và điều kiện ngày.

## 7. Sắp xếp và tìm kiếm (Chương 8, 9)

File: `sorting_search.py`.

- `sort_transactions(transactions, key, reverse=False) -> list`: sắp xếp theo `date` hoặc `amount`. Tự cài đặt merge sort hoặc quick sort, không dùng `sorted()` trong phần chính.
- `binary_search_by_date(sorted_list, target_date) -> int`: tìm vị trí giao dịch đầu tiên của một ngày trong danh sách đã sắp xếp theo ngày.
- `binary_search_by_amount(sorted_list, target_amount) -> int`.
- `linear_search(transactions, predicate) -> list`: dùng để so sánh.
- `benchmark(n_values=(1000, 10000, 100000)) -> dict`: sinh dữ liệu ngẫu nhiên, đo thời gian tìm tuyến tính và binary search bằng `time.perf_counter()`, in bảng kết quả.

Phân tích Big-O cần có trong báo cáo:

| Thao tác | Độ phức tạp |
| --- | --- |
| Tìm tuyến tính | O(n) |
| Binary search | O(log n) |
| Merge sort | O(n log n) |
| Tra hash | O(1) trung bình |

## 8. Lưu dữ liệu và thống kê (Chương 15)

File: `database.py` và `statistics.py`.

- `get_connection() -> sqlite3.Connection`: bật `PRAGMA foreign_keys = ON`, dùng `row_factory = sqlite3.Row`.
- `init_db()`: tạo bảng và chỉ mục nếu chưa tồn tại.
- Mọi câu SQL dùng tham số `?`, không nối chuỗi, để tránh SQL injection.

Hàm thống kê:

- `total_by_category(user_id, month, type='expense') -> list[tuple[str, float]]`
- `total_by_month(user_id, year, type) -> list[tuple[str, float]]`
- `monthly_summary(user_id, month) -> dict`: gồm `total_income`, `total_expense`, `balance`.

Truy vấn mẫu:

```sql
SELECT c.name, SUM(t.amount) AS total
FROM transactions t
JOIN categories c ON c.id = t.category_id
WHERE t.user_id = ? AND t.type = 'expense' AND t.date LIKE ? || '%'
GROUP BY c.name
ORDER BY total DESC;
```

## 9. Biểu đồ (`charts.py`)

### 9.1 Biểu đồ tròn: tỷ lệ chi tiêu theo danh mục

- `plot_category_pie(data: list[tuple[str, float]], title: str)`.
- Mỗi lát là một danh mục, nhãn hiển thị tên và phần trăm (`autopct='%1.1f%%'`).
- Danh mục lớn nhất được tách nhẹ ra khỏi biểu đồ (`explode`).
- Nếu không có dữ liệu, hiển thị thông báo "Chưa có dữ liệu chi tiêu".

Ví dụ dữ liệu: Ăn uống 3.000 (50%), Giải trí 1.200 (20%), Đi lại 900 (15%), Học tập 900 (15%).

### 9.2 Biểu đồ cột nhóm: so sánh hai tháng

- `plot_month_comparison(prev: dict, curr: dict, prev_label: str, curr_label: str)`.
- Mỗi danh mục có 2 cột: tháng trước và tháng này.
- Có chú thích (legend) và nhãn trục.
- Danh mục có trong tháng này nhưng không có tháng trước được tính là 0.

### 9.3 Yêu cầu chung

- Hỗ trợ chọn tháng trên giao diện.
- Phông chữ hiển thị được tiếng Việt (ví dụ `plt.rcParams['font.family'] = 'DejaVu Sans'`).

## 10. Quản lý ngân sách (`budget.py`)

- `set_budget(user_id, category_id, month, limit_amount)`: đặt hoặc cập nhật hạn mức.
- `get_budget_status(user_id, month) -> list[dict]`: mỗi phần tử gồm `category`, `limit`, `spent`, `percent_used`.
- Mức trạng thái: dưới 80% là "An toàn", từ 80% đến 100% là "Sắp vượt", trên 100% là "Đã vượt".

## 11. Trợ lý AI tài chính (Chương 20)

File: `ai_assistant.py`. Cách tiếp cận: agent dựa trên luật (rule-based), không cần mô hình học máy. Agent quan sát dữ liệu chi tiêu, áp dụng luật, rồi đưa ra hành động là cảnh báo hoặc gợi ý.

### 11.1 Bộ luật

| Mã luật | Điều kiện | Hành động |
| --- | --- | --- |
| R1 | Chi tiêu danh mục đạt từ 80% hạn mức | Cảnh báo "Sắp vượt ngân sách" |
| R2 | Chi tiêu danh mục vượt 100% hạn mức | Cảnh báo "Đã vượt ngân sách" |
| R3 | Chi tiêu danh mục tăng trên 30% so với tháng trước | Cảnh báo tăng đột biến |
| R4 | Một danh mục chiếm trên 40% tổng chi | Gợi ý giảm chi danh mục đó |
| R5 | Tổng chi lớn hơn tổng thu trong tháng | Cảnh báo chi vượt thu |
| R6 | Dự báo cuối tháng vượt hạn mức | Cảnh báo xu hướng |

Dự báo cuối tháng (R6): `dự báo = đã chi ÷ số ngày đã qua × số ngày trong tháng`.

### 11.2 Hàm cần viết

- `analyze(user_id, month) -> list[dict]`: chạy toàn bộ luật, trả về danh sách `{rule, severity, message}`.
- `severity` gồm `info`, `warning`, `critical`.
- `ask(user_id, question: str) -> str`: trả lời câu hỏi đơn giản bằng cách khớp từ khóa, ví dụ "tháng này tôi chi nhiều nhất vào đâu", "tôi còn bao nhiêu ngân sách", "so với tháng trước thì sao".
- Câu trả lời tạo từ mẫu câu cố định, số liệu lấy từ SQL.

## 12. Xuất báo cáo (`export.py`, mức nâng cao)

- `export_csv(user_id, month, path)`: xuất danh sách giao dịch của tháng gồm ngày, loại, danh mục, số tiền, ghi chú.
- Tùy chọn: xuất thêm bảng tổng hợp theo danh mục.
- Làm sau cùng, chỉ khi các chức năng chính đã chạy ổn.

## 13. Đa ngôn ngữ (Anh, Việt, Trung phồn thể)

Ứng dụng hỗ trợ 3 ngôn ngữ: Tiếng Việt (`vi`), English (`en`) và 繁體中文 (`zh_TW`), đổi ngay khi đang chạy, không cần khởi động lại.

### 13.1 Cách tổ chức

- Thư mục `locales/` chứa 3 file JSON: `vi.json`, `en.json`, `zh_TW.json`. Mỗi file là một từ điển `khóa → chuỗi hiển thị`.
- Mọi chuỗi hiển thị trong giao diện, thông báo lỗi, cảnh báo của AI và nhãn biểu đồ đều lấy từ file này. Không viết chuỗi cứng trong code.
- Ngôn ngữ mặc định là `vi`. Nếu thiếu khóa ở ngôn ngữ đang chọn thì lấy từ `en`, nếu vẫn thiếu thì hiển thị chính khóa đó.
- Ngôn ngữ người dùng chọn được lưu vào cột `users.language` và tự áp dụng ở lần đăng nhập sau. Màn hình đăng nhập dùng ngôn ngữ chọn gần nhất hoặc `vi`.

### 13.2 Module `i18n.py`

- `load_language(code: str) -> None`: nạp file `locales/<code>.json`, chỉ chấp nhận `vi`, `en`, `zh_TW`.
- `t(key: str, **kwargs) -> str`: trả về chuỗi theo ngôn ngữ hiện tại và thay tham số, ví dụ `t('alert.over_budget', category=name, percent=120)`.
- `set_language(code: str) -> None` và `get_language() -> str`.
- `available_languages() -> dict[str, str]`: `{'vi': 'Tiếng Việt', 'en': 'English', 'zh_TW': '繁體中文'}`, tên mỗi ngôn ngữ luôn viết bằng chính ngôn ngữ đó.
- `format_money(amount: float) -> str` và `format_date(date_str: str) -> str`: định dạng số tiền và ngày theo ngôn ngữ. Dữ liệu trong SQLite luôn lưu ngày dạng `YYYY-MM-DD` và số tiền dạng số, chỉ chuyển đổi khi hiển thị.

### 13.3 Đổi ngôn ngữ khi đang chạy

- Có ô chọn ngôn ngữ (Combobox) ở thanh trên cùng của mọi màn hình.
- Khi đổi, gọi `set_language(code)`, cập nhật `users.language`, rồi gọi `refresh_texts()` trên từng màn hình để gán lại toàn bộ nhãn, nút, tiêu đề cột.
- Biểu đồ được vẽ lại bằng nhãn của ngôn ngữ mới.

### 13.4 Ví dụ file ngôn ngữ

| Khóa | vi | en | zh\_TW |
| --- | --- | --- | --- |
| `menu.transactions` | Giao dịch | Transactions | 交易 |
| `menu.statistics` | Thống kê | Statistics | 統計 |
| `menu.budget` | Ngân sách | Budget | 預算 |
| `menu.assistant` | Trợ lý AI | AI Assistant | AI 助理 |
| `category.food` | Ăn uống | Food | 飲食 |
| `category.transport` | Đi lại | Transport | 交通 |
| `category.study` | Học tập | Study | 學習 |
| `category.entertainment` | Giải trí | Entertainment | 娛樂 |
| `alert.over_budget` | {category} đã vượt ngân sách ({percent}%) | {category} is over budget ({percent}%) | {category} 已超出預算（{percent}%） |

### 13.5 Các điểm cần xử lý riêng

1. **Danh mục mặc định.** Bảng `categories` thêm cột `key TEXT` (ví dụ `food`, `transport`). Danh mục mặc định lưu bằng `key` và hiển thị qua `t('category.' + key)`, nên đổi ngôn ngữ thì tên danh mục đổi theo. Danh mục người dùng tự tạo có `key` rỗng và hiển thị đúng tên đã nhập.
2. **Tìm kiếm tiếng Trung.** Tiếng Trung không có khoảng trắng giữa các từ. Trong `normalize()` của `search_index.py`: tiếng Việt và tiếng Anh tách theo khoảng trắng, còn chuỗi chữ Hán tách thành từng ký tự và từng cặp 2 ký tự liên tiếp (bigram). Ví dụ "咖啡" tạo ra khóa `咖`, `啡`, `咖啡`.
3. **Ghi chú của người dùng không dịch.** Nội dung ghi chú giữ nguyên như đã nhập.
4. **Biểu đồ.** Matplotlib cần phông hỗ trợ chữ Hán. Đặt danh sách phông ưu tiên: `Microsoft JhengHei`, `PingFang TC`, `Noto Sans CJK TC`, `DejaVu Sans`. Đặt `axes.unicode_minus = False`.
5. **Trợ lý AI.** Câu cảnh báo và câu trả lời lấy từ file ngôn ngữ. Hàm `ask()` có bộ từ khóa riêng cho từng ngôn ngữ, ví dụ `chi nhiều nhất` / `spent the most` / `花最多`.
6. **Mã hóa file.** Mọi file JSON và file xuất CSV dùng UTF-8. File CSV xuất cho người dùng tiếng Trung và tiếng Việt ghi bằng `utf-8-sig` để Excel đọc đúng.

### 13.6 Tiêu chí hoàn thành cho đa ngôn ngữ

- Đổi giữa 3 ngôn ngữ ngay trên giao diện, không cần khởi động lại.
- Không còn chuỗi cứng trong code giao diện.
- Biểu đồ hiển thị đúng chữ Hán và dấu tiếng Việt.
- Tìm "咖啡", "cà phê" và "coffee" cho kết quả đúng với ghi chú tương ứng.
- Ngôn ngữ đã chọn được nhớ sau khi đăng nhập lại.

## 14. Giao diện (`ui/`)

Các màn hình:

1. Đăng nhập / đăng ký.
2. Trang chính: số dư, tổng thu, tổng chi của tháng.
3. Danh sách giao dịch: ô tìm kiếm, bộ lọc danh mục, sắp xếp theo ngày hoặc số tiền, nút thêm, sửa, xóa.
4. Thống kê: biểu đồ tròn và biểu đồ cột.
5. Ngân sách: bảng hạn mức và thanh tiến độ.
6. Trợ lý AI: danh sách cảnh báo và ô hỏi đáp.

## 15. Quy tắc viết code cho Copilot

- Viết theo từng module, mỗi lần chỉ một file.
- Mọi hàm có type hint và docstring ngắn.
- Xử lý lỗi rõ ràng: dữ liệu sai thì báo lỗi dễ hiểu, không làm chương trình thoát.
- Phần Chương 14 và Chương 8, 9 phải tự cài đặt thuật toán, kèm comment giải thích bằng tiếng Việt.
- Mỗi module có file kiểm thử trong `tests/` dùng `unittest` hoặc `pytest`.
- Không dùng biến toàn cục, truyền `user_id` và kết nối qua tham số.

## 16. Thứ tự làm

1. `database.py`, `auth.py`.
2. `transactions.py` kèm danh mục mặc định.
3. `sorting_search.py`.
4. `search_index.py`.
5. `statistics.py`, `charts.py`.
6. `budget.py`, `ai_assistant.py`.
7. Giao diện trong `ui/`, ghép các module.
8. `export.py`.
9. Chạy benchmark, viết báo cáo.

## 17. Prompt mẫu cho Copilot

Dán đoạn sau vào Copilot Chat, thay tên module cho mỗi bước:

```
Đọc tài liệu đặc tả dự án. Hãy viết file search_index.py theo đúng mục 6:
- Tự cài inverted index và hash table, không dùng thư viện tìm kiếm.
- Có type hint, docstring và comment tiếng Việt.
- Viết kèm tests/test_search_index.py với ít nhất 5 trường hợp kiểm thử.
```

## 18. Tiêu chí hoàn thành

- Đăng ký, đăng nhập, thêm, sửa, xóa giao dịch hoạt động đúng.
- Tìm theo từ khóa trả về đúng kết quả, nhanh hơn tìm tuyến tính (có số liệu benchmark).
- Biểu đồ tròn hiển thị đúng phần trăm theo danh mục.
- Biểu đồ cột so sánh đúng hai tháng.
- Trợ lý AI đưa ra ít nhất 4 loại cảnh báo đúng luật.
- Dữ liệu lưu bền vững trong SQLite, đóng và mở lại chương trình vẫn còn.
