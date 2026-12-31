# Task 2: ghi chép các thử nghiệm

Dùng để viết mục 6 của `REPORT.md`. Cập nhật: 31/12/2026.

**Đề yêu cầu:** nêu điểm yếu nhất bằng số; thử ít nhất hai thay đổi; mỗi lần đổi một thứ so với cùng một baseline; trước/sau trong một bảng, kèm chi phí và thời gian; giải thích vì sao mỗi thay đổi giúp hoặc không giúp.

| | Thay đổi | Nhánh | Trạng thái |
|---|---|---|---|
| Baseline | Extract cũ + ask bằng RAG một lượt | `baseline` | Đã chạy dev và test |
| 1 | Đọc bảng nhiều cột theo cột | `change1-table` | Đã chạy dev và test |
| 2 | Ask: thêm tool và cho LLM tự lặp (agent) | `change2-agent` | Đã chạy dev và test |
| Cả hai | Bản cuối | `final` | Đã chạy dev và test |

**Số chính thức nằm ở bảng mục 6 của `REPORT.md`.** Bốn nhánh trên đều chấm skills bằng khớp chính xác, nên f1_skills là 0,958 → 0,976. Bảng của thử nghiệm 1 bên dưới là lần đo trước: skills cho giống từ 0,9 và phần ask dùng agent.

`main` có cùng code với `final`. Extract, retrieval và số của agent: mục 14 của `Ghi_chu_ky_thuat.md` (nhánh `eval` là cùng agent, chỉ khác là `search` trả 20 chunk; mọi chỉ số giống hệt).

## Thử nghiệm 1: đọc bảng kỹ năng theo cột

### Vấn đề
Model layout gắn nhãn `table` cho bảng kỹ năng, nhưng `ocr_lines` trong `ris/read.py` bỏ nhãn, chỉ giữ toạ độ. `_rows` vì vậy nối các ô cùng hàng bằng dấu cách, như một đoạn văn thường:

| Lỗi | CV | Text LLM nhận được |
|---|---|---|
| Trộn cột: "Design for manufacture" + "FEA" thành "Design for FEA" | 019 | `SolidWorks, GD&T, Design for FEA, Thermal analysis…` / `manufacture Technical documentation` |
| Tách "Agile Scrum" thành hai kỹ năng | 033, 049 | `Docker Agile Scrum Golang` |

### Thay đổi
Giữ nhãn của layout. Vùng có nhãn `table`, từ 3 cột và mỗi cột từ 2 dòng, thì **mỗi cột thành một hàng**:

- Cột có danh sách ngăn bằng dấu phẩy: nối dòng bị xuống hàng, tên nhóm đứng trước dấu hai chấm. `Mechanical design: SolidWorks, GD&T, Design for manufacture`
- Cột không có dấu phẩy: mỗi dòng là một ô riêng. `Gitlab | CI/CD (Gitlab, Jenkins) | Agile Scrum | Sql`
- Bảng 2 cột vẫn đọc theo hàng. Layout cũng gọi mục có ngày ở bên phải là `table` (học vấn của 018, 019, 035; chứng chỉ của 020), và ngày phải ở cạnh mục của nó.

Không đổi prompt, model, OCR hay phần ask. Chỉ 5 CV dev đổi text: 018, 019, 033, 035, 049.

### Trước/sau trên dev (40 CV, 30 câu hỏi)

| Chỉ số | Baseline | Bảng theo cột | Thay đổi |
|---|---|---|---|
| f1_skills | 0,961 | **0,978** | +0,017 |
| f1_avg | 0,983 | **0,985** | +0,002 |
| Giá trị đúng / thừa / thiếu, mọi field | 1445 / 29 / 18 | **1448 / 18 / 15** | +3 / −11 / −3 |
| F1 các field khác | – | – | 0 |
| Recall@1 / @3 / @5 / @10 | 0,553 / 0,691 / 0,821 / 0,840 | 0,537 / 0,686 / 0,805 / 0,835 | −0,017 / −0,005 / −0,017 / −0,005 |
| MRR | 0,888 | 0,860 | −0,028 |
| Trả lời đúng, LLM chấm / code chấm | 20/20 / 18/20 | 20/20 / 18/20 | 0 |
| Trích dẫn đúng | 51/51 | 51/51 | 0 |
| Bằng chứng được trích dẫn | 65/69 | 65/69 | 0 |
| Từ chối đúng / từ chối nhầm | 10/10 / 0/20 | 10/10 / 0/20 | 0 |
| **Chi phí:** token mỗi CV | 2.853 | 2.852 | ≈ 0 |
| **Chi phí:** token mỗi câu hỏi | 5.950 | 5.953 | ≈ 0 |
| **Chi phí:** lượt gọi LLM mỗi CV / mỗi câu | 1 / 2,3 | 1 / 2,3 | 0 |
| **Thời gian:** xếp dòng, mỗi trang | 0,29 ms | 0,65 ms | +0,37 ms |
| **Thời gian:** LLM, mỗi CV | 2,73 s | 2,88 s | +0,15 s |
| **Thời gian:** mỗi câu hỏi | 2,69 s | 2,88 s | +0,19 s |

