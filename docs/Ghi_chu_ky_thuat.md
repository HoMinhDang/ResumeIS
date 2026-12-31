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
- [x] Bước layout đẩy ngày tháng căn phải ra xa mục của nó, cả ở CV một cột (bảng trên chỉ đo CV nhiều cột/thiết kế). Đã sửa phần lớn, xem mục 6.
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

## 6. Lỗi thứ tự đọc ở trang scan/ảnh (30/12/2026)

**Vấn đề.** Model layout bỏ sót nhiều dòng (311 dòng ở 26 CV scan/ảnh nhóm dev), nhất là ngày và bằng cấp căn lề phải. `order_lines` cũ gắn dòng bị sót vào dòng thẳng cột phía trên, không có thì đưa lên đầu trang. Ví dụ: "MA" của `resume_048` lên đầu trang; ba khoảng ngày học của `resume_042` nằm trước tiêu đề EDUCATION nên hai trường bị tráo ngày.

**Đã sửa** (`ris/read.py`, `VERSION = 2`):

1. Dòng ở mép trái một cột chữ được xếp trước, theo dòng phía trên như cũ.
2. Dòng còn lại (ngày, bằng cấp) ghép vào mục bên trái có khoảng hở nhỏ nhất, lệch tối đa 1,2 chiều cao dòng.

Test dùng tọa độ mô phỏng theo trang thật: `tests/test_read.py`.

**Trước/sau trên 40 CV dev**, cùng model và prompt, không tính `description`:

| | Trước | Sau |
|---|---|---|
| Số chỗ sai | 47 | 42 (sửa được 11, mới hỏng 6) |
| F1 micro | 0,982 | 0,985 |
| F1 ảnh (13 CV) | 0,966 | 0,980 |
| F1 scan (13 CV) | 0,977 | 0,975 |
| F1 PDF text (14 CV) | 1,000 | 1,000 |
| F1 ngày chứng chỉ | 0,868 | 1,000 |

Số này từ script chấm tạm, quy tắc được chỉnh trên chính 40 CV này, và 30 CV trong đó chỉ có nhãn được AI kiểm chéo. **Không đưa vào REPORT.md** cho đến khi `run.py eval` tính ra.

**Để xử lý sau** (42 chỗ còn sai):

- [ ] **Kỹ năng trộn cột hoặc mất ranh giới**, 23 chỗ (`019`, `033`, `035`, `040`, `049`, `050`): một vùng layout chứa nhiều cột, `_rows` nối ngang thành một dòng. Hướng thử: tách theo khoảng trắng dọc trong vùng, hoặc giữ dấu ngăn giữa các ô cùng hàng. Ứng viên cho Task 2.
- [ ] **OCR sai hoặc sót chữ**, 12 chỗ (`023`, `025`, `037`, `044`): "Ieva" thành "leva", "2006-09" thành "206 -09", mất "C#" và "Sql".
- [ ] **Dòng phụ dưới chứng chỉ**, 6 chỗ (`020`, `025`, `026`, `027`, `042`, `044`): LLM coi "Agile Delivery Programme" là nơi cấp hoặc chứng chỉ riêng. `LABELING.md` đã có quy tắc, prompt thì chưa.
- [ ] **Tên dài hai dòng bị ngày chen giữa**, 1 chỗ (`024`), do quy tắc mới gây ra: "Brightwater Ledger Mar 2024 - / Systems Present".

Xem từng lỗi: `python scripts/view_extract.py`, rồi mở `.store/view.html`.

## 7. Thử nghiệm: đọc theo cột bằng cách so khoảng cách (31/12/2026)

Dùng cho mục "Improvement experiments (Task 2)" và "Error analysis" của `REPORT.md`.

**Trạng thái: đã thử và đã gỡ (31/12/2026).** Bản nộp dùng cách xếp dòng cũ (`VERSION = 2`). Code của luật (hàm `_cut`), cache và số liệu của lần thử nằm ở commit `8581797`.

