# Đặc tả dự án: Quản lý chi tiêu cá nhân

Đầu vào cho GitHub Copilot. Mỗi module có mô tả, hàm và quy tắc rõ ràng.

## 1. Tổng quan

Ứng dụng desktop ghi thu nhập và chi tiêu, tìm kiếm giao dịch, thống kê bằng biểu đồ và cảnh báo bằng trợ lý AI dựa trên luật.

| Chương | Nội dung | Áp dụng |
| --- | --- | --- |
| 14 | File Structure | Inverted index, hash table |
| 8, 9 | Algorithms & Efficiency | Sắp xếp, binary search, Big-O |
| 15 | Databases | SQLite, thống kê bằng SQL |
| 20 | Artificial Intelligence | Naive Bayes đoán danh mục, agent theo luật cảnh báo ngân sách |

## 2. Công nghệ

Python 3.10+, sqlite3, Tkinter, matplotlib (nhúng bằng FigureCanvasTkAgg), hashlib.pbkdf2_hmac (SHA-256) kèm salt ngẫu nhiên, so sánh bằng hmac.compare_digest, csv, pytest. Không dùng framework nặng. Mỗi file tối đa khoảng 300 dòng.

## 3. Cấu trúc thư mục

```
expense_manager/
├── main.py
├── database.py        # kết nối SQLite, tạo bảng
├── auth.py            # đăng ký, đăng nhập
├── transactions.py    # giao dịch và danh mục
├── search_index.py    # inverted index + hash table
├── sorting_search.py  # sắp xếp, binary search, benchmark
├── stats.py           # thống kê SQL
├── charts.py
├── budget.py
├── ai_assistant.py
├── category_ai.py     # đoán danh mục từ ghi chú (Naive Bayes)
├── chat_parse.py      # đọc ý định, ngày, số tiền trong câu chat
├── chat_answers.py    # các câu trả lời chỉ đọc dữ liệu
├── chat_ai.py         # trợ lý chat, có thể ghi dữ liệu
├── receipt.py         # hiểu mã QR và chữ trên hóa đơn
├── recurring.py       # khoản lặp lại hằng tháng
├── goals.py           # mục tiêu tiết kiệm
├── export.py
├── i18n.py
├── settings.py        # đọc, ghi settings.json
├── seed_data.py       # hai tài khoản mẫu: demo (Việt), demo_zh (Trung)
├── run_benchmark.py   # đo tốc độ, lưu benchmark.png
├── settings.json      # ngôn ngữ cho màn hình đăng nhập
├── requirements.txt
├── locales/           # vi.json, en.json, zh_TW.json
├── ui/
└── tests/
```

## 4. Cơ sở dữ liệu

```sql
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'vi',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  name TEXT NOT NULL,
  key TEXT,
  type TEXT NOT NULL CHECK (type IN ('income','expense')),
  UNIQUE (user_id, name, type)
);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  category_id INTEGER NOT NULL REFERENCES categories(id),
  type TEXT NOT NULL CHECK (type IN ('income','expense')),
  amount REAL NOT NULL CHECK (amount > 0),
  note TEXT,
  date TEXT NOT NULL, -- YYYY-MM-DD
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS budgets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  category_id INTEGER NOT NULL REFERENCES categories(id),
  month TEXT NOT NULL, -- YYYY-MM
  limit_amount REAL NOT NULL CHECK (limit_amount > 0),
  UNIQUE (user_id, category_id, month)
);
CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions(user_id, date);
CREATE INDEX IF NOT EXISTS idx_tx_user_category ON transactions(user_id, category_id);
```

Danh mục mặc định: cột `key` lưu khóa, cột `name` lưu tên tiếng Việt tương ứng.
- Chi: food (Ăn uống), transport (Đi lại), study (Học tập), entertainment (Giải trí), shopping (Mua sắm), other (Khác)
- Thu: salary (Lương), parttime (Làm thêm), other_income (Thu nhập khác)

## 5. Chức năng cơ bản

Quy ước: mọi hàm có dùng database đều nhận `conn: sqlite3.Connection` làm tham số đầu tiên.

