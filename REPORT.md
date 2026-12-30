# Resume Intelligence System – Report

> **Draft.** Sections marked `TODO` wait for code or results. Section 2 describes the planned design and must be checked against the code before submission. No metric appears here until `python run.py eval --labels labels/ --output metrics.json` produces it.

## 1. Data

### 1.1 Collection

The dataset has 50 resumes of 50 fictional candidates: 35 have one page and 15 have two.

| | Single-column | Multi-column | Designed | Total |
|---|---|---|---|---|
| Text PDF | 6 | 6 | 5 | 17 |
| Scanned PDF | 6 | 5 | 6 | 17 |
| Image (JPG/PNG) | 5 | 6 | 5 | 16 |
| **Total** | **17** | **17** | **16** | **50** |

No real person's resume is included. The resumes come from two public sources:

- **Reactive-Resume** (MIT), 18 sample resumes.
- **resume-parsing-vision** (CC BY 4.0), 32 fully synthetic resumes. We rendered 14 of them with our own templates, because the source provides page images and we also needed text PDFs and designed layouts.

The 17 scanned PDFs were printed on paper and scanned with a phone app (CamScanner). The images are digital exports, not camera photos. `data/SOURCES.md` lists the origin, layout and licence of every file.

### 1.2 Information extraction labels

`labels/ie_gold.json` covers all 50 resumes: 40 for development (prompt tuning) and 10 for test (run only for the final result). The first 20 (10 dev, 10 test) were chosen to cover every combination of input type and layout at least twice. The other 30 were added after the extraction pipeline had already been run on them, so all 30 went to dev and the test set did not change.

| | Text PDF | Scanned PDF | Image | Total |
|---|---|---|---|---|
| Dev | 14 | 13 | 13 | 40 |
| Test | 3 | 4 | 3 | 10 |

**How they were labelled.** An AI assistant (Claude) drafted the labels from the content of each page, following the written rules in `labels/LABELING.md`. The main rules are: copy values exactly as written, never guess a missing value, and leave out volunteer work. The labels were then checked against the resumes, by the author or by other AI agents as described below. Only entries marked `done` are scored. The untouched draft is kept in `labels/ie_gold_ai_draft.json`, so the corrections can be counted. Job and project descriptions are for reference and are not scored; in 12 of the later 30 resumes, which exist only as images, their wording was copied from the source dataset and checked against the page.

The author reviewed the first 20 drafts, including the whole test set, and changed none of the scored values. The other 30 (all dev) were not reviewed by a person. Two Claude Haiku agents checked them independently against the pages, on copies with six planted errors each; both found all six and reported no error in the real labels. These entries are marked `ai_draft_ai_cross_checked`, so they can be separated from the human-reviewed ones. Because the reviewer saw the draft first, this is weaker evidence than independent double labelling.

Both sources ship their own ground truth. We did not copy it. We used it only as a cross-check of the draft, and it is not part of the submission.

### 1.3 Question answering labels

`labels/qa_gold.jsonl` has 50 questions, split evenly into dev and test.

| | Single | Multiple | Comparison | Counting | Calculation | Multi-hop | Negation | Job description | Unanswerable |
|---|---|---|---|---|---|---|---|---|---|
| Questions | 10 | 6 | 4 | 4 | 4 | 4 | 2 | 6 | 10 |