### Vấn đề
- `resume_019` (scan): phần Skills có 3 cột, nhưng PP-DocLayoutV3 trả về một vùng duy nhất. Code cũ nối các dòng cùng hàng, nên "Design for / manufacture" thành "Design for FEA". Kỹ năng đúng 7/9, thừa 5.
- Model nhận vùng này là `table` (điểm 0,74). Code chỉ dùng toạ độ của vùng, không dùng nhãn.
- Chỉnh tham số không sửa được:
  - `conf_thresh` 0,5 → 0,2: vẫn một vùng. Khung của từng ô chỉ có điểm khoảng 0,03–0,10. Từ 0,1 trở xuống: mất luôn vùng này.
  - `iou_thresh`: `rapid_layout` nhận tham số nhưng không dùng với model này (NMS cố định 0,6 / 0,98).

### Cách sửa
XY-cut đệ quy trên các dòng OCR **trong từng nhóm** (vùng layout và các dòng lẻ gắn vào nó):
1. Khe giữa hai hàng ≥ 0,4 chiều cao dòng: tách thành hai khối.
2. Nếu không, khe giữa hai cột rộng hơn khe giữa hai hàng, và dòng trong mỗi cột nằm sát nhau: đọc từng cột.
3. Còn lại: tách theo hàng, để ngày ở cạnh mục của nó.

Điều kiện "dòng trong cột nằm sát nhau" được thêm vì bản đầu dồn ngày của nhiều bằng cấp xuống cuối (`resume_023`, `resume_026`, trang 2).

### Kết quả trên 40 CV dev
F1, trong ngoặc là đúng/thừa/thiếu. Cùng OCR, cùng prompt, cùng LLM; chỉ đổi cách xếp dòng.

| Trường | Bản cũ | A. Từ 3 cột, mỗi cột từ 2 dòng | B. So khoảng cách |
|---|---|---|---|
| Skills | 0,960 (377/18/13) | **0,977** (380/8/10) | 0,973 (380/11/10) |
| Experience | 0,998 (519/1/1) | 0,998 (519/1/1) | **1,000** (520/0/0) |
| Certifications | **0,963** (77/6/0) | **0,963** (77/6/0) | 0,944 (76/8/1) |
| Education | 0,993 (293/2/2) | 0,993 (293/2/2) | 0,993 (293/2/2) |
| **Micro** | 0,984 (1445/29/18) | **0,988** (1448/19/15) | 0,987 (1448/23/15) |
| Số CV đổi text | – | 6 | 22 |

Name, email, phone, projects không đổi. Thời gian xếp dòng: 0,28 → 0,43 ms/trang (B), không đáng kể so với OCR khoảng 2,5 giây/trang. Không thêm lần gọi LLM hay model nào.

### Vì sao tốt lên, vì sao chưa
- **Tốt lên:** `resume_019` đúng 9/9 kỹ năng, còn thừa 1. `resume_033`, `resume_049`, `resume_035` bớt kỹ năng thừa. `resume_024` lấy đủ tên công ty "Brightwater Ledger Systems", vì ngày không còn chen vào giữa tên bị xuống dòng.
- **Xấu đi:** lỗi nằm ở bước LLM hiểu text mới.
  - `resume_048`: tên nhóm ("Learning design", "Production", "Research") bị tính là kỹ năng.
  - `resume_024`, `resume_044`: dòng phụ dưới chứng chỉ bị tính là chứng chỉ riêng; ở `resume_044` nó còn lấy mất ngày.
- **Vì sao thử tiếp B chứ không phải A, dù A cao hơn 0,001:** chênh lệch quá nhỏ để kết luận. B xử lý được cả bảng 2 cột và ngày bị ngắt dòng ("Jun 2021 - Aug" / "2022"), và không cần quy định số cột.

### Giới hạn phải nêu trong report
- Đây là heuristic. Ngưỡng 0,4 và các điều kiện được chọn sau khi xem chính nhóm dev, nên mức tăng trên CV mới có thể thấp hơn.
- Bảng "công ty | chức danh | ngày" có các hàng sát nhau có thể bị đọc theo cột, làm mất liên hệ giữa các ô. Dev không có CV nào như vậy.
- Text đổi thì chunk cũng đổi: phải đo lại cả Recall/MRR và QA, không chỉ extraction.

