"""Cost-driver analysis over the DuckDB marts.

Produces the QBR-style deliverables:
  (a) top-15 drugs by latest-year total spend
  (b) top movers by absolute spend growth, decomposed into price vs utilization
  (c) spend concentration (share held by the top 1% of drugs)
  (d) per-beneficiary cost trend

Writes charts to docs/charts/*.png and a narrative docs/findings.md with the
actual numbers.

Usage:
  python analysis/cost_drivers.py                 # against warehouse.duckdb
  DUCKDB_PATH=... DOCS_DIR=... python analysis/cost_drivers.py
"""

from __future__ import annotations

import math
import os
from datetime import date
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

REPO_ROOT = Path(__file__).resolve().parents[1]
DUCKDB_PATH = os.environ.get("DUCKDB_PATH", str(REPO_ROOT / "warehouse.duckdb"))
DOCS_DIR = Path(os.environ.get("DOCS_DIR", REPO_ROOT / "docs"))
CHART_DIR = DOCS_DIR / "charts"

# ---------------------------------------------------------------------------
# Chart tokens (colorblind-safe palette, validated for CVD separation)
# ---------------------------------------------------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
BASELINE = "#c3c2b7"
GRID = "#e1e0d9"
BLUE = "#2a78d6"   # primary series / magnitude
AQUA = "#1baf7a"
ORANGE = "#eb6834"

plt.rcParams.update(
    {
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "font.family": "sans-serif",
        "font.size": 11,
        "text.color": INK,
        "axes.edgecolor": BASELINE,
        "axes.labelcolor": INK_2,
        "xtick.color": MUTED,
        "ytick.color": INK_2,
        "axes.grid": False,
        "svg.fonttype": "none",
    }
)


def dollars(x: float, compact: bool = True) -> str:
    """$288.7B / $6.3B / $412M / $4,695 style formatting."""
    neg = "-" if x < 0 else ""
    v = abs(x)
    if not compact or v < 1_000_000:
        return f"{neg}${v:,.0f}"
    if v >= 1e9:
        return f"{neg}${v / 1e9:,.1f}B"
    return f"{neg}${v / 1e6:,.0f}M"


def _despine(ax, keep=("left", "bottom")) -> None:
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(side in keep)


def _save(fig, name: str) -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    out = CHART_DIR / name
    fig.savefig(out, dpi=200, bbox_inches="tight")  # 2x for crisp READMEs
    plt.close(fig)
    print(f"chart -> {out}")


def _short(drug: str, max_len: int = 34) -> str:
    """Brand name only for axis labels; truncate very long generics."""
    name = drug.split(" (")[0]
    return name if len(name) <= max_len else name[: max_len - 1] + "…"


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def chart_top15(top15, latest_year: int) -> None:
    top15 = top15[::-1]  # largest at top
    fig, ax = plt.subplots(figsize=(9, 6.4))
    names = [_short(d) for d, *_ in top15]
    vals = [s for _, s, *_ in top15]
    ax.barh(names, vals, color=BLUE, height=0.62, zorder=3)
    for i, v in enumerate(vals):
        ax.text(v + max(vals) * 0.012, i, dollars(v), va="center", ha="left",
                fontsize=10, color=INK_2)
    ax.set_xlim(0, max(vals) * 1.14)
    ax.set_xticks([])
    _despine(ax, keep=("left",))
    ax.tick_params(axis="y", length=0, labelsize=10.5)
    ax.set_title(
        f"Top 15 drugs by Medicare Part D gross spend, {latest_year}",
        loc="left", fontsize=13, fontweight="bold", color=INK, pad=14,
    )
    _save(fig, "top15_spend.png")