### 5.1 auth.py
- `register(conn, username, password) -> int`: username chưa tồn tại, mật khẩu từ 6 ký tự, salt ngẫu nhiên, tạo danh mục mặc định.
- `login(conn, username, password) -> int | None`
- Không lưu mật khẩu dạng văn bản thường.
- `get_user_language(conn, user_id) -> str` trả `users.language` của người dùng; `user_id` không phải số nguyên dương (không phải `bool`) hoặc người dùng không tồn tại thì ném `ValueError`.
- `set_user_language(conn, user_id, code) -> bool`: `code` phải thuộc `available_languages()` (sai thì ném `ValueError`), `user_id` được kiểm tra như trên; trả `True` khi cập nhật được, `False` khi người dùng không tồn tại.

### 5.2 transactions.py
- `add_transaction(conn, user_id, category_id, type, amount, note, date) -> int`
- `update_transaction(conn, user_id, transaction_id, **fields) -> bool`
- `delete_transaction(conn, user_id, transaction_id) -> bool`
- `list_transactions(conn, user_id, start_date=None, end_date=None, category_id=None) -> list[dict]`
- Giao dịch không thuộc `user_id` hoặc không tồn tại thì `update_transaction` và `delete_transaction` trả về `False`, không sửa hay xóa gì.
- Kiểm tra: số tiền > 0, ngày đúng định dạng YYYY-MM-DD và có thật, danh mục thuộc đúng người dùng, `type` giao dịch khớp `type` danh mục. Dữ liệu sai thì ném `ValueError`.
- Nối với tìm kiếm: `add_transaction`, `update_transaction`, `delete_transaction` nhận thêm tham số từ khóa `cache=None` (một `SearchCache`, mục 6). Cache chỉ được cập nhật sau khi ghi database thành công; lỗi hoặc trả về `False` thì cache không đổi.
- `load_search_cache(conn, user_id) -> SearchCache`: xây cache từ `list_transactions` của đúng người dùng đó.

### 5.3 Danh mục
Mỗi giao dịch thuộc một danh mục. Người dùng thêm, đổi tên, xóa được danh mục tự tạo. Không xóa danh mục đang có giao dịch. Tên danh mục được cắt khoảng trắng hai đầu trước khi kiểm tra trùng và lưu.

## 6. search_index.py (tự cài, không dùng thư viện tìm kiếm)

- Inverted index `dict[str, set[int]]`.
- `normalize(text) -> list[str]`: chữ thường, bỏ dấu câu, giữ dấu tiếng Việt. Tiếng Việt, Anh tách theo khoảng trắng; chữ Hán tách từng ký tự và bigram ("咖啡" → 咖, 啡, 咖啡).
- `strip_accents(text) -> str`: bỏ dấu tiếng Việt, kể cả đ thành d. Index lưu mỗi từ dưới cả khóa có dấu và không dấu: gõ "ca phe" tìm được "Cà phê", còn gõ "cà phê" chỉ tìm đúng từ có dấu.
- `build_index(transactions) -> dict`
- `add_to_index(index, transaction)`, `remove_from_index(index, transaction)`
- `search_keyword(index, query) -> set[int]`: nhiều từ thì lấy giao (AND).
- Ví dụ: "Cà phê với bạn" (1), "Mua cà phê sáng" (2), "Tiền trà sữa" (3). Tìm "cà phê" → {1, 2}.
- Hash table: `category_table: dict[int, list[int]]`, `id_table: dict[int, dict]`.
- Kết hợp bộ lọc: giao giữa kết quả index, danh mục và điều kiện ngày.
- Hàm bảng băm: `build_hash_tables`, `add_to_tables`, `remove_from_tables`, `get_by_id`, `get_by_category`.
- `search_transactions(index, category_table, id_table, query=None, category_id=None, start_date=None, end_date=None) -> list[dict]`: query rỗng thì không lọc theo từ khóa; khoảng ngày gồm cả hai mốc; kết quả sắp xếp ngày giảm dần bằng `sort_transactions`.
- Lớp `SearchCache(transactions=None)`: giữ index và hai bảng băm của một người dùng. Phương thức: `add(transaction)`, `remove(transaction_id) -> bool`, `replace(transaction)`, `search(query=None, category_id=None, start_date=None, end_date=None)`, `get_by_id`, `get_by_category`. `remove` và `replace` gỡ index theo bản ghi đang lưu trong cache, không dựa vào dữ liệu người gọi truyền vào; `replace` chuyển giao dịch sang danh mục mới khi `category_id` đổi.

