"""Text -> dense and sparse vectors with bge-m3 on the CPU, from a single run of the model.

The dense vector stands for the meaning of a text. The sparse vector has a weight for each token
that occurs in it, so it finds exact words, such as the name of a company.
"""
import zipfile
from functools import lru_cache
from typing import NamedTuple

import numpy as np

MODEL = "Xenova/bge-m3"  # BAAI/bge-m3 in ONNX format; a fixed revision, so that results do not change
REVISION = "4de13258303883538bd53b696b452bf8099f0858"
WEIGHTS = "onnx/sentence_transformers_int8.onnx"
SPARSE = ("BAAI/bge-m3", "sparse_linear.pt", "5617a9f61b028005a4858fdac845db406aefb181")  # not in the repository above
SPECIAL_TOKENS = 4  # ids 0-3 are <s>, <pad>, </s> and <unk>
MAX_TOKENS = 2048  # the model accepts 8192, but long inputs need much memory
BATCH = 8


class Vectors(NamedTuple):
    dense: np.ndarray  # one unit vector per text
    rows: np.ndarray  # the sparse vectors: text rows[i] contains token tokens[i] with weight weights[i]
    tokens: np.ndarray
    weights: np.ndarray


class ModelError(Exception):
    """The model is not on this computer and cannot be downloaded."""


@lru_cache(maxsize=None)
def _load():
    # imported here so that commands without embeddings do not pay for it
    import onnxruntime
    from huggingface_hub import hf_hub_download
    from tokenizers import Padding, Tokenizer, Truncation

    # downloaded on first use, then read from the Hugging Face cache without a network connection
    try:
        vocabulary, weights = (hf_hub_download(MODEL, f, revision=REVISION) for f in ("tokenizer.json", WEIGHTS))
        repository, name, revision = SPARSE
        sparse = hf_hub_download(repository, name, revision=revision)
    except Exception as e:  # the library raises many unrelated types
        reason = str(e).splitlines()[0]
        raise ModelError(f"Cannot download {MODEL} (570 MB, only needed once). Check the network. ({reason})") from e
    tokenizer = Tokenizer.from_file(vocabulary)
    tokenizer.truncation = Truncation(MAX_TOKENS)
    tokenizer.padding = Padding(pad_id=1, pad_token="<pad>")
    with zipfile.ZipFile(sparse) as f:  # a PyTorch file; reading the numbers directly avoids PyTorch
        layer = [np.frombuffer(f.read(f"sparse_linear/data/{i}"), "<f2").astype(np.float32) for i in (0, 1)]
    return tokenizer.compile(), onnxruntime.InferenceSession(weights, providers=["CPUExecutionProvider"]), layer


def embed(texts):
    """Vectors of all texts. Questions and passages are treated alike: bge-m3 needs no prefix."""
    tokenizer, session, (weight, bias) = _load()
    dense = np.zeros((len(texts), 1024), np.float32)
    sparse = []
    by_length = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # less padding in each batch
    for start in range(0, len(texts), BATCH):
        rows = by_length[start : start + BATCH]
        encoded = tokenizer.encode_batch([texts[i] for i in rows])
        ids = np.array([e.ids for e in encoded], np.int64)
        inputs = {"input_ids": ids, "attention_mask": np.array([e.attention_mask for e in encoded], np.int64)}
        dense[rows], hidden = session.run(["sentence_embedding", "token_embeddings"], inputs)
        for row, tokens, values in zip(rows, ids, hidden @ weight + bias):
            best = {}  # a token that occurs more than once counts with its largest weight
            for token, value in zip(tokens.tolist(), values.tolist()):
                if token >= SPECIAL_TOKENS and value > best.get(token, 0):
                    best[token] = value
            sparse += [(row, token, value) for token, value in best.items()]
    rows, tokens, weights = zip(*sparse) if sparse else ((), (), ())
    dense /= np.linalg.norm(dense, axis=1, keepdims=True)
    return Vectors(dense, np.array(rows, np.int32), np.array(tokens, np.int32), np.array(weights, np.float32))


def similarity(query, vectors):
    """(dense scores, sparse scores) of every text in `vectors` for the only text in `query`."""
    wanted = np.zeros(max(vectors.tokens.max(initial=0), query.tokens.max(initial=0)) + 1, np.float32)
    wanted[query.tokens] = query.weights
    matches = vectors.weights * wanted[vectors.tokens]
    return vectors.dense @ query.dense[0], np.bincount(vectors.rows, matches, minlength=len(vectors.dense))
