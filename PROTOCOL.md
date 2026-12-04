# Giao thức kiểm chứng trên Git và PMD

## Câu hỏi và đầu ra chính

Kiểm tra liệu xếp theo số cảnh báo phân tích tĩnh có thu hồi thêm tệp thực sự thay đổi so với xếp theo số commit gần đây, ở ngân sách chọn 10% số tệp. So sánh thêm baseline theo mức ưu tiên cao nhất của PMD. Giữ ngân sách 5% và 20% để kiểm tra độ nhạy. Các phát hiện PMD là thước đo quy ước của vấn đề mã nguồn và có thể bao gồm cả cảnh báo ngoài phạm vi nợ kỹ thuật.

## Dự án và thời gian

Chọn jsoup và JFreeChart vì cả hai là kho Java công khai ngoài Technical Debt Dataset và có lịch sử mã sản xuất dưới src/main/java. Đây là mẫu thuận tiện gồm hai dự án. Manifest cố định đầu Git và tám mốc UTC, ngày 1/1 và 1/7 trong các năm 2022–2025. Chỉ dùng nhánh mặc định theo chuỗi first-parent, với thay đổi merge tính theo diff so với cha đầu. Chạy PMD 7.21.0 với Java quickstart tại commit lịch sử gần nhất thỏa cutoff. Báo cáo số tệp đã quét, tệp có cảnh báo và mọi phân tích lỗi. Tính các commit đổi đường dẫn Java trong 90 ngày trước và 90 ngày sau mốc. Đếm theo đường dẫn tại mốc, với giới hạn đã biết khi đổi tên hoặc chuyển vị trí tệp. Kết thúc nhãn phải nằm trong phạm vi lịch sử đã tải.

## Phân tích

Mỗi ứng viên là tệp sản xuất có ít nhất một cảnh báo PMD. Xếp hạng theo số cảnh báo, ưu tiên PMD cao nhất hoặc số thay đổi Git trước mốc. Nhãn dương là ít nhất một thay đổi sau mốc. Ngân sách phần nguyên dưới, với kỳ vọng khi đồng điểm tại ngưỡng. Báo cáo recall trung bình theo mốc có ca dương trong từng dự án, chênh lệch trên cùng mốc và số mốc thắng/hòa/thua. Giữ cả mốc không có ca dương trong JSON chi tiết. Dùng phần dữ liệu và công cụ mới để kiểm chứng phép so sánh baseline. Các mô hình logistic và tuổi cảnh báo Sonar cần phép đo tương thích để kiểm chứng riêng. Phân tích mang tính mô tả vì có hai dự án và dữ liệu lặp theo thời gian.

## Truy nguyên

Manifest và mã chạy nằm trong workspace. Giữ SHA-256 của manifest, phiên bản PMD, mã commit từng mốc, số tệp quét và kết quả theo ngân sách. Dữ liệu thô và bản tải runtime lưu trong data. Kết quả sinh ra trong results/modern.

Mốc bị loại do thiếu thời gian theo dõi được ghi riêng trong coverage, kể cả khi các mốc khác của cùng dự án đủ điều kiện. Khi hai mốc dùng cùng commit lịch sử, PMD chỉ quét một lần trong mỗi lượt chạy và Git vẫn tính hai cửa sổ nhãn riêng.

Bản chạy Windows dùng Temurin 21.0.13.1+2. SHA-256 của PMD ZIP là 195671615a1d1b54496da14e7369a856b38dff5db8a84b7708dd19b25af455ed. SHA-256 của JRE ZIP là e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1.
