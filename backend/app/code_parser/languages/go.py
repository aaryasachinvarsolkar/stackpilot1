from typing import List, Optional, Tuple

from tree_sitter import Node

from app.code_parser.evidence import Evidence, position, qualify
from app.code_parser.identity import MODULE_NAME
from app.code_parser.models import CodeSymbol, ImportReference, SymbolKind


def extract_go_symbols_and_imports(
    root_node: Node,
    source_bytes: bytes,
    evidence: Optional[Evidence] = None,
) -> Tuple[List[CodeSymbol], List[ImportReference]]:
    symbols: List[CodeSymbol] = []
    imports: List[ImportReference] = []
    ev = evidence or Evidence(source_bytes)
    text = ev.text

    def bind_names(decl, scope, kind):
        for ident in decl.children_by_field_name("name"):
            if text(ident) != "_":
                ev.bind(scope, ident, kind)

    def receiver_info(receiver):
        if not receiver:
            return None, None, False
        for param in receiver.named_children:
            typ = param.child_by_field_name("type")
            if not typ:
                continue
            pointer = typ.type == "pointer_type"
            if pointer:
                typ = next((n for n in typ.named_children if n.type != "comment"), None)
            if typ and typ.type == "generic_type":
                typ = typ.child_by_field_name("type")
            if typ and typ.type == "type_identifier":
                return param.child_by_field_name("name"), text(typ), pointer
        return None, None, False

    def visit(node, scope=MODULE_NAME):
        kind = node.type
        if kind == "func_literal":
            return
        if kind == "package_clause":
            ev.module_name = next((text(c) for c in node.named_children if c.type == "package_identifier"), None)
            return
        if kind == "import_spec":
            path = node.child_by_field_name("path")
            alias_node = node.child_by_field_name("name")
            module = text(path).strip('"`')
            alias = text(alias_node) or None
            local = alias or module.rsplit("/", 1)[-1]
            specs = []
            if path and local not in (".", "_"):
                specs.append(ev.imported(scope, alias_node or path, module, local))
            imports.append(ImportReference(
                module, alias=alias, line_number=position(node)[0], scope_key=scope,
                is_wildcard=alias == ".", bindings=specs, column=position(node)[1],
            ))
            return
        if kind == "type_spec":
            ident = node.child_by_field_name("name")
            typ = node.child_by_field_name("type")
            name = text(ident) or "<anonymous>"
            symbol_kind = {"struct_type": SymbolKind.STRUCT, "interface_type": SymbolKind.INTERFACE}.get(
                typ.type if typ else "", SymbolKind.TYPE_DEF
            )
            ev.bind(scope, ident, symbol_kind.value)
            symbols.append(CodeSymbol(
                name, symbol_kind, position(node)[0], node.end_point[0] + 1,
                signature=f"type {name} {symbol_kind.value}", qualified_name=qualify(scope, name),
                declaration_column=position(ident or node)[1], scope_key=scope,
                exported=scope == MODULE_NAME and name[0].isupper(),
            ))
            return
        if kind in ("function_declaration", "method_declaration"):
            ident = node.child_by_field_name("name")
            name = text(ident) or "<anonymous>"
            receiver = node.child_by_field_name("receiver")
            variable, receiver_type, pointer = receiver_info(receiver)
            method = kind == "method_declaration"
            if method and not receiver_type:
                return
            owner = receiver_type or scope
            qualified = qualify(owner, name)
            params = node.child_by_field_name("parameters")
            result = node.child_by_field_name("result")
            signature = "func " + (text(receiver) + " " if receiver else "") + name + text(params)
            if result:
                signature += " " + text(result)
            symbol_kind = SymbolKind.METHOD if method else SymbolKind.FUNCTION
            ev.bind(owner, ident, symbol_kind.value)
            if variable and text(variable) != "_":
                ev.bind(qualified, variable, "receiver")
            for group in (params, result):
                if group and group.type == "parameter_list":
                    for param in group.named_children:
                        bind_names(param, qualified, "parameter" if group == params else "result")
            symbols.append(CodeSymbol(
                name, symbol_kind, position(node)[0], node.end_point[0] + 1,
                parent_symbol=receiver_type, signature=signature, qualified_name=qualified,
                declaration_column=position(ident or node)[1], scope_key=owner,
                receiver_name=text(variable) or None, receiver_type=receiver_type,
                receiver_pointer=pointer, exported=name[0].isupper(),
            ))
            body = node.child_by_field_name("body")
            if body:
                visit(body, qualified)
            return
        if kind == "call_expression":
            ev.call(node, scope, scope)
        elif kind in ("var_spec", "const_spec"):
            bind_names(node, scope, "local")
        elif kind in ("short_var_declaration", "range_clause") and any(c.type == ":=" for c in node.children):
            left = node.child_by_field_name("left")
            for ident in left.named_children if left else ():
                if ident.type == "identifier" and text(ident) != "_":
                    ev.bind(scope, ident, "local")
        for child in node.named_children:
            visit(child, scope)

    visit(root_node)
    return symbols, imports
