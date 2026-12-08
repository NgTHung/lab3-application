# Ghi chú lỗi frontend

Danh sách các lỗi giao diện hỏi đáp Sổ tay SV: lỗi đã chỉnh và lỗi còn cần chỉnh.
Trạng thái được đối chiếu với `master` tại commit `b24cf00` (PR #2, commit sửa `144130d`).

## Đã chỉnh

| # | Lỗi | Cách sửa | Vị trí |
|---|-----|----------|--------|
| 1 | Xóa lịch sử nhưng màn hình vẫn giữ nguyên câu hỏi/câu trả lời hiện tại | `clearHistory()` xóa lịch sử rồi gọi `newQuestion()` để đưa về màn hình mới | `frontend/src/App.tsx:152` |
| 2 | Nút thích/không thích bị khóa sau lần bấm đầu, không đổi được đánh giá | `toggleRating()` cho phép đổi hoặc rút đánh giá (rating `0`); đánh giá được lưu cùng lịch sử, backend nhận `feedback_id` | `frontend/src/Answer.tsx:48` |
| 3 | Ô nhập chat có chiều cao cố định, không giãn theo nội dung | Ô nhập dùng `field-sizing: content`, cao từ 1 đến 10 dòng rồi cuộn | `frontend/src/index.css:97` |
| 4 | Dòng cảnh báo dưới ô chat luôn hiện, kể cả khi chưa hỏi gì | Cảnh báo chỉ hiện dưới ô chat khi đã có câu hỏi; ở màn hình trống thì nằm dưới các gợi ý | `frontend/src/App.tsx:374` |
| 5 | Chế độ so sánh không xóa nội dung ô nhập sau khi gửi | Gọi `setInput('')` sau khi gửi câu hỏi | `frontend/src/Compare.tsx:59` |

Lưu ý cho mục 3: `field-sizing` chưa được Firefox hỗ trợ, trên trình duyệt đó ô nhập vẫn giữ chiều cao 1 dòng. Nếu cần hỗ trợ Firefox thì thêm cách tự tính chiều cao bằng JS (`scrollHeight`).

## Cần chỉnh

### 6. Render lại markdown trong câu trả lời của mô hình

- **Hiện trạng:** `AnswerText` (`frontend/src/Answer.tsx:12`) chỉ tách chuỗi theo trích dẫn `[n]` rồi hiển thị dạng văn bản thô với `white-space: pre-wrap` (`frontend/src/index.css:148`). Các ký hiệu markdown như `**đậm**`, `- danh sách`, `1.`, `###`, bảng… hiện nguyên ký tự.
- **Cần làm:**
  - Render markdown (ví dụ `react-markdown` + `remark-gfm` cho bảng và danh sách) và giữ được nút trích dẫn `[n]` bấm được bên trong đoạn văn, danh sách, bảng.
  - Chạy được khi câu trả lời đang stream: markdown dở dang (như `**` chưa đóng) không làm vỡ giao diện.
  - Không render HTML thô từ mô hình (tránh XSS).
  - Áp dụng cho cả trang hỏi đáp và hai cột ở chế độ so sánh (`Compare.tsx` dùng chung `AnswerText`).
  - Thêm style cho tiêu đề, danh sách, bảng, code trong `.answer-text` và bỏ `pre-wrap` khi đã render markdown.
