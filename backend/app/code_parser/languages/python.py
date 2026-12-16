from typing import List, Optional, Tuple
from tree_sitter import Node
from app.code_parser.evidence import Evidence, position, qualify
from app.code_parser.identity import MODULE_NAME
from app.code_parser.models import CodeSymbol, ImportReference, SymbolKind


def _get_node_text(node: Optional[Node], source_bytes: bytes) -> str:
    if not node:
        return ""
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _extract_docstring(body_node: Optional[Node], source_bytes: bytes) -> Optional[str]:
    if not body_node:
        return None
    for child in body_node.children:
        if child.type == "expression_statement":
            for sub in child.children:
                if sub.type == "string":
                    raw = _get_node_text(sub, source_bytes).strip()
                    # Strip leading/trailing quotes (''' or """ or ' or ")
                    if (raw.startswith('"""') and raw.endswith('"""')) or (raw.startswith("'''") and raw.endswith("'''")):
                        return raw[3:-3].strip()
                    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
                        return raw[1:-1].strip()
                    return raw
        elif child.type not in ("comment", "\n"):
            break
    return None


def extract_python_symbols_and_imports(
    root_node: Node,
    source_bytes: bytes,
    evidence: Optional[Evidence] = None,
) -> Tuple[List[CodeSymbol], List[ImportReference]]:
    symbols: List[CodeSymbol] = []
    imports: List[ImportReference] = []
    ev = evidence or Evidence(source_bytes)
    text = ev.text

    def bind_pattern(pattern, scope, kind):
        if not pattern:
            return
        if pattern.type == "identifier":
            ev.bind(scope, pattern, kind)
        elif pattern.type in ("default_parameter", "typed_default_parameter"):
            bind_pattern(pattern.child_by_field_name("name"), scope, kind)
        elif pattern.type in ("typed_parameter", "list_splat_pattern", "dictionary_splat_pattern",
                              "pattern_list", "tuple_pattern", "list_pattern", "as_pattern_target"):
            for part in pattern.named_children:
                bind_pattern(part, scope, kind)

    def read_import(node, scope):
        line, column = position(node)
        module = text(node.child_by_field_name("module_name"))
        specs = []
        names = []
        for item in node.children_by_field_name("name"):
            original = text(item.child_by_field_name("name") or item)
            alias = item.child_by_field_name("alias")
            if node.type == "import_statement":
                local = text(alias) or original.split(".")[0]
                spec = ev.imported(scope, alias or item, original, local)
                imports.append(ImportReference(original, alias=text(alias) or None, line_number=line,
                                               scope_key=scope, bindings=[spec], column=column))
            else:
                local = text(alias) or original
                names.append(local)
                specs.append(ev.imported(scope, alias or item, original, local))
        if node.type == "import_from_statement":
            wildcard = any(c.type == "wildcard_import" for c in node.named_children)
            imports.append(ImportReference(
                module, names, wildcard, line_number=line, scope_key=scope,
                relative_level=len(module) - len(module.lstrip(".")), bindings=specs, is_from=True,
                column=column,
            ))

    # G4 only. Keep G2 dynamic call evidence intact. Restrict instance
    # dispatch to plain local classes without custom construction or lookup.
    plain_methods = set()
    for cls in root_node.named_children:
        if cls.type != "class_definition" or cls.child_by_field_name("superclasses"):
            continue
        body = cls.child_by_field_name("body")
        if not body or any(n.type not in ("function_definition", "comment", "pass_statement")
                           for n in body.named_children):
            continue
        methods = [n for n in body.named_children if n.type == "function_definition"]
        names = {text(n.child_by_field_name("name")) for n in methods}
        if not names.intersection({"__new__", "__getattribute__", "__getattr__", "__init__"}):
            owner = text(cls.child_by_field_name("name"))
            plain_methods.update(f"{owner}.{name}" for name in names)

    def visit(node, scope=MODULE_NAME, caller=MODULE_NAME, in_class=False):
        kind = node.type
        if kind in ("lambda", "generator_expression", "list_comprehension",
                    "set_comprehension", "dictionary_comprehension"):
            return  # implicit executable scope, no named caller
        if kind in ("import_statement", "import_from_statement"):
            read_import(node, scope)
            return
        if kind in ("class_definition", "function_definition"):
            ident = node.child_by_field_name("name")
            name = text(ident) or "<anonymous>"
            owner = qualify(scope, name)
            body = node.child_by_field_name("body")
            is_class = kind == "class_definition"
            receiver = None
            if is_class:
                symbol_kind = SymbolKind.CLASS
                bases = node.child_by_field_name("superclasses")
                signature = f"class {name}{text(bases)}"
                if bases:
                    for base in bases.named_children:
                        ev.base(owner, base)
            else:
                symbol_kind = SymbolKind.METHOD if in_class else SymbolKind.FUNCTION
                params = node.child_by_field_name("parameters")
                result = node.child_by_field_name("return_type")
                signature = f"def {name}{text(params)}"
                if result:
                    signature += f" -> {text(result)}"
                if params:
                    if in_class and params.named_children:
                        decorators = [text(c) for c in node.parent.named_children if c.type == "decorator"]
                        decorator_names = {
                            value.lstrip("@").split("(", 1)[0].strip()
                            for value in decorators
                        }
                        first = params.named_children[0]
                        if first.type == "typed_parameter":
                            first = first.named_children[0]
                        if first.type == "identifier" and (
                            (text(first) == "self" and not {"classmethod", "staticmethod"} & decorator_names)
                            or (text(first) == "cls" and "classmethod" in decorator_names)
                        ):
                            receiver = text(first)
                    for param in params.named_children:
                        bind_pattern(param, owner, "parameter")
                        default = param.child_by_field_name("value")
                        if default:
                            visit(default, scope, caller, in_class)
            ev.bind(scope, ident, symbol_kind.value)
            symbols.append(CodeSymbol(
                name, symbol_kind, position(node)[0], node.end_point[0] + 1,
                parent_symbol=None if scope == MODULE_NAME else scope.rsplit(".", 1)[-1],
                signature=signature, docstring=_extract_docstring(body, source_bytes),
                receiver_name=receiver,
                qualified_name=owner, declaration_column=position(ident or node)[1], scope_key=scope,
            ))
            if body:
                visit(body, owner, caller if is_class else owner, is_class)
            return
        if kind == "call":
            ev.call(node, caller, scope)
            fn = node.child_by_field_name("function")
            obj = fn.child_by_field_name("object") if fn and fn.type == "attribute" else None
            if obj and obj.type == "call":
                ctor = obj.child_by_field_name("function")
                if ctor and ctor.type == "identifier" and not obj.child_by_field_name("arguments").named_children:
                    target = text(ctor) + "." + text(fn.child_by_field_name("attribute"))
                    if target in plain_methods:
                        line, column = position(node)
                        ev.constructor_calls.append(dict(caller=caller, target=target, line=line, column=column))
        elif kind in ("assignment", "augmented_assignment", "for_statement"):
            bind_pattern(node.child_by_field_name("left"), scope, "local")
        elif kind in ("named_expression", "as_pattern"):
            bind_pattern(node.child_by_field_name("name" if kind == "named_expression" else "alias"),
                         scope, "local")
        for child in node.named_children:
            visit(child, scope, caller, in_class)

    visit(root_node)
    return symbols, imports