def chart_decomposition(movers, latest_year: int) -> None:
    movers = movers[:10][::-1]
    names = [_short(m["drug"]) for m in movers]
    price = [m["price_effect"] for m in movers]
    util = [m["utilization_effect"] for m in movers]

    fig, ax = plt.subplots(figsize=(9.5, 6.8))
    y = range(len(names))
    h = 0.36
    ax.barh([i + h / 2 + 0.02 for i in y], util, height=h, color=BLUE,
            label="Utilization effect (claim volume)", zorder=3)
    ax.barh([i - h / 2 - 0.02 for i in y], price, height=h, color=ORANGE,
            label="Price effect (cost per claim)", zorder=3)
    span = max(max(util), 0) - min(min(price), 0)
    for i in y:
        ax.text(util[i] + span * 0.012, i + h / 2 + 0.02, dollars(util[i]),
                va="center", ha="left", fontsize=9, color=INK_2)
        px = price[i]
        ax.text(px + math.copysign(span * 0.012, px), i - h / 2 - 0.02,
                dollars(px), va="center",
                ha="left" if px >= 0 else "right", fontsize=9, color=INK_2)
    ax.axvline(0, color=BASELINE, lw=1, zorder=2)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names, fontsize=10.5)
    # leave room left of the negative bars so value labels clear the drug names
    ax.set_xlim(min(min(price), 0) - span * 0.16, max(util) * 1.18)
    ax.set_xticks([])
    _despine(ax, keep=())
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="lower right", frameon=False, fontsize=10)
    ax.set_title(
        f"What drove the biggest {latest_year} spend increases — price or utilization?",
        loc="left", fontsize=13, fontweight="bold", color=INK, pad=14,
    )
    _save(fig, "top_movers_decomposition.png")


def chart_concentration(cum_share, top1_n: int, top1_share: float,
                        latest_year: int) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5.4))
    n = len(cum_share)
    xs = [100 * (i + 1) / n for i in range(n)]
    ax.plot(xs, [100 * s for s in cum_share], color=BLUE, lw=2,
            solid_capstyle="round", zorder=3)
    x1 = 100 * top1_n / n
    y1 = 100 * top1_share
    ax.scatter([x1], [y1], s=64, color=BLUE, edgecolor=SURFACE, linewidth=2,
               zorder=4)
    ax.annotate(
        f"Top 1% of drugs ({top1_n:,}) =\n{y1:.0f}% of all spend",
        xy=(x1, y1), xytext=(x1 + 8, y1 - 16), fontsize=10.5, color=INK_2,
        arrowprops=dict(arrowstyle="-", color=MUTED, lw=1),
    )
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 102)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlabel("Share of drugs (ranked by spend)", fontsize=10)
    ax.set_ylabel("Cumulative share of gross spend", fontsize=10)
    ax.grid(axis="y", color=GRID, lw=1, zorder=1)
    _despine(ax)
    ax.set_title(
        f"Part D spend concentration, {latest_year}",
        loc="left", fontsize=13, fontweight="bold", color=INK, pad=14,
    )
    _save(fig, "spend_concentration.png")


def chart_program_trend(years, spend, claims, unit_cost) -> None:
    """Indexed to the first year = 100, one axis, three series."""
    fig, ax = plt.subplots(figsize=(8.5, 5.4))
    series = [
        ("Total spend", spend, BLUE),
        ("Claims (utilization)", claims, AQUA),
        ("Cost per claim", unit_cost, ORANGE),
    ]
    for label, vals, color in series:
        idx = [100 * v / vals[0] for v in vals]
        ax.plot(years, idx, color=color, lw=2, solid_capstyle="round",
                marker="o", markersize=5, markeredgecolor=SURFACE,
                markeredgewidth=1.5, label=label, zorder=3)
        ax.annotate(f"{idx[-1]:.0f}", xy=(years[-1], idx[-1]),
                    xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=10, color=INK_2)
    ax.set_xticks(years)
    ax.grid(axis="y", color=GRID, lw=1, zorder=1)
    _despine(ax)
    ax.set_ylabel(f"Index ({years[0]} = 100)", fontsize=10)
    ax.legend(loc="upper left", frameon=False, fontsize=10)
    ax.set_title(
        "Part D spend growth is a utilization story, not a price story",
        loc="left", fontsize=13, fontweight="bold", color=INK, pad=14,
    )
    _save(fig, "program_trend_indexed.png")


