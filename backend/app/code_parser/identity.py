"""Logical identity v1. Callers supply canonical language, kind and lexical name."""

import hashlib
import json
from pathlib import PurePosixPath, PureWindowsPath

IDENTITY_VERSION = 1
MODULE_NAME = "<module>"


def stable_symbol_id(
    project_id: str, language: str, path: str, kind: str, qualified_name: str
) -> str:
    """Hash a project-local definition, independent of chunks, ranges and signatures.

    Paths are case-sensitive, relative to the workspace. Ambiguous definitions
    deliberately collide so a resolver must abstain rather than assign ordinals.
    """
    if not all(value.strip() for value in (project_id, language, kind, qualified_name)):
        raise ValueError("Symbol identity fields must be nonempty")
    relative = PurePosixPath(path.replace("\\", "/"))
    if (
        not relative.parts
        or relative.is_absolute()
        or PureWindowsPath(path).drive
        or ".." in relative.parts
        or "\x00" in path
    ):
        raise ValueError("Expected a project-relative file path")
    key = [IDENTITY_VERSION, project_id, language, relative.as_posix(), kind, qualified_name]
    encoded = json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
