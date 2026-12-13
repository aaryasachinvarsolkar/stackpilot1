from types import SimpleNamespace

from app.services.impact import ReverseImpact


def run(*pairs, **limits):
    edges = [SimpleNamespace(source_id=p[0], target_id=p[1], kind=p[2] if len(p)>2 else "calls",
                             line=1, column=1, binding_slot=0) for p in pairs]
    walk = ReverseImpact("T", **limits)
    walk.add_outgoing(edges)
    while walk.frontier:
        walk.advance(edges)
    return walk


def test_shortest_cycles_and_order():
    pairs = [("T", "T"), ("T", "out"), ("A", "T"), ("B", "T"), ("B", "A"),
             ("C", "B"), ("C", "A"), ("D", "C"), ("A", "D"), ("X", "Y")]
    for order in (pairs, reversed(pairs)):
        walk = run(*order)
        assert list(walk.paths) == ["T", "A", "B", "C", "D"]
        assert list(walk.outgoing) == ["T", "out"]
        assert [len(path) for path in walk.paths.values()] == [0, 1, 1, 2, 3]
        assert [(e.source_id, e.target_id) for e in walk.paths["D"]] == [("D", "C"), ("C", "A"), ("A", "T")]
        assert not walk.reasons


def test_kinds_and_limits():
    pairs = [("A", "T", "inherits"), ("B", "A", "imports"), ("C", "B")]
    assert [e.kind for e in run(*pairs).paths["C"]] == ["calls", "imports", "inherits"]
    assert list(run(*pairs, kinds=["inherits"]).paths) == ["T", "A"]
    assert run(*pairs, max_depth=1).reasons == {"max_depth"}
    assert run(*pairs, max_nodes=1).reasons == {"max_nodes"}
    assert run(*pairs, max_sites=2).reasons == {"max_sites"}
    assert not run(("A", "T"), ("T", "A"), max_depth=1).reasons
    assert run(*[("T", str(i)) for i in range(101)]).reasons == {"max_outgoing"}
