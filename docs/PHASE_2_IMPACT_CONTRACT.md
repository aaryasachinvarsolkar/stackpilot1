# Phase 2 impact contract

## Read-only static analysis

Use `GET /api/projects/{project_id}/impact` with a stable ID from the project's symbol graph. No model, provider consent or project execution is required for this endpoint.

| Query | Meaning |
| --- | --- |
| symbol_id | Required logical symbol ID, at most 64 characters |
| max_depth | Reverse hops, default 3, range 1–8 |
| max_nodes | Impacted symbols excluding the target and outgoing list, default 100, range 1–500 |
| kind | Repeat for a subset of calls, imports, inherits. Defaults to all three in both directions |
| index_generation | Optional positive generation for an existing selection |

A project-scoped breadth-first search follows incoming edges a layer at a time. Direct dependents are one hop away. Indirect dependents are two or more hops away. First discovery keeps a deterministic shortest path, with ties ordered by stable source ID, target ID, relationship and source position. Every dependent appears once. Paths and evidence retain the stored directions from caller to callee, importer to dependency or subclass to base. A named import may introduce an additional module dependent. Use kind=calls for callers alone.

Outgoing dependencies are one hop from the target and are listed separately. A cycle member can appear in both directions when it also depends on the target. Self-recursion can appear in outgoing. The target never appears in direct or indirect. Static reachability indicates a possible effect and says nothing about runtime failure or severity.

### Captured example

This request used a disposable indexed project. Substitute IDs from your own project.

```http
GET /api/projects/953d3fc2-7e1a-4a0c-8cf5-0b8cd04eb7e6/impact?symbol_id=ea31bfe68a3f12561e4c5625fc813f4ebfd1b40113afd82e176bdc97c00dff27&kind=calls
```

Selected response fields with abbreviated IDs and direct callers shown by name follow.

```json
{
  "target": {"symbol_id":"ea31bfe6…","qualified_name":"process_payment","path":"payments.py","kind":"function","signature":"def process_payment(amount)","start_line":2,"end_line":5},
  "direct": [
    {"qualified_name":"checkout","path":"checkout.py","distance":1},
    {"qualified_name":"refund","path":"refunds.py","distance":1}
  ],
  "indirect": [{
    "qualified_name":"place_order","path":"orders.py","distance":2,
    "classification":"indirect","kinds":["calls"],
    "path_ids":["3f72de39…","bdde0948…","ea31bfe6…"],
    "evidence":[
      {"source":"3f72de39…","target":"bdde0948…","kind":"calls","path":"orders.py","line":2,"column":27,"rule":"explicit_import"},
      {"source":"bdde0948…","target":"ea31bfe6…","kind":"calls","path":"checkout.py","line":2,"column":24,"rule":"explicit_import"}
    ]
  }],
  "outgoing":[{"qualified_name":"normalize","distance":1}],
  "generation":1,"freshness":"fresh","truncated":false,"limit_reasons":[],
  "unresolved_count":1,"examined_sites":4
}
```

### Response and coverage

- Every symbol includes symbol_id, qualified_name, kind, path, safe nullable signature, start_line and end_line. No source bodies are returned.
- Each relationship entry adds classification, distance, path_ids, kinds and evidence. Each evidence site includes source, target, path, line, column, kind, binding_slot, language, rule, resolver_version and optional import_line. Coordinates use one-based lines and UTF-8 byte columns. A dependent carries one witness per path hop. Outgoing entries group the retained sites by destination.
- affected_files maps dependent file paths to their impacted IDs. A file used only by the target is excluded.
- generation and freshness identify the validated publication. The service checks the live manifest before and after loading. A concurrent generation change fails closed.
- kinds, max_depth, max_nodes, max_sites, max_outgoing and examined_sites describe the search. Up to 100 outgoing sites count against the shared 2,000-site budget. Serialized evidence including repeated path steps is also capped at 2,000. Bounded queries allow one lookahead row to detect omissions. Traversal stops if a complete witness would exceed budget.
- truncated and limit_reasons report omitted work under max_depth, max_nodes, max_sites or max_outgoing. An untruncated result still covers only resolved dependencies within the selected kinds. unresolved_count and reason_counts are project-wide. limitations summarizes static coverage. Dynamic calls, unresolved externals and unsupported dispatch do not create edges.

Unknown or foreign targets in a fresh project return HTTP 404 with symbol_not_found. A nonfresh index returns HTTP 409 with index_not_fresh. A mismatched generation returns HTTP 409 with generation_mismatch. Refresh the index if needed and select again. Invalid limits or kinds return HTTP 422.

## Guided changes

Both POST /api/projects/{project_id}/changes/analyze and POST /api/projects/{project_id}/changes/propose accept optional target_symbol_id and index_generation. The example below is an analysis body. For a proposal also provide the approved steps and optional notes as usual.

```json
{
  "request":"Update payment processing",
  "target_symbol_id":"ea31bfe68a3f12561e4c5625fc813f4ebfd1b40113afd82e176bdc97c00dff27",
  "index_generation":1
}
```

Omit both fields for the original file workflow. A generation alone returns 422. The real Impact tab can load up to 500 symbol nodes and select a function, method or class without a connected provider. The displayed generation is a snapshot. Reload after edits. A selection passes both fields into guided requests. The server never chooses a symbol from the request text.

After consent checks, the server uses the unfiltered static analysis and M7's validated candidate set. It selects only the requested indexed symbol. A missing permitted chunk or disk fallback returns 409 target_context_unavailable. A changed target hash also blocks use. A bounded sample includes up to four direct and four outgoing neighbors, preferring named symbols, with safe signatures where available and reference provenance. Neighbor bodies are not automatically attached. The selected body uses whole-file redaction before slicing and at most 3,000 characters. Oversized excerpts report complete=false. Create context stays within 4,000 characters. For edits to another file, up to 5,000 characters are reserved for the approved edit source within the 9,000-character window. Target-file edits use the selected excerpt. Existing secret restrictions, proposal approval, conflict checks and apply/revert rules remain in force.

Targeted responses add static_impact (the full bounded result), target_context (excerpt_id, path, start_line, end_line, complete and file_sha256) and assessment_source set to model. The existing summary, affected_files, risk, reasons, suggested steps and edits remain model-generated. They cannot replace static_impact or authorize additional writes. The server rechecks generation and target source before model use. No provider call is made by static traversal itself.
