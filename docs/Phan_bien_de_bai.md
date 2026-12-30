# Nhận xét đề bài – Resume Intelligence System

Hạn nộp: 11h ngày 1/1/2027.

## Đề thật sự chấm điều gì
- Chạy được trên **test set ẩn**, và người chấm **chạy lại evaluation** của mình.
- Đề nói rõ kết quả trên dữ liệu lạ, chất lượng đánh giá và phân tích lỗi nặng hơn nhiều so với số tính năng.

## Điều kiện loại
Đề chỉ nêu hai điều:
1. Code không chạy đúng interface: không được chấm tiếp.
2. Số liệu bịa hoặc không kiểm chứng được: bị loại.

## Chỗ đề chưa rõ và cách xử lý đề xuất

| Chỗ chưa rõ | Cách xử lý |
|---|---|
| `index --input` là thư mục CV gốc hay thư mục JSON? | Nhận cả hai; thiếu JSON thì tự extract |
| `ask` không có tham số chỉ index | Lưu index ở đường dẫn cố định; Docker phải mount volume |
| `ask` không có tham số chỉ job description | Đọc `data/job_description.md` ở đường dẫn cố định; nếu câu hỏi chứa sẵn mô tả công việc thì ưu tiên nó |
| `eval` chỉ nhận `labels/`, không nhận thư mục CV | Quy ước CV của mình nằm ở `data/resumes/` |
| Format file câu hỏi | Giả định `{"id", "question"}`, ghi rõ trong README |
| `resume_id` là gì | Tên file; xử lý trùng như `a.pdf` và `a.png` |
| Số trang của ảnh | Luôn là 1 |
| API key do ai cấp khi chấm | Hỏi người ra đề |

## Rủi ro lớn nhất
1. **Index lẫn dữ liệu.** `eval` index CV của mình, còn người chấm index CV của họ. Dùng chung một index thì hai lệnh ghi đè hoặc trộn vào nhau. `eval` cần index riêng, và `index` phải tạo mới thay vì cộng dồn.
2. **Câu hỏi trên toàn bộ ứng viên** ("ai nhiều kinh nghiệm nhất?"). Top-k chunk chỉ thấy một phần, nên cần dùng JSON đã extract của mọi CV.
3. **PDF nhiều cột có text layer** vẫn có thể bị đọc sai thứ tự.
4. **Dữ liệu giả quá sạch** làm điểm nội bộ cao hơn điểm trên test ẩn.
5. **LLM không cho kết quả giống hệt mỗi lần chạy**, trong khi số trong report phải tái lập được. Cần temperature 0 nếu model hỗ trợ, ghi rõ phiên bản model và công bố nếu có dùng cache.
6. **Vision LLM có thể tự bịa chữ.** Kiểm tra quote với văn bản do chính nó chép ra không chứng minh quote có trên ảnh. Cần đối chiếu tay một số mẫu scan.

## Yêu cầu dễ bỏ sót
- Mỗi câu trong `qa_gold.jsonl` phải có đáp án mong đợi và resume/trang nguồn; thiếu nguồn thì không tính được Recall@K và MRR.
- Xử lý 30 CV nên dưới 2 USD nếu dùng API trả phí, và phải ghi chi phí thật.
- Đề chỉ cần 3 câu không trả lời được, nhưng nên có 8–10 câu: với 3 câu, sai một câu là lệch 33 điểm phần trăm.
- Baseline nên chỉ dùng vector search và Tesseract. Hybrid search và vision LLM để dành cho Task 2, đổi từng thứ một.

## Thứ tự làm đề xuất
1. Chốt các quy ước ở bảng trên.
2. Cho 4 lệnh chạy trọn trên vài CV, gồm cả `eval` tối thiểu.
3. Hoàn thiện dataset và nhãn.
4. Đo baseline.
5. Chọn hai thí nghiệm nhắm vào phần yếu nhất theo số liệu.
6. Phân tích lỗi, viết report, chạy thử từ môi trường sạch.

## Cần chốt
- API trả phí hay free tier, và nhà cung cấp nào?
- Hỏi người ra đề: `index --input` là thư mục nào, và khi chấm dùng API key của ai?
