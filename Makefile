# Run `make setup` once, then `make data`, then `make ee608`.
# Python runs in isolated mode (-I) because it reads downloaded files.
PY := uv run --frozen python -I

.PHONY: setup data test ee608 submission

setup:
	uv sync --frozen

data:
	$(PY) -m tollgate.data.prepare

test:
	uv run --frozen ruff check .
	uv run --frozen pytest -q

ee608:
	$(PY) experiments/run_all.py

submission:
	$(PY) tools/make_submission.py
