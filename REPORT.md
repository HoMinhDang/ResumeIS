# Resume Intelligence System – Report

**Author:** Ho Minh Dang  |  **Date:** 31 December 2026

This is my submission for the AI Intern assignment "Resume Intelligence System". The task is to build a system that reads resumes as text PDFs, scanned PDFs or images, extracts their content into structured JSON, and answers questions about the candidates. Every answer has to cite the resume and page it comes from, and the system has to say so when the resumes do not contain the answer. The assignment also asks for a self-made labelled dataset, an evaluation that can be run again with one command, and an analysis of the errors.

## 1. Data

**Resumes.** 50 fictional candidates, 65 pages: 18 resumes from **Reactive-Resume** (MIT) and 32 from **resume-parsing-vision** (CC BY 4.0). The scans were printed and scanned with a phone app; the images are digital exports. Origins and licences are in `data/SOURCES.md`.

| | Single-column | Multi-column | Designed | Total |
|---|---|---|---|---|
| Text PDF / scanned PDF / image | 6 / 6 / 5 | 6 / 5 / 6 | 5 / 6 / 5 | 17 / 17 / 16 |

**Labels.** Claude drafted all labels, following `labels/LABELING.md`.

| | Dev / test | Content | Checked by |
|---|---|---|---|
| Extraction (`ie_gold.json`) | 40 / 10 resumes | All scored fields | The author: 20 resumes, including all of test. Claude Haiku: the other 30 |
| Questions (`qa_gold.jsonl`) | 30 / 30 questions | 40 answerable, 20 unanswerable, each with its answer and evidence (resume, page, quote) | Claude Haiku: the first 50. The author: some of the 60 |

## 2. Architecture and choices

**Baseline** (section 4): *Ask* is basic RAG.

<img src="docs/architecture_baseline.svg" width="58%" alt="Baseline architecture: Ask is RAG with hybrid search">

- **Extract**
  - **Text PDF:** stored text (`pypdfium2`), because it has no reading errors.
  - **Scan, image:** RapidOCR, which read poor images better than Tesseract in a first test, on a CPU. PP-DocLayoutV3 gives the reading order, because OCR alone mixes columns.
  - **JSON:** one call of a local LLM (Qwen3.8-27B, 4-bit), because layouts vary too much for rules.
- **Index**
  - **Chunks from the JSON,** one per entry, so that a job keeps its title, company and dates.
  - **Page text as a cross-check:** it gives each value its page and lines, and adds what the JSON lacks.
  - **Hybrid search** (`bge-m3`): dense vectors find meaning, sparse vectors find exact words.
- **Ask (baseline):** one LLM call answers from the 10 best chunks, the simplest approach to compare with. Code copies each quote from the page, so it cannot be invented.

## 3. How the system is evaluated

"Present" means December 2026. A technical failure counts as wrong everywhere. TP is a correct value, FP an extra one, FN a missing one; a wrong value is one FP and one FN.

### Extraction

| Metric | How it is computed |
|---|---|
| Precision, recall | TP/(TP+FP), TP/(TP+FN) |
| `f1_{field}`, such as `f1_skills` | 2TP/(2TP+FP+FN), with the counts of that field only |
| `f1_avg` | Mean of the eight `f1_{field}`; `macro_f1` in `metrics.json` |

A value is correct if it matches the label; case, spaces and punctuation are ignored:

| Field | Match |
|---|---|
| Name, email, phone | Exact |
| Skills | Exact, in any order |
| Education, experience, projects, certifications | Entries are paired by similarity, then compared part by part: dates exact, texts similar (≥ 0.9, same digits) |
| Descriptions, location, languages | Not scored |

### Retrieval (one search per answerable question)

| Part | What it is |
|---|---|
| Input | The question as it is written, searched once over the chunks of all 50 resumes |
| Output | All chunks, ranked from best to worst |
| Compared with | The labelled evidence of the question: resume, page and quote. A chunk is a hit if it is from that resume and page and contains that quote |
| Recall@K | Share of the question's evidence found in the first K chunks, averaged over the questions |
| MRR | 1/rank of the first hit, averaged over the questions |
| Example (q039) | Its two pieces of evidence are at ranks 1 and 4: Recall@3 = 1/2, Recall@5 = 2/2, 1/rank = 1/1 |