def chart_per_bene(years, med_per_bene) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    ax.plot(years, med_per_bene, color=BLUE, lw=2, marker="o", markersize=6,
            markeredgecolor=SURFACE, markeredgewidth=2, zorder=3,
            solid_capstyle="round")
    for x, v in zip(years, med_per_bene):
        ax.annotate(dollars(v, compact=False), xy=(x, v), xytext=(0, 9),
                    textcoords="offset points", ha="center", fontsize=10,
                    color=INK_2)
    ax.set_xticks(years)
    ax.set_ylim(0, max(med_per_bene) * 1.2)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.grid(axis="y", color=GRID, lw=1, zorder=1)
    _despine(ax)
    ax.set_title(
        "Median annual spend per beneficiary per drug",
        loc="left", fontsize=13, fontweight="bold", color=INK, pad=14,
    )
    _save(fig, "per_beneficiary_trend.png")


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def run() -> dict:
    con = duckdb.connect(DUCKDB_PATH)  # queries only; default config so a
    # same-process dbt handle (tests) doesn't conflict

    years, tot_spend, tot_claims, unit_cost, med_per_bene = zip(
        *con.execute(
            """
            select year,
                   sum(total_spending),
                   sum(total_claims),
                   sum(total_spending) / sum(total_claims),
                   median(avg_spend_per_bene)
            from main_staging.stg_drug_spending
            group by year order by year
            """
        ).fetchall()
    )
    latest, first = years[-1], years[0]

    top15 = con.execute(
        """
        select drug, total_spending, total_claims, avg_spend_per_bene
        from main_staging.stg_drug_spending
        where year = (select max(year) from main_staging.stg_drug_spending)
        order by total_spending desc limit 15
        """
    ).fetchall()

    movers = [
        dict(zip(("drug", "spend_change", "price_effect", "utilization_effect",
                  "cross_effect", "growth_driver"), row))
        for row in con.execute(
            """
            select drug, spend_change, price_effect, utilization_effect,
                   cross_effect, growth_driver
            from main_marts.top_movers
            order by spend_increase_rank
            """
        ).fetchall()
    ]

    agg = con.execute(
        """
        select sum(spend_change), sum(price_effect), sum(utilization_effect),
               sum(cross_effect)
        from main_marts.unit_cost_vs_utilization
        where year = (select max(year) from main_marts.unit_cost_vs_utilization)
        """
    ).fetchone()

    cum = con.execute(
        """
        with ranked as (
            select total_spending,
                   row_number() over (order by total_spending desc) as rn,
                   sum(total_spending) over () as total
            from main_staging.stg_drug_spending
            where year = (select max(year) from main_staging.stg_drug_spending)
        )
        select sum(total_spending) over (order by rn) / total
        from ranked order by rn
        """
    ).fetchall()
    cum_share = [r[0] for r in cum]
    n_drugs = len(cum_share)
    top1_n = max(1, math.ceil(n_drugs * 0.01))
    top1_share = cum_share[top1_n - 1]
    top10_share = cum_share[min(9, n_drugs - 1)]

    con.close()

    # Charts ---------------------------------------------------------------
    chart_top15(top15, latest)
    chart_decomposition(movers, latest)
    chart_concentration(cum_share, top1_n, top1_share, latest)
    chart_program_trend(list(years), list(tot_spend), list(tot_claims),
                        list(unit_cost))
    chart_per_bene(list(years), list(med_per_bene))

    # Findings -------------------------------------------------------------
    results = {
        "years": years,
        "latest": latest,
        "tot_spend": tot_spend,
        "tot_claims": tot_claims,
        "unit_cost": unit_cost,
        "med_per_bene": med_per_bene,
        "top15": top15,
        "movers": movers,
        "agg": agg,
        "n_drugs": n_drugs,
        "top1_n": top1_n,
        "top1_share": top1_share,
        "top10_share": top10_share,
    }
    write_findings(results)
    return results


