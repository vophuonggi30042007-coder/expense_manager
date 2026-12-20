Dự án: ứng dụng quản lý chi tiêu cá nhân bằng Python 3.10, Tkinter, SQLite, matplotlib.
Luôn đọc docs/SPEC.md trước khi viết code. Dùng đúng tên hàm và tham số trong đặc tả.
Quy tắc:
- Mọi hàm có type hint và docstring ngắn.
- SQL luôn dùng tham số ?, không nối chuỗi.
- Không viết chuỗi cứng trên giao diện, dùng t('khóa') từ i18n.py.
- search_index.py và sorting_search.py phải tự cài thuật toán, không dùng sorted() hay thư viện tìm kiếm. Comment bằng tiếng Việt.
- Không sửa file khác ngoài file được yêu cầu.
- Không thêm thư viện ngoài matplotlib và pytest.
- Mỗi module có test trong tests/ dùng pytest, database tạm dùng tmp_path.
