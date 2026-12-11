"""Stock watchlist data models for Japanese and US stock analysis."""

from dataclasses import dataclass


@dataclass(slots=True)
class BaseStockData:
    """Base stock watchlist data model with common financial indicators."""

    ticker: str
    name: str
    market: str
    sector: str
    current_price: float | None = None
    market_cap: float | None = None

    # Financial indicators
    roe: float | None = None
    roic: float | None = None
    dividend_yield: float | None = None
    peg_ratio: float | None = None
    div_growth_3y: float | None = None
    predicted_per: float | None = None
    pbr: float | None = None
    relative_52w: float | None = None
    payout_ratio_total: float | None = None
    payout_ratio: float | None = None

    # Total shareholder yield (common to both JP & US)
    shareholder_yield: float | None = None
    net_cash_multiple: float | None = (
        None  # ネットキャッシュ倍率 (時価総額 / ネットキャッシュ)
    )
    score: int = 0


@dataclass(slots=True)
class CSVStockData(BaseStockData):
    """Stock watchlist data model from Japanese CSV metrics with scoring."""

    ev_ebitda: float | None = None  # EV/EBITDA
    is_jpx400: bool = False
    is_jpx_mid_small: bool = False


@dataclass(slots=True)
class USStockData(BaseStockData):
    """Stock watchlist data model for US stocks with scoring."""

    buyback_yield: float | None = None  # 自社株買い利回り
    ev_ebit: float | None = None  # EV/EBIT
    is_sp500: bool = False


# Alias for unified naming
StockData = CSVStockData
