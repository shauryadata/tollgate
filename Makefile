# Run `make setup` once, then `make data`, then `make ee608`.
# Python runs in isolated mode (-I) because it reads downloaded files.
PY := uv run --frozen python -I

.PHONY: setup data test ee608 submission live-status live-report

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

# Commands that can spend money are not Makefile targets on purpose.
live-status:
	$(PY) -m tollgate.live status

# Rebuilds the results, figures, and numbers page of both live gates from the small tables in git. Sends nothing.
# The routing analysis takes a few minutes, because it resamples the tasks 1,000 times.
live-report:
	$(PY) experiments/live/pilot_report.py
	$(PY) experiments/live/judge_report.py
	$(PY) experiments/live/pilot_figures.py
	$(PY) experiments/live/routing_report.py
	$(PY) experiments/live/routing_figures.py
	$(PY) experiments/live/live_numbers.py
