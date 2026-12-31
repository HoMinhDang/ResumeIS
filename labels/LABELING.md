# Hướng dẫn gán nhãn

## Cách làm

1. Mở `labels/ie_gold.json`. Có sẵn **bản nháp do AI soạn** cho cả 50 CV; CV chưa ai kiểm có `labeled_by: "ai_draft"`, `done: false`; mở file ở `label_from` để đối chiếu.
2. So từng trường với CV, sửa chỗ sai. Duyệt xong một CV thì đổi `done` thành `true` và `labeled_by` thành `"ai_draft_human_reviewed"`.
3. Chạy `python scripts/check_labels.py` (cần `pip install jsonschema pypdfium2`). Script bắt lỗi format và nhắc các giá trị không thấy trong file gốc.

**Phải đọc CV, không chỉ đọc bản nháp.** Không xem kết quả của model, và không chép từ `data/external/*/labels`, cho đến khi duyệt xong CV đó. Chỉ CV có `done: true` mới được dùng để tính điểm.

Report phải ghi rõ: nhãn do AI (Claude) soạn nháp từ nội dung từng trang, người làm duyệt và sửa; kèm số chỗ đã sửa (so với bản nháp gốc giữ ở `labels/ie_gold_ai_draft.json`, đừng sửa file này).

Ý nghĩa của `labeled_by`:

- `ai_draft_human_reviewed`: AI soạn nháp, người làm đã duyệt (20 CV đầu, gồm cả nhóm test).
- `ai_draft_ai_cross_checked`: AI soạn nháp, hai agent Claude Haiku kiểm độc lập, **chưa có người duyệt** (30 CV thêm sau, đều thuộc dev). Người duyệt xong CV nào thì đổi CV đó thành `ai_draft_human_reviewed`.

## Nguyên tắc chung

- **Chép nguyên văn** từ CV. Không dịch, không viết tắt, không sửa lỗi chính tả. Khoảng trắng hay hoa thường không quan trọng.
- Không có trong CV thì `null` (giá trị đơn) hoặc `[]` (danh sách). **Không suy đoán.**
- Giữ thứ tự xuất hiện trong CV. Mục bị ngắt giữa hai trang vẫn là **một** mục.
- Nhãn theo nội dung CV gốc, kể cả khi bản scan bị mờ.

## Từng trường

| Trường | Quy tắc | Ví dụ |
|---|---|---|
| `name` | Chỉ họ tên, không kèm chức danh | `Maya Bennett` |
| `email`, `phone` | Nguyên văn, giữ mã quốc gia | `+1 (202) 555-0110` |
| `location` | Nơi ở ghi ở phần liên hệ, không lấy từ công ty | `London, UK` |
| `education` | Mọi mục nằm trong phần học vấn, kể cả "Certificate" hay "Diploma" | |
| – `school` | Bỏ thành phố, quốc gia | `Coldridge University, Cardiff` → `Coldridge University` |
| – `degree`, `field` | Tách bằng cấp và ngành | `Bachelor of Science in Computer Science` → `Bachelor of Science` + `Computer Science` |
| `experience` | Mỗi vị trí một mục. **Không** gồm Community/Volunteer | |
| – `company`, `title` | Bỏ địa điểm của công ty | `Northstar Health` |
| – `description` | Chép nội dung mô tả; mỗi gạch đầu dòng một dòng. **Chỉ để tham khảo: không chấm, không bắt buộc duyệt** | |
| `skills` | Từng kỹ năng riêng. Bỏ tên nhóm và mức độ. Không tách dấu phẩy **trong ngoặc**. Chỉ lấy từ phần kỹ năng | Nhóm "Tools: Figma, FigJam" → `Figma`, `FigJam`; `CI/CD (Gitlab, Jenkins)` là một kỹ năng |
| `projects` | Mọi mục trong phần dự án; `description` như trên | |
| – `technologies` | Chỉ khi CV có dòng liệt kê riêng, không nhặt từ câu mô tả | `Tech: Html, Drupal` → `["Html", "Drupal"]` |
| `certifications` | Mọi mục trong phần chứng chỉ | |
| – `issuer` | Chỉ khi là **tổ chức** cấp. Dòng phụ ghi tên chương trình như "Distributed Systems Track" thì `null`; dòng đó không được lưu và không phải một chứng chỉ riêng | `Google` |
| – `date` | Ngày cấp. Có khoảng thời hạn thì lấy ngày đầu | `Jul 2016 – Jul 2019` → `Jul 2016` |
| `languages` | Chỉ tên ngôn ngữ, bỏ mức độ | `English (Bilingual)` → `English` |

**Ngày tháng:** chép nguyên văn từng đầu (`Mar 2024`, `2021-11`, `11/2023`, `Present`), bỏ ngoặc và dấu gạch ở giữa. Chỉ có một mốc thì điền `end_date`, để `start_date` là `null`. Eval tự quy về cùng dạng.