## 7. sorting_search.py (tự cài, không dùng sorted())

- `sort_transactions(transactions, key, reverse=False) -> list`: merge sort theo date hoặc amount.
- `binary_search_by_date(sorted_list, target_date) -> int`: vị trí đầu tiên, không có trả -1. Danh sách sắp tăng dần.
- `binary_search_by_amount(sorted_list, target_amount) -> int`
- `slice_by_date(sorted_list, start_date, end_date) -> tuple[list, int]`: lấy khoảng ngày bằng hai lần tìm nhị phân, trả kèm số lần so sánh. Trang giao dịch của bản web dùng để lọc theo tháng hoặc từ ngày đến ngày, và hiện số lần so sánh.
- `linear_search(transactions, predicate) -> list`
- `benchmark(n_values=(1000, 10000, 100000)) -> dict`: so tìm tuyến tính với binary search bằng `time.perf_counter()`.
- `benchmark_keyword(n_values=(1000, 10000, 100000)) -> dict`: so `search_keyword` với tìm tuyến tính trên ghi chú (không tính thời gian xây index, ghi riêng). Nhập `search_index` bên trong thân hàm này, không nhập ở đầu file, để tránh nhập vòng tròn (`search_index` đã nhập `sorting_search`).

Big-O: tuyến tính O(n); binary search O(log n); merge sort O(n log n); tra hash O(1) trung bình; tra inverted index O(1) cho mỗi từ, cộng chi phí lấy giao.

## 8. database.py và stats.py

- `get_connection(db_path='expense.db') -> sqlite3.Connection`: bật `PRAGMA foreign_keys = ON`, `row_factory = sqlite3.Row`.
- `init_db(conn)`
- Mọi SQL dùng tham số `?`.
- `total_by_category(conn, user_id, month, type='expense') -> list[tuple[int, str | None, str, float]]`: (id, key, name, total).
- `total_by_month(conn, user_id, year, type) -> list[tuple[str, float]]`
- `monthly_summary(conn, user_id, month) -> dict`: total_income, total_expense, balance.
- `user_id` phải là số nguyên dương; `type` chỉ nhận `income` hoặc `expense`. `month` phải là chuỗi `YYYY-MM` hợp lệ, tháng từ `01` đến `12`; `year` phải gồm đúng bốn chữ số, chấp nhận `int` hoặc `str`. Giá trị sai thì ném `ValueError`. Các kiểm tra này được thực hiện trước khi truy vấn database.
- Lọc ngày dùng `BETWEEN` trên chuỗi ngày ISO để sử dụng chỉ mục theo ngày: tháng từ `YYYY-MM-01` đến `YYYY-MM-31`, năm từ `YYYY-01-01` đến `YYYY-12-31`.
- Mọi tổng được làm tròn đến 2 chữ số thập phân. `balance` được tính bằng `total_income - total_expense` từ hai tổng đã làm tròn, rồi làm tròn lại đến 2 chữ số.
- `total_by_category` sắp xếp theo tổng đã làm tròn giảm dần; nếu hòa điểm thì sắp theo mã danh mục tăng dần.

```sql
SELECT c.id, c.key, c.name, SUM(t.amount) AS total
FROM transactions t JOIN categories c ON c.id = t.category_id
WHERE t.user_id = ? AND t.type = ? AND t.date BETWEEN ? AND ?
GROUP BY c.id, c.key, c.name
ORDER BY ROUND(SUM(t.amount), 2) DESC, c.id ASC;
```

## 9. charts.py

- `calc_percentages(data)`: không phụ thuộc matplotlib.
- `plot_category_pie(data: list[tuple[str, float]], title)`: nhãn đã dịch, autopct '%1.1f%%', explode lát lớn nhất, không có dữ liệu thì hiện thông báo.
- `plot_month_comparison(prev: dict, curr: dict, prev_label, curr_label)`: cột nhóm, có legend và nhãn trục, thiếu thì tính 0.
- Hàm vẽ trả về Figure, không gọi `plt.show()`.
- Phông: Microsoft JhengHei, PingFang TC, Noto Sans CJK TC, DejaVu Sans; `axes.unicode_minus = False`.

## 10. budget.py

