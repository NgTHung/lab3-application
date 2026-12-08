# Ghi chú lỗi frontend

Danh sách các lỗi giao diện hỏi đáp Sổ tay SV: lỗi đã chỉnh và lỗi còn cần chỉnh.
Trạng thái được đối chiếu với `master` tại commit `b24cf00` (PR #2, commit sửa `144130d`). Mục 6 được sửa trên nhánh `fix/answer-markdown`.

## Đã chỉnh

| # | Lỗi | Cách sửa | Vị trí |
|---|-----|----------|--------|
| 1 | Xóa lịch sử nhưng màn hình vẫn giữ nguyên câu hỏi/câu trả lời hiện tại | `clearHistory()` xóa lịch sử rồi gọi `newQuestion()` để đưa về màn hình mới | `frontend/src/App.tsx:152` |
| 2 | Nút thích/không thích bị khóa sau lần bấm đầu, không đổi được đánh giá | `toggleRating()` cho phép đổi hoặc rút đánh giá (rating `0`); đánh giá được lưu cùng lịch sử, backend nhận `feedback_id` | `frontend/src/Answer.tsx:106` |
| 3 | Ô nhập chat có chiều cao cố định, không giãn theo nội dung | Ô nhập dùng `field-sizing: content`, cao từ 1 đến 10 dòng rồi cuộn | `frontend/src/index.css:97` |
| 4 | Dòng cảnh báo dưới ô chat luôn hiện, kể cả khi chưa hỏi gì | Cảnh báo chỉ hiện dưới ô chat khi đã có câu hỏi; ở màn hình trống thì nằm dưới các gợi ý | `frontend/src/App.tsx:374` |
| 5 | Chế độ so sánh không xóa nội dung ô nhập sau khi gửi | Gọi `setInput('')` sau khi gửi câu hỏi | `frontend/src/Compare.tsx:59` |
| 6 | Câu trả lời của mô hình hiện nguyên ký hiệu markdown (`**đậm**`, `- danh sách`, `###`, bảng…), HTML và công thức | `AnswerText` render bằng `react-markdown` + `remark-gfm` (bảng, gạch ngang) + `remark-breaks` (giữ xuống dòng đơn). HTML của mô hình được render qua `rehype-raw` rồi lọc bằng `rehype-sanitize` (danh sách cho phép của GitHub, thêm `<u>`; bỏ script, `<style>`, iframe, form, thuộc tính sự kiện, style inline, URL không an toàn). Công thức LaTeX `$…$`, `$$…$$`, `\(…\)`, `\[…\]` render bằng `remark-math` + KaTeX. Plugin `rehypeCitations` đổi `[n]` thành nút nguồn ở mọi chỗ (đoạn văn, danh sách, bảng, HTML); `[n]` trong code, công thức và chữ của link giữ nguyên; dòng `[n]: url` không biến `[n]` thành link ngoài. `\[…\]` chỉ thành khối công thức khi đứng riêng dòng (giữ thụt lề nên vẫn nằm trong mục danh sách), còn trong bảng, danh sách hay giữa câu thì giữ dạng inline; `\[n\]` là trích dẫn. `$…$` theo quy tắc của Pandoc: chỉ là công thức khi sau `$` mở và trước `$` đóng không có khoảng trắng, và sau `$` đóng không có chữ số; các `$` đơn khác (`$5`, `$10.`, `$1,000`) là ký hiệu tiền. Link `#…` và chú thích cuối (`[^1]`) hiện dạng chữ để không đổi route hash của app. Ảnh bị chặn. Bỏ `pre-wrap`, thêm style cho tiêu đề, danh sách, bảng (cuộn ngang), code, trích dẫn khối, công thức. Áp dụng cho trang hỏi đáp, lịch sử và chế độ so sánh | `frontend/src/Answer.tsx:33`, `frontend/src/lib/rehypeCitations.ts`, `frontend/src/lib/prepareMarkdown.ts`, `frontend/src/lib/math.ts`, `frontend/src/index.css:148` |

Lưu ý cho mục 3: `field-sizing` chưa được Firefox hỗ trợ, trên trình duyệt đó ô nhập vẫn giữ chiều cao 1 dòng. Nếu cần hỗ trợ Firefox thì thêm cách tự tính chiều cao bằng JS (`scrollHeight`).

Lưu ý cho mục 6: khi đang stream, `**` hay `$$` chưa đóng hiện tạm dạng ký tự cho tới khi dấu đóng tới, giao diện không vỡ. Giá tiền mà sau đó có `$` dính liền chữ, kiểu `$5 hoặc 10$ mỗi tháng`, vẫn bị hiểu là công thức "5 hoặc 10" (Pandoc cũng vậy); cách viết tiền thông thường như `$5 và $10` không bị. KaTeX (JS khoảng 79 kB gzip, CSS và font) chỉ được tải khi câu trả lời có công thức; trong lúc tải, công thức hiện dạng mã TeX. Bundle chính tăng từ khoảng 92 kB lên 195 kB gzip, chủ yếu do bộ parse markdown và HTML. Khi stream, câu trả lời được render qua `useDeferredValue`: máy kịp thì render mọi chunk, máy không kịp thì React bỏ các chunk ở giữa và render bản mới nhất. Mỗi lần parse vẫn chạy liền một mạch, nên với câu trả lời rất dài trên máy chậm, mỗi lần cập nhật vẫn có thể khựng một chút.

## Cần chỉnh

Hiện không còn mục nào.
