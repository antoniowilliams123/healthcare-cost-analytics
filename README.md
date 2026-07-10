# Healthcare Cost Analytics — Medicare Part D Drug-Spend Cost Drivers

**The question this pipeline answers: what is driving Medicare Part D drug-spend
growth — price or utilization?**

An end-to-end, reproducible analytics pipeline over the public CMS
[Medicare Part D Spending by Drug](https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug)
dataset: API ingest → DuckDB warehouse → tested dbt models → cost-driver
decomposition → QBR-style findings and charts. It mirrors the quarterly
cost-of-care review a payer finance/analytics team runs on its own claims:
rank the book, isolate the movers, and split every spend increase into
**unit cost** versus **utilization** before anyone debates strategy.

**Full write-up with all tables and charts: [docs/findings.md](docs/findings.md)**

## Key findings (2020–2024 data years)

**1. Part D growth is a utilization story, not a price story.** Gross drug
spend grew from $194.1B (2020) to $288.7B (2024), a 10.4% CAGR. In 2024, spend
rose $12.9B (+4.7%) while claim volume grew 5.9% and average cost per claim
*fell* 1.1% ($171 → $169). Decomposed drug-by-drug, utilization contributed
**+$40.3B** of gross increase in 2024 while unit-cost movement contributed
**−$27.7B**. The book got bigger — not more expensive per fill.

![Program trend](docs/charts/program_trend_indexed.png)

**2. The 2024 movers are volume plays, led by GLP-1s / diabetes therapies.**
Mounjaro added $4.0B of spend — $4.3B of it from claim growth, with a slightly
*negative* price effect (−$101M). The top three movers (Mounjaro, Ozempic,
Jardiance) account for $10.3B of gross increase, and all ten of the top ten
movers are utilization-driven.

![Top movers decomposition](docs/charts/top_movers_decomposition.png)

**3. Spend is extremely concentrated.** The top 1% of drugs (37 of 3,625) hold
**49.7%** of 2024 gross spend; the top 10 drugs alone hold 28.5% — led by
Eliquis at $20.8B. Formulary and negotiation leverage on a few dozen products
moves the whole book.

![Concentration](docs/charts/spend_concentration.png)

## Architecture

```mermaid
flowchart LR
    A["CMS Data API\ndata.cms.gov"] -->|"pipeline/ingest.py\npaged download + retry\n+ manifest"| B["data/raw/*.csv\n(gitignored)"]
    S["data/sample/sample.csv\n200 rows, committed"] -.->|"sample mode\n(offline / CI)"| C
    B --> C["DuckDB warehouse\nwarehouse.duckdb"]
    C -->|"dbt build"| D["staging\nstg_drug_spending\n(wide → long, typed)"]
    D --> E["marts\ndrug_spend_yoy\nunit_cost_vs_utilization\ntop_movers"]
    E -->|"analysis/cost_drivers.py"| F["docs/findings.md\ndocs/charts/*.png"]
    D & E ---|"schema.yml\nnot_null / unique /\naccepted_values"| T["dbt data tests"]
```

## Quickstart

**Sample mode — zero setup, no network.** Runs the full model + analysis stack
on a committed 200-row sample (the top-200 drugs by latest-year spend):

```bash
pip install -r requirements.txt
make sample      # dbt build + analysis against data/sample/sample.csv
make test        # transform unit tests + sample-mode end-to-end test
```

**Full pipeline** (downloads ~14.5k rows from the CMS Data API, ~30 seconds):

```bash
make all         # ingest -> dbt build -> charts + findings
```

Individual stages: `make ingest`, `make build`, `make analyze`.

## How the decomposition works

Spend is claims × unit cost, so each drug's year-over-year change splits
*exactly* into three terms:

```
price_effect        = (unit_cost_now − unit_cost_prior) × claims_prior
utilization_effect  = (claims_now − claims_prior) × unit_cost_prior
cross_effect        = Δunit_cost × Δclaims
spend_change        = price_effect + utilization_effect + cross_effect
```

The identity is enforced two ways: a pytest against hand-computed fixture
values, and an end-to-end check that every real CMS row reconstructs to within
floating-point tolerance (`tests/`).

## Repository layout

```
pipeline/ingest.py            CMS catalog discovery, paged API download w/ retry,
                              raw CSV + manifest (dataset id, vintage, row count)
dbt/
  models/staging/             stg_drug_spending — unpivot wide year columns to
                              one row per drug per year, typed, drug-level grain
  models/marts/               drug_spend_yoy · unit_cost_vs_utilization · top_movers
  models/*/schema.yml         column tests: not_null, unique keys, accepted_values
analysis/cost_drivers.py      rankings, decomposition, concentration, per-bene
                              trend -> docs/charts/*.png + docs/findings.md
tests/                        transform unit tests (synthetic fixture) +
                              sample-mode end-to-end test
data/sample/sample.csv        200-row committed sample for offline runs & CI
.github/workflows/ci.yml      pytest + models in sample mode (no network)
```

## Design decisions

- **DuckDB as the warehouse.** A single-file columnar OLAP engine: zero
  infrastructure, in-process, and fast enough to rebuild the entire warehouse
  from scratch on every run — which keeps the pipeline honest (no stale state).
- **dbt for the models.** The transforms are declarative SQL with documented
  lineage and column-level tests (`not_null`, `unique`, `accepted_values`)
  that run on every build — the same discipline you'd want on a production
  claims mart, scaled down to a laptop.
- **Long-form staging model.** CMS publishes one wide row per drug with five
  years of metrics as columns. Unpivoting to `(drug, year)` grain once, in
  staging, means every downstream model is a plain window function — YoY
  growth, decomposition, and ranking never touch year-suffixed columns.
- **Drug-level grain, not manufacturer rows.** The raw file repeats each drug
  per manufacturer plus a CMS "Overall" rollup; staging keeps only the rollup
  so spend is never double counted.
- **Committed sample = offline reproducibility.** CI and first-time readers
  never depend on the CMS API being up; the full run is one `make all` away.

## Data source & licensing

- **Source:** CMS, *Medicare Part D Spending by Drug* (data years 2020–2024),
  retrieved via the [data.cms.gov Data API](https://data.cms.gov/api-docs).
  Dataset UUID and download vintage are recorded in `data/raw/manifest.json`
  at ingest time.
- **Scope notes:** Dollars are gross drug cost (ingredient cost, dispensing
  fee, sales tax) **before rebates** — CMS does not publish drug-level rebate
  data, so net-cost conclusions require care. CMS suppresses low-volume cells;
  suppressed drug-years are excluded by the staging model.
- **Licensing:** CMS publishes this dataset as public, aggregate,
  de-identified summary statistics — no beneficiary-level or protected health
  information is present. Code in this repository is MIT licensed.

## License

MIT © 2026 Tony Williams
