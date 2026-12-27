# STLab04 – API testing cho EduCanteen API

Bài tập môn Software Testing: 174 API test (requests + pytest + jsonschema) cho 12 requirement của EduCanteen API.

| | v1 (chưa sửa) | v2 (đã sửa) |
|---|---|---|
| PASS / tổng số | 155 / 174 | 174 / 174 |
| FAIL | 19 (9 defect) | 0 |
| Requirement có test | 12/12 | 12/12 |

Bộ test phát hiện 10/10 mutant; bộ chỉ kiểm tra status code phát hiện 1/10.

## Chạy lại từ đầu

**Google Colab:** upload file `.ipynb` rồi chọn Runtime → Run all. Không cần cài gì thêm.

**Windows (PowerShell):** cần bật UTF-8 trước khi mở Jupyter, nếu không output tiếng Việt có thể gây lỗi mã hóa.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
jupyter lab
```

Mở notebook và chọn Run All. Chạy hết mất khoảng 2–3 phút. Notebook tự tạo lại mọi file trong `stlab04_assignment/`.

Một số cell cuối (3.5, 3.7, 4.1) có FAIL đúng ý đồ, để minh họa code sai.

## Cấu trúc

| Đường dẫn | Nội dung |
|---|---|
| `*_STLab04.ipynb` | Notebook đã chạy, còn output |
| `*_STLab04.pdf` | Báo cáo |
| `report/report.html` | Bản nguồn của báo cáo PDF |
| `stlab04_assignment/canteen_api_v1.py` | API gốc, có lỗi |
| `stlab04_assignment/canteen_api.py` | API v2, mỗi chỗ sửa có ghi chú DEF-xx |
| `stlab04_assignment/conftest.py`, `schemas.py` | Fixture dùng chung, JSON Schema |
| `stlab04_assignment/test_dishes.py`, `test_staff.py`, `test_orders.py` | Bộ test chính, REQ-01 → REQ-12 |
| `stlab04_assignment/test_data.xlsx` | Bảng test data |
| `stlab04_assignment/reports/v1`, `reports/v2` | Test Report: Excel, HTML, CSV, XML, biểu đồ |
| `stlab04_assignment/reports/mutants.csv` | Kết quả mutant |
| `stlab04_assignment/demo_*.py`, `test_code_review.py`, `test_proposal.py`, `canteen_api_proposal.py` | Minh chứng cho Phần 3 và Phần 4 |

## Cấu hình

File test chỉ đọc biến môi trường, xem `.env.example`. Tài khoản trong notebook và `canteen_api.py` là dữ liệu mẫu của đề bài, chỉ có trong API chạy trên máy; không phải mật khẩu thật.

Bật lại API trước mỗi lượt chạy vì test khóa tài khoản làm khóa SV3 cho tới khi API khởi động lại.
