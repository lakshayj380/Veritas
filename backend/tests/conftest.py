import os
import sys
import tempfile
from pathlib import Path

import pytest

# isolated runtime for API tests: temporary data dir, no demo documents, in-process sandbox
_TMP = tempfile.mkdtemp(prefix="medshield-test-")
os.environ.setdefault("MEDSHIELD_DATA_DIR", _TMP)
os.environ.setdefault("MEDSHIELD_SEED_DEMO", "0")
os.environ.setdefault("MEDSHIELD_SANDBOX", "0")
# Never let the checkout's .env.local direct ordinary tests at a real database.
# The explicitly opted-in Neon suite is the only exception.
if os.environ.get("MEDSHIELD_RUN_NEON_TESTS") != "1":
    os.environ["MEDSHIELD_DATABASE_PROFILE"] = "local_offline"
    os.environ["MEDSHIELD_DATABASE_URL"] = "sqlite:///" + str(Path(_TMP) / "medshield.db").replace("\\", "/")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medshield.core.validators import verhoeff_check_digit  # noqa: E402


def make_aadhaar(stem: str = "23456789012") -> str:
    """A structurally valid, *fictional* Aadhaar-format number for tests."""
    return stem + verhoeff_check_digit(stem)


@pytest.fixture
def aadhaar() -> str:
    return make_aadhaar()