### Kết quả cuối, gồm cả test
| | Dev trước | Dev sau | Test trước | Test sau |
|---|---|---|---|---|
| Micro F1 | 0,984 | 0,987 | 0,978 | 0,973 |
| MRR | 0,888 | 0,867 | 0,815 | 0,738 |
| Recall@5 | 0,821 | 0,762 | 0,693 | 0,702 |
| Độ chính xác trích dẫn | 0,965 | 0,923 | 0,789 | 0,696 |
| Trả lời đúng (LLM judge) | 20/20 | 20/20 | 19/20 | 19/20 |

- **Kết luận: sửa đúng một lỗi đọc, nhưng không chứng minh được là tốt hơn về tổng thể.** Đã gỡ: trên dev chỉ đúng thêm 3 và bớt thừa 6 giá trị, trong khi tìm kiếm và trích dẫn giảm; test cũng không tốt hơn. `resume_019` vì vậy vẫn còn lỗi trộn cột.
- Trích dẫn giảm chủ yếu vì ngày nay nằm ở dòng riêng: một trích dẫn bị tách thành hai, một nửa đứng riêng thì không chứng minh được gì.
- F1 test giảm do một CV (`resume_031`: năm dính vào tên dự án). Các dòng của dự án không đổi; LLM trả lời khác vì phần khác của trang đổi.
- Test đã được chấm hai lần: bản nộp và bản có luật này. Quyết định gỡ được đưa ra sau khi thấy cả số dev lẫn test.

## 8. Thử nghiệm: tắt bước xác định chiều chữ (31/12/2026, không dùng)

RapidOCR kiểm tra từng dòng xem có bị ngược không, và lật nhầm các từ ngắn ("Sql" → "IbS"). Tắt bước này (`use_cls=False`), 40 CV dev, so với cùng bản gốc như mục 7:

| | Có bước này | Tắt |
|---|---|---|
| Micro F1 | 0,984 (1445/29/18) | 0,988 (1453/24/10) |
| Skills | 0,961 | 0,973 |
| Education | 0,993 | 1,000 |
| Certifications | 0,963 | 0,957 |
| OCR, giây/trang (3 ảnh) | 2,51 | 2,43 |

Không dùng vì trang scan ngược 180° sẽ bị đọc ngược thứ tự. Muốn dùng phải kiểm tra chiều của cả trang trước; chưa làm. Chưa đo tìm kiếm, QA và nhóm test.

## 9. Thử nghiệm: cách tìm kiếm và reranker (31/12/2026, giữ hybrid)

Dùng được cho Task 2 (đề nêu ví dụ "hybrid search" và "reranker"). **Trạng thái:** chỉ đo riêng bước tìm kiếm, trên dev; code chính không đổi; chưa đưa vào `REPORT.md` (report vẫn ghi là chưa so sánh hybrid với dense).

Cách đo: 20 câu dev có đáp án, nguyên văn câu hỏi, 612 đoạn của 50 CV, cùng cách tính Recall@K và MRR như `eval`. Reranker chấm lại N đoạn đầu của hybrid, các đoạn sau giữ nguyên thứ tự.

| Dev | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|
| Dense | 0,529 | 0,693 | 0,737 | 0,800 | 0,888 |
| Sparse | 0,509 | 0,636 | 0,754 | 0,803 | 0,865 |
| **Hybrid (đang dùng)** | 0,554 | 0,691 | **0,821** | **0,840** | 0,888 |
| Hybrid + `bge-reranker-v2-m3`, N = 20 | **0,559** | **0,720** | 0,775 | 0,806 | **0,904** |
| Hybrid + `bge-reranker-v2-m3`, N = 50 | **0,559** | **0,720** | 0,772 | 0,829 | 0,903 |
| Hybrid + `bge-reranker-base`, N = 20 | 0,509 | 0,715 | 0,765 | 0,806 | 0,879 |
| Hybrid + `bge-reranker-base`, N = 50 | 0,500 | 0,690 | 0,749 | 0,801 | 0,840 |

