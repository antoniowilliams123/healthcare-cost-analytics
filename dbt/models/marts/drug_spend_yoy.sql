-- Year-over-year growth per drug: spend, claims, beneficiaries, and unit cost
-- (average spend per claim). One row per drug per year with a prior year on
-- the market; growth columns are null in a drug's first observed year.

with staged as (

    select * from {{ ref('stg_drug_spending') }}

),

with_lags as (

    select
        drug_year_key,
        drug,
        brand_name,
        generic_name,
        manufacturer_count,
        year,
        total_spending,
        total_claims,
        total_benes,
        avg_spend_per_claim,
        avg_spend_per_bene,
        lag(total_spending)      over w as prior_total_spending,
        lag(total_claims)        over w as prior_total_claims,
        lag(total_benes)         over w as prior_total_benes,
        lag(avg_spend_per_claim) over w as prior_avg_spend_per_claim,
        lag(avg_spend_per_bene)  over w as prior_avg_spend_per_bene,
        lag(year)                over w as prior_year
    from staged
    window w as (partition by brand_name, generic_name order by year)

)

select
    *,
    total_spending - prior_total_spending                          as spend_change,
    (total_spending / nullif(prior_total_spending, 0)) - 1         as spend_growth_pct,
    total_claims - prior_total_claims                              as claims_change,
    (total_claims::double / nullif(prior_total_claims, 0)) - 1     as claims_growth_pct,
    avg_spend_per_claim - prior_avg_spend_per_claim                as unit_cost_change,
    (avg_spend_per_claim / nullif(prior_avg_spend_per_claim, 0)) - 1
                                                                   as unit_cost_growth_pct,
    (avg_spend_per_bene / nullif(prior_avg_spend_per_bene, 0)) - 1 as per_bene_growth_pct
from with_lags
where prior_year is null or prior_year = year - 1   -- only true YoY pairs
