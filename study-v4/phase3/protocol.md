# Phase 3 — Pilot mở rộng

Đây là protocol nội bộ, chưa đăng ký công khai. Danh sách ban đầu trong projects.txt gồm 21 repo do nhóm chọn có chủ đích. Không đưa bốn dự án pilot vào tập kiểm định. Mỗi repo là một đơn vị, kể cả repo nhiều module. Dùng nhánh mặc định, ghim SHA khi tải. Không thay repo dựa trên kết quả mô hình.

## Sàng lọc

- Chỉ lấy file Java thuộc đường dẫn src/main/java ở gốc hoặc trong module. Chỉ đọc mã nguồn, không chạy build.
- Mốc cơ sở là 00:00 UTC ngày 01/01/2023. Lấy đoạn lịch sử first-parent liên tục kết thúc trước hoặc đúng mốc, không chứa commit muộn hơn mốc.
- Trong 12 quý lịch 2020–2022, yêu cầu ít nhất 8 quý có commit first-parent chạm file Java thuộc phạm vi. Hoạt động Git là chỉ báo sơ bộ, có thể gồm comment. Phải có lịch sử trước hoặc tại đầu 2020 và HEAD đủ bao phủ 90 ngày sau 01/10/2025.
- Yêu cầu ít nhất 40 file có cảnh báo PMD 7.21.0 quickstart ở mốc cơ sở. Báo riêng lỗi quét và thiếu dữ liệu. Giữ danh sách dự án cố định sau sàng lọc, không yêu cầu biết trước số ca dương trong giai đoạn kiểm định.

## Đánh giá dự kiến

12 mốc đầu quý 2023–2025, cửa sổ 90 ngày. Kiểm tra ngưỡng 40 ứng viên từng quý trước chấm. Công bố các quý bị loại và các quý không có ca dương. Dùng lịch sử huấn luyện ở các dự án khác có nhãn trưởng thành nghiêm ngặt trước cutoff. Tách thích ứng có lịch sử dự án đích khỏi đánh giá không dùng nhãn đích. So sánh M2, M2Count, M3, xếp theo số cảnh báo, Dynamic và BAWP k=3 z=0,5. Oracle chỉ làm tham chiếu.

Chỉ số chính là recall ở 10% byte, tổng hợp đều theo dự án sau khi tổng hợp đều theo quý hợp lệ. Báo thêm 10% file, trọng số theo số ca dương, bỏ lần lượt từng dự án và từng quý, và so sánh trên giao các quý. Tách kết quả theo từng outcome A–D. D đo giảm số lượng cùng rule, không suy diễn là sửa lỗi. Trước khi kiểm định cần khóa thêm quy tắc ghép từng cảnh báo, suppression, kiểm tra thủ công và xử lý dự án cùng họ.

## Bổ sung trước khi đánh giá

Sau khi có 7/11 dự án đầu đạt sàng lọc, thêm 8 ứng viên trong reserve.txt theo cùng quy tắc, giữ toàn bộ repo đạt điều kiện. Chưa xem nhãn tương lai hay điểm mô hình của tập mới. Sửa URL HikariCP sang brettwooldridge/HikariCP. Không bỏ qua lỗi xử lý PMD để đưa dự án vào mẫu.

## Khóa phân tích Phase 3B trước khi xem kết quả

Giữ nguyên A–D như pilot, với D là giảm số cảnh báo của ít nhất một rule có vị trí cũ gần hunk Git ±2 dòng. D là chỉ báo ở mức file. Không tự động kết luận đã sửa lỗi. Đối sánh instance theo track.py và kiểm tra suppression là phân tích bổ sung trên mẫu, không thay nhãn chính. Lấy tối đa 40 mẫu mỗi tầng Y1, Y2, C không D, D theo seed 20261219 để hai người chấm độc lập, chưa dùng nhãn thủ công trước khi hoàn tất. Dùng Git first-parent với thứ tự thời gian tích lũy đơn điệu. Thay đổi token giữa hai đầu kỳ hoặc xóa đường dẫn thuộc B. Một snapshot lỗi quét ở đầu kỳ hoặc lỗi quét cuối kỳ tại file ứng viên bị loại. Không dùng snapshot dưới 40 file để huấn luyện hoặc chấm. Kiểm tra thêm khi loại cả hai repo Jackson khỏi train nếu test trên một repo Jackson. Giữ các họ khác theo từng repo. Đánh giá độ nhạy bằng cách thay đổi tập tính điểm, giữ nguyên dự đoán.
