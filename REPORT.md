# Resume Intelligence System – Report

Every metric below comes from `python run.py eval --labels labels/ --output metrics.json`. By default it replays the submitted LLM replies in `cache/`, so it needs no LLM server.

## 1. Data

**Resumes.** 50 resumes of 50 fictional candidates, 35 with one page and 15 with two. No real person is included. 18 are samples of **Reactive-Resume** (MIT) and 32 come from the synthetic dataset **resume-parsing-vision** (CC BY 4.0); we rendered 14 of these with our own templates, because the source has only page images. The 17 scans were printed and scanned with a phone app. The images are digital exports, not photos. `data/SOURCES.md` lists the origin and licence of every file.

| | Single-column | Multi-column | Designed | Total |
|---|---|---|---|---|
| Text PDF / scanned PDF / image | 6 / 6 / 5 | 6 / 5 / 6 | 5 / 6 / 5 | 17 / 17 / 16 |

**Extraction labels** (`labels/ie_gold.json`). All 50 resumes: 40 dev (used for tuning) and 10 test. An AI assistant (Claude) drafted them from the pages, following `labels/LABELING.md`. The author reviewed the first 20, including the whole test set, and changed no scored value. The other 30, all dev, were checked only by two Claude Haiku agents; both found all six errors that we had planted in their copies and reported none in the real labels. Reviewing a draft is weaker evidence than labelling twice independently.

**Questions** (`labels/qa_gold.jsonl`). 50 questions, 25 dev and 25 test: single 10, multiple 6, comparison 4, counting 4, calculation 4, multi-hop 4, negation 2, job description 6, unanswerable 10. Each has a typed answer and the resumes, pages and quotes that support it. The unanswerable ones cover missing facts, unknown people, names close to a real one, and false premises. Claude drafted them. Claude Haiku agents then answered them from the resumes on their own; unclear questions were reworded, and one was replaced. **These are automated checks: no person has reviewed the questions yet.**

`data/job_description.md` describes a Junior Cloud Infrastructure Engineer.

## 2. Architecture and choices

```
file -> read_pages -> text per page -+-> LLM -> JSON -+-> candidate table -----------+
                                     |                +-> chunks -> bge-m3 -> vectors -+-> LLM agent -> quote check -> answer
                                     +-> page numbers, original lines, text that the JSON lacks (into both)
```

| Step | Choice | Why |
|---|---|---|
| LLM | Qwen3.8-27B, 4-bit GGUF, on a local server with an OpenAI-compatible API, temperature 0 | No API cost; any other server works by changing `.env` |
| Text PDFs | Text layer from `pypdfium2`, in its stored order | Reordering by detected layout moved dates away from their entries |
| Scans, images | RapidOCR; PP-DocLayoutV3 for reading order | OCR alone mixes columns |
| Extraction | One LLM call per resume, checked against `data/resume.schema.json`, one retry | Layouts vary too much for rules |
| Email, phone | Must occur in the page text, otherwise regex or `null` | Prevents invented contacts |
| Chunks | One per JSON entry; text outside all fields gets its own chunks | A job keeps its title, company and dates |
| Search | `bge-m3` dense and sparse vectors (int8, CPU), joined by reciprocal rank fusion | Meaning and exact words in one model run. Not yet compared with dense alone |
| Answers | LLM agent, at most 4 steps: exact filter over all candidates, whole resumes, search, LLM scan of everyone | Top-K search cannot list *all* matching people |
| Durations | Calculated by code | LLMs are unreliable at date arithmetic |
| Citations | Code checks each quote against the page and copies the original line | The model cannot cite text that is not there |

## 3. Evaluation

### 3.1 How each metric is computed

Dev and test are scored separately. "Present" means December 2026. A technical failure counts as wrong in every metric.

**Extraction.** A correct value is a true positive, an extra one a false positive, a missing one a false negative; a wrong value is one false positive and one false negative. P = TP/(TP+FP), R = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN). Case, spaces and punctuation are ignored. *Name, email, phone* need an exact match. *Skills* are compared as a set; two texts are equal at a similarity of at least 0.9 with the same digits. *Education, experience, projects and certifications* are first paired with the most similar labelled entry; then each sub-field is counted, dates exactly and texts like skills. An entry without a partner is wrong or missing in all sub-fields. Micro pools all counts; macro is the mean F1 of the eight fields. Descriptions, location and languages are not scored.

**Retrieval.** The question is the query, over all 50 resumes; answerable questions only. A chunk has a piece of evidence if it is from the labelled resume and page and contains the labelled quote (a few misread letters are allowed in long quotes, wrong digits never). *Recall@K* is the share of a question's evidence in the first K chunks, averaged over questions; *MRR* is the mean of 1/rank of the first chunk with evidence. The agent can write other queries and use other tools, so its answers can be better than these numbers suggest.

