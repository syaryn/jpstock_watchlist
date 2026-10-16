"""Unified multi-factor scoring engine for Japanese and US stock analysis."""

import math
from collections.abc import Callable

FINANCIAL_SECTORS: set[str] = {
    "保険業",
    "銀行業",
    "その他金融業",
    "証券、商品先物取引業",
    "Financial Services",
    "Financials",
}


def calculate_base_score(
    roe: float | None = None,
    roic: float | None = None,
    dividend_yield: float | None = None,
    peg_ratio: float | None = None,
    div_growth_3y: float | None = None,
    predicted_per: float | None = None,
    pbr: float | None = None,
    relative_52w: float | None = None,
    payout_ratio_total: float | None = None,
    payout_ratio: float | None = None,  # Kept for backward compatibility (no score)
    # Improved parameters
    shareholder_yield: float | None = None,
    ev_ebitda: float | None = None,
    ev_ebit: float | None = None,
    negative_equity: bool = False,
    net_cash_multiple: float | None = None,
    sector: str | None = None,
    is_financial: bool = False,
) -> int:
    """Calculate absolute valuation score (Max 150 points total).

    Evaluates core financial, valuation, and balance sheet indicators:
    - ① Shareholder yield (dividends + buybacks) prioritized over dividend-only yield
    - ② ROE fallback: when equity < 0 (buyback-driven) or missing in financial sector, uses ROIC score
    - ③ EV/EBITDA or EV/EBIT used for capital-structure-neutral valuation (fallback to PBR)
    - ④ Payout ratio isolated scoring removed (to prevent dividend double-counting)
    - ⑤ Net cash multiple evaluates balance sheet cash richness and downside protection
    - ⑥ PEG anomaly guard: suppresses max points when peg_ratio < 0.1 (transient swing protection)
    """
    score = 0

    # 1. 実績ROE (Max 30 / Min -20) — with negative equity & financial missing ROIC fallback
    roe_for_scoring = roe
    is_neg_equity = negative_equity or (pbr is not None and pbr < 0)
    is_fin = is_financial or (sector is not None and sector in FINANCIAL_SECTORS)
    if roic is not None and roic > 0:
        if (roe is None and is_fin) or ((roe is None or roe < 0) and is_neg_equity):
            roe_for_scoring = roic

    if roe_for_scoring is not None:
        if roe_for_scoring <= -10:
            score -= 20
        elif roe_for_scoring < 0:
            score -= 10
        elif roe_for_scoring >= 20:
            score += 30
        elif roe_for_scoring >= 15:
            score += 25
        elif roe_for_scoring >= 12:
            score += 20
        elif roe_for_scoring >= 10:
            score += 15
        elif roe_for_scoring >= 5:
            score += 10

    # 2. ROIC (Max 20 / Min -15)
    if roic is not None:
        if roic <= -5:
            score -= 15
        elif roic < 0:
            score -= 10
        elif roic >= 15:
            score += 20
        elif roic >= 10:
            score += 15
        elif roic >= 7:
            score += 10
        elif roic >= 4:
            score += 5

    # 3. 還元利回り: 総還元利回り または 予想配当利回り (Max 15 / Min 0)
    effective_yield = (
        shareholder_yield if shareholder_yield is not None else dividend_yield
    )
    if effective_yield is not None:
        if effective_yield >= 4.5:
            score += 15
        elif effective_yield >= 3.5:
            score += 12
        elif effective_yield >= 2.5:
            score += 8
        elif effective_yield >= 1.5:
            score += 4

    # 4. 予想PEGレシオ (Max 15 / Min -15) — with anomaly guard for transient swings
    if peg_ratio is not None:
        if peg_ratio <= 0:
            score -= 15
        elif peg_ratio < 0.1:
            score += 5  # 極端に低いPEG(一時的な業績急変動・特異値の可能性を考慮し抑制)
        elif peg_ratio <= 0.5:
            score += 15
        elif peg_ratio <= 1.0:
            score += 12
        elif peg_ratio <= 1.5:
            score += 8
        elif peg_ratio <= 2.0:
            score += 4
        else:
            score -= 10

    # 5. 3年配当成長率 / 還元成長力 (Max 20 / Min -20)
    if div_growth_3y is not None:
        if div_growth_3y <= -30:
            score -= 20
        elif div_growth_3y < 0:
            score -= 10
        elif div_growth_3y >= 50:
            score += 20
        elif div_growth_3y >= 30:
            score += 16
        elif div_growth_3y >= 10:
            score += 12
        elif div_growth_3y >= 0:
            score += 4

    # 6. 予想PER (Max 10 / Min -15)
    if predicted_per is not None and predicted_per > 0:
        if predicted_per <= 10:
            score += 10
        elif predicted_per <= 12:
            score += 8
        elif predicted_per <= 15:
            score += 6
        elif predicted_per <= 20:
            score += 4
        elif predicted_per <= 25:
            score += 0
        elif predicted_per <= 40:
            score -= 3
        elif predicted_per <= 60:
            score -= 8
        else:
            score -= 15
    else:
        # PER missing fallback
        roe_val = roe_for_scoring if roe_for_scoring is not None else 0.0
        if roe_val <= 0:
            score -= 8

    # 7. EV/EBITDA または EV/EBIT (Max 10 / Min -15) — fallback to PBR
    ev_val = ev_ebitda if ev_ebitda is not None else ev_ebit
    if ev_val is not None:
        if ev_val <= 0:
            score -= 8
        elif ev_val <= 10:
            score += 10
        elif ev_val <= 12:
            score += 8
        elif ev_val <= 15:
            score += 6
        elif ev_val <= 18:
            score += 4
        elif ev_val <= 22:
            score += 0
        elif ev_val <= 30:
            score -= 3
        elif ev_val <= 40:
            score -= 8
        else:
            score -= 15
    elif pbr is not None and pbr > 0:
        # Fallback to PBR for legacy CSV
        if pbr <= 0.8:
            score += 10
        elif pbr <= 1.0:
            score += 8
        elif pbr <= 1.3:
            score += 6
        elif pbr <= 1.6:
            score += 4
        elif pbr <= 2.0:
            score += 0
        elif pbr <= 4.0:
            score -= 3
        elif pbr <= 8.0:
            score -= 8
        else:
            score -= 15
    else:
        score -= 8

    # 8. 52週株価相対水準 (Max 10 / Min -10)
    if relative_52w is not None:
        if relative_52w <= 5:
            score -= 10
        elif relative_52w >= 90:
            pass  # 高値圏の減点ペナルティなし (0点)
        elif relative_52w <= 30:
            score += 10
        elif relative_52w <= 50:
            score += 5

    # 9. 総還元性向 (Max 10 / Min -5)
    if payout_ratio_total is not None:
        if payout_ratio_total < 0:
            score -= 5
        elif payout_ratio_total >= 80:
            score += 10
        elif payout_ratio_total >= 50:
            score += 8
        elif payout_ratio_total >= 30:
            score += 5
        elif payout_ratio_total >= 15:
            score += 2

    # 10. ネットキャッシュ倍率 / 比率 (Max 10 / Min -5)
    # net_cash_multiple = 時価総額 / ネットキャッシュ
    # ネットキャッシュ比率 = 1.0 / net_cash_multiple (時価総額に対するネットキャッシュの比率)
    if net_cash_multiple is not None and net_cash_multiple != 0:
        nc_ratio = 1.0 / net_cash_multiple
        if nc_ratio >= 1.0:  # ネットネット株 (時価総額 <= ネットキャッシュ)
            score += 10
        elif nc_ratio >= 0.5:  # 清原氏推奨水準 (キャッシュ比率 50%以上)
            score += 8
        elif nc_ratio >= 0.2:  # 財務余力十分 (キャッシュ比率 20%以上)
            score += 5
        elif nc_ratio >= 0.05:  # 実質無借金 (キャッシュ比率 5%以上)
            score += 2
        elif nc_ratio >= -0.5:  # 軽度〜中度の借入 (キャッシュ比率 -50%以上)
            score += 0
        else:  # 重債務 (ネットデットが時価総額の50%超)
            score -= 5

    return score