- **Thời gian thêm mỗi câu** (CPU, 4 luồng): `v2-m3` khoảng 1,3 giây cho 20 đoạn (đo một câu), 3,4 giây cho 50 đoạn; `base` 1,1 giây cho 50 đoạn. Chi phí API: 0.
- **Model** (ONNX int8, tối đa 512 token): `onnx-community/bge-reranker-v2-m3-ONNX` bản `6f5ff652`, 571 MB; `Xenova/bge-reranker-base` bản `280bcc27`, 279 MB.

### Kết luận
- **Giữ hybrid.** Tốt nhất ở R@5 và R@10; MRR ngang dense.
- **Không thêm reranker.** `v2-m3` tăng nhẹ MRR và R@3 nhưng giảm R@5 và R@10, lại chậm hơn. `base` kém hơn hybrid ở gần như mọi chỉ số.
- **Vì sao:** reranker chấm từng đoạn riêng lẻ với nguyên văn câu hỏi.
  - q039 (công ty **trước** Caledonian): đoạn cần tìm không nhắc tới Caledonian, tụt từ hạng 4 xuống 16.
  - q017 (so sánh công việc đầu tiên của hai người): từ hạng 4 và 11 xuống 12 và 14.
  - q013 (hỏi thẳng về monolith) thì tốt hơn: cả 4 đoạn vào top 4.

### Giới hạn
- 20 câu là ít; chênh lệch đến từ vài câu.
- Chưa đo trên test, và chưa chạy lại phần trả lời với reranker.
- Bản int8 có thể kém bản đầy đủ (khoảng 2,3 GB); chưa so.

### Điểm yếu còn lại của tìm kiếm
| Loại câu | Ví dụ (dev) | Hạng của bằng chứng |
|---|---|---|
| Nhiều bước | q040: trường của người làm một dự án | 1 và 118 |
| Thiếu từ khoá | q020: hợp với vị trí trong mô tả công việc | 342–546 |
| Liệt kê, đếm | q032: ai bắt đầu việc hiện tại năm 2025 | 2 đến 37 |
| Phủ định | q043: không ghi Docker | 1, 5 và 25 |
| Nêu tên người (tên có ở đầu mọi đoạn) | q017 | 4 và 11 |

- **Mức tối đa của Recall@5** là 0,968 (dev) và 0,947 (test), vì có câu cần hơn 5 đoạn.
- **Ảnh hưởng tới câu trả lời nhỏ:** agent còn lọc theo bảng, đọc cả CV và tự viết lại câu tìm; chỉ 6/50 câu dùng `search`. Trung bình 96% (dev) và 94% (test) bằng chứng đã được đưa cho LLM.
- Câu sai duy nhất (q033, test) không do tìm kiếm mà do OCR đọc "Junior" thành "Junlor", nên bước lọc theo bảng bỏ sót. Đã thử trong bộ nhớ: coi `I`/`l`/`1` và `O`/`0` là một khi so chữ thì tìm ra đủ người, và không đổi kết quả của 18 lần lọc còn lại. **Đã sửa ngày 31/12, xem mục 11.**

## 10. Câu không thể trả lời, bản khó hơn (q051–q060)

10 câu đầu đều được từ chối đúng nên không cho biết hệ thống yếu ở đâu. Thêm 10 câu mà CV có thông tin **rất gần** đáp án: 5 dev, 5 test.

| Kiểu bẫy | Dev | Test |
|---|---|---|
| Tên công ty gần giống | q051 đúng | q056 đúng |
| CV ghi kém chi tiết hơn câu hỏi | q052 đúng | q057 đúng |
| Số liệu thuộc công việc khác | q053 đúng | q058 đúng |
| Kiến thức chung trả lời được, CV không ghi | q054 đúng | q059 đúng |
| Qua bước trung gian hoặc so sánh | q055 đúng | **q060 sai** |

- Từ chối đúng: dev 10/10, test 9/10 (trước đó 5/5 và 5/5). Các chỉ số khác không đổi.
- **q060:** hỏi ai dùng Docker lâu hơn; CV chỉ liệt kê Docker, không ghi thời gian. Model lấy tổng thời gian đi làm làm thời gian dùng Docker. Trích dẫn có thật nhưng không chứng minh được câu trả lời, mà code chỉ kiểm trích dẫn có thật hay không.
- Chưa sửa prompt cho lỗi này: nó lộ ra từ test, nếu sửa thì điểm test không còn khách quan.
- Câu hỏi chốt trước khi chạy hệ thống; chưa có người duyệt.