## Ví dụ hoàn chỉnh (`resume_007`)

```json
{
  "name": "Maya Bennett",
  "email": "maya.bennett@example.com",
  "phone": "+1 (202) 555-0110",
  "location": "London, UK",
  "education": [
    {"school": "University of Brighton", "degree": "BA", "field": "Communication Design", "start_date": "2013", "end_date": "2017"}
  ],
  "experience": [
    {"company": "Northstar Health", "title": "Senior Product Designer", "start_date": "2022", "end_date": "Present", "description": "Led a patient booking redesign across web and mobile, ..."},
    {"company": "Studio Assembly", "title": "Product Designer", "start_date": "2019", "end_date": "2022", "description": "Designed self-service journeys for retail and education clients, ..."},
    {"company": "Westbridge Partners", "title": "Associate, Digital product design", "start_date": "2017", "end_date": "2019", "description": "Supported client projects from research and planning through delivery, ..."}
  ],
  "skills": ["Interaction design", "Design systems", "Prototyping", "Usability testing", "Interviewing", "Journey mapping", "Figma", "FigJam", "Adobe Creative Cloud"],
  "projects": [
    {"name": "CareConnect Design System", "technologies": [], "description": "Created 64 reusable components and practical accessibility guidance. ..."},
    {"name": "Team Knowledge & Practice Library", "technologies": [], "description": "Developed practical templates, examples and onboarding resources for digital product design. ..."}
  ],
  "certifications": [
    {"name": "UX Design Professional Certificate", "issuer": "Google", "date": "2024"}
  ],
  "languages": ["English", "French"]
}
```

"Community Skills Network" không có mặt vì là hoạt động cộng đồng.

## 50 CV được gán

- **test** (10 CV): giữ nguyên, chỉ chạy khi chốt.
- **dev** (40 CV): 10 CV đầu và 30 CV thêm ngày 30/12. Pipeline đã chạy trên 30 CV này trước khi có nhãn nên chúng chỉ được nằm ở dev. Người soạn nháp không xem kết quả của model.

Hai bảng dưới là 20 CV đầu, chọn để trải đều loại file và layout. Các CV còn lại đều thuộc dev.

| | Text PDF | Scan | Ảnh |
|---|---|---|---|
| **dev** (dùng để chỉnh) | 001, 011, 014, 016 | 018, 024, 026 | 035, 038, 050 |
| **test** (chỉ chạy khi chốt) | 005, 008, 012 | 021, 022, 031, 034 | 039, 043, 045 |

| | Một cột | Nhiều cột | Thiết kế |
|---|---|---|---|
| Text PDF | 001, 005 | 008, 011, 012 | 014, 016 |
| Scan | 018, 021, 022 | 024, 026 | 031, 034 |
| Ảnh | 035, 043 | 038, 045 | 039, 050 |

Nhãn lấy từ file gốc ở `label_from` cho dễ đọc.

Lưu ý khi viết report: các PDF text đã được dùng để chọn cách đọc PDF, nên nhóm test chỉ độc lập với việc chỉnh prompt và model.

## Câu hỏi QA

`labels/qa_gold.jsonl` có 60 câu (30 dev, 30 test), mỗi dòng một câu. Cách ghi đáp án (`type`, `answer`, `alias`) theo kiểu bộ dữ liệu của Zalo AI Challenge để chấm được bằng code; câu hỏi là câu mới viết cho bộ CV này. Thêm `resume_ids` và `evidence` vì đề yêu cầu nguồn CV/trang.

```json
{"id": "q004", "split": "dev", "category": "single", "question": "By what percentage did Marcus Evans reduce stockouts at Horizon Goods?", "answerable": true, "type": "percent", "answer": 29, "alias": [], "resume_ids": ["resume_041"], "evidence": [{"resume_id": "resume_041", "page": 1, "quote": "Reduced stockouts by 29% through improved demand reviews"}], "checked_by": "ai_cross_check", "done": true}
```

**Mỗi `type` có một format duy nhất:**

| `type` | `answer` | Coi là đúng khi |
|---|---|---|
| `string` | Chuỗi, lấy nguyên từ CV | Trùng `answer` hoặc một `alias`, không tính hoa thường và khoảng trắng |
| `number` | Số, không kèm đơn vị | Bằng nhau |
| `percent` | Số, không kèm `%` | Bằng nhau |
| `date` | `YYYY`, `YYYY-MM` hoặc `YYYY-MM-DD`, chỉ chi tiết đến mức CV ghi | Bằng nhau sau khi quy về cùng dạng |
| `list` | Mảng, một phần tử vẫn là mảng | Đúng **cả tập**: thiếu hoặc thừa đều sai. Không xét thứ tự |
| `unanswerable` | `null`, kèm `reason` | Hệ thống trả `answerable: false` |

