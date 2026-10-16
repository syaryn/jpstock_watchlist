"""Unit tests for multi-factor scoring engine."""

from jpstock_watchlist.scoring import (
    calculate_base_score,
    calculate_relative_scores,
    calculate_us_base_score,
    calculate_us_relative_scores,
    get_market_cap_bonus_jpy,
    get_market_cap_bonus_usd,
)


def test_calculate_base_score_perfect() -> None:
    """Test perfect score calculation across all indicators."""
    score = calculate_base_score(
        roe=25.0,  # +30
        roic=18.0,  # +20
        dividend_yield=5.0,  # +15
        peg_ratio=0.4,  # +15
        div_growth_3y=60.0,  # +20
        predicted_per=9.0,  # +10
        pbr=0.7,  # +10
        relative_52w=20.0,  # +10
        payout_ratio_total=85.0,  # +10
        net_cash_multiple=0.8,  # +10
        payout_ratio=45.0,  # 0 (no payout ratio score)
    )
    assert score == 150


def test_calculate_base_score_penalties_and_none() -> None:
    """Test penalty handling and None fallback values."""
    score = calculate_base_score(
        roe=-15.0,  # -20
        roic=-8.0,  # -15
        dividend_yield=None,  # 0
        peg_ratio=-1.0,  # -15
        div_growth_3y=-40.0,  # -20
        predicted_per=70.0,  # -15
        pbr=12.0,  # -15
        relative_52w=3.0,  # -10
        payout_ratio_total=-5.0,  # -5
        net_cash_multiple=-0.5,  # -5 (heavy net debt)
        payout_ratio=-10.0,  # 0 (no payout ratio score)
    )
    assert score == -120

    # Test all None
    none_score = calculate_base_score(
        None, None, None, None, None, None, None, None, None, None
    )
    # PER fallback (-8) + PBR fallback (-8) = -16
    assert none_score == -16


def test_calculate_relative_scores() -> None:
    """Test relative score calculation with percentile ranking."""
    data = [
        {
            "ticker": "A",
            "roe": 30.0,
            "roic": 20.0,
            "dividend_yield": 4.0,
            "peg_ratio": 0.8,
            "div_growth_3y": 50.0,
            "predicted_per": 10.0,
            "pbr": 1.0,
            "relative_52w": 20.0,
            "payout_ratio_total": 80.0,
            "net_cash_multiple": 0.8,
            "payout_ratio": 40.0,
        },
        {
            "ticker": "B",
            "roe": 10.0,
            "roic": 5.0,
            "dividend_yield": 1.0,
            "peg_ratio": 2.5,
            "div_growth_3y": 10.0,
            "predicted_per": 25.0,
            "pbr": 3.0,
            "relative_52w": 80.0,
            "payout_ratio_total": 20.0,
            "net_cash_multiple": -0.5,
            "payout_ratio": 10.0,
        },
    ]
    scored = calculate_relative_scores(data)
    # Stock A should have top rank across all metrics (150 pts)
    stock_a = next(d for d in scored if d["ticker"] == "A")
    stock_b = next(d for d in scored if d["ticker"] == "B")
    assert stock_a["rel_score"] == 150
    assert stock_b["rel_score"] < stock_a["rel_score"]


def test_get_market_cap_bonus_jpy() -> None:
    """Test JPY market cap bonuses."""
    assert get_market_cap_bonus_jpy(None) == 0
    assert get_market_cap_bonus_jpy(50_000_000_000) == 0
    assert get_market_cap_bonus_jpy(100_000_000_000) == 10
    assert get_market_cap_bonus_jpy(300_000_000_000) == 20
    assert get_market_cap_bonus_jpy(1_000_000_000_000) == 30


def test_get_market_cap_bonus_usd() -> None:
    """Test USD market cap bonuses."""
    assert get_market_cap_bonus_usd(None) == 0
    assert get_market_cap_bonus_usd(5_000_000_000) == 0
    assert get_market_cap_bonus_usd(10_000_000_000) == 10
    assert get_market_cap_bonus_usd(30_000_000_000) == 20
    assert get_market_cap_bonus_usd(100_000_000_000) == 30
    assert get_market_cap_bonus_usd(3_000_000_000_000) == 30


# ============================================================
# US-specific scoring tests
# ============================================================


