# Resume Intelligence System

Extracts structured data from resumes (text PDF, scanned PDF, JPG, PNG) and answers questions about the candidates, with citations that are checked against the page. Design, results and known errors are in [REPORT.md](REPORT.md).

## Setup

You need Python 3.14 (the version we tested), about 2 GB of free disk space, and an LLM server (below).

```bash
./setup.sh                 # packages, OCR, layout and embedding models, .env
. .venv/bin/activate
```

The first run needs the internet to download the packages and models. After that, only the LLM server has to be reachable. If `python3` is another version, use `PYTHON=python3.14 ./setup.sh`.

### The LLM

Any server with an OpenAI-compatible API works. Our results come from **Qwen3.8-27B** in the 4-bit version `UD-Q4_K_M`. With [llama.cpp](https://github.com/ggml-org/llama.cpp):

```bash
llama-server -hf unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M -c 32768 -np 1 --port 8080
```

The model file has roughly 17 GB, so a GPU is strongly recommended. We used the same model file on another server program, so this exact command is not tested. `.env` already points to this address. For another server or a hosted API, change these values in `.env`:

| Variable | Meaning |
|---|---|
| `LLM_BASE_URL` | Address up to `/v1` |
| `LLM_MODEL` | Model name. Keep `local-model` to replay our cached results |
| `LLM_API_KEY` | Key, if the server needs one |
| `LLM_TIMEOUT` | Seconds to wait for one reply; raise it on a slow computer |

The context length has to be at least 32,000 tokens. Some servers use much less by default.

## Run

```bash
python run.py extract --input <dir> --output <dir>        # one JSON file per resume
python run.py index --input <dir>                         # resumes, extracted JSON files, or both
python run.py ask --questions <file.jsonl> --output <answers.jsonl>
python run.py eval --labels labels/ --output metrics.json # every metric of the current branch
```

- `index` replaces the previous index. If the folder has only JSON files, run `extract` on the resumes first, on the same computer; the citations need the original pages.
- Each line of the questions file needs a `question` and should have an `id`. A question that fails still gets a line, with an answer that starts with `[ERROR]`.
- `eval` needs no LLM server, because it replays the replies in `cache/`. To run it again from scratch, move `cache/` away first. `--split dev` or `--split test` scores one part only. Every answer and every mistake is written to `.store/eval/details.json`.
- A command that is stopped continues from the cache when you run it again.

To see how a resume was read, use the viewer. It shows each page with its OCR lines and layout regions, next to the page text and the extracted JSON. Its labels are in Vietnamese:

```bash
python scripts/view_extract.py --input <dir>   # then open .store/view.html in a browser
```

Tests: `python -m unittest discover -s tests`

## Versions in the report

Each version has its own branch. One setup is enough for all of them. `main` has the same code as `final`.

| Branch | Version | Section of [REPORT.md](REPORT.md) |
|---|---|---|
| `baseline` | Basic RAG: one search and one LLM call per question | 4 |
| `change1-table` | Baseline + tables read by column | 6.1 |
| `change2-agent` | Baseline + LLM agent for the questions | 6.2 |
| `final` | Both changes | 6.3 |

To compute the metrics of all four versions, without an LLM server:

```bash
for branch in baseline change1-table change2-agent final; do
  git switch $branch && python run.py eval --labels labels/ --output .store/metrics_$branch.json
done
```

This takes about 40 seconds per version on an 8-core CPU. To use one version on your own resumes, switch to its branch and run `extract`, `index` and `ask` as above. Run `extract` and `index` again after every switch, because the versions read tables differently.

## Models and cost

| Task | Model | Runs on |
|---|---|---|
| Extraction, answers, judge | Qwen3.8-27B, `UD-Q4_K_M` | Your LLM server |
| OCR | RapidOCR | CPU |
| Reading order | PP-DocLayoutV3 | CPU |
| Search | bge-m3, int8 ONNX | CPU |

With a local model, the API cost is **USD 0**. Measured without cache, a resume takes about 3,150 tokens and 8 seconds with OCR. A question takes about 2,290 tokens and 1.6 seconds with basic RAG, or 5,900 tokens and 2.7 seconds with the agent. 30 resumes would need about 94,500 tokens and 4 minutes. On a slower LLM server it takes longer.

## Folders

`ris/` code and prompts, `data/` resumes, schema and job description, `labels/` labels and labelling rules, `cache/` page texts and LLM replies for the dataset, `docs/` figures of the report, the design of the baseline and its review (Vietnamese).
