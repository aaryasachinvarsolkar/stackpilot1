"""Parser-independent extension registry shared with the indexing coordinator."""
from pathlib import Path

EXTENSION_TO_LANG = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".go": "go",
}


def detect_language(path_or_ext: str):
    return EXTENSION_TO_LANG.get(Path(path_or_ext).suffix.lower())
