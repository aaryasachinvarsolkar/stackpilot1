from dataclasses import dataclass, field
from enum import Enum
from typing import List, Literal, Optional

from .identity import MODULE_NAME

# Shared by the coordinator and independently imported by spawned workers.
PARSER_VERSION = 6


class SymbolKind(str, Enum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    INTERFACE = "interface"
    TYPE_DEF = "type_def"
    STRUCT = "struct"


@dataclass(frozen=True)
class CodeSymbol:
    name: str
    kind: SymbolKind
    start_line: int  # 1-based, inclusive
    end_line: int  # 1-based, inclusive
    parent_symbol: Optional[str] = None
    signature: Optional[str] = None
    docstring: Optional[str] = None
    qualified_name: str = ""
    declaration_column: int = 1
    scope_key: str = MODULE_NAME  # enclosing declaration scope
    exported: bool = False
    default_export: bool = False
    receiver_name: Optional[str] = None
    receiver_type: Optional[str] = None
    receiver_pointer: bool = False
    export_names: tuple[str, ...] = ()
    is_static: bool = False


@dataclass(frozen=True)
class ImportBinding:
    imported_name: str
    bound_name: str
    type_only: bool = False
    line_number: int = 1
    column: int = 1


@dataclass(frozen=True)
class CallReference:
    """Syntactic call site. Positions start at one and columns count UTF-8 bytes."""

    caller: str
    callee_name: str
    receiver: Optional[str]
    qualified_scope: str
    line_number: int
    column: int
    form: Literal["direct", "member", "dynamic"] = "direct"


@dataclass(frozen=True)
class BaseReference:
    owner: str
    base_name: str
    receiver: Optional[str]
    line_number: int
    column: int


@dataclass(frozen=True)
class ScopeBinding:
    scope_key: str
    name: str
    kind: str
    line_number: int
    column: int


@dataclass(frozen=True)
class ImportReference:
    module: str
    names: List[str] = field(default_factory=list)
    is_wildcard: bool = False
    alias: Optional[str] = None
    line_number: int = 1  # 1-based
    scope_key: str = MODULE_NAME
    relative_level: int = 0
    type_only: bool = False
    bindings: List[ImportBinding] = field(default_factory=list)
    is_from: bool = False
    column: int = 1
    is_reexport: bool = False
    is_commonjs: bool = False


@dataclass(frozen=True)
class ParsedFile:
    language: str
    symbols: List[CodeSymbol] = field(default_factory=list)
    imports: List[ImportReference] = field(default_factory=list)
    syntax_valid: bool = True
    error: Optional[str] = None
    error_line: Optional[int] = None
    error_column: Optional[int] = None
    calls: List[CallReference] = field(default_factory=list)
    bases: List[BaseReference] = field(default_factory=list)
    bindings: List[ScopeBinding] = field(default_factory=list)
    module_name: Optional[str] = None
    constructor_calls: List[dict] = field(default_factory=list)
    architecture: List[dict] = field(default_factory=list)