**Question answering.** *Correctness* is the share of answerable questions answered correctly, measured by (1) an **LLM judge**, which is the same model that answers, comparing the answer with the expected one, and (2) code, which compares numbers, dates, texts, and the set of people returned. *Citation accuracy* is the share of citations whose resume and page match labelled evidence and whose quote overlaps it or states the answer. *Citation recall* is the share of labelled evidence that is cited. *Correct refusal* is the share of unanswerable questions declined; *wrong refusal* is the share of answerable ones declined.

**Validation of the judge.** `labels/judge_human.jsonl` holds 18 answers to dev questions for grading by hand: 8 from the system and 10 rewritten by Claude, some still correct and some wrong, because the system made no mistake on dev. The author graded all 18; the judge agrees on **17 of 18 (0.944)**. It was never too lenient and once stricter than the author: in q045 the answer adds "Docker", which the resume lists but the job description does not name; the author accepts it, the judge does not.

On the first pass the author graded 17 answers and the judge agreed on 15 (0.882). After seeing the two disagreements, the author corrected one grade (q001, a missed typo in an email address) and kept the other. The eighteenth (q003) was graded after its expected answer had been checked against the resume. The first figure is therefore the more independent one.

### 3.2 Results

| Extraction | Dev P | Dev R | Dev F1 | Test P | Test R | Test F1 |
|---|---|---|---|---|---|---|
| Name | 0.975 | 0.975 | 0.975 | 1.000 | 1.000 | 1.000 |
| Email | 0.975 | 0.975 | 0.975 | 0.900 | 0.900 | 0.900 |
| Phone | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Education | 0.993 | 0.993 | 0.993 | 1.000 | 0.973 | 0.987 |
| Experience | 0.998 | 0.998 | 0.998 | 1.000 | 1.000 | 1.000 |
| Skills | 0.954 | 0.967 | 0.961 | 0.990 | 0.980 | 0.985 |
| Projects | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Certifications | 0.928 | 1.000 | 0.963 | 0.684 | 0.765 | 0.722 |
| **Micro** | 0.980 | 0.988 | 0.984 | 0.980 | 0.977 | 0.978 |
| **Macro F1** | | | 0.983 | | | 0.949 |

| Micro F1 by group (resumes) | Text PDF | Scan | Image | Single-column | Multi-column | Designed |
|---|---|---|---|---|---|---|
| Dev | 1.000 (14) | 0.975 (13) | 0.975 (13) | 0.980 (13) | 0.984 (14) | 0.988 (13) |
| Test | 1.000 (3) | 0.994 (4) | 0.935 (3) | 1.000 (4) | 0.961 (3) | 0.966 (3) |

| Retrieval and QA | Dev | Test |
|---|---|---|
| Recall@1 | 0.553 | 0.422 |
| Recall@3 | 0.691 | 0.591 |
| Recall@5 | 0.821 | 0.693 |
| Recall@10 | 0.840 | 0.889 |
| MRR | 0.888 | 0.815 |
| Correctness, LLM judge | 1.000 (20/20) | 0.950 (19/20) |
| Correctness, code | 0.900 (18/20) | 0.900 (18/20) |
| Citation accuracy | 0.965 (55/57) | 0.789 (45/57) |
| Citation recall | 0.942 (65/69) | 0.800 (48/60) |
| Correct refusal | 1.000 (5/5) | 1.000 (5/5) |
| Wrong refusal | 0.000 (0/20) | 0.000 (0/20) |

- **Test is small:** 10 resumes and 20 + 5 questions, so one error moves a score by 5 to 20 points.
- **Scans and images are the weak spot.** Text PDFs have no extraction error at all. Not every error comes from OCR: about 21 of the 47 dev errors are the LLM misreading correct text. The lowest field is certifications (test F1 0.722).
- **Code and judge disagree on three questions** (q017, q018, q048). All three are comparisons where the answer names the right person but the returned set also has the other one.
- **Citation accuracy on test is probably too low.** Claude inspected the 12 rejected citations: 9 support the answer but are not in the labels, such as older jobs that show long experience (q047). The other 3 (q015) are the dates of the right job without the company name.
- After the first dev run, the citation check was relaxed for dates that wrap around another table cell (dev accuracy 0.930 → 0.965).
- **The test split was scored twice:** for the submitted system, and once more with experiment 1, which was then removed. Nothing in the submitted system was changed after its test score was known.

**Cost and speed.** The model runs locally, so 30 resumes cost USD 0 in API fees. Measured without cache on 6 resumes and 5 questions: about 2,900 tokens and 7 seconds per resume (3 of them in the LLM), and 7,400 tokens and 4 seconds per question. At that rate, 30 resumes need about 90,000 tokens and 4 minutes. The LLM ran on a separate server and everything else on a laptop CPU (i5-11300H).

## 4. Improvement experiments (Task 2)

The baseline scored lowest on scans and images (dev F1 0.975, against 1.000 for text PDFs), so both experiments change how those are read. Each changes one thing against the same baseline, on the 40 dev resumes, with the same prompt and LLM. **The baseline is the submitted system; neither change was adopted.**