## 11. Khớp mờ có trọng số ở bước tìm

OCR đọc "Junior" thành "Junlor", "Ieva" thành "leva". Phần trích xuất giữ nguyên; bước lọc ứng viên và tìm tên chấp nhận khớp mờ (`word_closeness`, `closeness` trong `ris/ask.py`).

- Khớp đúng có trọng số 1 và luôn được ưu tiên; chỉ khi CV đó không có chỗ nào khớp đúng mới xét khớp mờ.
- Nhầm chữ do OCR (I/l/1, O/0, S/5, B/8, rn/m) trừ 1/4 chữ; sai khác trừ 1 chữ; khác số thì không khớp. **Từng từ** phải đạt từ 0,9, nên "Senior Machine Learning Engineer" không khớp "Junior Machine Learning Engineer". Từ dưới 4 chữ phải khớp đúng.
- LLM được báo chỗ nào là khớp mờ. Hàm `contains` dùng để chấm điểm không đổi.
- Kiểm tra: 736 giá trị trong nhãn, tìm trên 50 CV, chỉ có 2 khớp mờ (Junlor, Cl/CD), đều đúng. Trong 20 lần lọc của `eval` chỉ q033 đổi. Test: đúng 19/20 → 20/20, trích dẫn đúng 45/57 → 46/58, bằng chứng được trích 48/60 → 50/60; dev không đổi.
- **Sửa sau khi đã xem kết quả test**, report đã ghi rõ.

**Đã thử cách khác: few-shot cho LLM sửa lỗi OCR khi trích xuất** (40 CV dev, chỉ đổi prompt của 26 CV scan và ảnh). F1 0,984 → 0,984 (1445/29/18 → 1446/30/17). Sửa đúng 4 từ, không sửa nhầm từ nào, nhưng không sửa được "leva", "IbS", "Comtition"; thêm 3 tiêu đề thành kỹ năng ở resume_048; hai giá trị mất dòng gốc để trích dẫn. Không dùng, và không có trong repo.

## 12. Trích dẫn bị cắt vụn và cách chấm

12 trích dẫn bị tính sai trên test có ba nguyên nhân:

| Nguyên nhân | Số lượng | Xử lý |
|---|---|---|
| LLM trích đúng một mục, code tách thành nhiều trích dẫn vì các dòng không liền nhau trên trang | 3 (q015) | Gộp các dòng của cùng bằng chứng, cùng trang thành một trích dẫn, đánh dấu chỗ ngắt bằng "…" (`_cite` trong `ris/ask.py`) |
| Trích dẫn và nhãn cùng một câu nhưng lệch hai đầu vì xuống dòng | 1 (q016) | Trùng ít nhất 4 từ liền nhau, bằng nửa nhãn trở lên, và đủ mọi con số thì tính là đúng (`supports` trong `ris/evaluate.py`) |
| Nhãn chỉ ghi một bằng chứng trong khi có nhiều cách chứng minh | 8 (q044, q047) | Không sửa nhãn, vì như vậy là sửa đáp án theo kết quả |

- Trích dẫn đúng: dev 55/57 → 51/51, test 46/58 → 47/52. Bằng chứng được trích trên test: 50/60 → 51/60. Câu trả lời không đổi.
- Điểm tăng chủ yếu do số trích dẫn giảm, không phải do tìm thêm được bằng chứng.
- Sửa sau khi đã xem kết quả test; report ghi cả điểm cũ.
- Thử nghiệm đọc theo cột (mục 7) từng bị giảm điểm trích dẫn một phần vì lỗi cắt vụn này; chưa đo lại cùng nhau.
- Còn lại: câu phủ định không trích người bị loại, câu nhiều bước không trích bước giữa (q039, q042), và chưa kiểm tra trích dẫn có chứng minh được câu trả lời không (q060).

