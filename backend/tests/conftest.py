"""Per-module isolation for the FastAPI/SQLAlchemy app.

App settings and the async engine are bound at first import. Each test module's
fixture points at its own temporary SQLite database, so the cached ``app``
package must be purged before that module's fixtures run; otherwise the second
module would reuse the first module's engine and database URL.
"""
import sys

import pytest


@pytest.fixture(scope="module", autouse=True)
def _isolate_app_modules():
    for module in list(sys.modules):
        if module == "app" or module.startswith("app."):
            del sys.modules[module]
    yield