class TestCalculateUSBaseScore:
    """Tests for calculate_us_base_score with 4 structural improvements."""

    def test_perfect_score(self) -> None:
        """Max 150 points (no payout ratio item)."""
        score = calculate_us_base_score(
            roe=25.0,  # +30
            roic=18.0,  # +20
            shareholder_yield=5.0,  # +15
            peg_ratio=0.4,  # +15
            div_growth_3y=60.0,  # +20
            predicted_per=9.0,  # +10
            ev_ebit=8.0,  # +10
            relative_52w=20.0,  # +10
            payout_ratio_total=85.0,  # +10
            net_cash_multiple=0.8,  # +10
        )
        assert score == 150

    def test_all_none_fallback(self) -> None:
        """All None: PER fallback (-8) + EV/EBIT fallback (-8) = -16."""
        score = calculate_us_base_score(
            roe=None,
            roic=None,
            shareholder_yield=None,
            peg_ratio=None,
            div_growth_3y=None,
            predicted_per=None,
            ev_ebit=None,
            relative_52w=None,
            payout_ratio_total=None,
        )
        assert score == -16

    def test_negative_equity_roic_fallback(self) -> None:
        """改善②: ROE=None + negative_equity → use ROIC for ROE score."""
        # ORLY-like: ROE missing, ROIC=36%, negative equity
        score = calculate_us_base_score(
            roe=None,
            roic=36.0,  # ROE score uses this: +30, ROIC score: +20
            shareholder_yield=5.0,  # +15
            peg_ratio=1.9,  # +4
            div_growth_3y=40.0,  # +16
            predicted_per=24.0,  # +0
            ev_ebit=18.0,  # +4
            relative_52w=22.0,  # +10
            payout_ratio_total=60.0,  # +8
            negative_equity=True,
        )
        # ROE(via ROIC): +30, ROIC: +20, SY: +15, PEG: +4,
        # Growth: +16, PER: +0, EV/EBIT: +4, 52w: +10, TotalPayout: +8 = 107
        assert score == 107

    def test_negative_equity_without_flag_no_fallback(self) -> None:
        """Without negative_equity flag, ROE=None gives 0 for ROE."""
        score_no_flag = calculate_us_base_score(
            roe=None,
            roic=36.0,
            shareholder_yield=5.0,
            peg_ratio=1.9,
            div_growth_3y=40.0,
            predicted_per=24.0,
            ev_ebit=18.0,
            relative_52w=22.0,
            payout_ratio_total=60.0,
            negative_equity=False,
        )
        score_with_flag = calculate_us_base_score(
            roe=None,
            roic=36.0,
            shareholder_yield=5.0,
            peg_ratio=1.9,
            div_growth_3y=40.0,
            predicted_per=24.0,
            ev_ebit=18.0,
            relative_52w=22.0,
            payout_ratio_total=60.0,
            negative_equity=True,
        )
        # With flag should be 30 pts higher (ROIC 36% → +30 for ROE)
        assert score_with_flag - score_no_flag == 30

    def test_negative_equity_negative_roe_fallback(self) -> None:
        """ROE < 0 due to negative equity buybacks should fall back to positive ROIC."""
        score = calculate_us_base_score(
            roe=-25.0,  # Negative ROE due to negative equity
            roic=36.0,  # ROIC score uses this: +30, ROIC score: +20
            shareholder_yield=5.0,  # +15
            peg_ratio=1.9,  # +4
            div_growth_3y=40.0,  # +16
            predicted_per=24.0,  # +0
            ev_ebit=18.0,  # +4
            relative_52w=22.0,  # +10
            payout_ratio_total=60.0,  # +8
            negative_equity=True,
        )
        assert score == 107

    def test_buyback_company_no_dividend(self) -> None:
        """Company with 0% dividend but high buyback yield is properly scored."""
        score = calculate_us_base_score(
            roe=None,
            roic=36.0,
            shareholder_yield=4.5,  # All from buyback → +15
            peg_ratio=1.9,
            div_growth_3y=None,
            predicted_per=24.0,
            ev_ebit=18.0,
            relative_52w=22.0,
            payout_ratio_total=0.0,
            negative_equity=True,
        )
        # Should get shareholder yield credit
        assert score > 0

    def test_ev_ebit_thresholds(self) -> None:
        """EV/EBIT scoring thresholds."""

        def score_with_ev_ebit(ev_ebit: float | None) -> int:
            return calculate_us_base_score(
                roe=None,
                roic=None,
                shareholder_yield=None,
                peg_ratio=None,
                div_growth_3y=None,
                predicted_per=None,
                ev_ebit=ev_ebit,
                relative_52w=None,
                payout_ratio_total=None,
            )

        base = score_with_ev_ebit(None)  # -8 (EV/EBIT) + -8 (PER) = -16
        assert base == -16

        # Best: EV/EBIT <= 10 -> +10
        assert score_with_ev_ebit(8.0) - base == 18  # +10 vs -8

        # EV/EBIT 12 -> +8
        assert score_with_ev_ebit(12.0) - base == 16

        # EV/EBIT 30 -> -3
        assert score_with_ev_ebit(30.0) - base == 5

        # EV/EBIT 50 -> -15
        assert score_with_ev_ebit(50.0) - base == -7

    def test_no_payout_ratio_scoring(self) -> None:
        """改善④: Payout ratio should not affect score (removed)."""
        # Since payout_ratio is not a parameter of calculate_us_base_score,
        # this test verifies the signature doesn't include it
        import inspect

        params = inspect.signature(calculate_us_base_score).parameters
        assert "payout_ratio" not in params