def calculate_relative_scores(
    data: list[dict],
) -> list[dict]:
    """Calculate relative scores based on percentile rank (Max 150 pts total)."""
    for d in data:
        d["rel_score"] = 0

    # Prepare effective values for relative ranking
    has_ev_metrics = any(
        (d.get("ev_ebitda") is not None and d["ev_ebitda"] > 0)
        or (d.get("ev_ebit") is not None and d["ev_ebit"] > 0)
        for d in data
    )

    for d in data:
        # Effective ROE (ROIC fallback for missing ROE in financials or negative equity)
        roe_val = d.get("roe")
        is_neg_equity = d.get("negative_equity") or (
            d.get("pbr") is not None and d["pbr"] < 0
        )
        is_fin = d.get("is_financial") or (
            d.get("sector") is not None and d["sector"] in FINANCIAL_SECTORS
        )
        if (
            d.get("roic") is not None
            and d["roic"] > 0
            and (
                (roe_val is None and is_fin)
                or ((roe_val is None or roe_val < 0) and is_neg_equity)
            )
        ):
            d["_effective_roe"] = d["roic"]
        else:
            d["_effective_roe"] = roe_val

        # Effective yield
        d["_effective_yield"] = (
            d.get("shareholder_yield")
            if d.get("shareholder_yield") is not None
            else d.get("dividend_yield")
        )

        # Effective valuation multiple (ev_ebitda or ev_ebit; fallback to pbr only when no EV metrics exist)
        if has_ev_metrics:
            d["_effective_ev"] = (
                d.get("ev_ebitda")
                if d.get("ev_ebitda") is not None
                else d.get("ev_ebit")
            )
        else:
            d["_effective_ev"] = d.get("pbr")

        # Effective net cash ratio (1.0 / net_cash_multiple)
        nc_mult = d.get("net_cash_multiple")
        if nc_mult is not None and nc_mult != 0:
            d["_effective_nc_ratio"] = 1.0 / nc_mult
        else:
            d["_effective_nc_ratio"] = None

    metrics_config: list[
        tuple[
            str,
            bool,
            float,
            Callable[[float], bool],
            Callable[[float], float] | None,
        ]
    ] = [
        # (key, reverse [True=higher is better], max_pts, valid_fn, cap_fn)
        ("_effective_roe", True, 30.0, lambda v: v > 0, None),
        ("roic", True, 20.0, lambda v: v > 0, None),
        ("_effective_yield", True, 15.0, lambda v: v >= 0, None),
        (
            "peg_ratio",
            False,
            15.0,
            lambda v: v > 0,
            lambda v: max(0.1, float(v)),
        ),
        ("div_growth_3y", True, 20.0, lambda v: v > 0, None),
        ("predicted_per", False, 10.0, lambda v: v > 0, None),
        ("_effective_ev", False, 10.0, lambda v: v > 0, None),
        ("relative_52w", False, 10.0, lambda v: v >= 0, None),
        (
            "payout_ratio_total",
            True,
            10.0,
            lambda v: v >= 0,
            lambda v: min(100.0, float(v)),
        ),
        (
            "_effective_nc_ratio",
            True,
            10.0,
            lambda v: math.isfinite(v),
            lambda v: min(2.0, max(-2.0, float(v))),
        ),
    ]

    for key, reverse, max_pts, valid_fn, cap_fn in metrics_config:
        valid_stocks = [d for d in data if d.get(key) is not None and valid_fn(d[key])]
        if not valid_stocks:
            continue

        def get_val(
            d: dict,
            target_key: str = key,
            target_cap_fn: Callable[[float], float] | None = cap_fn,
        ) -> float:
            val = float(d[target_key])
            if target_cap_fn is not None:
                val = target_cap_fn(val)
            return val

        sorted_stocks = sorted(valid_stocks, key=get_val, reverse=reverse)
        n = len(sorted_stocks)
        if n == 1:
            sorted_stocks[0]["rel_score"] += round(max_pts)
            continue

        # Map tied values to average percentile rank
        val_to_pct = {}
        i = 0
        while i < n:
            j = i
            v = get_val(sorted_stocks[i])
            while j < n and get_val(sorted_stocks[j]) == v:
                j += 1
            avg_rank_idx = (i + j - 1) / 2.0
            pct = (n - 1 - avg_rank_idx) / (n - 1)
            val_to_pct[v] = pct
            i = j

        for d in valid_stocks:
            v = get_val(d)
            d["rel_score"] += round(val_to_pct[v] * max_pts)

    # Clean up temporary keys
    for d in data:
        d.pop("_effective_roe", None)
        d.pop("_effective_yield", None)
        d.pop("_effective_ev", None)
        d.pop("_effective_nc_ratio", None)

    return data


