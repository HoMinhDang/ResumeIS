# Ghi chú kỹ thuật

Cập nhật: 29/12/2026. Hạn nộp: 11h ngày 1/1/2027. **Thiết kế chốt nằm ở `THIET_KE.md`; chỗ nào khác nhau thì theo file đó.** Chưa có code hệ thống; đây là các hướng đã bàn và kết quả thử.

## 1. Luồng xử lý (đề xuất)

```
PDF có text ──> lấy text trực tiếp ─────────────────────────┐
                                                            ├─> text theo trang ─┬─> LLM ─> JSON (extract)
Scan / ảnh ──> chỉnh thẳng ──> RapidOCR + PP-DocLayoutV3 ───┘                    └─> chia đoạn ─> index ─> RAG
```

- Bước đọc file là một hàm riêng `read_pages(file)`, trả về text từng trang, để Task 2 chỉ cần thay bước này (ví dụ bằng vision LLM).
- Trang PDF gần như không có text thì chuyển sang OCR. Không đoán loại file theo tên thư mục.
- RAG dùng text gốc để trích dẫn `page` + `quote`, dùng JSON cho câu hỏi trên nhiều ứng viên.
- `quote` được kiểm tra bằng code: phải có trong text của trang đó.
- LLM: Qwen chạy local (sẽ có sau). Gọi qua API kiểu OpenAI, cấu hình trong `.env`: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`.

## 2. Thử OCR

Dữ liệu: trang đầu của 11 CV nhiều cột/thiết kế (`resume_007`–`017`), 200 dpi. "Ảnh chụp" là **giả lập** (nghiêng 2°, méo, mờ, nhiễu, tối một bên). Đáp án lấy từ lớp text của PDF.

| Cách đọc | Đủ chữ, nét | Thứ tự, nét | Đủ chữ, ảnh chụp | Thứ tự, ảnh chụp |
|---|---|---|---|---|
| Tesseract | 98,2% | 85,4% (281) | 57,4% | 63,3% (139) |
| Tesseract + chỉnh nghiêng, cân sáng | chưa đo | chưa đo | 94,8% | 81,9% (260) |
| RapidOCR, không tách layout | 98,9% | 50,2% (285) | 98,8% | 36,1% (285) |
| **RapidOCR + PP-DocLayoutV3** | **98,9%** | **88,8%** (285) | **98,8%** | 80,0% (285) |

- *Đủ chữ*: tỷ lệ từ trong đáp án được đọc ra, trung bình theo CV.
- *Thứ tự*: tỷ lệ cặp dòng liền nhau trong cùng khối vẫn liền nhau. Chỉ tính cặp mà cả hai dòng đọc được; số cặp ghi trong ngoặc, nên các hàng không hoàn toàn so ngang được.

Nhận xét:
- Chọn RapidOCR + PP-DocLayoutV3 vì đọc đủ chữ trên ảnh xấu. Về thứ tự, Tesseract đã chỉnh ảnh ngang ngửa.
- RapidOCR bắt buộc đi kèm model layout, nếu không sẽ trộn cột.
- Lỗi thường gặp: ngày tháng/địa điểm căn lề phải bị ghép sai dòng, nhất là khi ảnh nghiêng.
- Tốc độ trên CPU: khoảng 4 giây/trang khi chạy riêng (đo 1 trang), nạp model khoảng 8 giây.
- Phiên bản: rapidocr 3.10.1, rapid-layout 1.2.1, onnxruntime 1.32.0, Python 3.14. Model layout 125 MB, giấy phép Apache-2.0.

**Không đưa các số này vào REPORT.md** nếu chưa đo lại trên scan/ảnh thật bằng lệnh chạy lại được.

## 3. Còn phải kiểm tra

- [ ] Chỉnh thẳng ảnh trước RapidOCR có giảm lỗi ngày tháng không.
- [ ] Đo lại với 17 bản scan thật. 16 ảnh đều là bản xuất nên chưa thử được trên ảnh chụp thật; nếu có, chụp vài CV để thử riêng.
- [x] PDF có text: `pdftotext` sai thứ tự ở `resume_013`; dùng `pypdfium2` và giữ thứ tự lưu trong PDF (xem D6 trong `THIET_KE.md`).
- [ ] Bước layout đẩy ngày tháng căn phải ra xa mục của nó, cả ở CV một cột (bảng trên chỉ đo CV nhiều cột/thiết kế).
- [ ] Người chấm không truy cập được Qwen trên máy mình: cần cách chạy thay thế (model nhỏ trong Docker hoặc API miễn phí).
- [ ] Task 2: so với vision LLM (PaddleOCR-VL, MinerU2.5-Pro, GLM-OCR). Chưa rõ PaddleOCR-VL có vừa GPU 4 GB không.

## 4. Data còn thiếu

- [x] 17 PDF scan và 10 ảnh JPG: đã đủ 50 CV
- [ ] `labels/ie_gold.json`: ít nhất 10 CV, nên làm 12–15, trải đều loại file và layout
- [ ] `labels/qa_gold.jsonl`: ít nhất 20 câu, ít nhất 3 câu không trả lời được
- [ ] `data/job_description.md`


## 5. Thứ tự làm

1. `data/resume.schema.json` + quy tắc gán nhãn (chốt trước khi gán nhãn)
2. `read_pages()`, chưa cần Qwen
3. `extract`, rồi eval phần IE
4. `index` + `ask`, rồi eval phần tìm kiếm và QA
5. Docker, `.env.example`, README, REPORT
6. Task 2 nếu còn thời gian