### Question answering

| Metric | How it is computed |
|---|---|
| Correctness | Share of answerable questions answered correctly, measured in two ways. **LLM judge:** the same model that answers compares the answer with the expected one. **Code:** compares numbers, dates, texts and the set of people returned |
| Citations | **Accuracy:** share of citations whose resume and page match labelled evidence and whose quote overlaps it or states the answer. **Recall:** share of labelled evidence that is cited |
| Refusal | **Correct refusal:** share of unanswerable questions that are declined. **Wrong refusal:** share of answerable questions that are declined |

**Validation of the judge.** The author graded 18 answers to dev questions by hand (`labels/judge_human.jsonl`), 8 from the system and 10 rewritten by Claude, some of them wrong. The judge agrees with the author on **17 of 18**; it was too strict once.

## 4. Results of the baseline

The results of the baseline are as follows. A second run without the cache gave the same scores, except for one dev question (q017).

| Extraction | Dev precision | Dev recall | Dev F1 | Test precision | Test recall | Test F1 |
|---|---|---|---|---|---|---|
| `f1_name` | 0.975 | 0.975 | 0.975 | 1.000 | 1.000 | 1.000 |
| `f1_email` | 0.975 | 0.975 | 0.975 | 0.900 | 0.900 | 0.900 |
| `f1_phone` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `f1_education` | 0.993 | 0.993 | 0.993 | 1.000 | 0.973 | 0.987 |
| `f1_experience` | 0.998 | 0.998 | 0.998 | 1.000 | 1.000 | 1.000 |
| `f1_skills` | 0.952 | 0.964 | 0.958 | 0.990 | 0.980 | 0.985 |
| `f1_projects` | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| `f1_certifications` | 0.928 | 1.000 | 0.963 | 0.684 | 0.765 | 0.722 |
| **`f1_avg`** | – | – | **0.983** | – | – | **0.949** |

| F1 over all values of a group (resumes) | Text PDF | Scan | Image | Single-column | Multi-column | Designed |
|---|---|---|---|---|---|---|
| Dev | 1.000 (14) | 0.975 (13) | 0.973 (13) | 0.977 (13) | 0.984 (14) | 0.988 (13) |
| Test | 1.000 (3) | 0.994 (4) | 0.935 (3) | 1.000 (4) | 0.961 (3) | 0.966 (3) |

| Retrieval | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|
| Dev | 0.553 | 0.691 | 0.821 | 0.840 | 0.888 |
| Test | 0.422 | 0.591 | 0.693 | 0.889 | 0.815 |

| Question answering | Dev | Test |
|---|---|---|
| Correctness: LLM judge<br>Correctness: code | 0.700 (14/20)<br>0.650 (13/20) | 0.750 (15/20)<br>0.700 (14/20) |
| Citation accuracy<br>Citation recall | 1.000 (38/38)<br>0.667 (46/69) | 1.000 (41/41)<br>0.783 (47/60) |
| Correct refusal<br>Wrong refusal | 1.000 (10/10)<br>0.150 (3/20) | 1.000 (10/10)<br>0.150 (3/20) |

**Note:** the author checked the LLM judge by hand on 18 dev answers; both agree on 17 (section 3).

**Overall,** extraction is reliable, and answering is the weak part.

- **Extraction:** every error is in a scan or an image. On dev, skills have 19 of the 30 extra values and 14 of the 19 missing ones. On test, certifications are the weakest field.
- **Answers:** simple questions about one person are all correct (10/10); most errors need several searches or a look at every candidate.
- **Citations:** what is cited is right; on dev, evidence is missing only where the answer is wrong.
- **Test** is small: one wrong answer changes a score by 5 points or more.

**Cost and latency.** The LLM runs locally, so the API cost is USD 0. It writes about 280 tokens/s. Measured without our reply cache:

