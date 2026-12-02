# Bộ thiết kế hi-fi: Sổ tay SV Hỏi đáp

Bộ HTML hi-fi dựng theo plan thiết kế UI/UX và `../MASTER.md`, dùng để nhập vào Figma bằng plugin **html.to.design**. Mỗi file HTML là một trang trong file Figma.

| File | Trang Figma | Bề rộng viewport khi nhập |
|---|---|---|
| `00-cover.html` | 00 Cover | 1536 |
| `01-foundations.html` | 01 Foundations (màu, chữ, khoảng cách, icon, bảng tương phản) | 1632 |
| `02-components.html` | 02 Components (22 component + Button, đủ variant) | 1536 |
| `03-mobile-375.html` | 03 Screens / Mobile 375 (S1–S13 + màn phụ, 29 frame) | 2304 |
| `04-desktop-1440-tablet-768.html` | 04 Screens / Desktop 1440 + Tablet 768 (27 frame) | 3072 |
| `05-prototype.html` | 05 Prototype (bảng nối 2 luồng) | 1536 |
| `06-handoff.html` | 06 Handoff (hành vi, ánh xạ API, token CSS) | 1536 |
| `index.html` | Mục lục + hướng dẫn | 1536 |

## Xem nhanh

Mở `index.html` bằng Chrome. Font (Be Vietnam Pro, Noto Sans, JetBrains Mono, giấy phép SIL OFL) nằm trong `fonts/`, nên xem được cả khi không có mạng.

## Nhập vào Figma

1. Cài plugin **html.to.design** trong Figma và tiện ích Chrome **html.to.design**.
2. Trong thư mục này chạy `python -m http.server 8000`, mở `http://localhost:8000/` bằng Chrome.
3. Mở từng file, đặt bề rộng viewport như bảng trên, bấm tiện ích html.to.design để chụp trang.
4. Trong Figma chạy plugin html.to.design, nhập vào đúng trang (00 Cover, 01 Foundations…). Bật "Create local styles" nếu được hỏi.
5. Sau khi nhập: gom các ô variant ở trang 02 thành Component Set, tạo Variables theo trang 01, nối prototype theo bảng ở trang 05.

Frame đặt tên `Man / TrangThai / ThietBi` (ví dụ `HoiDap / S7-TuChoi / 375`). Dữ liệu mẫu lấy từ `backend/app/services/mock.py`.

## Plugin hoàn thiện (Variables, Component Set, Prototype)

Dùng cho file đã nhập bằng Figma MCP (khung `02 Components`, `03 Screens…`, `04 Screens…`).

1. Mở file trong **Figma desktop**.
2. Menu **Plugins → Development → Import plugin from manifest…**, chọn `plugin/manifest.json`.
3. Chạy **Sổ tay SV · Hoàn thiện thiết kế**, đợi bảng "Kết quả". Dòng có `⚠` là phần cần làm tay.

Link "Mở trang 61" trỏ tới `http://localhost:8000/static/sotay.pdf#page=62`.
