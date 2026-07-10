# Orchestrator. `make sample` needs zero setup beyond pip install (no network).
DBT ?= dbt
PY  ?= python3

.PHONY: all ingest build analyze sample test clean

all: ingest build analyze          ## full pipeline: CMS API -> warehouse -> findings

ingest:                            ## download the full CMS extract to data/raw/
	$(PY) pipeline/ingest.py

build:                             ## dbt models + data tests against the full extract
	$(DBT) build --project-dir dbt --profiles-dir dbt

analyze:                           ## charts + docs/findings.md from the marts
	$(PY) analysis/cost_drivers.py

sample:                            ## offline demo: models + analysis on the 200-row sample
	DRUG_SPEND_CSV=data/sample/sample.csv DUCKDB_PATH=warehouse_sample.duckdb \
		$(DBT) build --project-dir dbt --profiles-dir dbt
	DUCKDB_PATH=warehouse_sample.duckdb DOCS_DIR=build/sample_docs \
		$(PY) analysis/cost_drivers.py

test:                              ## pytest: transform unit tests + sample-mode e2e
	$(PY) -m pytest

clean:
	rm -rf warehouse.duckdb warehouse_sample.duckdb build dbt/target dbt/logs \
		.pytest_cache tests/__pycache__ pipeline/__pycache__ analysis/__pycache__