**Cách đo chi phí và thời gian:** không dùng cache, hai bản chạy luân phiên. Mỗi CV: 5 CV bị đổi text, mỗi CV 2 lần. Mỗi câu: 10 câu dev. Xếp dòng: 31 trang scan/ảnh, lặp 20 lần. Chưa gồm OCR, khoảng 2,5 s/trang và giống nhau ở hai bản. Token và số lượt gọi bằng nhau, nên chênh lệch 0,15–0,19 s nhiều khả năng là dao động của server.

### Từng CV (skills: đúng / thừa / thiếu)

| CV | Trước | Sau | Còn lại |
|---|---|---|---|
| 019 | 7 / 5 / 2 | **9 / 0 / 0** | – |
| 033 | 9 / 2 / 2 | **10 / 1 / 1** | OCR đọc "C++" thành "++" |
| 035 | 8 / 4 / 1 | **8 / 1 / 1** | OCR đọc "mapping" thành "mapinu" |
| 049 | 10 / 2 / 1 | **10 / 0 / 1** | Đúng "Agile Scrum" nhưng LLM bỏ sót "Communication", có thể vì tưởng ô đầu là tên nhóm |

018 đổi text nhưng kết quả trích xuất không đổi.

### Vì sao giúp, vì sao không
- **Extract tốt lên:** cụm từ không còn bị cột bên cạnh chen ngang, và ranh giới giữa các kỹ năng được giữ. Dạng `Tên nhóm: a, b, c` là dạng prompt đã hướng dẫn sẵn, nên LLM bỏ đúng tên nhóm.
- **Ask không đổi:** không câu dev nào sai do các kỹ năng vừa sửa, và LLM judge đã đúng 20/20 từ trước.
- **Tìm kiếm giảm nhẹ:** gần như toàn bộ mức giảm MRR đến từ q043 ("ai không có Docker trong kỹ năng"). Hai kết quả đầu có điểm gần bằng nhau (0,0320 và 0,0318) nên đổi chỗ. Câu phủ định vốn khó: đoạn có chữ "Docker" lại lên đầu. Agent còn có công cụ lọc ứng viên nên câu trả lời không bị ảnh hưởng.

### Giới hạn
- Chưa sửa được 050 (layout báo là `text`), 037 (vùng bị xếp nhầm vào phần học vấn), 024 (dòng tên công ty không thuộc vùng nào).
- Bảng 3 cột kiểu "công ty | chức danh | ngày" sẽ bị đọc sai; dev không có CV nào như vậy.
- Cải thiện chỉ đến từ 4 CV, và luật được viết sau khi xem chính các CV dev này. Mức tăng trên CV mới có thể thấp hơn.
- `run.py eval` tính lại được mọi chỉ số chất lượng. Chi phí và thời gian đo bằng script tạm, **chưa có trong repo**.

### So với luật cột cũ (đã gỡ, commit `8581797`)
Cả hai so với cùng baseline, trên dev:

| | Luật cũ: so khe ngang và khe dọc | Luật mới: dùng nhãn `table` |
|---|---|---|
| f1_skills | 0,973 | **0,978** |
| f1_certifications (baseline 0,963) | 0,944 | **0,963** |
| Recall@5 (baseline 0,821) | 0,762 | **0,805** |
| MRR (baseline 0,888) | **0,867** | 0,860 |
| Số CV đổi text | 22 | **5** |

Luật cũ sửa được cả tên công ty ở 024; luật mới thì không.

### Chạy lại
```
git switch change1-table
python run.py eval --labels labels/ --split dev --output metrics.json
```