- `set_budget(conn, user_id, category_id, month, limit_amount) -> int`: đặt hoặc cập nhật hạn mức, trả mã bản ghi ngân sách. Nếu đã có ngân sách cùng `(user_id, category_id, month)` thì cập nhật hạn mức, không tạo bản ghi thứ hai.
- `set_budget` ném `ValueError` nếu `user_id` không phải số nguyên dương; `month` không phải chuỗi `YYYY-MM` hợp lệ; `limit_amount` không phải số hữu hạn lớn hơn 0 (bao gồm `bool`, chuỗi, NaN và vô cực); hoặc danh mục không tồn tại, không thuộc người dùng hay không phải loại `expense`.
- `get_budget_status(conn, user_id, month) -> list[dict]`: chỉ gồm danh mục có ngân sách trong tháng; mỗi dict có đúng các khóa `category_id`, `category_key` (key danh mục, có thể `None`), `category` (tên trong database), `limit`, `spent`, `remaining`, `percent_used`, `status`.
- `spent` lấy từ `total_by_category` của `stats.py` với loại `expense`, đã làm tròn 2 chữ số; danh mục chưa có giao dịch có `spent` là `0.0`. `remaining = round(limit - spent, 2)` và có thể âm; `percent_used = round(spent / limit * 100, 2)`.
- status tính từ `percent_used`: `safe` (< 80%), `near` (từ 80% đến 100%, gồm cả hai mốc), `over` (> 100%).
- Kết quả sắp theo `percent_used` giảm dần, hòa điểm theo `category_id` tăng dần. Không có ngân sách thì trả `[]`.

## 11. ai_assistant.py

| Luật | Điều kiện | Hành động |
| --- | --- | --- |
| R1 | 80% ≤ chi/hạn mức ≤ 100% | Sắp vượt ngân sách |
| R2 | chi/hạn mức > 100% | Đã vượt ngân sách |
| R3 | Tăng trên 30% so với tháng trước; bỏ qua nếu tháng trước = 0 | Tăng đột biến |
| R4 | Một danh mục > 40% tổng chi (bỏ qua nếu tổng chi = 0) | Gợi ý giảm chi |
| R5 | Tổng chi > tổng thu | Chi vượt thu |
| R6 | Chưa vượt hạn mức nhưng dự báo sẽ vượt | Cảnh báo xu hướng |

Dự báo = đã chi ÷ số ngày đã qua (`today.day`) × số ngày trong tháng (chỉ cho tháng hiện tại).

