"""Unit tests for the dbt transform logic, run against a synthetic fixture
whose decomposition terms are hand-computable round numbers."""

import pytest

# Hand math for Drug A (spend, claims -> unit cost 10/15/20/20/30):
#   2021: d_spend=650, price=(15-10)*100=500, util=(110-100)*10=100, cross=50
#   2022: d_spend=750, price=(20-15)*110=550, util=(120-110)*15=150, cross=50
#   2023: d_spend=200, price=0,               util=(130-120)*20=200, cross=0
#   2024: d_spend=400, price=(30-20)*130=1300, util=(100-130)*20=-600, cross=-300
A_EXPECTED = {
    2021: (650.0, 500.0, 100.0, 50.0),
    2022: (750.0, 550.0, 150.0, 50.0),
    2023: (200.0, 0.0, 200.0, 0.0),
    2024: (400.0, 1300.0, -600.0, -300.0),
}


class TestStagingUnpivot:
    def test_row_count_per_drug(self, con):
        counts = dict(
            con.execute(
                "select brand_name, count(*) from main_staging.stg_drug_spending group by 1"
            ).fetchall()
        )
        # A: 5 years; B: 4 (2020 blank -> dropped); C: 1 (2024 entrant)
        assert counts == {"Alphacor": 5, "Betazine": 4, "Gammavir": 1}

    def test_manufacturer_rows_excluded(self, con):
        # 6 fixture rows collapse to 3 drugs: only 'Overall' rollups staged,
        # so spend is never double counted across manufacturer rows.
        (n_drugs,) = con.execute(
            "select count(distinct brand_name) from main_staging.stg_drug_spending"
        ).fetchone()
        assert n_drugs == 3
        total_2024 = con.execute(
            "select sum(total_spending) from main_staging.stg_drug_spending where year=2024"
        ).fetchone()[0]
        assert total_2024 == pytest.approx(3000.0 + 900.0 + 250.0)

    def test_wide_to_long_values(self, con):
        rows = con.execute(
            """
            select year, total_spending, total_claims, total_benes,
                   avg_spend_per_claim, manufacturer_count
            from main_staging.stg_drug_spending
            where brand_name = 'Alphacor' order by year
            """
        ).fetchall()
        assert [r[0] for r in rows] == [2020, 2021, 2022, 2023, 2024]
        assert rows[0][1:] == (1000.0, 100, 50, 10.0, 1)
        assert rows[4][1:] == (3000.0, 100, 40, 30.0, 1)

    def test_key_is_unique(self, con):
        dupes = con.execute(
            """
            select drug_year_key from main_staging.stg_drug_spending
            group by 1 having count(*) > 1
            """
        ).fetchall()
        assert dupes == []


class TestYoyGrowth:
    def test_first_year_growth_is_null(self, con):
        row = con.execute(
            """
            select spend_growth_pct, prior_total_spending from main_marts.drug_spend_yoy
            where brand_name = 'Betazine' and year = 2021
            """
        ).fetchone()
        assert row == (None, None)

    def test_growth_pct_values(self, con):
        spend_pct, claims_pct, unit_pct = con.execute(
            """
            select spend_growth_pct, claims_growth_pct, unit_cost_growth_pct
            from main_marts.drug_spend_yoy
            where brand_name = 'Alphacor' and year = 2021
            """
        ).fetchone()
        assert spend_pct == pytest.approx(0.65)   # 1000 -> 1650
        assert claims_pct == pytest.approx(0.10)  # 100 -> 110
        assert unit_pct == pytest.approx(0.50)    # 10 -> 15


class TestDecomposition:
    @pytest.mark.parametrize("year", sorted(A_EXPECTED))
    def test_effects_match_hand_math(self, con, year):
        row = con.execute(
            """
            select spend_change, price_effect, utilization_effect, cross_effect
            from main_marts.unit_cost_vs_utilization
            where brand_name = 'Alphacor' and year = ?
            """,
            [year],
        ).fetchone()
        assert row == pytest.approx(A_EXPECTED[year])

    def test_identity_holds_for_every_row(self, con):
        # price + utilization + cross must reconstruct the spend change exactly
        bad = con.execute(
            """
            select count(*) from main_marts.unit_cost_vs_utilization
            where abs(price_effect + utilization_effect + cross_effect
                      - spend_change) > 1e-6
            """
        ).fetchone()[0]
        assert bad == 0

    def test_entrant_has_no_decomposition_row(self, con):
        assert (
            con.execute(
                "select count(*) from main_marts.unit_cost_vs_utilization where brand_name='Gammavir'"
            ).fetchone()[0]
            == 0
        )


class TestTopMovers:
    def test_latest_year_only_and_ranked(self, con):
        rows = con.execute(
            "select year, brand_name, spend_increase_rank, growth_driver "
            "from main_marts.top_movers order by spend_increase_rank"
        ).fetchall()
        assert {r[0] for r in rows} == {2024}
        # A: +400 price-driven (price +1300, util -600); B: +200 utilization-driven
        assert rows[0][1:] == ("Alphacor", 1, "price-driven")
        assert rows[1][1:] == ("Betazine", 2, "utilization-driven")
