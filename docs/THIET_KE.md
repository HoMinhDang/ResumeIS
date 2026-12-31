# Thiết kế hệ thống – Task 1

Phiên bản: v5, bản chốt (30/12/2026, sau 2 vòng phản biện; xem `Bien_ban_phan_bien.md`). Hạn nộp: 11h ngày 1/1/2027, một người làm. Cả 4 lệnh đã có code.
Mỗi quyết định có mã `D..` để tham chiếu khi phản biện.

## 1. Overview

Hệ thống nhận CV (PDF có text, PDF scan, JPG/PNG), trích xuất ra JSON theo schema, và trả lời câu hỏi về ứng viên kèm trích dẫn kiểm chứng được.

**Ưu tiên, theo thứ tự:** (1) đúng interface và luôn chạy được; (2) kết quả trên dữ liệu lạ; (3) đánh giá và phân tích lỗi đáng tin; (4) tính năng.

```
             extract                          index                               ask
file ─> read_pages ─> text theo trang ─┬─> LLM ─> JSON ─┬─> bảng ứng viên ─────────────┐
                                       │                └─> chunk ─> embedding ─> vector ─┴─> LLM ─> kiểm quote ─> câu trả lời
                                       └─> số trang, dòng gốc, phần JSON không có ─> (bảng và chunk)
eval: chạy lại đúng ba bước trên với data/resumes, rồi so với labels/
```

