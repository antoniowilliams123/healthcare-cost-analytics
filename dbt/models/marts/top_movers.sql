-- Top movers: the drugs with the largest absolute spend increases in the
-- latest data year, with the price-vs-utilization decomposition attached and
-- a driver classification for the QBR narrative.

with latest as (

    select max(year) as latest_year from {{ ref('unit_cost_vs_utilization') }}

),

ranked as (

    select
        d.*,
        rank() over (order by d.spend_change desc) as spend_increase_rank
    from {{ ref('unit_cost_vs_utilization') }} d
    join latest l on d.year = l.latest_year

)

select
    *,
    case
        when price_effect >= 0 and utilization_effect < 0 then 'price-driven'
        when utilization_effect >= 0 and price_effect < 0 then 'utilization-driven'
        when abs(price_effect) >= 2 * abs(utilization_effect) then 'price-driven'
        when abs(utilization_effect) >= 2 * abs(price_effect) then 'utilization-driven'
        else 'mixed'
    end as growth_driver
from ranked
where spend_increase_rank <= 25
order by spend_increase_rank