## 13. Trích dẫn trước, xác minh sau, bớt trích dẫn thừa

Luồng mới trong `ris/ask.py`: tìm bằng chứng → chọn trích dẫn → viết câu trả lời → một lượt LLM riêng xác minh → bỏ trích dẫn thừa.

- **Trích dẫn trước:** schema của câu trả lời đặt `citations` trước `answer`; prompt yêu cầu chỉ nêu điều được hỏi và điều trích dẫn cho thấy.
- **Xác minh hậu kỳ** (`_verify`, `prompts/verify.txt`): LLM chỉ thấy câu hỏi, câu trả lời và trích dẫn. Nó tách câu trả lời thành từng ý, ghi trích dẫn nói gì, có giống không, và trích dẫn số mấy. Có ý chưa được chứng minh thì trả lại sửa **một lần**; sau đó nếu không còn trích dẫn nào thì từ chối. Lượt xác minh bị lỗi thì giữ câu trả lời.
- **Bớt trích dẫn thừa:** bỏ trích dẫn không chứng minh ý nào, và trích dẫn nằm trọn trong trích dẫn khác. Các dòng thuộc cùng một mục của CV (một công việc, phần kỹ năng) trên cùng trang là một trích dẫn.
- Prompt được chỉnh trên dev qua vài bản, rồi chốt và chạy test một lần.

| | Dev trước | Dev sau | Test trước | Test sau |
|---|---|---|---|---|
| Trả lời đúng, LLM chấm | 20/20 | 20/20 | 20/20 | 20/20 |
| Trả lời đúng, code chấm | 18/20 | 20/20 | 19/20 | 19/20 |
| Trích dẫn đúng | 51/51 | 52/53 | 47/52 | 46/49 |
| Bằng chứng được trích dẫn | 65/69 | 66/69 | 51/60 | 52/60 |
| Từ chối đúng | 10/10 | 10/10 | 9/10 | 9/10 |

"Trước" là sau mục 12.

- **Tác dụng rõ nhất:** câu so sánh trên dev hết trả thừa người (q017, q018); câu nhiều bước có trích bước giữa (q039, q042); trích đúng dòng cần thay vì cả danh sách kỹ năng (q031).
- **Số trích dẫn giảm ít**, vì hầu hết câu vốn chỉ có số trích dẫn tối thiểu.
- **Thử bước xác minh trên 18 câu trả lời dev đã chấm tay:** bắt được 4/7 câu sai; lọt câu liệt kê thiếu người, câu đếm sai tổng và một câu nhầm công ty. 2/11 câu đúng bị yêu cầu sửa vì có chi tiết mà trích dẫn không cho thấy. Vì vậy nó giảm lỗi chứ không đảm bảo.
- **q060 vẫn sai.** Lượt xác minh đã ghi "dùng Docker lâu hơn" là không có trích dẫn nào cho thấy, nhưng xếp ý đó vào loại "job description", mà code bỏ qua loại này. Hướng sửa: ý thuộc loại "job description" mà trích dẫn không cho thấy thì cũng phải trả lại. Chưa sửa, vì lỗi lộ ra từ test.
- **Chi phí:** thêm một lượt gọi LLM cho mỗi câu được trả lời, hai lượt nữa nếu phải sửa. Chưa đo lại thời gian và số token mỗi câu.

### Việc cần làm với report (để sau)
- [ ] `REPORT.md` đang là bản nháp dở: đã có số mới của mục 10, 11, 12 nhưng dài khoảng 4,04 trang, phải rút xuống dưới 4.
- [ ] Thử nghiệm 2 của Task 2 (tắt bước xác định chiều chữ) chưa chạy lại được từ repo. Phải đưa dữ liệu vào repo hoặc thay bằng thử nghiệm khác, vì đề yêu cầu mọi số liệu chạy lại được bằng `eval` và cần ít nhất hai thử nghiệm.
- [ ] Ứng viên thay thế: gộp trích dẫn (mục 12; dev 55/57 → 51/51) hoặc few-shot sửa lỗi OCR (mục 11; F1 không đổi).
- [ ] Ba thay đổi sau khi xem test (khớp mờ, gộp trích dẫn, cách chấm) phải ghi kèm điểm cũ: test đúng 19/20 (LLM chấm) và 18/20 (code), trích dẫn đúng 45/57, bằng chứng được trích 48/60; dev trích dẫn đúng 55/57.
- [ ] `REPORT.md` chưa có mục 13: số trong đó cũ hơn `metrics.json`. Phải cập nhật bảng QA, phần mô tả trích dẫn, chi phí mỗi câu, và ghi rằng đây cũng là thay đổi sau khi đã xem test.