class TestCalculateUSRelativeScores:
    """Tests for calculate_us_relative_scores."""

    def test_basic_ranking(self) -> None:
        """Stocks ranked by new metrics (shareholder_yield, ev_ebit)."""
        data = [
            {
                "ticker": "ORLY",
                "roe": None,
                "roic": 36.0,
                "shareholder_yield": 5.0,
                "peg_ratio": 1.9,
                "div_growth_3y": 40.0,
                "predicted_per": 24.0,
                "ev_ebit": 18.0,
                "relative_52w": 22.0,
                "payout_ratio_total": 0.0,
                "negative_equity": True,
            },
            {
                "ticker": "KO",
                "roe": 42.0,
                "roic": 21.0,
                "shareholder_yield": 2.4,
                "peg_ratio": 4.4,
                "div_growth_3y": 16.0,
                "predicted_per": 25.0,
                "ev_ebit": 25.0,
                "relative_52w": 90.0,
                "payout_ratio_total": 63.0,
                "negative_equity": False,
            },
        ]
        scored = calculate_us_relative_scores(data)

        orly = next(d for d in scored if d["ticker"] == "ORLY")
        ko = next(d for d in scored if d["ticker"] == "KO")

        # ORLY should get relative points for shareholder_yield, roic, etc
        assert orly["rel_score"] > 0

        # Temporary _effective_roe key should be cleaned up
        assert "_effective_roe" not in orly
        assert "_effective_roe" not in ko

    def test_negative_equity_roe_fallback_in_relative(self) -> None:
        """Negative equity stocks use ROIC for ROE relative ranking."""
        data = [
            {
                "ticker": "A",
                "roe": None,
                "roic": 36.0,
                "shareholder_yield": 3.0,
                "peg_ratio": None,
                "div_growth_3y": None,
                "predicted_per": None,
                "ev_ebit": None,
                "relative_52w": None,
                "payout_ratio_total": None,
                "negative_equity": True,
            },
            {
                "ticker": "B",
                "roe": 10.0,
                "roic": 5.0,
                "shareholder_yield": 1.0,
                "peg_ratio": None,
                "div_growth_3y": None,
                "predicted_per": None,
                "ev_ebit": None,
                "relative_52w": None,
                "payout_ratio_total": None,
                "negative_equity": False,
            },
        ]
        scored = calculate_us_relative_scores(data)
        stock_a = next(d for d in scored if d["ticker"] == "A")
        stock_b = next(d for d in scored if d["ticker"] == "B")

        # A (ROIC=36 as effective ROE) should rank higher than B (ROE=10)
        assert stock_a["rel_score"] > stock_b["rel_score"]

    def test_no_payout_ratio_in_relative(self) -> None:
        """配当性向 should not be scored in US relative scores."""
        data = [
            {
                "ticker": "A",
                "roe": 20.0,
                "roic": 15.0,
                "shareholder_yield": 3.0,
                "peg_ratio": 1.0,
                "div_growth_3y": 20.0,
                "predicted_per": 15.0,
                "ev_ebit": 15.0,
                "relative_52w": 50.0,
                "payout_ratio_total": 50.0,
                "net_cash_multiple": 0.8,
                "payout_ratio": 45.0,
                "negative_equity": False,
            },
        ]
        scored = calculate_us_relative_scores(data)
        # With single stock, all 10 valid metrics get max: 30+20+15+15+20+10+10+10+10+10 = 150
        stock_a = next(d for d in scored if d["ticker"] == "A")
        assert stock_a["rel_score"] == 150


