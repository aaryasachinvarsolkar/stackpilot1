"""Select one verified excerpt and bounded, signature-only neighbor context."""
import asyncio
import json
from dataclasses import dataclass
from itertools import zip_longest

from fastapi import HTTPException

from app.api.impact_schemas import ImpactResult
from app.services import grounding
from app.services.impact import impact_for_project, require_fresh
from app.services.retrieval_contracts import RankedCandidate


class _SelectTarget:
    def __init__(self, impact):
        self.impact = impact
        self.signatures = {}

    def rank(self, question, candidates):
        nearby = self.impact.direct + self.impact.outgoing
        neighbors = {item.symbol_id: item.signature for item in nearby}
        permitted = {c.path for c in candidates}
        for item in nearby:
            if item.kind == "module" and item.path in permitted:
                self.signatures[item.symbol_id] = None
        matches = []
        for candidate in candidates:
            if candidate.origin != "indexed" or candidate.generation != self.impact.generation:
                continue
            if candidate.symbol_id in neighbors:
                # A redaction elsewhere in the file can suppress an otherwise safe signature.
                safe = neighbors[candidate.symbol_id]
                self.signatures[candidate.symbol_id] = candidate.signature or (
                    safe if safe and safe in candidate.text.split("\n", 1)[0] else None
                )
            if candidate.symbol_id == self.impact.target.symbol_id:
                matches.append(RankedCandidate(candidate, 1.0, "explicit"))
        return matches


@dataclass
class Selected:
    impact: ImpactResult
    result: object
    signatures: dict

    @property
    def excerpt(self):
        return self.result.excerpts[0]

    def response(self):
        e = self.excerpt
        return dict(static_impact=self.impact.model_dump(), assessment_source="model",
                    target_context=dict(excerpt_id=e.id, path=e.path, start_line=e.start_line,
                                        end_line=e.end_line, complete=e.complete, file_sha256=e.file_sha256))

    def metadata(self, budget):
        e = self.excerpt
        lines = [f"Target {e.id} {e.path}:{e.start_line}-{e.end_line} complete={e.complete}"]
        if len(lines[0]) > budget:
            lines = [f"Target {e.id} complete={e.complete}"]
        # Alternate directions so callers cannot crowd out every callee.
        incoming = [x for x in self.impact.direct if x.symbol_id in self.signatures]
        outgoing = [x for x in self.impact.outgoing if x.symbol_id in self.signatures]
        incoming.sort(key=lambda x: x.kind == "module")
        outgoing.sort(key=lambda x: x.kind == "module")
        for pair in zip_longest(incoming[:4], outgoing[:4]):
            for item in pair:
                if item is None:
                    continue
                site = item.evidence[0]
                row = json.dumps([item.classification, site.kind, item.path, item.qualified_name,
                                  self.signatures[item.symbol_id], site.path, site.line, site.column, site.rule])
                if len(row) + len("\n".join(lines)) + 1 <= budget:
                    lines.append(row)
        return "\n".join(lines) if len(lines[0]) <= budget else ""

    async def validate(self, context):
        db, project = context
        await require_fresh(db, project, self.impact.generation)
        e = self.excerpt
        item = await asyncio.to_thread(grounding.load_permitted_file, project.root_path, e.path)
        if not item or item.sha256 != e.file_sha256:
            raise HTTPException(409, detail={"code": "target_source_changed"})


async def select_target(context, symbol_id, generation, request):
    if symbol_id is None:
        if generation is not None:
            raise HTTPException(422, detail={"code": "target_required"})
        return None
    db, project = context
    impact = await impact_for_project(db, project, symbol_id, generation=generation)
    ranker = _SelectTarget(impact)
    result = await grounding.retrieve_for_project(
        db, project, "target_symbol " + request, max_excerpts=1, max_chars=3000, ranker=ranker,
    )
    if not result.excerpts or result.excerpts[0].symbol_id != symbol_id or result.excerpts[0].generation != impact.generation:
        raise HTTPException(409, detail={"code": "target_context_unavailable",
                                         "message": "Refresh the index and select a readable named symbol."})
    return Selected(impact, result, ranker.signatures)
