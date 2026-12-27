# Optional local code embeddings

From backend in a Windows x64 Python 3.13 virtual environment, run
`python -m pip install --only-binary=:all: -r requirements-rag.lock` and
`python -m pip check`. The lock includes the core runtime. For tests also
install `requirements-dev.lock` in the same environment.

Provision these two files under an absolute local directory outside the repository,
preserving their paths. Use the [pinned Jina AI release](https://huggingface.co/jinaai/jina-embeddings-v2-base-code/tree/516f4baf13dec4ddddda8631e019b5737c8bc250)
(Apache-2.0). The provider verifies SHA-256 before loading.

| File | SHA-256 |
|---|---|
| `onnx/model_quantized.onnx` | `ed45870251c9f0cf656e78aab0d37a23489066df8a222bb1c8caf8a45f2cb16d` |
| `tokenizer.json` | `b01c78a902aa4facb2f47f95449f48e2f7bbfea5d2472ee2f6ce92323c6f86e5` |

Reuse one `LocalEmbeddingProvider(model_dir)` per process. Await `embed_query(text)`
or `embed_documents(texts)` with already validated, redacted text. Both use plain
text, right truncation to 512 tokens including special tokens, masked mean pooling
and L2 normalization. Defaults are four documents per batch and three CPU threads.
There is no network fallback. The provider is independent of indexing and chat.

To include the synthetic model test in PowerShell, set
`$env:STACKPILOT_TEST_JINA_DIR = "$env:LOCALAPPDATA\StackPilot\models\jina-code-v2"`
and run `python -B -m pytest -p no:cacheprovider -q tests/test_embeddings.py`.
Without this variable, the real model test is skipped.
