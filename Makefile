.PHONY: setup dev api web test bench samples build docker ocr-setup

setup:            ## create the Python venv and install everything
	uv venv -p 3.12 .venv && . .venv/bin/activate && uv pip install -e "backend[dev,ner,postgres,benchmark]" \
	  && python -m spacy download en_core_web_sm && cd frontend && npm ci

ocr-setup:        ## install system tesseract and language packs (eng, hin)
	@if [ "$$(uname)" = "Darwin" ]; then \
		brew install tesseract tesseract-lang; \
	elif [ -f /etc/debian_version ]; then \
		sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin; \
	else \
		echo "Please install tesseract with eng and hin language packs for your OS"; exit 1; \
	fi

api:              ## API on :8000 (serves the built console too)
	cd backend && ../.venv/bin/uvicorn medshield.api.app:app --reload --port 8000 $(if $(wildcard .env.local),--env-file ../.env.local,)

web:              ## console with hot reload on :5173 (proxies /api to :8000)
	cd frontend && npm run dev

test:             ## backend test suite
	cd backend && ../.venv/bin/python -m pytest

bench:            ## regenerate benchmark results
	cd backend && ../.venv/bin/python -m benchmark.run

samples:          ## regenerate synthetic demo files
	.venv/bin/python samples/generate.py

build:            ## production console build
	cd frontend && npm run build

docker:           ## full stack with PostgreSQL row-level security
	docker compose up --build
