# Common developer targets for a source checkout.
.PHONY: help install test lint-smoke cli-smoke

help:
	@echo "make install     - editable install with dev extras"
	@echo "make test        - run pytest"
	@echo "make cli-smoke   - installed CLI help / readers / reference check"
	@echo "make lint-smoke  - compile all Python sources"

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest

cli-smoke:
	ts48-validator --help
	esim-inspector --help
	ts48-esim-inspector --help
	ts48-validator check-reference
	ts48-validator readers

lint-smoke:
	python -m compileall -q src tests
