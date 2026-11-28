"""Table of contents of So tay Sinh vien 2023-2024 (printed page -> section).

Taken from the MUC LUC page. Printed page = PDF page - 1 (the cover has no number).
"""

TOC: list[tuple[int, str]] = [
    (0, "Mở đầu"),
    (2, "Tổng quan về Trường ĐH Khoa học tự nhiên, ĐHQG-HCM"),
    (6, "Các phòng chức năng, Thư viện"),
    (18, "Các khoa"),
    (42, "Đoàn Thanh niên, Hội Sinh viên, Trung tâm Hỗ trợ Sinh viên"),
    (45, "Trung tâm Ngoại ngữ"),
    (46, "Kế hoạch năm học 2023 - 2024"),
    (48, "Quy chế Đào tạo trình độ Đại học"),
    (72, "Quy định Công tác Khảo thí"),
    (77, "Quy định trách nhiệm của cán bộ và người học trong các kỳ thi"),
    (85, "Quy chế Công tác sinh viên"),
    (98, "Phụ lục vi phạm và khung xử lý kỷ luật sinh viên"),
    (102, "Quy chế Đánh giá kết quả rèn luyện sinh viên"),
    (110, "Phụ lục Khung điểm đánh giá kết quả rèn luyện"),
    (119, "Quy chế Ngoại trú, Nội trú"),
    (124, "Nội quy cơ quan"),
    (128, "Quy định xét cấp học bổng khuyến khích học tập"),
    (133, "Miễn giảm học phí, Trợ cấp xã hội, Chính sách sinh viên dân tộc thiểu số và khuyết tật"),
    (138, "Danh mục điện thoại các tổ đảm bảo ANTT"),
    (141, "Một vài mách nhỏ tân sinh viên"),
    (147, "Các tuyến xe buýt trong khu ĐHQG-HCM"),
]

PAGE_OFFSET = 1  # printed = pdf_page - PAGE_OFFSET


def section_for_page(printed_page: int) -> str:
    current = TOC[0][1]
    for start, title in TOC:
        if printed_page >= start:
            current = title
        else:
            break
    return current
