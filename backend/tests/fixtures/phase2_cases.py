"""Inert source strings for two isolated workspaces. Never import or execute them."""

# alpha.entry -> local -> beta.remote -> alpha.entry, plus self recursion.
# Both modules define local. Identical paths in different projects are intentional.
SOURCES = {
    "alpha.py": (
        "from beta import remote\n"
        "def entry():\n    return local()\n"
        "def local():\n    return remote()\n"
    ),
    "beta.py": (
        "from alpha import entry\n"
        "def remote():\n    return entry()\n"
        "def local(n):\n    return local(n - 1) if n else 0\n"
    ),
}


def write_workspace(root):
    root.mkdir(parents=True, exist_ok=True)
    for path, source in SOURCES.items():
        (root / path).write_bytes(source.encode("utf-8"))
    return root
