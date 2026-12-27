"""Offline Jina code embeddings from pinned, explicitly provisioned artifacts."""
import asyncio
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path
from threading import Lock

from ..contracts import EmbeddingIdentity, Vector, validate_text
from ..vectors import normalize

REVISION = "516f4baf13dec4ddddda8631e019b5737c8bc250"
MODEL = "onnx/model_quantized.onnx"
TOKENIZER = "tokenizer.json"
MODEL_SHA256 = "ed45870251c9f0cf656e78aab0d37a23489066df8a222bb1c8caf8a45f2cb16d"
TOKENIZER_SHA256 = "b01c78a902aa4facb2f47f95449f48e2f7bbfea5d2472ee2f6ce92323c6f86e5"


class LocalEmbeddingProvider:
    is_external = False

    def __init__(self, model_dir: Path, *, max_tokens=512, batch_size=4, threads=3):
        if type(max_tokens) is not int or not 3 <= max_tokens <= 512:
            raise ValueError("Expected 3–512 tokens including special tokens")
        if type(batch_size) is not int or not 1 <= batch_size <= 4:
            raise ValueError("Expected a batch size of 1–4")
        if type(threads) is not int or not 2 <= threads <= 4:
            raise ValueError("Expected 2–4 CPU threads")
        self._root = Path(model_dir)
        if not self._root.is_absolute() or self._root.as_posix().startswith("//"):
            raise ValueError("Provide an absolute local model directory")
        self._batch_size = batch_size
        self._threads = threads
        self._lock = Lock()
        self._runtime = None
        self.identity = EmbeddingIdentity(
            "jinaai/jina-embeddings-v2-base-code", REVISION, MODEL_SHA256, 768,
            max_tokens, f"redacted-v1:plain:right:{TOKENIZER_SHA256}", "masked-mean",
        )

    def _read(self, name: str, digest: str) -> bytes:
        data = (self._root / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Artifact checksum mismatch: {name}")
        return data

    def _initialize(self):
        # Use verified bytes directly. No Hub lookup, Python model code or external weights.
        tokenizer_data = self._read(TOKENIZER, TOKENIZER_SHA256)
        model_data = self._read(MODEL, MODEL_SHA256)
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_buffer(tokenizer_data)
        tokenizer.enable_truncation(max_length=self.identity.max_tokens, direction="right")
        options = ort.SessionOptions()
        options.intra_op_num_threads = self._threads
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(model_data, options, providers=["CPUExecutionProvider"])
        inputs = {x.name: x.type for x in session.get_inputs()}
        output, = session.get_outputs()
        if (inputs != {"input_ids": "tensor(int64)", "attention_mask": "tensor(int64)"}
                or output.name != "last_hidden_state" or output.type != "tensor(float)"
                or len(output.shape) != 3 or output.shape[-1] != self.identity.dimensions):
            raise ValueError("Unexpected Jina ONNX signature")
        return tokenizer, session

    def _embed_batch(self, texts: Sequence[str]) -> list[Vector]:
        # Also serialize initialization and inference across concurrent callers.
        with self._lock:
            if self._runtime is None:
                self._runtime = self._initialize()
            tokenizer, session = self._runtime
            import numpy as np

            encoded = [tokenizer.encode(validate_text(text)).ids for text in texts]
            ids = np.full((len(texts), max(map(len, encoded))), tokenizer.token_to_id("<pad>"), dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, tokens in enumerate(encoded):
                ids[i, :len(tokens)] = tokens
                mask[i, :len(tokens)] = 1
            hidden, = session.run(["last_hidden_state"], {"input_ids": ids, "attention_mask": mask})
            if hidden.shape != (*ids.shape, self.identity.dimensions):
                raise ValueError("Unexpected Jina output shape")
            pooled = np.einsum("bsh,bs->bh", hidden, mask.astype(np.float32))
            pooled /= mask.sum(axis=1, keepdims=True)
            return [normalize(row.tolist()) for row in pooled]

    async def embed_query(self, query: str) -> Vector:
        return (await self.embed_documents([query]))[0]

    async def embed_documents(self, documents: Sequence[str]) -> list[Vector]:
        if isinstance(documents, (str, bytes)):
            raise ValueError("Expected a sequence of documents")
        result = []
        for start in range(0, len(documents), self._batch_size):
            batch = tuple(documents[start:start + self._batch_size])
            result.extend(await asyncio.to_thread(self._embed_batch, batch))
        return result
