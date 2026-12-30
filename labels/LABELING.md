# Hướng dẫn gán nhãn

## Cách làm

1. Mở `labels/ie_gold.json`. Có sẵn **bản nháp do AI soạn** cho 20 CV (`labeled_by: "ai_draft"`); mở file ở `label_from` để đối chiếu.
2. So từng trường với CV, sửa chỗ sai. Duyệt xong một CV thì đổi `done` thành `true` và `labeled_by` thành `"ai_draft_human_reviewed"`.
3. Chạy `python scripts/check_labels.py` (cần `pip install jsonschema pypdfium2`). Script bắt lỗi format và nhắc các giá trị không thấy trong file gốc.

**Phải đọc CV, không chỉ đọc bản nháp.** Không xem kết quả của model, và không chép từ `data/external/*/labels`, cho đến khi duyệt xong cả 20 CV. Chỉ CV có `done: true` mới được dùng để tính điểm.

Report phải ghi rõ: nhãn do AI (Claude) soạn nháp từ nội dung từng trang, người làm duyệt và sửa; kèm số chỗ đã sửa (so với bản nháp gốc giữ ở `labels/ie_gold_ai_draft.json`, đừng sửa file này).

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
| – `issuer` | Chỉ khi là **tổ chức** cấp. Dòng mô tả như "Distributed Systems Track" thì `null` | `Google` |
| – `date` | Ngày cấp. Có khoảng thời hạn thì lấy ngày đầu | `Jul 2016 – Jul 2019` → `Jul 2016` |
| `languages` | Chỉ tên ngôn ngữ, bỏ mức độ | `English (Bilingual)` → `English` |

**Ngày tháng:** chép nguyên văn từng đầu (`Mar 2024`, `2021-11`, `11/2023`, `Present`), bỏ ngoặc và dấu gạch ở giữa. Chỉ có một mốc thì điền `end_date`, để `start_date` là `null`. Eval tự quy về cùng dạng.

## Ví dụ hoàn chỉnh (`resume_007`, không thuộc 20 CV)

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

## 20 CV được gán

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

## Câu hỏi QA (làm sau khi đóng băng danh sách CV)

Mỗi dòng của `labels/qa_gold.jsonl` là một câu:

```json
{"id": "q001", "split": "dev", "question": "Where did Maya Bennett study?", "type": "single", "answerable": true, "expected_answer": "University of Brighton", "key_facts": ["University of Brighton"], "resume_ids": ["resume_007"], "evidence": [{"resume_id": "resume_007", "page": 1, "quote": "University of Brighton"}]}
```

- `type`: `single`, `multi`, `comparison`, `jd`, `unanswerable`.
- `resume_ids`: những người **thuộc đáp án**, phải đủ và không thừa.
- `quote`: chép nguyên văn một đoạn ngắn đủ chứng minh; `page` đếm từ 1; ảnh luôn là trang 1.
- Câu không trả lời được: `answerable: false`, `expected_answer: null`, ba danh sách còn lại để `[]`. Nên có đủ kiểu: thông tin CV không ghi, người không có trong kho, tên gần giống người có thật, câu hỏi chứa tiền đề sai.
- "X có biết Java không?" mà CV không nhắc tới Java là **không trả lời được**: CV không ghi không có nghĩa là không biết.
- Khoảng 30 câu: 10 `single`, 6 `multi`, 6 `comparison`/`jd`, 8 `unanswerable`, chia đều dev/test. Có vài câu hỏi nội dung ở trang 2.
- Câu hỏi cả kho: soát thuộc tính đó trên **mọi** CV và ghi vào `labels/corpus_facts.csv` trước khi viết đáp án.