| Dev | Baseline | 1. Read by columns | 2. No text-direction step |
|---|---|---|---|
| Micro F1 (correct / extra / missing) | 0.984 (1445/29/18) | 0.987 (1448/23/15) | **0.988** (1453/24/10) |
| Skills F1 | 0.961 | 0.973 | 0.973 |
| Certifications F1 | **0.963** | 0.944 | 0.957 |
| Education / experience F1 | 0.993 / 0.998 | 0.993 / **1.000** | **1.000** / 0.998 |
| MRR / Recall@5 | **0.888 / 0.821** | 0.867 / 0.762 | not measured |
| Correctness, judge / citation accuracy | 1.000 / **0.965** | 1.000 / 0.923 | not measured |
| Time | OCR 2.51 s/page | +0.15 ms/page | OCR 2.43 s/page (3 images) |
| Cost | USD 0, one LLM call per resume | same | same |

**1. Read by columns.** The layout model returns a skills table as one region, so the baseline joined lines across its columns: "Design for" + "FEA" (`resume_019`). No setting fixes this: lowering the confidence threshold never gives one region per column. The rule we tried compares empty bands. A high band between rows separates blocks; otherwise a band between columns that is wider than the one between rows separates columns, if the lines of each column are close together.

- *Helped:* `resume_019` went from 7 to all 9 skills, and a company name that a wrapped date had cut in two is complete again (`resume_024`).
- *Did not help:* with a title and its date on separate lines, the LLM took more certificate subtitles for certificates, chunks moved a few ranks, and one citation often became two, of which one alone proves nothing.
- *Test:* micro F1 0.978 → 0.973, MRR 0.815 → 0.738, citation accuracy 0.789 → 0.696; correctness stayed at 19/20. The extraction loss is one resume (`resume_031`) whose affected lines had not changed.
- *Conclusion:* it repairs a real reading error, but **we cannot show an overall gain**: on dev, 3 more correct and 6 fewer extra values stand against lower retrieval and citation scores, and test shows no gain either. We removed it after seeing both. It also has risks: its band height (0.4 of a line) was chosen on dev, and a table with close rows, such as company, title, date, may be read by column. The code is in the git history (commit `8581797`).

**2. No text-direction step.** RapidOCR checks every line for upside-down text and wrongly turned short words: "Sql" → "IbS". Without this step, skills and one set of dates improved. The cost is that a page scanned upside down comes out in reverse order. We did not adopt it: that needs a check of the whole page first, which we have not built.

## 5. Error analysis

| # | Input | Expected | Actual | Cause |
|---|---|---|---|---|
| 1 | q033 (test): "How many candidates currently work as a Junior Data Analyst?" | 3 | 2; Ieva Skuja is missing | OCR read "Jun**l**or Data Analyst" (`resume_025`, scan). The filter needs exact words, and the agent trusted its count without a search |
| 2 | `resume_045` (test, image), education and certifications | Master's degree 2021–2023; two certificates | Degree without dates; an extra certificate dated 2021 | In the text after OCR, the right-aligned dates of the degree stand in the neighbouring column, below a certificate's subtitle |
| 3 | `resume_045`, `037`, `044` (images), skills | Sql, C++, C#, NoSql | "IbS", "IbSoN" or nothing | OCR reads short words upside down ("Sql" → "IbS") or drops them. No later step can recover them |
| 4 | `resume_031` (test, scan), email | adrian.cole@example.com | @adrian.cole@example.com | An icon before the address was read as "@". The check only asks whether the value occurs in the page text, and there it does |
| 5 | `resume_019` (dev, scan), skills | Design for manufacture; FEA | "Design for FEA"; "manufacture" | Three skill columns were read row by row, so an entry that wraps was joined with its neighbour. Experiment 1 repairs this one |
| 6 | `resume_020`, `026`, `042`, `044` (dev), certifications | Subtitle is not a certificate | "Platform Operations Track" and others as extra certificates | A line below the certificate names its programme. The model takes it for a second certificate |
| 7 | q031 (dev), citation for Daniel Brooks | The line with TypeScript | Also "PostgreSQL, AWS, Docker" | The model quoted the whole skill list; code split it into lines and kept those that do not support the answer |
| 8 | "What salary does Ieva Skuja expect?" (own trial, not in the labels) | The resume does not say | "There is no candidate named Ieva Skuja" | OCR read "**l**eva". In a short name, one wrong letter is too much for the name match |

Errors 1 to 5 and 8 start in OCR or reading order, before any LLM call.

## 6. Limitations

- **No camera photos.** Skew, blur and shadows are not measured.
- **Synthetic, English-only resumes.** Many share templates and phrasing; real ones vary more.
- **Labels drafted by AI,** and the questions not yet reviewed by a person. The assistant that helped write the prompts also drafted the test labels.
- **The judge is the model it grades,** and was checked by one person on only 18 dev answers, 10 of them written for this check.
- **Exact filters depend on clean OCR.** One misread letter can remove a person from a list or a count, or make a name unknown, and nothing warns the user.
- **The test set is not fully independent.** Its text PDFs were used to choose how PDFs are read.
- **It needs a computer that can run a 27B model,** or a hosted model, whose results may differ from those above.
