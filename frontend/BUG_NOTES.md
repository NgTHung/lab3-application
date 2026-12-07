# Ghi chú lỗi frontend

Danh sách các lỗi giao diện hỏi đáp Sổ tay SV: lỗi đã chỉnh và lỗi còn cần chỉnh.
Trạng thái được đối chiếu với `master` tại commit `b24cf00` (PR #2, commit sửa `144130d`). Mục 6 được sửa trên nhánh `fix/answer-markdown`.

## Đã chỉnh

| # | Lỗi | Cách sửa | Vị trí |
|---|-----|----------|--------|
| 1 | Xóa lịch sử nhưng màn hình vẫn giữ nguyên câu hỏi/câu trả lời hiện tại | `clearHistory()` xóa lịch sử rồi gọi `newQuestion()` để đưa về màn hình mới | `frontend/src/App.tsx:152` |
| 2 | Nút thích/không thích bị khóa sau lần bấm đầu, không đổi được đánh giá | `toggleRating()` cho phép đổi hoặc rút đánh giá (rating `0`); đánh giá được lưu cùng lịch sử, backend nhận `feedback_id` | `frontend/src/Answer.tsx:68` |
| 3 | Ô nhập chat có chiều cao cố định, không giãn theo nội dung | Ô nhập dùng `field-sizing: content`, cao từ 1 đến 10 dòng rồi cuộn | `frontend/src/index.css:97` |
| 4 | Dòng cảnh báo dưới ô chat luôn hiện, kể cả khi chưa hỏi gì | Cảnh báo chỉ hiện dưới ô chat khi đã có câu hỏi; ở màn hình trống thì nằm dưới các gợi ý | `frontend/src/App.tsx:374` |
| 5 | Chế độ so sánh không xóa nội dung ô nhập sau khi gửi | Gọi `setInput('')` sau khi gửi câu hỏi | `frontend/src/Compare.tsx:59` |
| 6 | Câu trả lời của mô hình hiện nguyên ký hiệu markdown (`**đậm**`, `- danh sách`, `###`, bảng…) | `AnswerText` render bằng `react-markdown` + `remark-gfm` (bảng, gạch ngang) + `remark-breaks` (giữ xuống dòng đơn). Plugin `remarkCitations` đổi `[n]` thành nút nguồn trong đoạn văn, danh sách, bảng; `[n]` trong code và trong chữ của link giữ nguyên. HTML thô hiện dạng chữ, link không an toàn bị bỏ, ảnh bị chặn. Bỏ `pre-wrap`, thêm style cho tiêu đề, danh sách, bảng (cuộn ngang), code, trích dẫn khối. Áp dụng cho cả trang hỏi đáp, lịch sử và chế độ so sánh | `frontend/src/Answer.tsx:15`, `frontend/src/lib/remarkCitations.ts`, `frontend/src/index.css:148` |

Lưu ý cho mục 3: `field-sizing` chưa được Firefox hỗ trợ, trên trình duyệt đó ô nhập vẫn giữ chiều cao 1 dòng. Nếu cần hỗ trợ Firefox thì thêm cách tự tính chiều cao bằng JS (`scrollHeight`).

Lưu ý cho mục 6: khi đang stream, `**` chưa đóng hiện tạm dạng ký tự cho tới khi dấu đóng tới, giao diện không vỡ. Thẻ HTML mô hình viết (kể cả `<br>` trong bảng) hiện dạng chữ, vì không render HTML thô. Bundle JS tăng khoảng 50 kB gzip.

## Cần chỉnh

Hiện không còn mục nào.