def get_market_cap_bonus_jpy(market_cap_jpy: float | None) -> int:
    """Calculate Market Cap Bonus for Japanese stocks (Max 30 points)."""
    if market_cap_jpy is None:
        return 0
    if market_cap_jpy >= 1_000_000_000_000:  # 1 trillion JPY
        return 30
    if market_cap_jpy >= 300_000_000_000:  # 300 billion JPY
        return 20
    if market_cap_jpy >= 100_000_000_000:  # 100 billion JPY
        return 10
    return 0


def get_market_cap_bonus_usd(market_cap_usd: float | None) -> int:
    """Calculate Market Cap Bonus for US stocks in USD (Max 30 points).

    Scale matched to US market structure:
    - >= $100B (Mega Cap): +30 pts
    - >= $30B (Large Cap): +20 pts
    - >= $10B (Mid-Large Cap): +10 pts
    - < $10B: 0 pts
    """
    if market_cap_usd is None:
        return 0
    if market_cap_usd >= 100_000_000_000:  # $100 Billion USD
        return 30
    if market_cap_usd >= 30_000_000_000:  # $30 Billion USD
        return 20
    if market_cap_usd >= 10_000_000_000:  # $10 Billion USD
        return 10
    return 0


def calculate_us_base_score(
    roe: float | None = None,
    roic: float | None = None,
    shareholder_yield: float | None = None,
    peg_ratio: float | None = None,
    div_growth_3y: float | None = None,
    predicted_per: float | None = None,
    ev_ebit: float | None = None,
    relative_52w: float | None = None,
    payout_ratio_total: float | None = None,
    negative_equity: bool = False,
    net_cash_multiple: float | None = None,
    sector: str | None = None,
    is_financial: bool = False,
) -> int:
    """Calculate US stock absolute valuation score (Max 150 points total).

    Alias/wrapper for unified calculate_base_score.
    """
    return calculate_base_score(
        roe=roe,
        roic=roic,
        shareholder_yield=shareholder_yield,
        peg_ratio=peg_ratio,
        div_growth_3y=div_growth_3y,
        predicted_per=predicted_per,
        ev_ebit=ev_ebit,
        relative_52w=relative_52w,
        payout_ratio_total=payout_ratio_total,
        negative_equity=negative_equity,
        net_cash_multiple=net_cash_multiple,
        sector=sector,
        is_financial=is_financial,
    )


def calculate_us_relative_scores(
    data: list[dict],
) -> list[dict]:
    """Calculate US stock relative scores based on percentile rank (Max 150 pts total).

    Alias/wrapper for unified calculate_relative_scores.
    """
    return calculate_relative_scores(data)
