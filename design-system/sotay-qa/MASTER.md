# Design System Master: Sổ tay Sinh viên Q&A

Nguồn sự thật cho mọi quyết định giao diện của app. Khi thiết kế hoặc code một màn, đọc file này trước.
Nếu có file trong `design-system/sotay-qa/pages/<tên-màn>.md` thì quy tắc ở đó ghi đè file này.

Chọn bằng skill UI UX Pro Max v2.15.0 (`.claude/skills/ui-ux-pro-max`), đã chỉnh cho sản phẩm tiếng Việt cần độ tin cậy.
Plan đầy đủ (màn hình, trạng thái, component, câu chữ, ánh xạ API): doc "Plan thiết kế UI/UX: Sổ tay Sinh viên Q&A (RAPTOR)".

## Lựa chọn chính

| Thành phần | Chọn | Ghi chú |
|---|---|---|
| Phong cách | AI-Native UI (`ai-native-ui`) | Ít khung viền, chữ stream dần, context card viền trái, ô nhập dính đáy |
| Mode | Chỉ light mode | Không làm dark mode |
| Màu nhấn | Xanh tri thức `#2563EB` | Không dùng tím AI mặc định (#7C3AED / #6366F1) |
| Font | Be Vietnam Pro (tiêu đề, nút) + Noto Sans (chữ thân) | Cặp "Vietnamese Friendly". Không dùng DM Sans (không có bộ chữ tiếng Việt) |
| Icon | Lucide (`lucide-react`), nét 1.75px, cỡ 16/20/24 | Không dùng emoji làm icon |

## Stack

Frontend là React + Vite + CSS thuần (biến trong `frontend/src/index.css`), không dùng Tailwind hay shadcn/ui.
Không dùng các skill `ui-styling`, `design`, `brand`, `banner-design`, `slides` cho app này; chỉ dùng `ui-ux-pro-max` và file này.

## Token (CSS variables, đặt trong `frontend/src/index.css`)

```css
@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=Noto+Sans:wght@400;500;600;700&display=swap');

:root {
  /* Màu */
  --color-primary: #2563EB;        --color-on-primary: #FFFFFF;
  --color-primary-hover: #1D4ED8;  /* hover nút chính */
  --color-primary-soft: #DBEAFE;   /* nền chip [n], bong bóng câu hỏi */
  --color-on-primary-soft: #1D4ED8; /* chữ trên nền primary-soft (chip [n]): 5.49:1; primary trên soft chỉ 4.24:1 */
  --color-text: #0F172A;           --color-text-muted: #475569;
  --color-text-subtle: #64748B;    /* placeholder, chú thích (4.55:1 trên bg) */
  --color-border: #E2E8F0;         --color-border-strong: #CBD5E1;  /* viền ô nhập */
  --color-surface: #FFFFFF;        --color-bg: #F8FAFC;
  --color-layer-0: #475569;        --color-layer-0-bg: #F1F5F9;  /* Đoạn gốc */
  --color-layer-1: #6D28D9;        --color-layer-1-bg: #EDE9FE;  /* Tóm tắt cấp 1 */
  --color-layer-2: #0F766E;        --color-layer-2-bg: #CCFBF1;  /* Tóm tắt cấp 2 */
  --color-layer-3: #BE185D;        --color-layer-3-bg: #FCE7F3;  /* Tóm tắt cấp 3+ */
  --color-refusal: #92400E;        --color-refusal-bg: #FFFBEB;  --color-refusal-border: #FCD34D;
  --color-danger: #B91C1C;         --color-danger-bg: #FEF2F2;   --color-danger-border: #FECACA;
  --color-success: #15803D;        --color-success-bg: #F0FDF4;
  --color-overlay: rgb(15 23 42 / 0.40);  /* lớp phủ sau sheet, drawer, modal */

  /* Chữ */
  --font-heading: 'Be Vietnam Pro', 'Noto Sans', system-ui, sans-serif;
  --font-body: 'Noto Sans', 'Be Vietnam Pro', system-ui, sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, monospace;
  /* xs 12/16/500 · sm 14/20/400 · base 16/26/400 · lg 18/28/600 · xl 24/32/700 */

  /* Khoảng cách, bo góc, bóng */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-6: 24px; --space-8: 32px; --space-12: 48px; --space-16: 64px;
  --radius-sm: 6px; --radius-md: 10px; --radius-lg: 16px; --radius-full: 9999px;
  --shadow-sm: 0 1px 2px rgb(15 23 42 / 0.06);
  --shadow-md: 0 4px 12px rgb(15 23 42 / 0.08);

  /* Layout */
  --content-max: 720px; --panel-width: 420px; --sidebar-width: 260px; --header-height: 56px;

  /* Chuyển động */
  --duration-fast: 150ms; --duration-base: 250ms; --ease: cubic-bezier(0.2, 0, 0, 1);
}
/* Breakpoints: sm 640, md 768, lg 1024, xl 1280 */
```

## Quy tắc thống nhất (checklist review)

- [ ] Chỉ một màu nhấn (`--color-primary`). Màu tầng chỉ cho badge và viền trái thẻ Nguồn; vàng chỉ cho từ chối; đỏ chỉ cho lỗi.
- [ ] Không gradient, không glassmorphism, không nền tím/hồng kiểu AI.
- [ ] Bóng chỉ `--shadow-sm` (thẻ) và `--shadow-md` (ngăn, modal). Bo góc 10px thẻ, 6px chip/badge, tròn cho nút icon.
- [ ] Câu hỏi của người dùng: bong bóng nhỏ canh phải, nền `--color-primary-soft`. Câu trả lời: thẻ rộng canh trái, nền trắng.
- [ ] Thẻ Nguồn là context card: viền trái 3px theo màu tầng, các viền khác 1px `--color-border`. Badge tầng luôn có chữ, không chỉ màu.
- [ ] Đang tìm nguồn: skeleton 3 dòng kèm chỉ báo 3 chấm nhấp nháy, không spinner. Câu trả lời stream từng chữ.
- [ ] Chuyển động 150–250ms, cùng `--ease`; tắt khi `prefers-reduced-motion`.
- [ ] Chữ thân 16px (ô nhập cũng 16px để iOS không zoom), không chữ nào dưới 12px, line-height câu trả lời ≥ 1.6.
- [ ] Mọi màu lấy từ biến, không có mã hex rời trong component.
- [ ] Mọi phần tử bấm được có `cursor: pointer`, hover và focus ring rõ (2px `--color-primary`, offset 2px). Vùng bấm ≥ 44×44px trên mobile.
- [ ] Tương phản chữ ≥ 4.5:1.
- [ ] Kiểm tra ở 375, 768, 1024, 1440px.

## Cần tránh

- Màu neon, nhiều màu nhấn cạnh nhau, hoạt ảnh gắt.
- Spinner chờ lâu không giải thích.
- Hiện dữ liệu API không trả về (ví dụ "độ tin cậy %").
- Dùng thuật ngữ kỹ thuật (node, token, retrieve) ở giao diện thường; chỉ dùng trong Chế độ nâng cao.
