# maestro — common tasks. Run `make install` first.

PY := .venv/bin/python
PIP := .venv/bin/pip

.PHONY: help install run benchmark test clean

help:
	@echo "maestro — available commands:"
	@echo "  make install                Create .venv and install dependencies"
	@echo "  make run Q=\"your question\"   Research a question (needs your LLM key)"
	@echo "  make benchmark              FLAT vs HIERARCHICAL benchmark (needs key)"
	@echo "  make test                   Run the test suite (no key needed)"
	@echo "  make clean                  Remove caches"

install:
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@echo "Done. Now: cp .env.example .env (add your key), then make run Q=\"...\""

# Usage: make run Q="Compare BEVs and hydrogen cars on cost, range, and emissions"
run:
	$(PY) -m maestro.cli "$(Q)"

benchmark:
	$(PY) benchmark/run_benchmark.py

test:
	$(PY) -m pytest -q

clean:
	rm -rf .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