- `analyze(conn, user_id, month, *, today=None) -> list[dict]`: `today` là chuỗi `YYYY-MM-DD`, mặc định là ngày hiện tại. Mỗi dict có đúng ba khóa `rule` (`R1` đến `R6`), `severity`, `message`.
- R1 và R2 dựa trên `status` lần lượt là `near` và `over` từ `get_budget_status`.
- R3: với mỗi danh mục chi, báo khi tổng chi tháng này lớn hơn tháng lịch liền trước trên 30%; bằng đúng 30% thì không báo. Bỏ qua nếu tháng trước bằng 0. `percent = (tháng này / tháng trước - 1) * 100`.
- R4: báo khi tỷ lệ chi của danh mục trên tổng chi lớn hơn 40%; bỏ qua nếu tổng chi bằng 0.
- R5: báo khi tổng chi lớn hơn tổng thu; `diff = tổng chi - tổng thu`.
- R6: chỉ xét khi `month` là tháng của `today`; nếu ngân sách chưa `over` và dự báo chi lớn hơn hạn mức thì báo.
- `severity`: R1 `warning`, R2 `critical`, R3 `warning`, R4 `info`, R5 `critical`, R6 `warning`.
- `message` là chuỗi dịch bằng `t()` theo ngôn ngữ hiện tại, dùng các khóa lần lượt `alert.near_budget`, `alert.over_budget`, `alert.spike`, `alert.dominant`, `alert.expense_over_income`, `alert.forecast_over`. `{diff}`, `{forecast}`, `{limit}` được định dạng bằng `format_money`; `{percent}` làm tròn 1 chữ số; `{category}` dùng tên đã dịch bằng `t('category.' + key)` nếu danh mục có key, nếu không dùng tên lưu trong database.
- Kết quả sắp theo severity: `critical`, `warning`, `info`; cùng mức theo số rule tăng dần (R1 đến R6), cùng rule theo `category_id` tăng dần. Không có cảnh báo thì trả `[]`; giao diện hiển thị `assistant.no_alerts`.
- `ask(conn, user_id, question, *, today=None) -> str`: không phân biệt hoa thường, khớp từ khóa của cả ba ngôn ngữ. `today` là chuỗi `YYYY-MM-DD`, mặc định là ngày hiện tại; tháng hiện tại lấy từ `today`.
- Ưu tiên câu hỏi so sánh tháng trước (`tháng trước` / `last month` / `上個月`), trả `answer.compare` cho danh mục có thay đổi lớn nhất; tiếp theo là câu hỏi ngân sách (`ngân sách` / `budget` / `預算`), trả một dòng `answer.remaining_budget` cho mỗi danh mục có ngân sách trong tháng hiện tại; tiếp theo là câu hỏi chi nhiều nhất (`chi nhiều nhất` / `spent the most` / `花最多`), trả `answer.top_category`. Trường hợp khác trả `answer.unknown`.
- `ask` hiểu cả câu hỏi gõ không dấu ("ngan sach").
- `ask` nhận từ khóa của cả ba ngôn ngữ bất kể ngôn ngữ giao diện hiện tại; câu trả lời theo ngôn ngữ hiện tại. `question` không phải chuỗi thì ném `ValueError`.
- Câu hỏi chi nhiều nhất trả `t("chart.no_data")` khi tháng hiện tại không có chi tiêu. Câu hỏi ngân sách trả `t("chart.no_data")` khi tháng hiện tại không có ngân sách nào; danh mục có ngân sách nhưng chưa chi vẫn hiển thị hạn mức còn nguyên. Câu hỏi so sánh trả `t("chart.no_data")` khi không danh mục nào có tổng chi tháng trước lớn hơn 0; nếu tháng hiện tại không chi thì tổng chi tháng này của danh mục là 0 và mức giảm là 100%.
- `answer.compare`: xét danh mục có tổng chi tháng trước lớn hơn 0, chọn danh mục có thay đổi phần trăm tuyệt đối lớn nhất so với tháng hiện tại; hòa điểm lấy `category_id` nhỏ hơn. `{direction}` là `t("answer.up")` hoặc `t("answer.down")`; `{percent}` là giá trị tuyệt đối làm tròn 1 chữ số; `{category}` là nhãn danh mục. `answer.top_category`: `{amount}` = `format_money(tổng chi)`, `{percent}` = tỷ lệ trên tổng chi tháng làm tròn 1 chữ số. Nhãn danh mục: `t("category." + key)` nếu key khác `None`, ngược lại tên lưu trong database.

### 11.1 category_ai.py
- `CategoryPredictor`: Naive Bayes đa thức tự cài, không dùng thư viện học máy. `learn(note, category_id, weight)`, `predict(note) -> int | None`.
- Từ lấy từ `normalize` của `search_index.py`, bỏ dấu. Dùng log xác suất và làm trơn. Trả `None` khi không có từ nào đã học hoặc xác suất cao nhất dưới 50%.
- `build_predictor(conn, user_id)`: học ví dụ ban đầu của danh mục mặc định (trọng số 1) và giao dịch của đúng người dùng đó (trọng số 3), nên sửa danh mục là lần sau AI đoán theo.
- Form thêm giao dịch: gõ ghi chú thì tự chọn loại và danh mục, hiện `tx.ai_category`. Người dùng đã tự chọn hoặc đang sửa giao dịch cũ thì AI không ghi đè.

