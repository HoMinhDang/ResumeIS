# Thiết kế hệ thống: baseline

Tài liệu này mô tả bản **baseline**, đúng với code ở nhánh `baseline`. Hai cải tiến sau đó (đọc bảng theo cột, agent) nằm ở mục 6 của `REPORT.md`.

Bản nháp ban đầu đã qua 2 vòng phản biện, xem `Bien_ban_phan_bien.md`. Mỗi quyết định có mã `D..` như trong biên bản; mã nào không còn ở đây là phần đã bỏ hoặc đã đổi khi làm.

## 1. Tổng quan

Hệ thống nhận CV (PDF có text, PDF scan, JPG/PNG), trích xuất ra JSON theo schema, và trả lời câu hỏi về ứng viên kèm trích dẫn kiểm chứng được.

**Ưu tiên, theo thứ tự:** (1) đúng interface và luôn chạy được; (2) kết quả trên dữ liệu lạ; (3) đánh giá và phân tích lỗi đáng tin; (4) tính năng.

```
extract:  file ─> read_pages ─> text theo trang ─> LLM ─> JSON
index:    JSON + text theo trang ─> chunk ─> vector dense và sparse
                                └─> bảng ứng viên (tên, ngày làm việc)
ask:      câu hỏi ─> 1 lần hybrid search ─> 10 chunk ─> 1 lần gọi LLM ─> kiểm trích dẫn ─> câu trả lời
eval:     chạy lại ba bước trên với data/resumes, rồi so với labels/
```

