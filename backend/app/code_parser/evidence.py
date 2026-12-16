"""Per-parse evidence collector. No name resolution or workspace access."""

from tree_sitter import Node

from .identity import MODULE_NAME
from .models import BaseReference, CallReference, ImportBinding, ScopeBinding


def position(node: Node) -> tuple[int, int]:
    row, column = node.start_point
    return row + 1, column + 1


def qualify(scope: str, name: str) -> str:
    return name if scope == MODULE_NAME else f"{scope}.{name}"


class Evidence:
    def __init__(self, source: bytes):
        self.source = source
        self.constructor_calls: list[dict] = []
        self.calls: list[CallReference] = []
        self.bases: list[BaseReference] = []
        self.bindings: list[ScopeBinding] = []
        self.module_name: str | None = None

    def text(self, node: Node | None) -> str:
        if node is None:
            return ""
        return self.source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    def bind(self, scope: str, node: Node | None, kind: str, name: str | None = None):
        if node and (name or self.text(node)):
            self.bindings.append(ScopeBinding(scope, name or self.text(node), kind, *position(node)))

    def imported(self, scope, node, original, local, type_only=False):
        if not type_only and local:
            self.bind(scope, node, "import", local)
        return ImportBinding(original, local, type_only, *position(node))

    def target(self, node: Node | None) -> str | None:
        """Only keep identifier paths. Never copy a computed expression's arguments."""
        if not node:
            return None
        if node.type in ("identifier", "type_identifier", "this", "super"):
            return self.text(node)
        fields = {
            "attribute": ("object", "attribute"),
            "member_expression": ("object", "property"),
            "selector_expression": ("operand", "field"),
        }.get(node.type)
        if fields:
            prefix = self.target(node.child_by_field_name(fields[0]))
            name = node.child_by_field_name(fields[1])
            if prefix and name and name.type in ("identifier", "property_identifier", "field_identifier"):
                return f"{prefix}.{self.text(name)}"
        return None

    def call(self, node, caller, scope, *, dynamic=False):
        target = self.target(node.child_by_field_name("function"))
        receiver, _, name = (target or "<dynamic>").rpartition(".")
        form = "dynamic" if dynamic or not target else "member" if receiver else "direct"
        self.calls.append(CallReference(caller, name, receiver or None, scope, *position(node), form))

    def base(self, owner, node):
        target = self.target(node)
        if target:
            receiver, _, name = target.rpartition(".")
            self.bases.append(BaseReference(owner, name, receiver or None, *position(node)))