### 11.2 Trợ lý chat (chat_parse.py, chat_answers.py, chat_ai.py)
- `ChatAssistant(conn, user_id, cache).reply(text, *, today=None) -> str`. `today` là `date`, mặc định là hôm nay. Chạy hoàn toàn trên máy, không gọi dịch vụ ngoài, không phải mô hình ngôn ngữ lớn.
- `Message` bỏ dấu câu chat rồi tách ngày, khoảng thời gian, số tiền và ý định bằng từ khóa của cả ba ngôn ngữ. Có nhiều số thì lấy số có đơn vị tiền, không có thì lấy số lớn nhất. Ngày sai thì trả `error.invalid_date` và không ghi gì.
- Ghi giao dịch khi câu có số tiền và nội dung, không phải câu hỏi: `午餐 120`, `昨天早餐 50，午餐 120`. Danh mục chọn theo thứ tự: tên danh mục tự tạo, Naive Bayes, tên danh mục có sẵn, cuối cùng là `other`. Danh mục sắp vượt hoặc đã vượt ngân sách thì nhắc ngay.
- `復原` xóa đúng lần ghi gần nhất bằng chat. `改成購物` đổi danh mục của khoản vừa ghi, lần sau Naive Bayes đoán theo.
- Trả lời: tổng chi theo thời gian, danh mục hoặc từ khóa (inverted index), chi nhiều nhất, số dư, ngân sách, số tiền mỗi ngày còn được chi, dự báo cuối tháng, khoản tăng so với tháng trước, có nên mua món này không (theo ngân sách danh mục và số dư tháng).
- Đặt hạn mức tháng này: `飲食預算 7000`.
- Câu không hiểu thì trả `chat.help`. Giao diện lưu câu trả lời, không gọi `reply` lại khi vẽ lại màn hình.

### 11.3 receipt.py (đọc hóa đơn)
- `read_invoice(codes, today) -> dict | None`: đọc mã QR bên trái của hóa đơn điện tử Đài Loan (77 ký tự đầu: số hóa đơn, ngày Dân Quốc, mã ngẫu nhiên, hai số tiền hệ 16, hai mã số thuế, mã kiểm tra), rồi tên món theo bảng mã Big5, UTF-8 hoặc Base64.
- `read_text(text, today) -> dict`: tìm số ở dòng tổng cộng (bỏ qua tạm tính, tiền khách đưa, tiền thối), ngày và tên cửa hàng.
- Trong trình duyệt, `web/receipt.js` đọc mã QR bằng zxing-wasm; không có thì làm sạch bóng đổ, xoay thẳng ảnh rồi nhận dạng chữ bằng Tesseract (mạng nơ-ron LSTM). Ảnh không gửi đi đâu. Kết quả chỉ điền sẵn vào form, người dùng kiểm tra rồi mới lưu.

### 11.4 recurring.py và goals.py
- `run_recurring(conn, user_id, today, cache) -> int`: gọi khi mở tài khoản, ghi các khoản đã tới ngày kể cả tháng lỡ mở app, không ghi hai lần. Ngày 31 ở tháng ngắn là ngày cuối tháng. Khoản mới có ngày đã qua thì bắt đầu từ tháng sau.
- Mục tiêu: `monthly = ceil(còn thiếu / số tháng còn lại)`, tháng tạo tính là tháng đầu. Trạng thái `on_track`, `behind`, `late`, `done`. Tiền bỏ vào mục tiêu không tính là chi tiêu.
- Hiện chỉ bản web có màn hình cho các phần 11.3, 11.4 và biểu đồ cả năm.

## 12. export.py

- `export_csv(conn, user_id, path, *, month=None) -> int`: ghi file CSV và trả số dòng dữ liệu đã ghi, không tính dòng tiêu đề.
- Cột và thứ tự: `date`, `type`, `category`, `amount`, `note`. Bảng `transactions` có cột ghi chú tên `note`; dòng tiêu đề cố định bằng tiếng Anh, không dịch.
- Cột `type` ghi giá trị gốc `income` hoặc `expense`, không dịch. Cột `note` là `NULL` thì ghi chuỗi rỗng.
- Dùng module `csv`, mã hóa `utf-8-sig`, mở file với `newline=""`; ghi đè nếu file đã tồn tại. Thư mục không tồn tại thì để `FileNotFoundError` tự nổi lên, không tự tạo thư mục.
- `path` nhận `str` hoặc `pathlib.Path`. Không có giao dịch nào khớp thì vẫn tạo file chỉ có dòng tiêu đề và trả `0`.
- Chỉ xuất giao dịch của `user_id`; module chỉ đọc database. `user_id` phải là số nguyên dương, không phải `bool`, sai thì ném `ValueError`.
- `month=None` xuất tất cả giao dịch của người dùng. Nếu `month` có giá trị thì phải khớp `^[0-9]{4}-(0[1-9]|1[0-2])$`; sai thì ném `ValueError` trước khi mở file. Lọc theo tháng bằng `BETWEEN` trên ngày ISO, từ `YYYY-MM-01` đến `YYYY-MM-31`, như `stats.py`.
- Sắp xếp dòng theo `date` tăng dần, rồi `id` tăng dần.
- `category` là `t("category." + key)` nếu key khác `None`, ngược lại là tên đã lưu. `amount` định dạng bằng `f"{amount:.2f}"`.
- Chống CSV injection: nếu ô chữ `category` hoặc `note` bắt đầu bằng `=`, `+`, `-`, `@`, tab hoặc xuống dòng (`\n` hoặc `\r`) thì thêm dấu nháy đơn `'` vào đầu. Không đổi ô `amount` và `date`.