- `category`:
  - `single`: một dữ kiện của một người; `multi`: liệt kê nhiều người; `comparison`: so sánh hai người; `jd`: so với mô tả công việc; `unanswerable`: không trả lời được.
  - `aggregation`: đếm; `calculation`: phải tính từ số hoặc ngày trên CV; `multi_hop`: phải tìm ra người (hoặc dữ kiện) trung gian trước; `negation`: tìm người **không ghi** một thứ.
  - Bốn loại `aggregation`, `calculation`, `multi_hop`, `negation` thêm sau (trong q031–q050) khi đối chiếu với CRAG, JobResQA và ResumeSearch. Chỉ lấy loại câu hỏi, không chép câu nào.
- Khoảng thời gian = mốc kết thúc trừ mốc bắt đầu (2013-06 đến 2017-06 là 4 năm; tháng 2 đến tháng 4 là 2 tháng).
- Câu phủ định luôn hỏi "do not list", không hỏi "không biết", vì CV không ghi không có nghĩa là không biết.
- "List as a skill" chỉ tính mục kỹ năng (kể cả khi CV đặt tên mục là "Tools & Technologies" hay "Toolbox"), không tính công nghệ ghi trong dự án. "Hiện tại" là việc còn ghi `Present`.
- `resume_ids`: những người **thuộc đáp án**, phải đủ và không thừa. Câu so sánh và câu phủ định thì `evidence` có cả người không được chọn. Câu đếm thì ghi đủ mọi người được đếm.
- `quote`: chép nguyên văn một đoạn ngắn đủ chứng minh; `page` đếm từ 1; ảnh luôn là trang 1.
- `reason` của câu không trả lời được: `not_in_resume` (CV không ghi), `person_not_in_corpus` (không có người này), `similar_name` (tên gần giống người có thật), `false_premise` (câu hỏi giả định sai), `no_candidate` (không CV nào nhắc tới).
- q051–q060 là các câu không trả lời được **khó hơn**: CV có thông tin rất gần nên dễ trả lời nhầm. Có năm kiểu, mỗi kiểu một câu dev và một câu test: tên công ty gần giống công ty thật (q051, q056); CV chỉ ghi kém chi tiết hơn câu hỏi (q052, q057); số liệu thuộc công việc khác của cùng người (q053, q058); kiến thức chung trả lời được nhưng CV không ghi (q054, q059); phải qua một bước trung gian hoặc so sánh rồi mới thấy thiếu (q055, q060). Soạn sau khi đã có điểm của q001–q050, nhưng chốt trước khi chạy hệ thống trên chúng; không sửa hay bỏ câu nào sau khi thấy kết quả.
- "X có biết Java không?" mà CV không nhắc tới Java là **không trả lời được**: CV không ghi không có nghĩa là không biết.

**Duyệt:** mở CV ở đúng trang, so `answer` và `quote`, xong đổi `checked_by` thành `"human"` và `done` thành `true`. `"ai_cross_check"` nghĩa là mới có model khác (Claude Haiku) tự trả lời lại và so, **chưa có người duyệt**: q001–q030 một agent, q031–q050 hai agent độc lập, không thấy đáp án nháp. `"ai_page_check"` (q051–q060) nghĩa là AI soạn câu hỏi đã đọc lại nguyên trang các CV liên quan để chắc là không có đáp án; **chưa có model khác hay người duyệt**. `null` nghĩa là chưa ai kiểm (câu mới soạn, `done: false`). Câu hỏi nhiều người thì tìm từ khoá trên mọi CV để chắc là không sót ai. Chạy `python scripts/check_qa.py` để bắt lỗi format.

## Chấm tay để kiểm LLM giám khảo

`labels/judge_human.jsonl` có 18 câu trả lời của nhóm dev. Với mỗi dòng, so `answer` với `expected` rồi đổi `"human": null` thành `true` (đúng) hoặc `false` (sai). Đề yêu cầu **người chấm ít nhất 10 câu**; AI không được điền cột này. Chấm xong thì chạy lại `eval`: giám khảo chấm đúng các câu đó và `metrics.json` ghi tỷ lệ đồng thuận.

- Đúng: nêu cùng dữ kiện. Khác cách viết, khác dạng ngày hoặc thêm chi tiết không mâu thuẫn vẫn là đúng.
- Sai: khác số, khác ngày, kém chi tiết hơn đáp án, danh sách thiếu hoặc thừa mục, hoặc trả lời không tìm thấy.
- `source`: `system` là câu trả lời thật của hệ thống; `edited` là câu do AI (Claude) viết lại, có câu vẫn đúng và có câu sai. Cần loại này vì hệ thống không trả lời sai câu dev nào, mà chỉ chấm câu đúng thì không biết giám khảo có phát hiện được lỗi không.
