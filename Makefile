.PHONY: ingest ingest-mainstream api frontend update update-mainstream update-manuals evaluate evaluate-judge clean export-data import-data test cover test-ui cover-ui

ingest:
	cd backend && uv run python -m src.etl.ingest

ingest-mainstream:
	cd backend && uv run python -m src.etl.ingest --mainstream

api:
	cd backend && uv run python -m src.api

frontend:
	cd frontend && npm run dev

update:
	cd backend && uv run python -m src.etl.update

update-mainstream:
	cd backend && uv run python -m src.etl.update --mainstream

update-manuals:
	cd backend && uv run python -m src.etl.update --manuals

evaluate:
	cd backend && uv run python -m src.evaluate

# LLM-as-a-judge: scores retrieved chunks for content relevance (not just exact ID match).
# Override judge model with: make evaluate-judge JUDGE_MODEL=qwen3.5:9b
JUDGE_MODEL ?= gemma3:12b-cloud
evaluate-judge:
	cd backend && uv run python -m src.evaluate --llm-judge --judge-model $(JUDGE_MODEL)

assess-content:
	cd backend && uv run python scratch/assess_manuals.py

clean:
	cd backend && uv run python -c "from src.qdrant_store import store; import asyncio; asyncio.run(store.wipe()); import os; f='data/ingest_state.json'; os.remove(f) if os.path.exists(f) else None; print('Cleared ingest state.')"

export-data:
	cd backend && uv run python -m src.snapshot export

import-data:
	cd backend && uv run python -m src.snapshot import

test:
	cd backend && uv run pytest

cover:
	cd backend && uv run pytest --cov src --cov-report=term-missing --api-cov-report

test-ui:
	cd frontend && npm run test

cover-ui:
	cd frontend && npm run test -- --coverage
