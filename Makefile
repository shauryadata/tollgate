# Run `make setup` once, then `make data`, then `make ee608`.
# Python runs in isolated mode (-I) because it reads downloaded files.
PY := uv run --frozen python -I

.PHONY: setup data test ee608 submission live-status live-report gate-2c mlflow \
	warehouse warehouse-report warehouse-docs warehouse-sql

# The second line installs dbt for the warehouse. It has its own locked environment in warehouse/.venv, because dbt
# cannot be installed beside the pins of the analysis.
setup:
	uv sync --frozen
	env -u VIRTUAL_ENV uv sync --frozen --project warehouse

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

# The warehouse of Gate 3A: dbt on DuckDB, in the file warehouse/tollgate.duckdb, which is not in git.
# Every target below reads the small tables in git. None sends a request, and dbt's usage statistics are off.
WAREHOUSE_ENV := env -u VIRTUAL_ENV TOLLGATE_WAREHOUSE=$(CURDIR)/warehouse/tollgate.duckdb \
	DBT_SEND_ANONYMOUS_USAGE_STATS=false DO_NOT_TRACK=1

# Lands the files, builds every model, runs every dbt test, lints the SQL, and compares the marts with the reports.
# Takes about a minute.
warehouse:
	$(PY) -m tollgate.warehouse.land
	$(PY) -m tollgate.warehouse.dbt build
	cd warehouse && $(WAREHOUSE_ENV) .venv/bin/sqlfluff lint models tests analyses
	$(PY) -m tollgate.warehouse.parity

# Writes what the gate's report reads: what a build makes, the parity table, the build in two steps against a build
# from nothing, the page of questions, and the page of numbers. Run `make warehouse` first. Takes about a minute.
warehouse-report:
	$(PY) -m tollgate.warehouse.inventory
	$(PY) -m tollgate.warehouse.parity --write
	$(PY) -m tollgate.warehouse.incremental
	$(PY) -m tollgate.warehouse.questions
	$(PY) -m tollgate.warehouse.pages

# dbt's own pages: every model and column with its description, and the lineage graph. One file, opened from disk.
warehouse-docs:
	$(PY) -m tollgate.warehouse.dbt docs generate --static
	@echo "Open warehouse/target/static_index.html in a browser. The lineage graph is the round button at the bottom right."

# A prompt to type SQL at. The file is opened read-only.
warehouse-sql:
	@$(PY) -m tollgate.warehouse.query