## Thử nghiệm 2: ask từ RAG một lượt lên agent

### Baseline: RAG một lượt (`baseline`)
Tìm hybrid **một lần** bằng nguyên câu hỏi trên mọi CV, lấy 10 chunk, gọi LLM **đúng một lần** để trả lời kèm trích dẫn. Không có tool, không thử lại; không trích dẫn nào xác nhận được thì từ chối.

### Thay đổi (`change2-agent`)
LLM được chọn tool và tự lặp, tối đa 4 bước, bước cuối phải trả lời:

| Tool | Làm gì |
|---|---|
| `find_candidates` | Lọc **mọi** ứng viên theo điều kiện, có thể loại trừ hoặc xếp theo số năm |
| `get_profile` | Xem cả CV của tối đa 5 người, có sẵn thời gian từng việc và tổng kinh nghiệm |
| `search` | Tìm hybrid bằng câu do LLM tự viết: 10 chunk trên mọi CV, hoặc 5 chunk mỗi người |
| `scan` | LLM đọc bản tóm tắt của mọi ứng viên theo một tiêu chí |

Vòng lặp có thêm vài lời nhắc bằng code: tìm lại trước khi từ chối, kiểm tra danh sách đã đủ người chưa, trích dẫn lại nếu không xác nhận được. Giữ giống nhau: extract, index, model, danh sách ứng viên và mô tả công việc trong prompt, quy tắc trả lời, cách ghi trích dẫn, cách chấm. Extract và retrieval của hai nhánh vì vậy giống hệt nhau.

### Trước/sau

| Chỉ số | Dev: RAG | Dev: agent | Test: RAG | Test: agent |
|---|---|---|---|---|
| Trả lời đúng, LLM chấm | 14/20 | **20/20** | 15/20 | **19/20** |
| Trả lời đúng, code chấm | 13/20 | **18/20** | 14/20 | **18/20** |
| Bằng chứng được trích dẫn | 46/69 (0,667) | **65/69 (0,942)** | 47/60 (0,783) | **49/60 (0,817)** |
| Trích dẫn đúng | 38/38 | 51/51 | **41/41 (1,000)** | 46/51 (0,902) |
| Từ chối nhầm (càng thấp càng tốt) | 3/20 | **0/20** | 3/20 | **0/20** |
| Từ chối đúng | 10/10 | 10/10 | **10/10** | 9/10 |

| Mỗi câu hỏi | RAG | Agent | Thay đổi |
|---|---|---|---|
| **Chi phí:** token (đọc + viết) | 2.105 + 223 = 2.328 | 5.660 + 291 = 5.950 | gấp 2,6 lần |
| **Chi phí:** lượt gọi LLM | 1 | 2,3 | +1,3 |
| **Thời gian:** trung bình / lâu nhất | 1,69 s / 2,1 s | 2,15 s / 3,9 s | +0,46 s |

Chi phí và thời gian đo trên 10 câu dev, không dùng cache, hai bản chạy luân phiên, bằng script tạm **chưa có trong repo**. Lần đo ở thử nghiệm 1 agent mất 2,69 s mỗi câu với cùng số token, nên thời gian chỉ là ước lượng.

### Đúng theo loại câu hỏi (LLM chấm; câu không có đáp án thì tính từ chối)

| Loại | Dev: RAG → agent | Test: RAG → agent |
|---|---|---|
| Một người (single) | 5/5 → 5/5 | 5/5 → 5/5 |
| Nhiều người (multi) | 3/3 → 3/3 | 2/3 → 3/3 |
| So sánh (comparison) | 1/2 → 2/2 | 2/2 → 2/2 |
| Đếm (aggregation) | 1/2 → 2/2 | 1/2 → 1/2 |
| Tính toán (calculation) | 2/2 → 2/2 | 2/2 → 2/2 |
| Nhiều bước (multi_hop) | 1/2 → 2/2 | 0/2 → 2/2 |
| Phủ định (negation) | 0/1 → 1/1 | 0/1 → 1/1 |
| Mô tả công việc (jd) | 1/3 → 3/3 | 3/3 → 3/3 |
| Không có đáp án | 10/10 → 10/10 | 10/10 → 9/10 |