## 13. Đa ngôn ngữ (vi, en, zh_TW)

- `load_language(code)`, `set_language(code)`, `get_language()`, `t(key, **kwargs)`, `available_languages()`, `format_money(amount)`, `format_date(date_str)`.
- Thiếu khóa: lấy từ en, rồi hiển thị chính khóa.
- Ngôn ngữ người dùng lưu ở `users.language`; ngôn ngữ cho màn hình đăng nhập lưu ở `settings.json`.
- Mọi chuỗi hiển thị lấy qua `t()`. Ghi chú không dịch.
- Danh mục mặc định hiển thị `t('category.' + key)`; danh mục tự tạo có key rỗng, hiển thị name.
- Đổi ngôn ngữ ngay khi đang chạy qua Combobox, gọi `refresh_texts()` và vẽ lại biểu đồ.
- `settings.py`: `load_settings(path="settings.json") -> dict` luôn trả `{"language": mã}`; nếu file không tồn tại, JSON hỏng, nội dung không phải dict, `language` không phải chuỗi hoặc mã không thuộc `available_languages()`, trả `{"language": "vi"}` và không ném lỗi; file JSON có BOM UTF-8 (ví dụ do Notepad lưu) vẫn được đọc bình thường.
- `save_settings(settings: dict, path="settings.json") -> None`: ném `ValueError` nếu `settings` không phải dict hoặc `settings["language"]` không thuộc `available_languages()`; chỉ ghi khóa `language`, bỏ các khóa khác, bằng JSON UTF-8 (`ensure_ascii=False`, `indent=2`) vào file tạm cùng thư mục rồi thay thế bằng `os.replace`; nếu ghi file tạm lỗi thì xóa file tạm và giữ nguyên file cũ; thư mục không tồn tại thì để `FileNotFoundError` tự nổi lên.
- Luồng: màn hình đăng nhập đọc ngôn ngữ từ `settings.json`; sau đăng nhập thành công giao diện gọi `set_language(get_user_language(...))`; khi người dùng đổi ngôn ngữ bằng Combobox thì gọi `set_user_language` và `save_settings`.

## 14. Giao diện (ui/)

1. Đăng nhập / đăng ký
2. Trang chính: số dư, tổng thu, tổng chi
3. Danh sách giao dịch: tìm kiếm, lọc, sắp xếp, thêm, sửa, xóa, nút xuất CSV
4. Thống kê: biểu đồ tròn và cột, chọn tháng
5. Ngân sách: bảng hạn mức, thanh tiến độ
6. Trợ lý AI: cảnh báo, ô hỏi đáp

### 14.1 Quy ước chung
- Mỗi màn hình là một lớp trong file riêng ở `ui/`, có `refresh_texts()` để dịch lại chuỗi đang hiển thị mà không mất dữ liệu đang nhập. Các thẻ có thêm `refresh_data()`, được gọi mỗi khi thẻ được mở.
- `ui/forms.py` chứa hàm kiểm tra dữ liệu nhập, không import tkinter; trả khóa dịch của lỗi hoặc `None`.
- Giao diện không hiển thị nội dung `ValueError` của module nghiệp vụ mà hiển thị `t(khóa lỗi)`. Lỗi ngoài dự kiến được báo bằng hộp thoại, không đóng chương trình.
- `parse_amount(text, language)`: tiếng Việt hiểu `35.000` là ba mươi lăm nghìn; tiếng Anh và tiếng Trung hiểu `35,000` là ba mươi lăm nghìn.

### 14.2 Đăng nhập và khung ứng dụng
- `main.py` dùng `expense.db` và `settings.json` trong thư mục chứa nó, luôn đóng kết nối khi thoát.
- Tên đăng nhập được `strip()` trước khi gọi `register` và `login`. Tài khoản mới giữ ngôn ngữ đang chọn ở màn hình đăng nhập.
- Đổi ngôn ngữ có hiệu lực ngay, lưu vào `settings.json` và `users.language`; không ghi được `settings.json` thì ngôn ngữ vẫn đổi.