- **D1.** Mọi lệnh gọi LLM đi qua một client kiểu OpenAI, cấu hình trong `.env`: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`. Phát triển bằng Qwen local. Nhiệt độ 0.
> **Cập nhật 31/12, người làm quyết định: chưa làm Docker, chạy local thuần.** `./setup.sh` là "one-command setup" mà đề cho phép thay cho `Dockerfile`: tạo `.venv`, cài gói, tải model OCR/layout/embedding, tạo `.env`. LLM là một server kiểu OpenAI do người chạy tự bật (model và lệnh ghi trong README). D2, D2a và các mốc Docker ở D45, mục 6 không còn áp dụng.

- **D2.** Người chấm không truy cập được máy tác giả. `docker compose` mặc định dựng cả LLM: service `ollama`, service `model-pull` tự tải model (đã có thì bỏ qua, không cần mạng), và `app` chỉ chạy khi `model-pull` xong (`service_completed_successfully`). Không dùng profile. Context đặt rõ bằng `OLLAMA_CONTEXT_LENGTH`. Muốn dùng API khác thì điền `LLM_BASE_URL` trong `.env`, khi đó `model-pull` cũng bỏ qua: compose dùng `${LLM_BASE_URL:-http://ollama:11434/v1}`, `.env.example` để trống biến này, chạy trên host mặc định `localhost`. Số trong report đo bằng đúng cấu hình mặc định được nộp.
- **D2a.** Trong container: thư mục dự án mount vào `/work` (cũng là thư mục làm việc, nên `.store/`, `data/`, `labels/` còn nguyên giữa các lần `run --rm`); model OCR/embedding nằm ở `/opt/models`, ngoài vùng mount. Thư mục ngoài dự án được đưa vào bằng `-v <dir>:/input -v <dir>:/output`; README ghi nguyên văn lệnh này, và khi không tìm thấy `--input` thông báo lỗi nhắc lại nó. Compose chạy **CPU**; khi phát triển thì chạy LLM bằng GPU trên host, cùng model và cùng bản lượng tử. Chạy thẳng trên host cũng được: `pip install`, model OCR/embedding tự tải lần đầu.
- **D2b.** **Một chính sách lỗi LLM duy nhất cho cả 4 lệnh:**
  1. Chỉ gọi LLM khi trượt cache; phát lại từ cache thì không cần LLM.
  2. Sai key, sai model, hoặc không kết nối được ngay lần gọi thật đầu tiên: in cách sửa, thoát mã khác 0.
  3. Timeout/429/5xx: chờ rồi thử lại tối đa 3 lần; vẫn lỗi thì chỉ file/câu đó bị lỗi, chạy tiếp; CV lỗi vẫn được ghi JSON fallback (D12) để đủ một file cho mỗi CV.
  4. 5 file/câu liên tiếp **không kết nối được** (timeout không tính): dừng, thoát mã khác 0, giữ kết quả đã xong; chạy lại thì tiếp tục từ cache.
  5. Câu lỗi vẫn có một dòng ra: `answer` bắt đầu bằng `[ERROR]`, `citations: []`, `answerable: false`. Khi dừng ở bước 4, mọi câu còn lại cũng được ghi như vậy. `eval` nhận biết lỗi qua trạng thái nội bộ, không suy từ `answerable`.
  6. Kết quả lỗi/fallback không bao giờ được cache.
- **D2c.** `llm.py` ước lượng token trước mỗi lần gọi. `ask`: mỗi tool trả tối đa 24.000 ký tự (khoảng 6.000 token), phần bị bỏ được ghi tên người; `scan` chia lô theo cùng mức này. `extract`: CV quá dài thì tách theo trang rồi gộp. So `usage.prompt_tokens` với ước lượng và kiểm `finish_reason` để phát hiện server cắt ngầm.
- **D3.** OCR, layout và embedding chạy CPU, model được tải sẵn trong Docker image. Chỉ LLM cần dịch vụ ngoài.
- **D4.** Không dùng LangChain hay vector DB. Vài nghìn chunk thì ma trận numpy là đủ.

## 2. Cây thư mục

```
ResumeIS/
├── run.py                  # CLI 4 lệnh, chỉ parse tham số
├── ris/
│   ├── config.py           # đọc .env, đường dẫn, tham số
│   ├── llm.py              # client, JSON output, retry, cache, ghi token/chi phí/thời gian
│   ├── read.py             # read_pages(file) -> [text từng trang]
│   ├── extract.py          # text -> JSON hợp lệ schema
│   ├── index.py            # chunk, dò nguồn, bảng ứng viên, lưu/đọc store, tìm kiếm
│   ├── embed.py            # text -> vector bằng bge-m3
│   ├── ask.py              # agent, các tool, kiểm quote
│   ├── career.py           # tính thời gian làm việc từ ngày trên CV
│   ├── evaluate.py         # mọi metric
│   └── prompts/            # extract.txt, ask.txt, scan.txt, judge.txt
├── tests/test_contract.py  # chạy 4 lệnh trên bộ nhỏ, kiểm format
├── labels/  ie_gold.json, qa_gold.jsonl, judge_human.jsonl, LABELING.md, dataset.json, corpus_facts.csv
├── data/    resume.schema.json, job_description.md, resumes/, reference/ (PDF gốc của CV scan/JPG), SOURCES.md, licenses/
├── cache/                  # phản hồi LLM + text trang của data/resumes, nộp kèm (D43)
├── .store/                 # sinh ra khi chạy, không nộp
├── docs/                   # đề bài, thiết kế, ghi chú, biên bản phản biện
├── Dockerfile, compose.yaml, requirements.txt, .env.example
└── README.md, REPORT.md, AI_USAGE.md
```

## 3. Luồng xử lý dữ liệu

### 3.1 Đọc file: `read_pages`

- **D5.** Loại file xác định bằng nội dung (magic bytes), không theo tên thư mục hay đuôi file. Duyệt đệ quy; bỏ qua file không hỗ trợ và ghi cảnh báo.
- **D6.** PDF xét **từng trang** bằng `pypdfium2`. Trang có từ 50 ký tự text: lấy lớp text, **giữ thứ tự lưu trong PDF**. Render 200 dpi và OCR khi trang có ít text hơn, hoặc khi trang có ảnh lớn **và** chữ ở chế độ vô hình (render mode 3, dấu hiệu của bản scan có lớp OCR nhúng sẵn).
  - Đã đọc thử trang 1 của 17 PDF: thứ tự lưu đúng ở 16 file; `resume_014` có tiêu đề nằm sau nội dung. 8 trong 17 file do chính dự án render, nên bằng chứng độc lập chỉ là 8/9. `pdftotext`, xếp lại bằng layout và XY-cut đều làm hỏng nhiều file hơn (xếp bằng layout đẩy 11/59 ngày tháng ra xa mục của nó).
  - Giới hạn: PDF lạ có thể có thứ tự lưu xấu; thử thêm vài PDF từ Word/Canva nếu có, và ghi vào phân tích lỗi.
- **D7.** Scan/ảnh: sửa hướng EXIF → chỉnh thẳng → RapidOCR → xếp thứ tự bằng PP-DocLayoutV3 (gán từng dòng vào vùng layout). Ảnh là trang 1.
- **D7a.** Lỗi đã biết của D7: ngày/bằng cấp căn lề phải bị tách khỏi mục, cả ở CV một cột. Khi làm, đo thêm "tỷ lệ ngày còn cạnh nhãn" trên bản OCR của 17 PDF text (có cả một cột), và thử ghép ngày về dòng cùng hàng bên trái. Chỉ làm chiều 31/12 nếu nhóm dev cho thấy lỗi này trên scan thật, tối đa 2 giờ; không cải thiện được thì giữ D7 và đưa vào phân tích lỗi.
- **D7b.** (31/12) Trong mỗi nhóm dòng, khe giữa hai cột rộng hơn khe giữa hai hàng thì đọc từng cột (XY-cut, hàm `_cut`). Lý do, số trước/sau và giới hạn: `Ghi_chu_ky_thuat.md` mục 7. Chỉ áp dụng cho trang OCR; PDF có text vẫn theo D6.
- **D8.** Text theo trang lưu ở `cache/pages/<sha256>.json`. `extract` cập nhật `.store/manifest.json`: `resume_id → {sha256, đường dẫn gốc, số trang}`, trùng `resume_id` thì lần mới nhất thắng. Nhờ đó nhánh JSON của D15 tìm được trang.
- **D9.** `resume_id` = tên file bỏ đuôi. Nếu trùng tên trong cùng lần chạy thì thêm đuôi file (`cv_pdf`, `cv_png`), nếu vẫn trùng thì thêm thư mục cha.

### 3.2 `extract`

- **D10.** Gửi text toàn bộ CV (có đánh dấu trang) cho LLM trong một lần gọi, yêu cầu JSON theo schema.
- **D11.** Schema bên trong: xem `data/resume.schema.json`. Education `{school, degree, field, start_date, end_date}`; experience `{company, title, start_date, end_date, description}`; skills là danh sách chuỗi; projects `{name, description, technologies}`; certifications `{name, issuer, date}`. Thêm hai key ngoài đề là `location` và `languages` (đề cho phép: "at least these top-level keys"). Ngày giữ **nguyên văn** trong CV.
- **D12.** Kiểm schema bằng `jsonschema`; sai thì gửi lại kèm lỗi một lần; vẫn sai thì ghi JSON hợp lệ với email/phone lấy bằng regex, các trường khác `null`/`[]`, và ghi cảnh báo. Lỗi kết nối theo D2b. Cuối lệnh in số file thành công/fallback.
- **D13.** Email và phone phải xuất hiện trong text gốc (sau chuẩn hoá), nếu không thì thay bằng kết quả regex hoặc `null`.
- **D14.** Thư mục output chỉ chứa đúng một `<resume_id>.json` cho mỗi CV.

### 3.3 `index`

- **D15.** `--input` nhận cả hai cách hiểu: thư mục CV gốc (tự đọc và extract nếu chưa có trong cache) hoặc thư mục JSON đã extract (nối với trang qua manifest). Thư mục trộn cả hai cũng được. JSON không đúng schema hoặc không nối được trang thì **bỏ qua kèm cảnh báo**; chỉ thoát mã lỗi khi không index được CV nào. Một CV có cả file gốc lẫn JSON thì dùng JSON.
- **D16.** Mỗi lần `index` dựng lại từ đầu, ghi vào `.store/index/`, không cộng dồn.
- **D17.** (Đổi 30/12, người làm quyết định: JSON là nguồn chính.) **Mỗi mục trong JSON là một chunk**: từng kinh nghiệm, dự án, học vấn, chứng chỉ; liên hệ, kỹ năng, ngôn ngữ mỗi loại một chunk. Đầu mỗi chunk có tên ứng viên. Text theo trang chỉ còn hai việc:
  - **Dò nguồn:** code tìm từng giá trị JSON trong text (bỏ qua dấu câu, dấu thanh, khoảng trắng, hoa thường) để lấy `page` và dòng gốc. Nhiều chỗ khớp thì lấy chỗ gần các giá trị khác của cùng mục nhất. Giá trị bị ngắt dòng, có ô khác chen giữa, được tìm trong 3 dòng liền nhau. Không thấy thì không có nguồn và `index` in tên giá trị đó.
  - **Bù phần thiếu:** các dòng không thuộc mục nào (giới thiệu, tình nguyện, sở thích) thành chunk loại `other`, tối đa 150 từ. Extract lỗi thì cả CV rơi vào đây nên vẫn tìm được.
  - Mỗi chunk: `resume_id`, `kind`, `text`, `sources: [{page, quote}]`; một mục trải qua hai trang có hai nguồn. Cách cũ (200 token, chồng 40) để dành làm mốc so sánh cho Task 2.
- **D18.** Embedding: `bge-m3`, chạy CPU bằng `onnxruntime`, bản int8 `Xenova/bge-m3` (570 MB) cố định revision. Đo trên 40 CV dev (486 chunk) và 8 câu hỏi dev: int8 mất 21 giây, RAM 1,1 GB, Recall@3 0,875, MRR 0,900; bản đầy đủ (2,3 GB) mất 57 giây, 1,9 GB, 0,938 và 0,917; Recall@1, @5, @10 bằng nhau. 8 câu là quá ít để kết luận bản nào tốt hơn, nên **không đưa các số này vào REPORT.md**.
- **D18a.** (Thêm 30/12, người làm quyết định.) **Hybrid search.** Một lần chạy model cho cả vector dense (nghĩa) và sparse (trọng số từng token, tìm đúng từ), lưu chung trong `vectors.npz`. Lớp sparse là file `sparse_linear.pt` 3,5 KB của `BAAI/bge-m3`, đọc bằng numpy. Đã đối chiếu với ví dụ trong README của model: điểm sparse 0,191 so với 0,196. `search(mode=...)` có `dense`, `sparse`, `hybrid` (mặc định); hybrid gộp hai bảng xếp hạng bằng RRF, k = 60, không có tham số phải chỉnh. Đo sơ bộ trên dev, 8 câu: hybrid Recall@5 bằng dense (0,938), Recall@10 cao hơn (1,000 so với 0,938), MRR thấp hơn (0,900 so với 0,938). Với 150 câu tự sinh từ bảng ứng viên, ba cách ngang nhau (MRR 0,978–0,979). **Chưa có bằng chứng hybrid tốt hơn**; so lại ở Task 2 khi có `eval`.
- **D19.** Bảng ứng viên: từ JSON, mỗi người một dòng gọn (tên, email, phone, địa điểm, chức danh, công ty, kỹ năng, ngôn ngữ, học vấn, chứng chỉ, tên dự án). Mỗi giá trị kèm `page` và dòng nguồn nguyên văn, do code dò lại trong text trang. Bảng chỉ lưu ngày bắt đầu, kết thúc của từng mục; **thời gian do code tính** (`career.py`) lúc `ask` nạp index, theo ngày mốc: `ask` dùng tháng hiện tại, `eval` dùng ngày cố định ghi trong `labels/`. Độ dài = kết thúc trừ bắt đầu; các việc trùng thời gian chỉ tính một lần; ngày chỉ có năm coi là giữa năm và kết quả ghi "about". Dòng nguồn là các dòng ngày tháng đã dùng.

### 3.4 `ask`

- **D20.** Đọc câu hỏi chịu lỗi: nhận `question`/`query`/`text`, thiếu `id` thì dùng số dòng. Mỗi câu vào có đúng một dòng ra, kể cả khi lỗi.
- **D21.** (Đổi 30/12, người làm quyết định: LLM là agent.) Mỗi bước LLM trả về một JSON gồm `thought` và một `action`; code thực hiện rồi gửi kết quả lại. Tối đa 4 bước (`ROUNDS`), bước cuối bắt buộc là `answer`. Dùng JSON qua `ask_json` chứ không dùng tool calling của server, nên chạy được với mọi server và phát lại được từ cache. Các hành động:
  - **`find_candidates`** (code): **mọi** người thỏa tất cả điều kiện `{field, values, exclude}`, khớp nguyên từ, một trong các `values` là đủ; `exclude` cho câu phủ định. Trường: kỹ năng, ngôn ngữ, việc (bất kỳ / hiện tại / gần nhất), dự án, học vấn, chứng chỉ, địa điểm, và `text` (từ bất kỳ trong CV). Thêm `min_years`, `max_years`, `sort_by`.
  - **`get_profile`** (code): toàn bộ chunk của tối đa 5 người, kèm thời lượng từng việc và tổng kinh nghiệm.
  - **`search`** (code): hybrid search, 20 chunk khi tìm toàn kho, 5 chunk mỗi người khi có tên. LLM tự viết truy vấn, nên không cần ghép JD vào câu hỏi.
  - **`scan`** (LLM): đọc bảng của mọi ứng viên theo lô, cho tiêu chí mờ như "hợp với JD". Tối đa 2 lần mỗi câu.
  - **`answer`**: trả lời, kết thúc.
- **D21a.** Code giữ các ràng buộc: (1) dò tên trong câu hỏi, báo cho LLM ai được nhắc tới và ai chỉ **gần giống** ("Daniel Brown" không phải Daniel Brooks); đây là lời nhắc, không chặn cứng; (2) lặp lại y nguyên một hành động thì phải trả lời ngay; (3) trước khi từ chối phải thử `search`, `get_profile` hoặc `scan`, trừ khi tên đã cho thấy không có người đó; (4) liệt kê từ hai người trở lên mà mới chỉ dùng `search` thì phải kiểm lại bằng `find_candidates`. Mục 3 và 4 chỉ nhắc một lần mỗi câu.
- **D22.** `data/job_description.md` luôn có trong prompt của agent (khoảng 350 token).
- **D23.** Mọi bằng chứng đưa cho LLM là một danh sách có mã `E1, E2…`: một chunk, hoặc một mục của bảng ứng viên gồm **giá trị + dòng nguồn nguyên văn**; đều có `resume_id`, `page`. LLM trả về `answer`, `answerable`, `resume_ids` (người thuộc đáp án, chỉ dùng nội bộ), và citation dạng (mã E, quote). Code tự điền `resume_id`, `page`.
- **D24.** Code kiểm quote với các dòng gốc của đúng mã E đó. Bỏ qua dấu câu, khoảng trắng, hoa thường; **chữ số phải có đủ**. Thử lần lượt: nguyên đoạn liền; từng phần của quote nằm ở các dòng khác nhau (chunk xếp lại thứ tự so với trang); 1–4 dòng liền nhau chứa ≥ 80% số từ; từng dòng của đoạn dài. Ba cách sau cũng phải đủ 80% số từ. Khớp thì ghi ra **dòng nguyên văn trong trang**; các dòng không liền nhau thành nhiều trích dẫn riêng, nhờ index lưu số thứ tự dòng (`lines`). Mã E là mục của bảng ứng viên thì dùng luôn dòng nguồn. Không đạt thì loại citation. Không còn citation nào thì hỏi lại một lần, kèm danh sách quote bị loại; vẫn không có thì chuyển thành `answerable: false`.
- **D24a.** Mọi bước của lần chạy gần nhất được ghi vào `.store/ask_trace.jsonl` để tìm nguyên nhân câu sai.
- **D25.** Thông tin không có trong CV, hoặc người không có trong kho → `answerable: false`, `citations: []`, câu trả lời nói rõ là không tìm thấy.
- **D26.** Nội dung CV được đặt trong thẻ dữ liệu; prompt nói rõ không làm theo chỉ dẫn nằm trong CV.

## 4. Cách đánh giá

> **Cập nhật 30/12, người làm quyết định: `eval` chỉ làm đúng những gì đề yêu cầu.** Cách tính chính xác ghi ở `REPORT.md` mục 3.1 và `ris/evaluate.py`. Khác với các mục dưới:
> - **Bỏ:** D27a (`corpus_facts.csv`), D30 (ResumeBench), D35 (đo lỗi OCR), D37b (độ phủ context), `eval --no-cache`.
> - **Đổi:** không có `dataset.json`; thư mục CV và ngày mốc (12/2026) là hằng số trong `evaluate.py`. Ghép cặp ở D33 lấy cặp giống nhất trước, không dùng Hungarian, để khỏi thêm thư viện. `judge_human.jsonl` (D39) có thêm câu trả lời viết lại vì hệ thống không sai câu dev nào.

### 4.1 Dữ liệu và nhãn

- **D27.** AI soạn nháp nhãn 20 CV (trải đều 3 loại × 3 layout) từ file gốc, người làm duyệt và sửa từng CV, **trước khi** xem kết quả model trên các CV đó; danh sách và quy tắc ở `labels/LABELING.md`; chạy thử pipeline chỉ dùng CV ngoài nhóm này. Khoảng 30 câu hỏi: 10 đơn, 6 nhiều người, 6 so sánh/JD, 8 không trả lời được; ưu tiên hỏi cả nội dung ở trang 2. (Cập nhật 30/12: tăng lên 50 câu, thêm 4 loại đếm, tính toán, nhiều bước, phủ định; xem `labels/LABELING.md`.)
- **D27a.** Câu hỏi cả kho chỉ xoay quanh tối đa 3 thuộc tính, trong đó **một thuộc tính không có cột trong bảng ứng viên** (ví dụ "từng làm việc với khách hàng ngành bán lẻ") và được báo cáo riêng, để không chỉ đo phần dễ. Người làm soát 3 thuộc tính đó trên **mọi** CV và ghi vào `labels/corpus_facts.csv`, chỉ viết câu hỏi này sau khi danh sách CV đã đóng băng (D45).
- **D28.** `qa_gold.jsonl`: `{id, split, category, question, answerable, type, answer, alias, resume_ids, evidence: [{resume_id, page, quote}], reason, done}`; `type` quyết định format của `answer` và cách so bằng code (xem `labels/LABELING.md`).
- **D29.** Chia dev/test: 40 CV và 25 câu để chỉnh prompt; 10 CV và 25 câu chỉ chạy khi chốt. (Cập nhật 30/12: gán nhãn cả 50 CV; 30 CV thêm vào đều thuộc dev vì pipeline đã chạy trên chúng.) Report ghi riêng hai nhóm.
- **D30.** (Tuỳ chọn; người làm quyết định giữ, dù Trọng tài đề nghị bỏ.) Careerflow ResumeBench 20 PDF, chỉ IE. **Chưa xác nhận được giấy phép**: chỉ dùng sau khi người làm đọc file giấy phép trên trang tải; nếu không cho phép phân phối lại thì không nộp kèm PDF, và không đưa số của bộ này vào report. Mỗi thư mục nhãn có `dataset.json` khai thư mục CV và ngày mốc, nên cùng lệnh `eval --labels labels_careerflow/` chạy được; kết quả ở file metrics riêng.

### 4.2 IE

- **D31.** Trường đơn (name, email, phone): so khớp chính xác sau chuẩn hoá. Đúng = TP; sai giá trị = 1 FP + 1 FN; thiếu = FN; thừa = FP.
- **D32.** Skills: so theo tập, chuẩn hoá chữ, khớp khi độ giống ≥ 0,9.
- **D33.** Education, experience, projects, certifications: ghép cặp mục dự đoán với mục nhãn (Hungarian theo trường chính), rồi tính TP/FP/FN cho từng trường con. `description` có trong nhãn để tham khảo nhưng không chấm, report nói rõ.
- **D34.** Báo cáo P/R/F1 theo từng trường, micro, macro; chia theo loại file và layout; luôn kèm số mẫu.
- **D35.** Với 12 CV scan/JPG mà PDF gốc có lớp text, so text OCR với bản gốc trong `data/reference/` để tách lỗi OCR và lỗi LLM. 15 CV còn lại gốc là ảnh nên không đo được.

### 4.3 Tìm kiếm

- **D36.** Chunk được coi là đúng nếu cùng `resume_id`, `page` và chứa quote nhãn (khớp gần đúng ≥ 0,85, vì OCR có thể sai chữ). Nhờ vậy đổi cách chunk không phải gán nhãn lại.
- **D37.** Hai số tách biệt, chỉ tính trên câu trả lời được. (a) **Bộ tìm kiếm:** tìm vector trên **toàn kho, không lọc tên**, một danh sách xếp hạng duy nhất. Recall@K (K = 1, 3, 5, 10) = số evidence nhãn có trong K chunk đầu / tổng evidence của câu, lấy trung bình theo câu; MRR = trung bình 1/hạng của chunk đúng đầu tiên. (b) **Độ phủ context:** tỷ lệ evidence nhãn có mặt trong những gì `ask` thật sự đưa cho LLM.

### 4.4 QA

- **D38.** Độ đúng: đáp án dạng số, tên thì so bằng code; đáp án tập ứng viên so `resume_ids` nội bộ, phải **bằng đúng** tập nhãn, thừa người là sai. LLM giám khảo chấm mọi câu trả lời được; report ghi cả số của code và của giám khảo.
- **D39.** Người làm chấm tay ít nhất 10 câu lấy từ nhóm dev, có cả câu đúng lẫn câu sai. `judge_human.jsonl` lưu nguyên (câu hỏi, đáp án, **câu trả lời đã chấm**, nhãn người); `eval` cho giám khảo chấm lại chính các bộ này để tính tỷ lệ đồng thuận, độc lập với câu trả lời hiện tại.
- **D40.** Độ chính xác trích dẫn: citation đúng khi trùng `(resume_id, page)` **và** quote giao với quote nhãn hoặc chứa `answer`/`alias`; kèm recall. Tỷ lệ quote có thật được báo cáo riêng, vì D24 khiến số này gần như luôn 100%.
- **D41.** Từ chối đúng = số câu không trả lời được mà hệ thống từ chối / tổng số câu đó. Báo cáo kèm tỷ lệ từ chối nhầm trên câu trả lời được. Câu bị lỗi kỹ thuật tính là **sai ở mọi metric**, kể cả từ chối; `metrics.json` ghi `n_errors`.

### 4.5 Tái lập

- **D42.** `eval` chạy lại toàn bộ extract, index, ask trên thư mục CV khai trong `labels/dataset.json` (mặc định `data/resumes`) với store riêng `.store/eval/`, không đụng index của người chấm. Tuỳ chọn `--split dev` để lúc chỉnh sửa không nhìn thấy kết quả nhóm test.
- **D43.** Phản hồi LLM được cache theo hash của (model, prompt, tham số). Cache này và text theo trang của `data/resumes` được nộp kèm, để người chấm ra đúng số trong report mà không cần cùng GPU; `eval --no-cache` chạy lại từ đầu, gồm cả OCR. `metrics.json` ghi số lần trúng và **trượt** cache; report nói rõ số mặc định là phát lại từ cache.
- **D44.** `metrics.json` chứa mọi số trong report, kèm model, số token, chi phí, thời gian.

## 5. Mốc thời gian và thứ tự cắt

- **D45.** Lịch, tính cả giờ người làm:

  | Khi nào | Code | Người làm |
  |---|---|---|
  | 30/12 sáng | schema, `LABELING.md`, `read_pages` | duyệt schema; in, scan (đã xong) |
  | 30/12 trước 14h | thử model **trên CPU trong Docker**: JSON có hợp lệ không, và giây/lần với prompt dài thật (extract CV 2 trang, quét khoảng 6.000 token, trả lời khoảng 3.000 token); **chốt model nộp**. Ngưỡng: 30 CV ≤ 60 phút và 30 câu ≤ 60 phút; không đạt thì dùng model nhỏ hơn hoặc API miễn phí làm mặc định | bật Qwen, quyết định model |
  | 30/12 chiều | `extract`, `index`, `ask` | gán nhãn IE từ file gốc, không cần chờ LLM |
  | 30/12 20h | **4 lệnh chạy trọn trong Docker** trên 3 CV, mỗi lệnh một container, volume Ollama **trống** | – |
  | 30/12 21h | – | **danh sách CV đã đóng băng**: đủ 50 CV, gồm 17 bản scan thật; ảnh là bản xuất, không phải ảnh chụp |
  | 31/12 sáng | `eval`, chỉ chạy nhóm dev | soát 3 thuộc tính, viết câu hỏi |
  | 31/12 chiều | sửa lỗi trên nhóm dev | chấm tay giám khảo ≥ 10 câu |
  | 31/12 18h | **ngừng sửa code**, chạy `eval` cuối gồm nhóm test | chọn 5+ ví dụ lỗi |
  | 31/12 tối | README | REPORT |
  | 1/1 8h–10h30 | clone sạch, chạy lại 4 lệnh | nộp |

  Tắt chế độ suy nghĩ của Qwen nếu có. Timeout đặt theo tốc độ đo được lúc 14h, không đoán trước; README ghi thời gian dự kiến.
- **D46.** Task 2 không có giờ trong lịch: chỉ làm khi xong sớm, ứng viên rẻ nhất là D7a vì đã có số trước/sau. Không cắt: 4 lệnh, Docker, nhãn 10 CV, 20 câu hỏi, 5 ví dụ lỗi.

## 6. Kiểm đầu tiên khi viết code (xếp theo rủi ro)

1. Model trên CPU trong Docker với prompt dài thật: JSON hợp lệ, giây/lần, `usage.prompt_tokens` có bị cắt không.
2. Bốn lệnh, mỗi lệnh một container, volume trống, thư mục CV nằm **ngoài** dự án và có một file `expected.json` lạ bên trong. Chạy lại lần hai khi tắt mạng.
3. Vài bản scan thật (CamScanner, có logo ở góc) qua `read_pages`: ngày tháng còn cạnh tên công ty không.
4. LLM chết giữa `ask`: đủ số dòng ra, mã thoát khác 0, `eval` không tính là từ chối đúng.
5. Câu hỏi thử: "Maya's email?", "Daniel Brown…", "ai nhiều kinh nghiệm hơn Maya?", "ai có kỹ năng communication?", và một câu không có đáp án.
6. `eval` trên bản clone sạch, không có LLM: ra đúng số, 0 lần trượt cache.
