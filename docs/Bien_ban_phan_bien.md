# Biên bản phản biện thiết kế

Ba bên: **Thiết kế** (Claude, phiên chính), **Phản biện** (agent riêng), **Trọng tài** (agent riêng). Tối đa 10 vòng; dừng khi trọng tài kết luận không còn lỗ hổng đáng kể.

## Vòng 1

### Phản biện nêu 12 điểm về bản v1, và lời đáp của Thiết kế

| Mã | Phản biện | Thiết kế trả lời |
|---|---|---|
| P1 CHẶN (D12, D20, D41) | LLM chết mà vẫn ra JSON rỗng hợp lệ; lỗi có thể tính thành "từ chối đúng" 100% | **Nhận.** D2b thoát mã lỗi; D12 fallback chỉ cho từng file; D41 lỗi tính sai ở mọi metric |
| P2 CHẶN (D2, D3, D8, D15) | `.store/` mất giữa các container; D15 nối theo `resume_id` còn D8 khoá theo SHA; chạy trên host sai URL | **Nhận.** D2a mount; D8 manifest; D15 báo lỗi khi thiếu trang |
| P3 CHẶN (D2, D17, D21) | Context mặc định của Ollama 4k, API kiểu OpenAI không đổi được; prompt khoảng 9k token bị cắt ngầm | **Nhận.** D2 đặt context; D2c ngân sách token |
| P4 NẶNG (D19, D21, D23, D24) | Giới hạn 8 người làm thiếu đáp án (13 CV có Python); đáp án từ bảng không trích dẫn được nên bị lật thành "không tìm thấy" | **Nhận.** D21 quét theo lô, không giới hạn; D19 + D23 dòng nguồn của bảng trích dẫn được |
| P5 NẶNG (D24, D43) | Kiểm quote quá chặt (`–` và `-`); hỏi lại với nhiệt độ 0 + cache ra đúng kết quả cũ. Đề nghị: vẫn không có quote thì gắn chunk gần nhất, giữ câu trả lời | **Nhận phần đầu, bác phần cuối.** D24 khớp gần đúng, chữ số phải đúng, prompt hỏi lại khác prompt đầu. Không gắn chunk gần nhất: đó là trích dẫn mà model không đưa ra, trái yêu cầu "grounded in the source documents". Sau khi đã khớp gần đúng và hỏi lại, quote vẫn không có thật là dấu hiệu bịa, nên từ chối; số lần lật được đếm để kiểm tra lập luận này |
| P6 NẶNG (D21, D37) | Mỗi CV chỉ 2–5 chunk nên top 5 trong CV là lấy cả CV, Recall ≈ 100%; thứ hạng khi gộp không xác định | **Nhận.** D37 tách thành hai số |
| P7 NẶNG (D11, D19, D43) | Số năm kinh nghiệm đổi theo ngày chạy, làm trượt cache và sai nhãn | **Nhận.** D19 ngày mốc; D43 nộp kèm text trang, ghi số lần trượt |
| P8 NẶNG (D21, D22) | "Most relevant candidate" không nhắc JD; câu có tên nhưng hỏi cả kho; khớp nhầm "Daniel Brown" với "Daniel Brooks". Đề nghị: nhánh có tên luôn kèm bảng cả kho | **Nhận lỗi, đổi cách sửa.** D21 phân biệt `specific`/`corpus`. Không đưa cả bảng vào câu hỏi về một người: tốn context đúng như P3 cảnh báo, và thêm nhiễu cho model nhỏ |
| P9 NẶNG (D27, D35) | 15/27 PDF gốc không có lớp text; hiện 0 PDF scan | **Nhận** (đã kiểm lại: đúng 15). D35, D45 |
| P10 NẶNG (D38–D40) | Liệt kê hết ứng viên vẫn đúng; trích đúng người là gần như đúng; giám khảo có thể chấm dưới 10 câu | **Nhận.** D38, D40 |
| P11 NẶNG (khối lượng, D30) | Quá sức; D30 không chạy lại được bằng một lệnh; bootstrap vô nghĩa với mẫu nhỏ | **Nhận phần lớn.** Bỏ bootstrap, còn 12 CV, thêm D45–D46. D30 giữ ở mức tuỳ chọn, cắt đầu tiên, vì người dùng đã chọn bộ này; `--labels` trỏ thư mục khác giúp nó chạy bằng cùng một lệnh. Về giấy phép: bộ này ghi CC BY 4.0 |
| P12 NHẸ (D6) | Chưa chốt thư viện PDF; scan có lớp OCR nhúng sẵn bị nhận là PDF text | **Nhận.** D6. Phép đo so thư viện của Thiết kế bị vòng tròn (đáp án lấy từ `pdftotext`) nên không dùng làm bằng chứng |

### Trọng tài phán trên v2: TIẾP TỤC (1 CHẶN, 6 NẶNG)

- **Đã đóng:** P1, P3, P5, P6, P7, P8 (phần định tuyến), P9, P10. **Còn mở:** P2, P4, P11, P12.
- **Ba điểm bị bác:** P5 – Thiết kế đúng khi không gắn chunk gần nhất, nhưng cả hai bên bỏ sót cách lấy dòng trong đúng mã E mà model đã chỉ. P8 – Thiết kế đúng. P11/D30 – Phản biện đúng về tái lập, Thiết kế đúng khi giữ ở mức tuỳ chọn.

