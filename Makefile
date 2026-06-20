.PHONY: install gen-data verify-data index calibrate screen eval eval-smoke \
        test lint type format ci clean help

help:
	@echo "defi-compliance-agent — make targets"
	@echo "  install      uv sync (all extras)"
	@echo "  gen-data     generate synthetic tx graph + cases (fixed seed)"
	@echo "  verify-data  regenerate and assert deterministic hashes match"
	@echo "  index        build the rulebook vector index"
	@echo "  calibrate    fit the conformal abstention threshold (alpha=0.05)"
	@echo "  screen       ADDR=... screen one address through the graph"
	@echo "  eval         full eval on 80 cases (mocked unless --live)"
	@echo "  eval-smoke   eval on 15 cases"
	@echo "  test         pytest with 85% coverage gate (mocked, zero spend)"
	@echo "  lint         ruff check + format --check"
	@echo "  type         mypy --strict"
	@echo "  ci           lint + type + test"

install:
	uv sync --all-extras

gen-data:
	uv run python -m defi_agent.data.generate_graph

verify-data:
	uv run python -m defi_agent.data.generate_graph --verify

index:
	uv run python -m defi_agent.chain.indexer

calibrate:
	uv run python -m defi_agent.scripts.calibrate

screen:
	uv run python -m defi_agent.cli screen --addr "$(ADDR)"

eval:
	uv run python -m evals.run_eval --limit 80

eval-smoke:
	uv run python -m evals.run_eval --limit 15

test:
	uv run pytest --cov=src/defi_agent --cov-report=term-missing --cov-fail-under=85

lint:
	uv run ruff check . && uv run ruff format --check .

format:
	uv run ruff format .

type:
	uv run mypy --strict src/

ci: lint type test

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	rm -f src/defi_agent/data/tx_graph.gexf audit_log.jsonl
