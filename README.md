# 個人記帳管理系統

用 Python 寫的桌面記帳程式。可以記帳、搜尋、看統計圖表、設定預算，AI 會自動選類別，也會提醒你別超支。

**[打開網頁版，直接試用](https://vophuonggi30042007-coder.github.io/expense_manager/)**

![網頁版首頁](docs/images/web.png)

## 功能

- 新增、編輯、刪除收入和支出
- 用關鍵字搜尋備註（中文、英文、越南文，越南文沒有聲調符號也可以）
- 圓餅圖和每月比較長條圖
- 每一類的預算和進度條
- 輸入備註，AI 自動選類別
- AI 助理：六種提醒
- 用聊天記帳和提問：「昨天早餐 50，午餐 120」、「可以買 500 的書嗎？」、「怎麼省錢？」
- 拍收據自動填金額：先讀電子發票 QR code，沒有的話用文字辨識（網頁版）
- 每月固定收支自動記錄、存錢目標（網頁版）
- 一整年的收支趨勢圖（網頁版）
- 匯出 CSV
- 繁體中文、英文、越南文隨時切換

## 四個章節怎麼用

| 章節 | 方法 | 檔案 |
| --- | --- | --- |
| 第 14 章 檔案結構 | 反向索引、雜湊表 | `search_index.py` |
| 第 8、9 章 演算法 | 合併排序、二分搜尋（日期篩選）、Big-O 速度比較 | `sorting_search.py`、`run_benchmark.py` |
| 第 15 章 資料庫 | SQLite、SQL 統計 | `database.py`、`transactions.py`、`stats.py`、`budget.py` |
| 第 20 章 人工智慧 | 單純貝氏分類、規則式代理人、聊天意圖辨識、收據文字辨識 | `category_ai.py`、`ai_assistant.py`、`chat_ai.py`、`receipt.py` |

畫面程式在 `ui/`，三種語言的文字在 `locales/`，測試在 `tests/`。

## 執行方式

需要 Python 3.10 以上。

```
pip install matplotlib pytest
python seed_data.py
python main.py
```

`seed_data.py` 會建立示範帳號：`demo_zh`，密碼 `demo123`。

比較搜尋速度：

```
python run_benchmark.py
```

執行測試：

```
pytest -q
```

## 網頁版

網頁版用 Pyodide 在瀏覽器裡執行同樣的 Python 程式（`web/bridge.py`）。打開就有示範資料，也可以註冊自己的帳號，資料存在自己的瀏覽器裡。完整功能請用桌面版。

## 使用的工具

開發時使用 GitHub Copilot 和 Claude 協助寫程式。讀收據用 [zxing-wasm](https://github.com/Sec-ant/zxing-wasm) 和 [Tesseract.js](https://github.com/naptha/tesseract.js)。
