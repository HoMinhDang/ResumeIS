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
python run.py eval --labels labels/ --output metrics.json # every metric in REPORT.md
```

- `index` replaces the previous index. If the folder has only JSON files, run `extract` on the resumes first, on the same computer; the citations need the original pages.
- Each line of the questions file needs a `question` and should have an `id`. A question that fails still gets a line, with an answer that starts with `[ERROR]`.
- `eval` needs no LLM server, because it replays the replies in `cache/`. To run it again from scratch, move `cache/` away first. `--split dev` or `--split test` scores one part only. Every answer and every mistake is written to `.store/eval/details.json`.
- A command that is stopped continues from the cache when you run it again.

Tests: `python -m unittest discover -s tests`

## Models and cost

| Task | Model | Runs on |
|---|---|---|
| Extraction, answers, judge | Qwen3.8-27B, `UD-Q4_K_M` | Your LLM server |
| OCR | RapidOCR | CPU |
| Reading order | PP-DocLayoutV3 | CPU |
| Search | bge-m3, int8 ONNX | CPU |

With a local model, the API cost is **USD 0**. Measured without cache on 6 resumes and 10 questions, a resume takes about 2,900 tokens and 7 seconds, and a question about 7,000 tokens and 4 seconds. 30 resumes would need about 90,000 tokens and 4 minutes. On a slower LLM server it takes longer.

## Folders

`ris/` code and prompts, `data/` resumes, schema and job description, `labels/` labels and labelling rules, `cache/` page texts and LLM replies for the dataset, `docs/` design notes (Vietnamese).