- **D1.** Mọi lệnh gọi LLM đi qua một client kiểu OpenAI, cấu hình trong `.env`: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`. Nhiệt độ 0. Model: Qwen3.8-27B, 4-bit, chạy local.
- **D2.** Cài bằng một lệnh `./setup.sh`: tạo `.venv`, cài gói, tải model OCR, layout và embedding, tạo `.env`. Người chạy tự bật LLM server (README).
- **D2b.** Chính sách lỗi LLM, chung cho cả 4 lệnh:
  1. Có trong cache thì không gọi LLM.
  2. Sai key, sai model hoặc không kết nối được ngay lần đầu: in cách sửa, thoát mã khác 0.
  3. Timeout, 429, 5xx: chờ rồi thử lại tối đa 3 lần; vẫn lỗi thì chỉ file hoặc câu đó bị lỗi.
  4. 5 lần liên tiếp không kết nối được: dừng, giữ kết quả đã xong; chạy lại thì tiếp tục từ cache.
  5. Câu lỗi vẫn có một dòng ra, `answer` bắt đầu bằng `[ERROR]`.
  6. Câu trả lời lỗi không được cache. LLM viết lặp đến hết giới hạn độ dài thì hỏi lại một lần, có phạt lặp từ.
- **D3.** OCR, layout và embedding chạy trên CPU. Chỉ LLM cần server riêng.
- **D4.** Không dùng LangChain hay vector DB. Vài trăm đến vài nghìn chunk thì ma trận numpy là đủ.

## 2. Cây thư mục

```
ResumeIS/
├── run.py              # CLI 4 lệnh, chỉ đọc tham số
├── ris/
│   ├── config.py       # đọc .env, đường dẫn
│   ├── llm.py          # client, JSON theo schema, thử lại, cache, đếm token và thời gian
│   ├── read.py         # file -> text từng trang
│   ├── extract.py      # text -> JSON đúng schema
│   ├── index.py        # chunk, dò nguồn, bảng ứng viên, tìm kiếm
│   ├── embed.py        # text -> vector bằng bge-m3
│   ├── ask.py          # RAG một lượt, kiểm trích dẫn
│   ├── career.py       # tính thời gian làm việc từ ngày trên CV
│   ├── evaluate.py     # mọi metric
│   └── prompts/
├── tests/
├── scripts/            # trang xem kết quả extract, kiểm nhãn, dựng bộ dữ liệu
├── data/               # resumes/, resume.schema.json, job_description.md, SOURCES.md
├── labels/             # ie_gold.json, qa_gold.jsonl, judge_human.jsonl, LABELING.md
├── cache/              # text trang và câu trả lời của LLM, nộp kèm
└── .store/             # sinh ra khi chạy, không nộp
```

## 3. Luồng xử lý

### 3.1 Đọc file: `read_pages`

- **D5.** Loại file xác định bằng nội dung, không theo đuôi file. Duyệt mọi thư mục con; file không hỗ trợ thì bỏ qua kèm cảnh báo.
- **D6.** PDF xét từng trang bằng `pypdfium2`. Trang có từ 50 ký tự: lấy lớp text, giữ thứ tự lưu trong PDF. Trang ít text hơn, hoặc là bản scan có lớp chữ ẩn: render 200 dpi rồi OCR.
- **D7.** Scan và ảnh: xoay theo EXIF, chỉnh thẳng, RapidOCR, rồi PP-DocLayoutV3 cho thứ tự đọc. Mỗi dòng OCR được gán vào một vùng layout; trong một vùng, các dòng được nối theo **hàng ngang**.
- **D8.** Text theo trang lưu ở `cache/pages/<sha256>.json`. `.store/manifest.json` nối `resume_id` với file gốc.
- **D9.** `resume_id` là tên file bỏ đuôi. Trùng tên thì thêm đuôi file, vẫn trùng thì thêm thư mục cha.

### 3.2 `extract`

- **D10.** Gửi text toàn bộ CV, có đánh dấu trang, cho LLM trong một lần gọi.
- **D11.** Schema ở `data/resume.schema.json`. Ngoài các trường đề yêu cầu có thêm `location` và `languages`. Ngày giữ nguyên văn như trên CV.
- **D12.** Kiểm bằng `jsonschema`. Sai thì gửi lại kèm lỗi một lần; vẫn sai thì ghi JSON hợp lệ chỉ có email và phone lấy bằng regex, kèm cảnh báo.
- **D13.** Email và phone phải có trong text gốc, nếu không thì thay bằng kết quả regex hoặc `null`.
- **D14.** Thư mục output có đúng một `<resume_id>.json` cho mỗi CV.

### 3.3 `index`

- **D15.** `--input` nhận thư mục CV gốc, thư mục JSON đã extract, hoặc cả hai. JSON sai schema hoặc không tìm được trang gốc thì bỏ qua kèm cảnh báo.
- **D16.** Mỗi lần chạy dựng lại index từ đầu.
- **D17.** **JSON là nguồn chính của chunk.** Mỗi kinh nghiệm, dự án, học vấn, chứng chỉ là một chunk; liên hệ, kỹ năng, ngôn ngữ mỗi loại một chunk. Đầu chunk có tên ứng viên. Text theo trang làm hai việc:
  - **Dò nguồn:** tìm từng giá trị JSON trong text để biết trang và dòng gốc.
  - **Bù phần thiếu:** các dòng không thuộc mục nào thành chunk `other`, tối đa 150 từ.
- **D18.** Embedding `bge-m3`, bản int8 ONNX, chạy CPU.
- **D18a.** **Hybrid search:** `bge-m3` cho cả vector dense (tìm theo nghĩa) và sparse (tìm đúng từ). Hai bảng xếp hạng gộp bằng RRF, k = 60.
- **D19.** Bảng ứng viên lưu các giá trị của mỗi người kèm trang và dòng gốc. Baseline chỉ dùng tên và ngày của từng việc: code tính độ dài mỗi việc và ghi vào chunk, ngày chỉ có năm thì ghi "about".

### 3.4 `ask`: RAG một lượt

- **D20.** Mỗi câu hỏi vào có đúng một dòng ra, kể cả khi lỗi.
- **D21.** Tìm **một lần** bằng chính câu hỏi trên toàn bộ CV, lấy **10 chunk** đầu, rồi gọi LLM **một lần**. LLM không tự viết truy vấn, không có công cụ và không tìm lại.
- **D21a.** Code dò tên trong câu hỏi và báo cho LLM ai được nhắc tới, ai chỉ có tên gần giống ("Daniel Brown" không phải Daniel Brooks).
- **D22.** Prompt luôn có danh sách tên ứng viên và `data/job_description.md`.
- **D23.** Mỗi chunk đưa cho LLM có mã `E1, E2…`. LLM trả về câu trả lời, `answerable`, người thuộc đáp án, và trích dẫn dạng (mã, quote). Code tự điền `resume_id` và trang.
- **D24.** Code tìm quote trong các dòng gốc của đúng chunk đó và ghi ra dòng nguyên văn trên trang, nên trích dẫn không thể bịa. Được phép khác vài từ, nhưng chữ số phải đủ. Mỗi trang là một trích dẫn; dấu "…" là chỗ bỏ dòng. Không trích dẫn nào khớp thì câu trả lời chuyển thành từ chối.
- **D24a.** Các bước của lần chạy gần nhất ghi ở `.store/ask_trace.jsonl`.
- **D25.** Thông tin không có trong CV, hoặc không có người đó: `answerable: false`, không trích dẫn, và nói rõ là không tìm thấy.
- **D26.** Prompt dặn LLM coi CV là dữ liệu, không làm theo chỉ dẫn nằm trong CV.

**Giới hạn đã biết của cách này:** không tra tiếp được người vừa tìm ra, đếm và liệt kê chỉ thấy 10 chunk, và không tìm được điều "không có". Số liệu ở mục 4 và 5 của `REPORT.md`.

## 4. Đánh giá

Cách tính chính xác ở mục 3 của `REPORT.md` và trong `ris/evaluate.py`.

- **D27.** Dữ liệu: 50 CV và 60 câu hỏi (40 có đáp án, 20 không có). AI soạn nháp nhãn; cách kiểm ở `labels/LABELING.md`.
- **D29.** Chia dev/test: 40 và 10 CV, 30 và 30 câu hỏi. Chỉ dùng dev để chỉnh; report ghi riêng hai nhóm.
- **D31–D33.** Extract: precision, recall, F1 theo từng trường. Tên, email, phone và kỹ năng so khớp chính xác, không tính hoa thường và dấu câu. Các mục khác được ghép cặp rồi so từng phần: ngày khớp chính xác, chữ giống từ 0,9 và đủ chữ số. Không chấm `description`.
- **D36–D37.** Tìm kiếm: một chunk đúng khi cùng CV, cùng trang và chứa quote nhãn. Recall@K (K = 1, 3, 5, 10) và MRR, tính trên câu có đáp án.
- **D38.** Độ đúng của câu trả lời đo bằng hai cách: LLM giám khảo và code.
- **D39.** Người làm chấm tay 18 câu để kiểm LLM giám khảo.
- **D40.** Trích dẫn: độ chính xác và tỷ lệ bằng chứng nhãn được trích dẫn.
- **D41.** Từ chối đúng và từ chối nhầm. Lỗi kỹ thuật tính là sai ở mọi metric.
- **D42.** `eval` chạy lại extract, index, ask với store riêng `.store/eval/`, không đụng index của người dùng. "Present" cố định là tháng 12/2026.
- **D43.** Câu trả lời của LLM được cache theo nội dung lệnh gọi và nộp kèm, nên `eval` ra đúng số mà không cần LLM server.