| | Cost (tokens) | Latency (s) |
|---|---|---|
| One resume, with OCR | 3,150 | 8 |
| One question | 2,290 | 1.6 |
| 30 resumes (estimated: 30 × one resume) | 94,500 | 240 |

## 5. Error analysis

### Extract

| Error | Example | Cite |
|---|---|---|
| Characters misread or lost by OCR | "Sql" is read as "IbS"; "2006 - 2009" as "206 -09"; an icon before an email as "@" | `resume_045` p. 1, `resume_023` p. 2, `resume_031` p. 1; also 025, 033, 040, 044 |
| Columns mixed up | "Design for manufacture" and "FEA" become "Design for FEA" and "manufacture"; "Sql" and "C#" end up in the education section and are lost | `resume_019` p. 1, `resume_037` p. 1; also 035, 045 |
| Value cut or split | "Brightwater Ledger Systems", which wraps to a second line, becomes "Brightwater Ledger"; "Agile Scrum" becomes "Agile" and "Scrum" | `resume_024` p. 1, `resume_049` p. 1; also 033, 039, 045, 050 |
| Line below a certificate taken as a certificate or its issuer | "Platform Operations Track" becomes a certificate of its own | `resume_042` p. 1; also 020, 025, 026, 027, 044, 045 |

### Ask

The baseline answers 11 of the 40 answerable questions wrongly (dev 6, test 5). It refuses all 20 unanswerable questions correctly.

| Error | Example | Question |
|---|---|---|
| Needs a second search | Finds Amelia Hart but not her university, so it refuses | q040, q041, q042 |
| People missing from a count or list | Answers 4 people instead of 10, because only the top-10 chunks are read | q032, q016, q046 |
| "Does not list" cannot be searched | Asked who does not list Docker, also names Pierce Hollanby, who lists it | q043, q044 |
| Question shares no words with the resumes | Asked who fits the job description, finds no evidence and refuses | q020 |
| Wrong reasoning by the LLM | Has the chunks of all 6 employers, but counts 7 | q034, q017 |
| Correct answer, but one person too many (wrong only by code) | Asked who led more people, returns both people compared | q018, q048 |
| Unanswerable question answered (final system only) | Asked who used Docker for longer, uses the length of the whole career | q060 |

## 6. Improvement experiments (Task 2)

Each change was made alone, against the same baseline.

### 6.1 Improve *Extract*: read tables by column (branch `change1-table`)

- **Error:** text from different columns of a table is mixed, and some values are cut or split (section 5). Therefore, the LLM reads the text in the wrong order and extracts wrong values.
- **Proposal:** after a close look at the layout errors, we adjusted the layout step so that it handles multi-column content better. The idea is to use the table regions that the layout model finds, group the text lines of a table into columns by their horizontal position, and then join each column from top to bottom into one row of text. The LLM then reads one whole column at a time, because words that are close together in the same column are usually related.
- **Experiment:** all fields are scored before and after the change. Cost and latency are averages per resume, without OCR.

| Metric | Dev before | Dev after | Test before | Test after |
|---|---|---|---|---|
| `f1_name` | 0.975 | 0.975 | 1.000 | 1.000 |
| `f1_email` | 0.975 | 0.975 | 0.900 | 0.900 |
| `f1_phone` | 1.000 | 1.000 | 1.000 | 1.000 |
| `f1_education` | 0.993 | 0.993 | 0.987 | 0.987 |
| `f1_experience` | 0.998 | 0.998 | 1.000 | 1.000 |
| `f1_skills` | 0.958 | **0.976** | 0.985 | 0.985 |
| `f1_projects` | 1.000 | 1.000 | 1.000 | 1.000 |
| `f1_certifications` | 0.963 | 0.963 | 0.722 | 0.722 |
| `f1_avg` | 0.983 | **0.985** | 0.949 | 0.949 |
| Extra / missing values | 30 / 19 | **19 / 16** | 8 / 9 | 8 / 9 |
| Cost: tokens per resume | 3,120 | 3,120 | 3,280 | 3,280 |
| Latency: LLM seconds per resume | 3.7 | 3.7 | 4.0 | 4.0 |

