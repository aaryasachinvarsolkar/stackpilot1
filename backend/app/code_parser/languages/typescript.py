from dataclasses import replace
from typing import List, Optional, Tuple

from tree_sitter import Node

from app.code_parser.evidence import Evidence, position, qualify
from app.code_parser.identity import MODULE_NAME
from app.code_parser.models import CodeSymbol, ImportReference, SymbolKind


def _has_token(node, token):
    return any(child.type == token for child in node.children)


def extract_typescript_symbols_and_imports(
    root_node: Node,
    source_bytes: bytes,
    evidence: Optional[Evidence] = None,
) -> Tuple[List[CodeSymbol], List[ImportReference]]:
    symbols: List[CodeSymbol] = []
    imports: List[ImportReference] = []
    ev = evidence or Evidence(source_bytes)
    text = ev.text
    exports: dict[str, list[str]] = {}

    def read_import(node, scope):
        module = text(node.child_by_field_name("source")).strip("'\"")
        type_only = _has_token(node, "type")
        names, specs = [], []
        namespace = None
        clause = next((n for n in node.named_children if n.type == "import_clause"), None)
        for part in clause.named_children if clause else ():
            if part.type == "identifier":
                names.append(text(part))
                specs.append(ev.imported(scope, part, "default", text(part), type_only))
            elif part.type == "namespace_import":
                ident = next((n for n in part.named_children if n.type == "identifier"), None)
                if ident:
                    namespace = text(ident)
                    specs.append(ev.imported(scope, ident, "*", namespace, type_only))
            elif part.type == "named_imports":
                for spec in part.named_children:
                    name = spec.child_by_field_name("name")
                    if name:
                        local = spec.child_by_field_name("alias") or name
                        names.append(text(name))
                        specs.append(ev.imported(scope, local, text(name), text(local),
                                                 type_only or _has_token(spec, "type")))
        imports.append(ImportReference(
            module, names, namespace is not None, namespace, position(node)[0],
            scope_key=scope, type_only=type_only, bindings=specs, column=position(node)[1],
        ))

    def bind_pattern(node, scope, kind):
        if not node:
            return
        if node.type in ("identifier", "shorthand_property_identifier_pattern"):
            ev.bind(scope, node, kind)
        elif node.type in ("required_parameter", "optional_parameter", "assignment_pattern", "pair_pattern"):
            target = {"assignment_pattern": "left", "pair_pattern": "value"}.get(node.type, "pattern")
            bind_pattern(node.child_by_field_name(target), scope, kind)
        elif node.type in ("object_pattern", "array_pattern", "rest_pattern"):
            for child in node.named_children:
                bind_pattern(child, scope, kind)

    def visit(node, scope=MODULE_NAME, this_known=False):
        kind = node.type
        if kind == "import_statement":
            read_import(node, scope)
            return
        if kind == "export_statement":
            if node.child_by_field_name("source") or _has_token(node, "type"):
                return  # no re-export chasing
            default = _has_token(node, "default")
            for part in node.named_children:
                if part.type == "export_clause":
                    for spec in part.named_children:
                        name = spec.child_by_field_name("name")
                        if name and not _has_token(spec, "type"):
                            exports.setdefault(text(name), []).append(text(spec.child_by_field_name("alias") or name))
                elif default and part.type == "identifier":
                    exports.setdefault(text(part), []).append("default")
                else:
                    visit(part, scope, this_known)
            return
        if kind in ("arrow_function", "function_expression", "generator_function", "class",
                    "class_static_block"):
            return  # no established executable owner
        if kind in ("function_signature", "method_signature", "abstract_method_signature"):
            ev.bind(scope, node.child_by_field_name("name"), "overload")
            return
        if kind == "call_expression":
            target = ev.target(node.child_by_field_name("function"))
            uncertain = target in ("require", "import") or (
                bool(target) and target.startswith("this.") and not this_known
            )
            ev.call(node, scope, scope, dynamic=uncertain)
        if kind == "catch_clause":
            bind_pattern(node.child_by_field_name("parameter"), scope, "local")
        if kind in ("assignment_expression", "augmented_assignment_expression", "for_in_statement"):
            bind_pattern(node.child_by_field_name("left"), scope, "local")

        variable = kind == "variable_declarator"
        field = kind in ("public_field_definition", "field_definition")
        method = kind == "method_definition" or field
        class_decl = kind in ("class_declaration", "abstract_class_declaration")
        type_decl = kind in ("interface_declaration", "type_alias_declaration")
        if variable or method or class_decl or type_decl or kind in ("function_declaration", "generator_function_declaration"):
            ident = node.child_by_field_name("name") or node.child_by_field_name("property")
            definition = node.child_by_field_name("value") if variable or field else node
            if field and (not definition or definition.type != "arrow_function"):
                return
            if variable and (not definition or definition.type not in ("arrow_function", "function_expression")
                             or not ident or ident.type != "identifier"):
                bind_pattern(ident, scope, "local")
                if definition:
                    visit(definition, scope, this_known)
                return
            if not ident or ident.type not in ("identifier", "type_identifier", "property_identifier"):
                return
            if method and node.parent.type == "object":
                # Only a directly named object supplies a stable method owner.
                container = node.parent.parent
                binding = container.child_by_field_name("name")
                if container.type != "variable_declarator" or not binding or binding.type != "identifier":
                    return
                scope = qualify(scope, text(binding))
            name = text(ident)
            owner = qualify(scope, name)
            declaration = node.parent if variable else node
            if declaration.parent.type == "export_statement" and scope == MODULE_NAME:
                exports.setdefault(name, []).append("default" if _has_token(declaration.parent, "default") else name)
            body = definition.child_by_field_name("body")
            if class_decl:
                symbol_kind = SymbolKind.CLASS
                signature = f"class {name}"
                for heritage in node.named_children:
                    if heritage.type == "class_heritage":
                        for base in heritage.named_children:
                            if base.type == "extends_clause":
                                ev.base(owner, base.child_by_field_name("value"))
                            elif base.type != "implements_clause":
                                ev.base(owner, base)
            elif type_decl:
                symbol_kind = SymbolKind.INTERFACE if kind == "interface_declaration" else SymbolKind.TYPE_DEF
                signature = ("interface " if symbol_kind == SymbolKind.INTERFACE else "type ") + name
            else:
                symbol_kind = SymbolKind.METHOD if method else SymbolKind.FUNCTION
                params = definition.child_by_field_name("parameters")
                single = definition.child_by_field_name("parameter")
                result = text(definition.child_by_field_name("return_type"))
                signature = (name if method else f"function {name}") + text(params or single) + result
                if variable:
                    signature = f"const {name} = {text(params or single)}{result} => ..."
                    ev.bind(owner, definition.child_by_field_name("name"), "function_name")
                bind_pattern(single, owner, "parameter")
                for param in params.named_children if params else ():
                    bind_pattern(param, owner, "parameter")
                    default = param.child_by_field_name("value") or param.child_by_field_name("right")
                    if default:
                        visit(default, owner, method)
            ev.bind(scope, ident, symbol_kind.value)
            block = declaration.parent
            if block.type == "statement_block" and block.parent.type not in (
                "function_declaration", "function_expression", "method_definition", "arrow_function",
            ):
                ev.bind(scope, ident, "uncertain_block")
            symbols.append(CodeSymbol(
                name, symbol_kind, position(declaration)[0], declaration.end_point[0] + 1,
                parent_symbol=None if scope == MODULE_NAME else scope.rsplit(".", 1)[-1],
                signature=signature, qualified_name=owner, declaration_column=position(ident)[1], scope_key=scope,
                is_static=method and _has_token(node, "static"),
            ))
            if body and not type_decl:
                visit(body, owner, method or (definition.type == "arrow_function" and this_known))
            return
        for child in node.named_children:
            visit(child, scope, this_known)

    visit(root_node)
    for i, symbol in enumerate(symbols):
        if symbol.scope_key == MODULE_NAME and symbol.name in exports:
            names = tuple(dict.fromkeys(exports[symbol.name]))
            symbols[i] = replace(symbol, exported=True, default_export="default" in names, export_names=names)
    return symbols, imports
