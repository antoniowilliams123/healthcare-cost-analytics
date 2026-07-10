-- Staging: unpivot the CMS wide extract (one row per drug, year metrics as
-- columns) into a long, typed table: one row per drug per data year.
--
-- Grain: (brand_name, generic_name, year) — drug-level "Overall" rows only.
-- The raw file also carries one row per manufacturer per drug; keeping only
-- the CMS-provided "Overall" rollup avoids double counting spend.

{% set years = var('spend_years') %}

with raw as (

    select *
    from read_csv_auto(
        '{{ env_var("DRUG_SPEND_CSV", "data/raw/part_d_spending_by_drug.csv") }}',
        header = true,
        all_varchar = true
    )

),

drug_level as (

    select * from raw where Mftr_Name = 'Overall'

),

unpivoted as (

    {% for y in years %}
    select
        Brnd_Name                                          as brand_name,
        Gnrc_Name                                          as generic_name,
        try_cast(Tot_Mftr as integer)                      as manufacturer_count,
        {{ y }}                                            as year,
        try_cast(Tot_Spndng_{{ y }} as double)             as total_spending,
        try_cast(Tot_Dsg_Unts_{{ y }} as double)           as total_dosage_units,
        try_cast(Tot_Clms_{{ y }} as bigint)               as total_claims,
        try_cast(Tot_Benes_{{ y }} as bigint)              as total_benes,
        try_cast(Avg_Spnd_Per_Clm_{{ y }} as double)       as avg_spend_per_claim,
        try_cast(Avg_Spnd_Per_Bene_{{ y }} as double)      as avg_spend_per_bene,
        try_cast(Outlier_Flag_{{ y }} as integer)          as outlier_flag
    from drug_level
    {% if not loop.last %}union all{% endif %}
    {% endfor %}

)

select
    brand_name || ' | ' || generic_name || ' | ' || year   as drug_year_key,
    brand_name || ' (' || generic_name || ')'              as drug,
    *
from unpivoted
where total_spending is not null   -- drug not on market / suppressed that year