class TestNetCashMultipleScoring:
    """Tests for net cash multiple absolute scoring thresholds."""

    def test_net_cash_thresholds(self) -> None:
        """Test base score points across different net cash multiples."""

        def score_for_nc(nc: float | None) -> int:
            return calculate_base_score(
                roe=None,
                roic=None,
                dividend_yield=None,
                peg_ratio=None,
                div_growth_3y=None,
                predicted_per=None,
                pbr=None,
                relative_52w=None,
                payout_ratio_total=None,
                net_cash_multiple=nc,
            )

        base = score_for_nc(None)  # -16 (PER -8, PBR -8)
        assert base == -16

        # Net net stock: multiple <= 1.0 -> +10
        assert score_for_nc(0.8) - base == 10
        assert score_for_nc(1.0) - base == 10

        # Kiyohara standard: multiple <= 2.0 (ratio >= 50%) -> +8
        assert score_for_nc(1.5) - base == 8
        assert score_for_nc(2.0) - base == 8

        # Strong cash: multiple <= 5.0 (ratio >= 20%) -> +5
        assert score_for_nc(2.9) - base == 5  # Shimamura
        assert score_for_nc(3.88) - base == 5  # Square Enix

        # Debt-free: multiple <= 20.0 (ratio >= 5%) -> +2
        assert score_for_nc(10.0) - base == 2

        # Small net cash: multiple > 20.0 -> 0
        assert score_for_nc(40.0) - base == 0

        # Mild net debt: ratio >= -50% (e.g. multiple <= -2.0) -> 0
        assert score_for_nc(-5.0) - base == 0
        assert score_for_nc(-100.0) - base == 0

        # Heavy net debt: ratio < -50% (e.g. multiple -0.5, -1.0) -> -5
        assert score_for_nc(-0.5) - base == -5
        assert score_for_nc(-1.08) - base == -5  # Daiwa House


class TestPEGAnomalyGuard:
    """Tests for PEG anomaly guard (suppressing points when peg_ratio < 0.1)."""

    def test_peg_thresholds(self) -> None:
        """Test score calculation across various PEG ratios."""

        def score_for_peg(peg: float | None) -> int:
            return calculate_base_score(
                roe=10.0,
                roic=10.0,
                dividend_yield=2.0,
                peg_ratio=peg,
                div_growth_3y=10.0,
                predicted_per=15.0,
                pbr=1.0,
                relative_52w=40.0,
                payout_ratio_total=30.0,
            )

        base_without_peg = calculate_base_score(
            roe=10.0,
            roic=10.0,
            dividend_yield=2.0,
            peg_ratio=None,
            div_growth_3y=10.0,
            predicted_per=15.0,
            pbr=1.0,
            relative_52w=40.0,
            payout_ratio_total=30.0,
        )

        # peg <= 0 -> -15
        assert score_for_peg(-1.0) - base_without_peg == -15
        assert score_for_peg(0.0) - base_without_peg == -15

        # 0 < peg < 0.1 -> +5 (anomaly guard: suppressed from max +15)
        assert score_for_peg(0.01) - base_without_peg == 5
        assert score_for_peg(0.04) - base_without_peg == 5  # Park24 / Sony
        assert score_for_peg(0.09) - base_without_peg == 5

        # 0.1 <= peg <= 0.5 -> +15 (normal sound growth)
        assert score_for_peg(0.1) - base_without_peg == 15
        assert score_for_peg(0.4) - base_without_peg == 15
        assert score_for_peg(0.5) - base_without_peg == 15

        # 0.5 < peg <= 1.0 -> +12
        assert score_for_peg(0.8) - base_without_peg == 12
        assert score_for_peg(1.0) - base_without_peg == 12

        # 1.0 < peg <= 1.5 -> +8
        assert score_for_peg(1.2) - base_without_peg == 8

        # 1.5 < peg <= 2.0 -> +4
        assert score_for_peg(1.8) - base_without_peg == 4

        # peg > 2.0 -> -10
        assert score_for_peg(2.5) - base_without_peg == -10


