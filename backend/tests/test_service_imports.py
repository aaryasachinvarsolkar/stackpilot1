"""Each service must work as the first application import in a fresh interpreter."""
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("service,entry", [
    ("dependency_context", "select_target"),
    ("impact", "impact_for_project"),
    ("graph", "get_graph"),
])
def test_standalone_service_import(service, entry):
    subprocess.run(
        [sys.executable, "-B", "-c", (
            f"from app.services.{service} import {entry}\n"
            f"assert callable({entry})\n"
            "from app.api import router\n"
            "from app.api.routes import router as registered\n"
            "assert router is registered\n"
        )],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=30,
    )