## 14. Baseline (31/12/2026)

**Baseline chốt là nhánh `eval`** (`eb84d10`, chưa push): `2d41ccd`, gộp trích dẫn (mục 12) và phần eval mới nhất. Chưa có khớp mờ, trích dẫn trước và xác minh (mục 11, 13).

**Đổi sau đó:** baseline của phần ask là RAG một lượt (nhánh `baseline`), xem `Task2_thu_nghiem.md`. Số ask trong bảng dưới là của agent; số extract và retrieval không đổi.

- **Phần eval lấy từ `main`:** `ris/evaluate.py`, `labels/qa_gold.jsonl` (60 câu), `LABELING.md` và test của phần eval (`55ef81f`).
- **Cách chạy:** xoá hết cache, chạy `eval` một lượt cho cả dev và test. 50 CV, 60 câu, khoảng 8,5 phút (extract 5 phút, index 0,5 phút, ask 3 phút), 241 lượt gọi LLM, 540 nghìn token, không lỗi kỹ thuật.

| F1 | Dev (40 CV) | Test (10 CV) |
|---|---|---|
| name | 0,975 | 1,000 |
| email | 0,975 | 0,900 |
| phone | 1,000 | 1,000 |
| education | 0,993 | 0,987 |
| experience | 0,998 | 1,000 |
| skills | 0,961 | 0,985 |
| projects | 1,000 | 1,000 |
| certifications | 0,963 | 0,722 |
| **f1_avg** | **0,983** | **0,949** |

| | Dev | Test |
|---|---|---|
| Recall@1 / @3 / @5 / @10 | 0,553 / 0,691 / 0,821 / 0,840 | 0,422 / 0,591 / 0,693 / 0,889 |
| MRR | 0,888 | 0,815 |
| Trả lời đúng, LLM chấm | 20/20 | 19/20 |
| Trả lời đúng, code chấm | 18/20 | 18/20 |
| Trích dẫn đúng | 51/51 (1,000) | 46/51 (0,902) |
| Bằng chứng được trích dẫn | 65/69 (0,942) | 49/60 (0,817) |
| Từ chối đúng | 10/10 | 9/10 |
| Từ chối nhầm | 0/20 | 0/20 |

LLM giám khảo khớp với điểm chấm tay 17/18 câu (khác ở q045).

- **So với số cũ của `2d41ccd`:** extract và retrieval giống hệt dù không dùng cache. Trên test, bằng chứng 48 → 49 do cách chấm mới công nhận thêm q016; từ chối đúng 5/5 → 9/10 vì thêm 5 câu khó và sai q060. Trích dẫn đúng 55/57 → 51/51 (dev) và 45/57 → 46/51 (test) do gộp trích dẫn và q016.
- **Các câu Ask còn lỗi:**
  - Trả lời sai: q033 (đếm thiếu vì extract sai "Junlor").
  - Trả lời câu không có đáp án: q060.
  - Trả lời thừa, code chấm sai: q017, q018 (dev), q048 (test).
  - Trích dẫn sai: q044, q047 (test).
  - Thiếu bằng chứng: q039, q043, q046 (dev), q033, q042, q044, q047 (test).
- **Lưu ý khi so sánh ở Task 2:** mục 11–13 ghi số "trước" theo từng bước nối tiếp, còn đề yêu cầu so từng thay đổi với cùng một baseline. Phải đo lại từng thay đổi trên nhánh `eval`.
- **Còn lệch:** report ghi skills so khớp chính xác, code vẫn cho giống từ 0,9. Nếu đổi code: f1_skills dev 0,961 → 0,958, f1_avg và test không đổi.
