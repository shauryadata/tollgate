# Run `make setup` once, then `make data`, then `make ee608`.
# Python runs in isolated mode (-I) because it reads downloaded files.
PY := uv run --frozen python -I

.PHONY: setup data test ee608 submission live-status live-report gate-2c mlflow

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

# Rebuilds the results, figures, and numbers page of Gate 2C from the small tables in git. Sends nothing.
# Takes about 45 minutes: part C fits its predictors on 60 splits and resamples the whole pipeline 1,000 times.
gate-2c:
	$(PY) experiments/live/effort_report.py
	$(PY) experiments/live/saving_report.py
	$(PY) experiments/live/escalation_report.py claude5
	$(PY) experiments/live/escalation_report.py wide
	$(PY) experiments/live/effort_figures.py
	$(PY) experiments/live/live_numbers.py

# Writes the runs of part C into the local folder mlruns/ and serves MLflow's page on http://127.0.0.1:5000.
# The folder is not in git. Stop the page with Ctrl-C.
mlflow:
	$(PY) experiments/live/escalation_runs.py
	MLFLOW_ALLOW_FILE_STORE=true uv run --frozen mlflow ui --backend-store-uri mlruns