class TestFinancialROEFallback:
    """Tests for ROIC fallback when ROE is missing in financial sectors."""

    def test_insurance_sector_roe_none_uses_roic(self) -> None:
        """Insurance sector with ROE=None uses ROIC for ROE score."""
        score = calculate_base_score(
            roe=None,
            roic=12.47,  # >= 12% -> +20 for ROE, and >= 10% -> +15 for ROIC
            predicted_per=15.0,
            pbr=1.0,
            sector="保険業",
        )
        score_non_financial = calculate_base_score(
            roe=None,
            roic=12.47,
            predicted_per=15.0,
            pbr=1.0,
            sector="化学",
        )
        # Financial sector should get +20 pts for ROE (via ROIC 12.47%)
        assert score - score_non_financial == 20

    def test_banking_sector_roe_none_uses_roic(self) -> None:
        """Banking sector with ROE=None uses ROIC for ROE score."""
        score = calculate_base_score(
            roe=None,
            roic=10.0,  # >= 10% -> +15 for ROE
            predicted_per=15.0,
            pbr=1.0,
            sector="銀行業",
        )
        score_non_fin = calculate_base_score(
            roe=None,
            roic=10.0,
            predicted_per=15.0,
            pbr=1.0,
            sector="情報・通信",
        )
        assert score - score_non_fin == 15

    def test_financial_flag_roe_none_uses_roic(self) -> None:
        """is_financial=True flag triggers fallback when ROE=None."""
        score = calculate_base_score(
            roe=None,
            roic=15.0,  # >= 15% -> +25 for ROE
            predicted_per=15.0,
            pbr=1.0,
            is_financial=True,
        )
        score_no_flag = calculate_base_score(
            roe=None,
            roic=15.0,
            predicted_per=15.0,
            pbr=1.0,
            is_financial=False,
        )
        assert score - score_no_flag == 25

    def test_financial_sector_with_valid_roe_retains_roe(self) -> None:
        """When ROE is present in financial sector, ROE is used directly."""
        score = calculate_base_score(
            roe=11.31,  # >= 10% -> +15 for ROE
            roic=6.76,  # >= 4% -> +5 for ROIC
            predicted_per=15.0,
            pbr=1.0,
            sector="保険業",
        )
        # Should evaluate roe=11.31 (+15), not roic=6.76 (+10)
        score_without_roe = calculate_base_score(
            roe=None,
            roic=6.76,
            predicted_per=15.0,
            pbr=1.0,
            sector="情報・通信",
        )
        # score has roe=11.31 (+15), score_without_roe has roe=None (0)
        assert score - score_without_roe == 15

    def test_financial_sector_negative_roe_does_not_fallback(self) -> None:
        """Negative ROE without negative_equity is penalized normally."""
        score = calculate_base_score(
            roe=-5.0,  # -10
            roic=8.0,
            sector="保険業",
            negative_equity=False,
        )
        score_positive = calculate_base_score(
            roe=None,
            roic=8.0,
            sector="保険業",
        )
        # Deficit gives -10 vs fallback gives +10 (ROIC 8% >= 5% -> +10)
        assert score < score_positive

    def test_financial_roe_fallback_in_relative_scores(self) -> None:
        """Financial stocks with ROE=None use ROIC for relative ranking."""
        data = [
            {
                "ticker": "8766.T",
                "sector": "保険業",
                "roe": None,
                "roic": 12.47,
                "dividend_yield": None,
                "peg_ratio": None,
                "div_growth_3y": None,
                "predicted_per": None,
                "ev_ebitda": None,
                "relative_52w": None,
                "payout_ratio_total": None,
            },
            {
                "ticker": "OTHER",
                "sector": "サービス業",
                "roe": 5.0,
                "roic": 4.0,
                "dividend_yield": None,
                "peg_ratio": None,
                "div_growth_3y": None,
                "predicted_per": None,
                "ev_ebitda": None,
                "relative_52w": None,
                "payout_ratio_total": None,
            },
        ]
        scored = calculate_relative_scores(data)
        stock_fin = next(d for d in scored if d["ticker"] == "8766.T")
        stock_other = next(d for d in scored if d["ticker"] == "OTHER")
        # 8766 uses ROIC 12.47% as effective ROE, which ranks higher than ROE 5.0%
        assert stock_fin["rel_score"] > stock_other["rel_score"]


def test_ev_negative_or_zero_receives_penalty() -> None:
    """Non-positive EV/EBITDA or EV/EBIT receives -8 penalty without falling back to PBR."""
    score_neg_ev = calculate_base_score(
        ev_ebitda=-2.0,
        pbr=0.7,
        predicted_per=15.0,
    )
    score_zero_ev = calculate_base_score(
        ev_ebitda=0.0,
        pbr=0.7,
        predicted_per=15.0,
    )
    score_pbr_only = calculate_base_score(
        ev_ebitda=None,
        pbr=0.7,
        predicted_per=15.0,
    )
    assert score_neg_ev == -2
    assert score_zero_ev == -2
    assert score_pbr_only == 16