### Vì sao giúp
- **Nhiều bước** (q040, q041, q042): RAG tìm ra người nhưng không tìm tiếp được thông tin của người đó, nên từ chối. Agent biết tên rồi thì xem hồ sơ.
- **Đếm và liệt kê** (q032, q016): 10 chunk không đủ mọi người. q032 có 10 người, RAG chỉ đếm được 4. `find_candidates` duyệt cả 50 CV.
- **Phủ định** (q043, q044): "không có Docker" cần xem kỹ năng của từng người; tìm theo nghĩa lại đưa các đoạn có Docker lên đầu.
- **Độ phù hợp với công việc** (q020, q046): câu hỏi không có từ khoá nào giống nội dung CV, nên tìm bằng nguyên câu hỏi gần như trượt.

### Vì sao không giúp, hoặc kém đi
- **Câu một người và tính toán:** RAG đã đúng hết, agent chỉ tốn thêm token.
- **q060 (không có đáp án):** RAG từ chối đúng; agent suy "dùng Docker lâu hơn" từ tổng số năm kinh nghiệm và trả lời sai.
- **Trích dẫn đúng trên test giảm** (41/41 → 46/51): 5 trích dẫn sai đều ở q044 và q047, nơi nhãn chỉ ghi một cách chứng minh. Agent trả lời được q044, còn RAG từ chối nên không có trích dẫn nào để tính.
- **Trả lời thừa** (q018, q048) có ở cả hai bản; q017 thì RAG trả lời sai, agent trả lời thừa.

### Có phải chỉ do agent đọc nhiều chunk hơn?
Không. RAG với số chunk khác nhau, trên dev, chạy riêng ngoài `eval`:

| | 10 chunk | 15 chunk | 20 chunk |
|---|---|---|---|
| Trả lời đúng, LLM chấm / code chấm | 15/20 / 13/20 | 15/20 / 13/20 | 15/20 / 13/20 |
| Bằng chứng được trích dẫn | 47/69 | **54/69** | 48/69 |
| Trích dẫn đúng | 39/40 | 43/43 | 39/39 |
| Từ chối nhầm / từ chối đúng | 2/20 / 10/10 | 2/20 / 10/10 | 3/20 / 10/10 |
| Token mỗi câu | 2.328 | 2.755 | 3.173 |
| Thời gian mỗi câu | 1,6 s | 1,6 s | 1,8 s |

Cả ba sai cùng 5 câu: q020, q032, q040, q043, q046. Thêm chunk không sửa được câu nào; 15 chunk chỉ trích thêm bằng chứng, chủ yếu ở q032 (đếm được 5 người thay vì 4, đáp án là 10). Giữ 10 chunk.

**Dao động:** cùng 10 chunk, lượt `eval` được 14/20 còn lượt này 15/20, vì q017 lúc sai lúc đúng. Server LLM không luôn trả lời giống nhau dù temperature 0, nên chênh lệch một câu không có ý nghĩa.

**Agent với 10, 15, 20 chunk mỗi lần `search` trên mọi CV** (dev, chạy riêng ngoài `eval`): mọi chỉ số giống hệt nhau (LLM chấm 20/20, code 18/20, trích dẫn 51/51, bằng chứng 65/69, từ chối 10/10). Lý do: chỉ 3 trong 30 câu dùng `search` trên mọi CV (q013, q020, q024); agent chủ yếu dùng `get_profile` (23 lần) và `find_candidates` (9 lần). 10 câu đo chi phí không có câu nào trong ba câu đó, nên token không đổi. Đã chốt 10 chunk, bằng với RAG; chạy lại `eval` cả dev và test, mọi chỉ số giống bản 20 chunk.

### Giới hạn
- Chỉ có 1–5 câu mỗi loại, nên số theo loại chỉ cho thấy xu hướng.
- Tool và prompt của agent được viết trước, khi đã xem các câu dev; baseline RAG được viết sau và không được chỉnh thêm.
- "Tool" và "tự lặp" được thêm cùng lúc, nên không biết riêng mỗi thứ giúp bao nhiêu.

### Chạy lại
```
git switch baseline      # hoặc change2-agent
python run.py eval --labels labels/ --output metrics.json
```

## Ý tưởng tiếp theo
Trích dẫn trước rồi mới trả lời, cho lỗi trả lời thừa. Số cũ trên dev, **so với một baseline khác** (nhánh `task2-baseline`): code chấm 18/20 → 20/20, trích dẫn đúng 51/51 → 51/52, token mỗi câu 5.953 → 5.994. Phải đo lại mới dùng được trong report.
