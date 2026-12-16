"""Local G5 browser verification. Run from backend with python -m tests.preview_architecture."""
import asyncio
import os
from pathlib import Path


async def serve():
    import uvicorn

    os.environ["CORS_ORIGINS"] = "http://127.0.0.1:18326"
    from tests import conftest as c
    from tests.test_architecture import UI, API
    from tests.test_zip_import import make_zip, upload

    root = Path(__file__).resolve().parents[2]
    folders = ["backend/app", "frontend/app", "frontend/lib", "frontend/components", "frontend/hooks",
               "frontend/chat", "frontend/project", "frontend/services", "frontend/editor"]
    files = [(p.relative_to(root).as_posix(), p.read_text(encoding="utf8"))
             for directory in folders for p in sorted((root / directory).rglob("*"))
             if p.suffix in (".py", ".ts", ".tsx", ".js") and ".test." not in p.name]
    weather = [
        ("client.ts", "export function load(){return fetch('/v3/wind')}"),
        ("weather.py", "from flask import Flask\napp=Flask(__name__)\n@app.get('/v3/wind')\ndef wind():return 0"),
        ("unit.go", "package unit\nfunc Scale() int {return 1}"),
    ]
    seeds = [("source-atlas", make_zip(files)), ("weather-station", make_zip(weather)),
             ("coastal-readings", make_zip([("Display.tsx", UI), ("services/tides.py", API)]))]
    if os.environ.get("G6_PREVIEW"):
        from tests.test_architecture_impact import UNSEEN

        seeds = seeds[-1:] + [("library-cards", make_zip(UNSEEN)),
                             ("partial-coast", make_zip([("Display.tsx", UI), ("broken.py", "def broken(")]))]
        if os.environ.get("G6_COPIES"):
            copies = Path(os.environ["G6_COPIES"]).resolve()
            m9 = copies / "M9"
            seeds.extend([
                ("m9-copy", make_zip([(p.name, p.read_bytes()) for p in sorted(m9.iterdir()) if p.is_file()])),
                ("tidal-copy", (copies / "tidal.zip").read_bytes()),
            ])
    sandbox = c.sandbox_cwd.__wrapped__()
    next(sandbox)
    try:
        await c.ensure_database_ready(c.engine)
        async with c.AsyncClient(transport=c.ASGITransport(app=c.app), base_url="http://127.0.0.1") as client:
            for name, archive in seeds:
                response = await upload(client, name, archive)
                response.raise_for_status()
                print(name, response.json()["id"], flush=True)
        await uvicorn.Server(uvicorn.Config(c.app, host="127.0.0.1", port=18325, access_log=False)).serve()
    finally:
        await c.engine.dispose()
        next(sandbox, None)


if __name__ == "__main__":
    asyncio.run(serve())