### 14.3 Các thẻ
- Menu dọc bên trái chọn thẻ. `ui/theme.py` chứa màu và kiểu bo góc (ảnh vẽ bằng Pillow, có sẵn khi cài matplotlib), `ui/icons.py` vẽ biểu tượng, `ui/chart_style.py` chỉnh màu biểu đồ; mỗi danh mục giữ một màu ở mọi tháng.
- Kích thước cửa sổ tính theo mức phóng to của màn hình.
- Mọi thẻ dùng chung một `SearchCache`. Thẻ giao dịch tìm bằng inverted index, sắp xếp bằng merge sort tự cài, lấy dòng đang chọn từ bảng băm.
- Dòng tổng dưới bảng giao dịch là thu trừ chi của các dòng đang hiện.
- Xuất CSV theo tháng đang lọc; không lọc tháng thì xuất tất cả. Không ghi được file thì hiện `error.export_failed`.
- Thẻ ngân sách cho đặt hạn mức trước cho tháng sau.

### 14.4 Bản web dùng thử
- `index.html` và `web/` chạy trên GitHub Pages. Trình duyệt tải Pyodide (Python bản WebAssembly) rồi chạy chính các module của dự án; `web/bridge.py` là cầu nối, `web/app.js` chỉ vẽ màn hình.
- Đăng ký, đăng nhập bằng `auth.py`. Tài khoản riêng nằm trong một file SQLite, chép vào IndexedDB của trình duyệt sau mỗi lần ghi, nên không đồng bộ sang máy khác. Tab khác vừa lưu thì tab này tải lại, tránh ghi đè.
- Mở trang là vào thẳng tài khoản mẫu `demo_zh` trong database `:memory:`; tải lại trang là về dữ liệu ban đầu. Nút đăng nhập / đăng ký ở cuối menu và trong trang cài đặt; đăng xuất thì hiện màn hình đăng nhập, từ đó quay lại được tài khoản mẫu. Khi khởi động, trang so số `v` với `index.html` mới nhất và tự tải lại nếu đang là bản cũ. Tab đang đăng nhập được nhớ bằng `sessionStorage`. Trang thống kê có thêm so sánh tổng chi với tháng trước (`compare_total`). Bản web không có quản lý danh mục và biểu đồ matplotlib như bản desktop.
- Giao diện: năm mục (trang chủ, giao dịch, thống kê, ngân sách, trợ lý AI). Màn hình rộng dùng menu bên trái, điện thoại dùng thanh dưới cùng và nút + tròn. Giao dịch gom theo ngày, bấm vào một dòng để sửa hoặc xóa; bộ lọc nằm sau nút lọc. Ngân sách, mục tiêu tiết kiệm và khoản lặp lại là ba tab của một trang.
- Trang cài đặt (bấm vào tên tài khoản): ngôn ngữ, đăng nhập / đăng xuất, xuất CSV toàn bộ giao dịch, bảng so sánh tốc độ tìm kiếm.

## 15. Quy tắc code

- Mỗi lần một file; type hint và docstring cho mọi hàm.
- Dữ liệu sai thì báo lỗi dễ hiểu, không thoát chương trình.
- Chương 14 và 8, 9 tự cài thuật toán, comment tiếng Việt.
- Mỗi module có test trong tests/.
- Truyền conn và user_id qua tham số, không dùng biến toàn cục (ngoại lệ: trạng thái ngôn ngữ trong i18n.py).
- Mỗi dòng tối đa 79 ký tự.

## 16. Thứ tự làm

database → auth → transactions → i18n → sorting_search → search_index → stats → charts → budget → ai_assistant → export → settings → ui → seed_data, benchmark, báo cáo.

## 17. Tiêu chí hoàn thành

- Đăng ký, đăng nhập, thêm, sửa, xóa đúng.
- Tìm từ khóa đúng và nhanh hơn tìm tuyến tính (có số liệu).
- Biểu đồ đúng; AI đưa ra ít nhất 4 loại cảnh báo.
- Dữ liệu và ngôn ngữ còn nguyên sau khi mở lại.
- Tìm được "咖啡", "cà phê", "coffee".
