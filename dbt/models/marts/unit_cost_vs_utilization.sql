-- Decompose each drug's YoY spend change into a price effect and a
-- utilization effect.
--
-- Identity (exact, since unit_cost = spend / claims):
--   spend        = claims x unit_cost
--   spend_change = price_effect + utilization_effect + cross_effect
-- where
--   price_effect       = (unit_cost_curr - unit_cost_prev) x claims_prev
--   utilization_effect = (claims_curr - claims_prev) x unit_cost_prev
--   cross_effect       = (unit_cost_curr - unit_cost_prev) x (claims_curr - claims_prev)
--
-- unit_cost is recomputed as total_spending / total_claims (not the CMS
-- pre-rounded average) so the identity holds to floating-point precision.

with yoy as (

    select * from {{ ref('drug_spend_yoy') }}
    where prior_total_spending is not null
      and total_claims is not null
      and prior_total_claims is not null
      and prior_total_claims > 0

),

effects as (

    select
        drug_year_key,
        drug,
        brand_name,
        generic_name,
        manufacturer_count,
        year,
        total_spending,
        prior_total_spending,
        total_claims,
        prior_total_claims,
        total_spending / total_claims               as unit_cost,
        prior_total_spending / prior_total_claims   as prior_unit_cost,
        total_spending - prior_total_spending       as spend_change
    from yoy
    where total_claims > 0

)

select
    *,
    (unit_cost - prior_unit_cost) * prior_total_claims          as price_effect,
    (total_claims - prior_total_claims) * prior_unit_cost       as utilization_effect,
    (unit_cost - prior_unit_cost)
        * (total_claims - prior_total_claims)                   as cross_effect,
    case
        when spend_change = 0 then null
        else (unit_cost - prior_unit_cost) * prior_total_claims / spend_change
    end                                                         as price_share_of_change
from effects
