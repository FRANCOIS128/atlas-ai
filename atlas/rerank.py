"""Optional local cross-encoder. Serving never downloads files or executes model code."""

import math
from functools import lru_cache
from hashlib import file_digest
from pathlib import Path

MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
DIRECTORY = Path(".cache/rerank")
FILES = {
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
    "onnx/model_qint8_arm64.onnx": "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
}
POOL = 10
TOKENS = 256
THREADS = 4


def verified(path, expected):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == expected


@lru_cache(maxsize=1)
def load(directory):
    for asset, checksum in FILES.items():
        if not verified(directory / Path(asset).name, checksum):
            raise ValueError("Unexpected model digest")
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=TOKENS, strategy="longest_first")
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(directory / "model_qint8_arm64.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


def logits(question, passages):
    tokenizer, session = load(DIRECTORY)
    import numpy as np

    encodings = tokenizer.encode_batch([(question, passage) for passage in passages])
    inputs = {
        "input_ids": np.asarray([e.ids for e in encodings], dtype=np.int64),
        "attention_mask": np.asarray([e.attention_mask for e in encodings], dtype=np.int64),
        "token_type_ids": np.asarray([e.type_ids for e in encodings], dtype=np.int64),
    }
    scores = session.run(None, {i.name: inputs[i.name] for i in session.get_inputs()})[0]
    return scores.reshape(-1).tolist()


def reorder(question, hits, trace):
    if not hits:
        return []
    texts = [f"{h.filename}\n{h.section}\n{h.text}" for h in hits]
    trace.counts["pairs"] = len(hits)
    try:
        scores = logits(question, texts)
    except Exception as exc:  # noqa: BLE001 - isolate third-party tokenizer and native runtime
        # Optional native providers expose several unrelated exception classes.
        trace.degraded = (
            "model_unavailable" if isinstance(exc, (OSError, ImportError)) else "reranker_error"
        )
        return hits
    if len(scores) != len(hits) or not all(math.isfinite(s) for s in scores):
        trace.degraded = "invalid_scores"
        return hits
    scored = [h.model_copy(update={"score": s}) for h, s in zip(hits, scores, strict=True)]
    return sorted(scored, key=lambda h: (-h.score, h.tie()))