**Why it helped:** words with a related meaning are now grouped together, so the LLM reads complete values in the right order and mixes up or splits fewer of them. For example, "Design for manufacture" is no longer broken by the text of the next column. The gain comes from four dev resumes; no test resume has a table that this change affects, so the test scores stay the same.

### 6.2 Improve *Ask*: from basic RAG to an agent (branch `change2-agent`)

- **Error:** some answers need a second search or a look at every resume, but the baseline searches only once and reads only the top-10 chunks (section 5). Therefore, it misses people or refuses questions that have an answer.
- **Proposal:** after a close look at these errors, we replaced the single search with an agent, so that the system can look for missing information itself. The idea is to give the LLM four tools: filter all candidates by exact values, read a whole resume, search the chunks, and scan every resume. At each step the LLM chooses a tool, reads the result, and then either continues or answers, with at most 4 steps. This suits questions with several parts, because each step can use what the previous one found. Retrieving more chunks is not enough, because RAG makes the same errors with the top 10, 15 or 20.

<img src="docs/architecture.svg" width="58%" alt="Improved architecture: Ask is an LLM agent">

- **Experiment** (cost and latency: average of all questions):

| Metric | Dev before | Dev after | Test before | Test after |
|---|---|---|---|---|
| Correct, LLM judge | 14/20 | **20/20** | 15/20 | **19/20** |
| Correct, code | 13/20 | **18/20** | 14/20 | **18/20** |
| Citation accuracy | 38/38 | 51/51 | 41/41 | 46/51 |
| Citation recall | 46/69 | **65/69** | 47/60 | **49/60** |
| Correct refusal | 10/10 | 10/10 | 10/10 | 9/10 |
| Wrong refusal | 3/20 | **0/20** | 3/20 | **0/20** |
| Cost: tokens per question | 2,250 | 6,300 | 2,330 | 5,490 |
| Latency: seconds per question | 1.4 | 3.0 | 1.8 | 2.5 |

**Why it helped:** the LLM can now see what is still missing and look for it, so it does not depend on one search. For example, it first finds Amelia Hart and then reads her resume to get her university. For counts and lists, the filter checks every resume, so nobody is missed because their chunk is not in the top 10. This corrects all 11 wrong answers, but at 2.6 times the tokens. The agent also makes new errors on test: q033 is miscounted, q060 is answered instead of refused, and five citations are wrong.

### 6.3 Final system: both changes together (branch `final`)

The final system uses the new table reading for *Extract* and the agent for *Ask*. The two changes work on different steps, so their gains add up and neither cancels the other.

| Metric | Dev baseline | Dev final | Test baseline | Test final |
|---|---|---|---|---|
| `f1_avg` | 0.983 | **0.985** | 0.949 | 0.949 |
| Recall@5 | 0.821 | 0.805 | 0.693 | 0.677 |
| Correct, LLM judge | 14/20 | **20/20** | 15/20 | **19/20** |
| Citation accuracy | 38/38 | 51/51 | 41/41 | 46/51 |
| Citation recall | 46/69 | **65/69** | 47/60 | **49/60** |
| Correct refusal | 10/10 | 10/10 | 10/10 | 9/10 |
| Wrong refusal | 3/20 | **0/20** | 3/20 | **0/20** |

Overall, the agent brings most of the improvement, while the table reading gives cleaner data at no extra cost. Recall@5 of a single search is slightly lower, but the answers do not suffer, because the agent can filter and search again. Cost and latency are those of 6.1 and 6.2.

## 7. Limitations

1. Extraction errors can affect the RAG answers, because the search index is built from the extracted data.
2. OCR can confuse characters that look alike, such as "I" and "l" or "O" and "0", and can misread or lose other characters.
3. The system has not been tested on Vietnamese resumes.
4. The test set is small, and AI drafted the labels because time was limited. The images are digital exports only; there are no camera photos.
5. The system needs a local 27B model. Smaller models have not been tested.
