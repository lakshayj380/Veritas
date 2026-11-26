"""Secret Wards CLI entry point for the existing MedSecure pipeline."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from medshield.competition import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
