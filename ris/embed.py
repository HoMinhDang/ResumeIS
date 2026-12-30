"""Text -> unit vectors with bge-m3 on the CPU. A dot product of two vectors is their similarity."""
from functools import lru_cache

import numpy as np

MODEL = "Xenova/bge-m3"  # BAAI/bge-m3 in ONNX format; a fixed revision, so that results do not change
REVISION = "4de13258303883538bd53b696b452bf8099f0858"
WEIGHTS = "onnx/sentence_transformers_int8.onnx"
MAX_TOKENS = 2048  # the model accepts 8192, but long inputs need much memory
BATCH = 8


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
    except Exception as e:  # the library raises many unrelated types
        reason = str(e).splitlines()[0]
        raise ModelError(f"Cannot download {MODEL} (570 MB, only needed once). Check the network. ({reason})") from e
    tokenizer = Tokenizer.from_file(vocabulary)
    tokenizer.truncation = Truncation(MAX_TOKENS)
    tokenizer.padding = Padding(pad_id=1, pad_token="<pad>")
    return tokenizer.compile(), onnxruntime.InferenceSession(weights, providers=["CPUExecutionProvider"])


def embed(texts):
    """One row per text. Questions and passages are treated alike: bge-m3 needs no prefix."""
    tokenizer, session = _load()
    vectors = np.zeros((len(texts), 1024), np.float32)
    by_length = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # less padding in each batch
    for start in range(0, len(texts), BATCH):
        rows = by_length[start : start + BATCH]
        encoded = tokenizer.encode_batch([texts[i] for i in rows])
        inputs = {
            "input_ids": np.array([e.ids for e in encoded], np.int64),
            "attention_mask": np.array([e.attention_mask for e in encoded], np.int64),
        }
        vectors[rows] = session.run(["sentence_embedding"], inputs)[0]
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
