# medshield (backend)

FastAPI service and detection engine for MedSecure. See the [project README](../README.md) and [docs](../docs/).

```bash
uv pip install -e ".[dev,ner,postgres]" && python -m spacy download en_core_web_sm
pytest                       # 98 tests (+4 PostgreSQL RLS tests when MEDSHIELD_TEST_PG_ADMIN_URL is set)
uvicorn medshield.api.app:app --reload --env-file .env.local  # when .env.local exists
python -m benchmark.run      # regenerate benchmark/results
```
# OCR verification setup

PDF and image verification requires a local Tesseract executable and language data. Install Tesseract separately; the Python `pytesseract` package is only a wrapper. The application uses `tesseract` on PATH, or the standard `C:\Program Files\Tesseract-OCR\tesseract.exe` location on Windows. For another location, set `MEDSHIELD_TESSERACT_CMD` to the executable path. Set `TESSDATA_PREFIX` to the directory containing the `eng.traineddata` and, for Hindi, `hin.traineddata` files. Restart the API and worker processes after changing OCR configuration.

The verifier blocks release when a required OCR check is unavailable. A known leak is still redacted and checked again, but the document cannot pass until all required checks complete. Existing incomplete documents can be retried from their details page by a user with review and content access; review the new verification report before release.
