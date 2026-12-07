"""Keep pytest away from the configured application database by default."""

import os

import pytest


if os.getenv("SYNAPLOGIX_TEST_SQL") == "1":
    if (
        os.getenv("DB_HOST") != "validation-db"
        or os.getenv("DB_NAME") != "SynapLogixTests"
        or os.getenv("DATABASE_URL") != ""
    ):
        raise pytest.UsageError("Use scripts/test-backend-isolated.py for SQL tests.")
else:
    # TestClient's lifespan can write even in tests without the db marker.
    # Override the settings before importing any application modules.
    os.environ["DATABASE_URL"] = ""
    os.environ["DB_HOST"] = ""