| Mã | Lỗi còn mở | Sửa ở v3 |
|---|---|---|
| T1 NẶNG | `pypdfium2` cũng sai thứ tự ở `resume_014`; Thiết kế chọn thư viện dựa trên một file | D6: xếp thứ tự bằng model layout cho cả PDF text. Thiết kế đã thử trên 17 PDF: tốt nhất trong 4 cách, nhưng 014 vẫn lẫn một phần nên gợi ý của Trọng tài cũng chưa trọn vẹn |
| T2 CHẶN | Container không thấy thư mục của người chấm; mount che mất model; compose đòi GPU | D2a |
| T3 NẶNG | Một file JSON lạ làm hỏng cả `index` | D15 bỏ qua kèm cảnh báo |
| T4 NẶNG | Các quy tắc lỗi mâu thuẫn nhau | D2b thành một chính sách duy nhất |
| T5 NẶNG | "Ai nhiều kinh nghiệm hơn Maya?" vẫn sai khi quét theo lô; số năm không trích dẫn được | D19, D21, D23 |
| T6 NẶNG | Kho CV chưa đóng băng mà đáp án cả kho phụ thuộc vào nó | D27a, D45 |
| T7 NẶNG | Lịch mâu thuẫn, thiếu mốc chốt model và viết report | D27, D45 |

Các ý NHẸ của Trọng tài cũng đã đưa vào D2c, D6, D8, D24, D30, D37, D38.

## Vòng 2

Phản biện chấp nhận cách giải quyết P5, P8 và P11/D30 (với điều kiện chứng minh giấy phép), rồi nêu 6 điểm mới trên v3.

| Mã | Phản biện | Thiết kế trả lời (v4) |
|---|---|---|
| Q1 CHẶN (D2, D2a, D2b) | Quên `--profile local` là compose dừng; model chưa tải thì lệnh đầu tiên thoát lỗi; URL ghi cứng làm `.env` vô tác dụng | **Nhận.** D2: bỏ profile, thêm `model-pull`, URL có giá trị mặc định; D45 thử với volume trống |
| Q2 NẶNG (D6, D7) | Xếp bằng layout làm hỏng PDF text đang đúng; phép đo của Thiết kế chỉ nhìn tiêu đề; nhánh OCR cũng bị | **Nhận, Thiết kế đã sai.** Kiểm lại: thứ tự lưu của 001 đúng hoàn toàn, còn bản xếp bằng layout đẩy "2025", "BS", "2013 – 2017" xuống cuối trang. D6 giữ thứ tự lưu; D7a đo và sửa nhánh OCR, có giới hạn giờ. Gợi ý T1 của Trọng tài vì thế cũng bị bác bằng số liệu |
| Q3 NẶNG (D24) | "Lấy dòng giống nhất trong E" không có ngưỡng nên hợp thức hoá câu bịa: quote 35%, trang ghi 31% | **Nhận.** D24 thêm ngưỡng 0,6 và luật số |
| Q4 NẶNG (D2a, D2b, D45) | Mặc định CPU mà chưa đo tốc độ; `eval` có thể mất vài giờ; timeout ngắn làm dừng cả lệnh | **Nhận.** D45 đo trên CPU trước 14h, có ngưỡng; D2b timeout không tính vào luật dừng; D21 lô to nhất có thể, giảm số lần gọi |
| Q5 NẶNG (D11, D19, D27a) | "Ai nói tiếng Pháp?" thiếu người vì bảng không có cột ngôn ngữ, và bộ câu hỏi không phát hiện được | **Nhận.** D11, D19 thêm cột; D27a có thuộc tính ngoài bảng |
| Q6 NẶNG (D21) | "Maya's email?" và "resume_007" bị từ chối vì đòi đủ họ tên | **Nhận.** D21 |

Đính chính vòng 1: câu "bộ Careerflow ghi CC BY 4.0" chưa có căn cứ. Tìm lại không xác nhận được, và có nguồn nói khác. D30 đã ghi điều kiện.

### Trọng tài phán trên v4: DỪNG (với điều kiện chép U1, U2 vào thiết kế)

- **Đã đóng:** toàn bộ T1–T7 và Q1–Q6. Ở T1, Trọng tài tự đo lại (layout làm hỏng 10/56 cặp ngày–nhãn), nhận mình sai và Phản biện đúng.
- **Lưu ý:** "đúng 16/17" gồm 8 file do chính dự án render; bằng chứng độc lập là 8/9.

| Mã | Lỗi mới ở v4 | Sửa ở v5 |
|---|---|---|
| U1 NẶNG | Bằng chứng tràn context khi nhiều người khớp (20 người × khoảng 400 token), không có luật xử lý | D2c, D21: quét chỉ gửi giá trị; trả lời chỉ nhận mục liên quan; vượt thì chia lô |
| U2 NẶNG | Nhãn chấm tay không còn khớp câu trả lời sau khi sửa code | D39 lưu nguyên câu trả lời đã chấm |
| U3–U8 NHẸ | Lách tên "Daniel"; ảnh nền kín trang; `eval` lộ nhóm test; trích từ bảng; file fallback; `model-pull` khi mất mạng | D21, D6, D42, D24, D2b, D2 |

**Đề nghị cắt ngay của Trọng tài:** `compose.gpu.yaml` (đã bỏ), D7a dời sang chiều 31/12 (đã dời), Task 2 không xếp lịch (đã ghi), Careerflow (người làm quyết định **giữ ở mức tuỳ chọn**).

## Kết thúc: 2 vòng trên tối đa 10

v5 sửa đúng theo điều kiện của Trọng tài nhưng chưa được Trọng tài đọc lại. Chưa ai đo được: tốc độ và chất lượng của Qwen, và OCR trên scan/ảnh thật.
