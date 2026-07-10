# Findings — Medicare Part D drug-spend cost drivers (2020–2024)

*Generated 2026-07-09 from the CMS "Medicare Part D Spending by Drug"
public dataset (3,625 drugs in the 2024 data year). Dollars are gross
drug cost (ingredient cost + dispensing fee + sales tax), before rebates — CMS does
not publish rebates at the drug level.*

## 1. Growth is a utilization story, not a price story

Part D gross drug spend grew from $194.1B in 2020 to
$288.7B in 2024 — a 10.4% CAGR. In 2024 spend rose
$12.9B (+4.7%), while claim volume grew +5.9%
and average cost per claim actually **fell 1.1%**
($171 → $169).

Decomposing the 2024 change drug-by-drug (drugs on the market both years):
utilization contributed **$40.3B** of gross increase, while price
(unit-cost) movement contributed **-$27.7B** and the cross term
-$826M — netting to $11.7B. In plan-finance terms:
the book got bigger, not more expensive per fill.

![Program trend](charts/program_trend_indexed.png)

## 2. The top movers are almost all volume plays — led by GLP-1s

Mounjaro alone added $4.0B of spend in
2024, $4.3B of it from claim growth
(price effect -$101M). The top three movers
(Mounjaro, Ozempic, Jardiance) account for $10.3B of gross increase, and
10 of the top 10 movers are utilization-driven.

| Drug | Spend change | Price effect | Utilization effect | Driver |
|---|---|---|---|---|
| Mounjaro (Tirzepatide) | $4.0B | -$101M | $4.3B | utilization-driven |
| Ozempic (Semaglutide) | $3.8B | -$568M | $4.6B | utilization-driven |
| Jardiance (Empagliflozin) | $2.6B | -$638M | $3.5B | utilization-driven |
| Eliquis (Apixaban) | $2.5B | $27M | $2.5B | utilization-driven |
| Vyndamax (Tafamidis) | $1.5B | $6M | $1.5B | utilization-driven |
| Lenalidomide (Lenalidomide) | $960M | -$58M | $1.1B | utilization-driven |
| Farxiga (Dapagliflozin Propanediol) | $948M | -$306M | $1.3B | utilization-driven |
| Brukinsa (Zanubrutinib) | $923M | -$13M | $952M | utilization-driven |
| Trelegy Ellipta (Fluticasone/Umeclidin/Vilanter) | $839M | -$213M | $1.1B | utilization-driven |
| Xtandi (Enzalutamide) | $799M | -$52M | $869M | utilization-driven |

![Top movers decomposition](charts/top_movers_decomposition.png)

## 3. Spend is extremely concentrated

The top 1% of drugs (37 of 3,625) hold
**49.7%** of 2024 gross spend; the top 10 drugs alone
hold 28.5%. Formulary and negotiation leverage on a few
dozen products moves the whole book.

![Concentration](charts/spend_concentration.png)

## 4. Top 15 drugs by 2024 gross spend

| # | Drug | Gross spend | Claims | Avg spend / beneficiary |
|---|---|---|---|---|
| 1 | Eliquis (Apixaban) | $20.8B | 24.1M | $4,695 |
| 2 | Ozempic (Semaglutide) | $13.0B | 10.4M | $6,642 |
| 3 | Jardiance (Empagliflozin) | $11.4B | 11.4M | $4,496 |
| 4 | Mounjaro (Tirzepatide) | $6.3B | 5.1M | $7,084 |
| 5 | Xarelto (Rivaroxaban) | $6.2B | 6.7M | $4,718 |
| 6 | Trulicity (Dulaglutide) | $5.5B | 4.3M | $6,915 |
| 7 | Trelegy Ellipta (Fluticasone/Umeclidin/Vilanter) | $5.3B | 6.3M | $4,172 |
| 8 | Farxiga (Dapagliflozin Propanediol) | $5.3B | 5.6M | $4,168 |
| 9 | Humira(Cf) Pen (Adalimumab) | $4.3B | 0.5M | $67,882 |
| 10 | Revlimid (Lenalidomide) | $4.2B | 0.2M | $107,531 |
| 11 | Entresto (Sacubitril/Valsartan) | $4.0B | 3.9M | $5,055 |
| 12 | Januvia (Sitagliptin Phosphate) | $3.8B | 4.0M | $4,597 |
| 13 | Biktarvy (Bictegrav/Emtricit/Tenofov Ala) | $3.5B | 0.8M | $37,466 |
| 14 | Xtandi (Enzalutamide) | $3.4B | 0.3M | $96,157 |
| 15 | Stelara* (Ustekinumab) | $3.4B | 0.1M | $136,463 |

![Top 15](charts/top15_spend.png)

## 5. Per-beneficiary cost trend

Median annual spend per beneficiary per drug rose from
$797 in 2020 to a peak of
$1,061 in
2023, easing to
$965 in 2024.

![Per-beneficiary trend](charts/per_beneficiary_trend.png)

---
*Method: spend = claims x unit cost, so YoY spend change decomposes exactly into
price effect ((Δunit cost) x prior claims), utilization effect
((Δclaims) x prior unit cost), and a cross term. Models and tests live in
`dbt/models/`; this report is regenerated end-to-end by `make all`.*
