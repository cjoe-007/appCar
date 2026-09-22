import os
import tempfile
from pathlib import Path

import pytest

# Debe configurarse antes de importar la app: el engine se crea al importar app.db.
_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["ADMIN_API_KEY"] = "clave-test"
os.environ["AUTH_MODO"] = "dev"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
