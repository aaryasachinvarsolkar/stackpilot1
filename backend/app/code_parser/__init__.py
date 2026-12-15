"""Public code-parser models with lazy native parser entry points.

Importing this package does not load Tree-sitter. The indexing coordinator can
therefore start and supervise a parser child before any native grammar is loaded.
"""
from app.code_parser.models import (
    BaseReference,
    CallReference,
    CodeSymbol,
    ImportBinding,
    ScopeBinding,
    ImportReference,
    ParsedFile,
    SymbolKind,
)
from app.code_parser.languages.registry import detect_language


def parse_source(*args, **kwargs):
    from app.code_parser.parser import parse_source as native_parse_source
    return native_parse_source(*args, **kwargs)


def parse_file(*args, **kwargs):
    from app.code_parser.parser import parse_file as native_parse_file
    return native_parse_file(*args, **kwargs)


__all__ = [
    "BaseReference",
    "CallReference",
    "CodeSymbol",
    "ImportBinding",
    "ScopeBinding",
    "ImportReference",
    "ParsedFile",
    "SymbolKind",
    "parse_source",
    "parse_file",
    "detect_language",
]