The first 30 questions follow the categories in the assignment. We then compared them with the question types of [CRAG](https://arxiv.org/abs/2406.04744), [JobResQA](https://arxiv.org/abs/2601.23183) and [ResumeSearch](https://hakari-bench-leaderboard.hf.space/docs/benchmark-tasks/NanoSSRB/ResumeSearch), and added 20 questions, mainly for the types we lacked: counting, calculation, multi-hop and negation. Only the types were borrowed; no question was copied.

Every answer has a fixed type (string, number, percent, date, list or unanswerable) and one allowed format, so code can grade it the same way each time. This answer format follows a Zalo AI Challenge dataset; the questions are new. Each answerable question also stores the resumes, pages and exact quotes that support the answer.

The unanswerable questions cover missing information, people who are not in the corpus, names close to a real candidate, false premises, and a skill that no resume mentions.

An AI assistant (Claude) drafted the questions. For multi-candidate questions, it searched all 50 resumes for the relevant term so that no candidate was missed.

A second model (Claude Haiku) then answered each of the first 30 questions from the resumes on its own and compared the result with the draft. This led us to reword one ambiguous question. For the 20 added questions, two separate Claude Haiku agents answered from the resumes without seeing the draft answers. Both agreed with the draft on 19 of 20. On the other one (q039) they named the university instead of the subject, because the question was unclear. We replaced it with a new question and reworded six others that could be read in more than one way. Two new Haiku agents then answered these seven the same way, and both agreed with the expected answer on all seven. These are automated cross-checks, not a human review.

`TODO` Human review: 0 of 50 done.

`data/job_description.md` describes one target role, Junior Cloud Infrastructure Engineer. The level is defined by years of experience, not by age. The author chose the expected answer to "Which two candidates are the most relevant?" (q020): Devin Castellanos and Greta Vollmar have junior-level experience in cloud or DevOps roles and list both Linux and Ansible. No resume mentions OpenStack, Ceph, Podman or libvirt, so a good answer also states what is missing.

## 2. Architecture and choices

`TODO` Planned design. Confirm each point once the code exists.

```
file -> read_pages -> text per page -+-> LLM -> JSON -+-> candidate table -----------+
                                     |                +-> chunks -> bge-m3 -> vectors -+-> LLM -> quote check -> answer
                                     +-> page numbers, original lines, text that the JSON lacks (into both)
```

| Step | Choice | Why |
|---|---|---|
| Text PDFs | Read the text layer with `pypdfium2`, keep its stored order | Reordering by detected layout moved dates away from their entries |
| Scans and images | RapidOCR, with PP-DocLayoutV3 for reading order | OCR alone mixes the columns of multi-column pages |
| Extraction | One LLM call per resume, validated against `data/resume.schema.json`, one retry | Section names and layouts vary too much for rules |
| Email and phone | Must occur in the page text; otherwise regex or `null` | Prevents invented contact details |
| Chunks | One per JSON entry (a job, a project); text that no field covers gets its own chunks | A job keeps its title, company and dates; summaries and volunteer work stay searchable |
| Embeddings | `bge-m3`, int8 ONNX, on the CPU | Multilingual, no GPU needed, 570 MB instead of 2.3 GB |
| Search | Hybrid: dense and sparse vectors of `bge-m3`, combined by reciprocal rank fusion | Dense finds the meaning, sparse finds exact words; `TODO` compare with dense alone |
| Question answering | The LLM is an agent with at most 4 steps. Its tools are an exact filter over all candidates, whole resumes, hybrid search, and an LLM scan of all candidates for vague criteria | Top-K search cannot list *all* matching candidates; a second step allows another query and multi-hop questions |
| Durations | Code calculates job lengths and total experience from the dates | LLMs are unreliable at date arithmetic |
| Citations | Code checks every quote against the cited page | The model cannot cite text that is not there |
| Storage | NumPy matrix, no vector database | The corpus is only a few hundred chunks |

All LLM calls use an OpenAI-compatible API configured in `.env`, so the same code runs with a local model or a hosted one.

## 3. Evaluation

### 3.1 How each metric is computed

**Extraction.** Values are compared after normalising case, spacing and date format.
- *Name, email, phone:* exact match. A wrong value counts as one false positive and one false negative.
- *Skills:* compared as a set, with a small tolerance for spelling.
- *Education, experience, projects, certifications:* predicted entries are first paired with labelled entries, then each sub-field is scored.
- *Descriptions* are included in the labels for reference but are not scored, because long free text has no clear right or wrong.

Precision, recall and F1 are reported per field, and by input type and layout.

**Retrieval.** Computed on answerable questions, searching the whole corpus. A chunk is correct when it comes from the labelled page and contains the labelled quote.
- *Recall@K:* share of the labelled evidence found in the first K chunks, averaged over questions.
- *MRR:* mean of 1/rank of the first correct chunk.

**Question answering.**
- *Correctness:* numbers, names and candidate sets are compared by code; free-text answers are graded by an LLM judge.
- *Citation accuracy:* share of citations that point to the right resume and page and support the answer.
- *Refusal rate:* share of unanswerable questions the system declines. The share of answerable questions it wrongly declines is reported next to it.

A technical error counts as wrong in every metric.

`TODO` LLM judge: agreement with at least 10 hand-graded answers.

### 3.2 Results

`TODO` Tables from `metrics.json`, dev and test separately, with sample sizes, cost and latency.

## 4. Improvement experiments

`TODO` Weakest part with numbers, at least two changes against the same baseline, one before/after table.

## 5. Error analysis

`TODO` At least five failures: input, expected output, actual output, cause.

## 6. Limitations

- **No camera photos.** Images are clean digital exports, so results on them do not show how the system handles skew, blur or shadows.
- **Synthetic resumes.** Many share templates and phrasing, and some contain odd facts, such as a city paired with the wrong country. Real resumes are more varied.
- **English only.**
- **AI-drafted labels.** Human review reduces but does not remove the risk that a reviewer accepts a plausible mistake.
- **Test set not fully independent.** The text PDFs, including those in the test split, were used to choose how PDFs are read. The assistant that helps write the prompts also drafted the test labels.

`TODO` Add limitations found during evaluation.
