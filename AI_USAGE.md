# AI usage

I used AI as a fast engineer and kept the decisions and the checks for myself. Claude wrote the code and the first drafts; I chose the direction, looked at the results of each step, and dropped changes that the numbers did not support.

## Tools

| Tool | Used for |
|---|---|
| Claude Code (Claude Opus 5.6) | Code and tests, drafts of the design, labels and documents, running experiments |
| Claude Haiku | A second opinion on the labels, independent of the model that drafted them |
| Qwen3.8-27B (local) | Part of the system: extraction, answers and the LLM judge |

## How I worked with it

- **One module at a time.** For extract, index and ask, I first asked for the architecture, discussed it, and only then let Claude write the code.
- **AI against AI, then a human.** I gave my own overview of the system. One agent refined it into a design, a second one attacked it, and a third one was the referee. Labels drafted by Claude were checked by Haiku. I reviewed the labels of 20 resumes, including the whole test set, and graded 18 answers by hand to validate the judge.
- **Measure, then decide.** Each change ran alone against the same baseline. A change that repaired one field but damaged others was removed.
- **My decisions:** the JSON as the only source of the chunks, an agent with tools for the questions, basic RAG as the baseline to compare it with, and joining table columns into rows.

## Key prompts

I worked in Vietnamese; these are short translations.

| Prompt | What it gave |
|---|---|
| "This is my overview: three separate modules in this order, extract, RAG and eval, with a local LLM. Refine it into a full design. Then let a separate agent attack it and a third one act as referee, for at most 10 rounds, and give me the final version." | Gaps found before any code was written, such as questions about languages that the candidate table could not answer |
| "Keep OCR and the LLM apart, so that we can see which one caused an error." | The error viewer shows whether a wrong value was already wrong in the page text |
| "Use two independent Haiku agents to check the questions." | Seven unclear questions were reworded |
| "Draw the OCR boxes and the layout regions on the page." | A viewer that led to the bug below |
| "If it is a table, join the parts of each column into one row." | `f1_skills` from 0.958 to 0.976 on dev |
| "Build a basic RAG first: one hybrid search with the question, and an answer with citations from the top 10 chunks." | A simple baseline: 14 of 20 dev questions correct, with clear weak points |
| "Now improve it into an agent that has tools and can repeat by itself." | 20 of 20 dev questions correct, and a clear measure of what the agent adds |

## Where the AI was wrong

**1. Tables were read across**

- **Wrong:** Claude's code dropped the label `table` that the layout model gives, and read tables across like normal text. In `resume_019`, "Design for manufacture" and "FEA" became "Design for FEA" and "manufacture".
- **How I noticed:** all tests passed, but in the viewer with the OCR boxes and layout regions I saw that the skills were joined across their columns.
- **First fix, rejected:** a rule based on the gaps between words repaired the skills, but `f1_certifications` fell from 0.963 to 0.944 on dev, so I had it removed.
- **Final fix, my idea:** keep the label and join each column into one row. `f1_skills` rose from 0.958 to 0.976, and no other field became worse (section 6.1 of [REPORT.md](REPORT.md)).

**2. "20 chunks are better than 10"**

- **Wrong:** Claude concluded this because one more question was correct with 20 chunks.
- **How I noticed:** I made it run again with 10, 15 and 20 chunks. The result did not change: 15 of 20 dev questions correct each time, with the same five errors. The difference was only noise of the LLM: q017 changes between runs, which is why the report has 14 of 20. So I kept 10 chunks.