def write_findings(r: dict) -> None:
    years, latest = r["years"], r["latest"]
    first = years[0]
    spend, claims, uc = r["tot_spend"], r["tot_claims"], r["unit_cost"]
    d_spend = spend[-1] - spend[-2]
    spend_pct = 100 * (spend[-1] / spend[-2] - 1)
    claims_pct = 100 * (claims[-1] / claims[-2] - 1)
    uc_pct = 100 * (uc[-1] / uc[-2] - 1)
    cagr = 100 * ((spend[-1] / spend[0]) ** (1 / (latest - first)) - 1)
    agg_chg, agg_price, agg_util, agg_cross = r["agg"]
    m0 = r["movers"][0]
    top3 = r["movers"][:3]
    top3_chg = sum(m["spend_change"] for m in top3)
    top3_names = ", ".join(m["drug"].split(" (")[0] for m in top3)
    util_driven = sum(1 for m in r["movers"][:10]
                      if m["growth_driver"] == "utilization-driven")

    top15_rows = "\n".join(
        f"| {i + 1} | {d} | {dollars(s)} | {c / 1e6:,.1f}M | {dollars(b, compact=False)} |"
        for i, (d, s, c, b) in enumerate(r["top15"])
    )
    movers_rows = "\n".join(
        f"| {m['drug']} | {dollars(m['spend_change'])} | {dollars(m['price_effect'])} "
        f"| {dollars(m['utilization_effect'])} | {m['growth_driver']} |"
        for m in r["movers"][:10]
    )

    md = f"""# Findings — Medicare Part D drug-spend cost drivers ({first}–{latest})

*Generated {date.today().isoformat()} from the CMS "Medicare Part D Spending by Drug"
public dataset ({r['n_drugs']:,} drugs in the {latest} data year). Dollars are gross
drug cost (ingredient cost + dispensing fee + sales tax), before rebates — CMS does
not publish rebates at the drug level.*

## 1. Growth is a utilization story, not a price story

Part D gross drug spend grew from {dollars(spend[0])} in {first} to
{dollars(spend[-1])} in {latest} — a {cagr:.1f}% CAGR. In {latest} spend rose
{dollars(d_spend)} ({spend_pct:+.1f}%), while claim volume grew {claims_pct:+.1f}%
and average cost per claim actually **fell {abs(uc_pct):.1f}%**
({dollars(uc[-2], compact=False)} → {dollars(uc[-1], compact=False)}).

Decomposing the {latest} change drug-by-drug (drugs on the market both years):
utilization contributed **{dollars(agg_util)}** of gross increase, while price
(unit-cost) movement contributed **{dollars(agg_price)}** and the cross term
{dollars(agg_cross)} — netting to {dollars(agg_chg)}. In plan-finance terms:
the book got bigger, not more expensive per fill.

![Program trend](charts/program_trend_indexed.png)

## 2. The top movers are almost all volume plays — led by GLP-1s

{m0['drug'].split(' (')[0]} alone added {dollars(m0['spend_change'])} of spend in
{latest}, {dollars(m0['utilization_effect'])} of it from claim growth
(price effect {dollars(m0['price_effect'])}). The top three movers
({top3_names}) account for {dollars(top3_chg)} of gross increase, and
{util_driven} of the top 10 movers are utilization-driven.

| Drug | Spend change | Price effect | Utilization effect | Driver |
|---|---|---|---|---|
{movers_rows}

![Top movers decomposition](charts/top_movers_decomposition.png)

## 3. Spend is extremely concentrated

The top 1% of drugs ({r['top1_n']:,} of {r['n_drugs']:,}) hold
**{100 * r['top1_share']:.1f}%** of {latest} gross spend; the top 10 drugs alone
hold {100 * r['top10_share']:.1f}%. Formulary and negotiation leverage on a few
dozen products moves the whole book.

![Concentration](charts/spend_concentration.png)

## 4. Top 15 drugs by {latest} gross spend

| # | Drug | Gross spend | Claims | Avg spend / beneficiary |
|---|---|---|---|---|
{top15_rows}

![Top 15](charts/top15_spend.png)

## 5. Per-beneficiary cost trend

Median annual spend per beneficiary per drug rose from
{dollars(r['med_per_bene'][0], compact=False)} in {first} to a peak of
{dollars(max(r['med_per_bene']), compact=False)} in
{years[r['med_per_bene'].index(max(r['med_per_bene']))]}, easing to
{dollars(r['med_per_bene'][-1], compact=False)} in {latest}.

![Per-beneficiary trend](charts/per_beneficiary_trend.png)

---
*Method: spend = claims x unit cost, so YoY spend change decomposes exactly into
price effect ((Δunit cost) x prior claims), utilization effect
((Δclaims) x prior unit cost), and a cross term. Models and tests live in
`dbt/models/`; this report is regenerated end-to-end by `make all`.*
"""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / "findings.md").write_text(md)
    print(f"findings -> {DOCS_DIR / 'findings.md'}")


if __name__ == "__main__":
    run()
